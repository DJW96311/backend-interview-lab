"""Interaction modes follow actual classroom and graded evidence across visits."""

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

import app
from storage import database
from tutor_chat import ChatQuestion, prompt


class ClassroomTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, {"STUDY_DB": str(Path(folder) / "class.db")})
        )
        self.client = self.enterContext(TestClient(app.app))

    def predict(self, key, success, identifier=None, **extra):
        right = app.activities()[key]["correct"]
        return self.client.post(
            f"/api/learning/{key}/checkpoint",
            json={
                "event_id": identifier or str(uuid4()),
                "choice": right if success else 1 - right,
                **extra,
            },
        )

    def grade(self, key, score):
        response = self.client.post(
            "/api/attempts",
            json={
                "lesson_id": key,
                "answer": "我用一个小例子复述这个过程。",
                "score": score,
                "mode": "self",
                "request_id": str(uuid4()),
            },
        )
        self.assertEqual(response.status_code, 200)

    def test_prediction_feedback_resume_and_grading_are_independent(self):
        key = "m01-01"
        url = "/api/learning/" + key
        self.assertEqual(self.client.get(url).json()["mode"], "guided")
        self.assertEqual(
            self.client.put(url + "/step", json={"step": 1}).json()["step"], 1
        )
        identifier = str(uuid4())
        miss = self.predict(key, False, identifier).json()
        self.assertEqual((miss["mode"], miss["correct"]), ("remedial", False))
        self.assertEqual(
            self.predict(key, False, identifier).json()["checkpoint"]["attempts"], 1
        )
        self.assertEqual(self.predict(key, True, identifier).status_code, 409)
        retry = self.predict(key, True).json()
        self.assertEqual((retry["mode"], retry["correct"]), ("guided", True))
        self.assertTrue(retry["checkpoint"]["had_error"])
        self.assertEqual(self.client.get("/api/state").json()["attempts"], [])
        app.init_classroom()
        self.assertEqual(self.client.get(url).json()["step"], 2)
        self.grade(key, 1)
        res = self.client.get(url).json()
        self.assertEqual((res["mode"], res["step"]), ("remedial", None))
        self.assertTrue(res["checkpoint"]["superseded"])
        plan = self.client.get("/api/state").json()["plan"]
        self.assertEqual(
            next(row for row in plan if row["lesson_id"] == key)["interaction"],
            "remedial",
        )
        self.grade(key, 2)
        plan = self.client.get("/api/state").json()["plan"]
        self.assertEqual(
            next(row for row in plan if row["lesson_id"] == key)["interaction"],
            "transfer",
        )

    def test_recent_outcomes_affect_new_lesson_of_same_module(self):
        for lesson in ("m01-01", "m01-02"):
            self.predict(lesson, False).raise_for_status()
        self.assertEqual(
            self.client.get("/api/learning/m01-03").json()["mode"], "remedial"
        )
        self.assertEqual(
            self.client.get("/api/learning/m02-01").json()["mode"], "guided"
        )
        for lesson in ("m01-01", "m01-02"):
            self.grade(lesson, 2)
        self.assertEqual(
            self.client.get("/api/learning/m01-03").json()["mode"], "challenge"
        )

    def test_confidence_changes_feedback_without_creating_formal_attempts(self):
        cases = [
            ("unsure", True, False, "guided"),
            ("sure", True, False, "challenge"),
            ("unsure", False, False, "remedial"),
            ("sure", False, False, "remedial"),
            ("unsure", True, True, "guided"),
            ("sure", True, True, "guided"),
            (None, True, False, "challenge"),
        ]
        feedback = []
        for key, (confidence, right, helped, mode) in zip(app.activities(), cases):
            with self.subTest(
                key=key, confidence=confidence, right=right, helped=helped
            ):
                if helped:
                    self.client.post(
                        f"/api/teacher-memory/help/{key}",
                        json={"event_id": str(uuid4())},
                    ).raise_for_status()
                received = self.predict(key, right, confidence=confidence).json()
                resumed = self.client.get(f"/api/learning/{key}").json()
                check = resumed["checkpoint"]
                self.assertEqual(check, {**received["submitted"], "superseded": False})
                self.assertEqual(
                    (check["confidence"], check["correct"], check["used_help"]),
                    (confidence, right, helped),
                )
                self.assertEqual(resumed["mode"], mode)
                feedback.append(check["feedback"])
        self.assertNotEqual(feedback[0], feedback[1])
        self.assertNotEqual(feedback[2], feedback[3])
        self.assertNotEqual(feedback[0]["next_step"], feedback[4]["next_step"])
        self.assertNotEqual(feedback[1]["next_step"], feedback[5]["next_step"])
        self.assertTrue(all(f["next_step"] for f in feedback))
        self.assertEqual(self.client.get("/api/state").json()["attempts"], [])

    def test_replay_returns_the_original_feedback_after_a_second_prediction(self):
        key, event = "m01-01", str(uuid4())
        original = self.predict(key, False, event, confidence="sure").json()[
            "submitted"
        ]
        self.assertFalse(original["used_help"])
        repeat = self.predict(key, True, confidence="unsure", assisted=True).json()[
            "submitted"
        ]
        self.assertTrue(repeat["used_help"])
        replay = self.predict(key, False, event, confidence="sure").json()
        self.assertEqual(replay["checkpoint"], {**repeat, "superseded": False})
        self.assertEqual(replay["submitted"], original)
        self.assertEqual(
            self.predict(key, False, event, confidence="unsure").status_code, 409
        )
        self.assertEqual(
            self.predict(
                key, False, event, confidence="sure", assisted=True
            ).status_code,
            409,
        )
        self.assertEqual(self.predict(key, False, confidence="other").status_code, 422)
        with database() as db:
            rows = db.execute(
                "SELECT choice,confidence FROM classroom_checks ORDER BY id"
            ).fetchall()
            self.assertEqual(
                [tuple(row) for row in rows],
                [
                    (original["choice"], "sure"),
                    (repeat["choice"], "unsure"),
                ],
            )
        lines = self.client.get("/api/teacher-memory").json()["episodes"][0]["lines"]
        self.assertIn("有把握", lines[0])
        self.assertIn("不确定", lines[1])

    def test_tutor_receives_only_observed_confidence_and_support(self):
        key = "m01-01"
        progress = self.predict(key, False, confidence="sure").json()
        question = ChatQuestion(request_id=uuid4(), question="我漏看了什么条件？")

        def tutor_state():
            system = prompt(app.get_lesson(key), progress, 1, question)[0]["content"]
            return json.loads(system.split("本课材料与教学提示：")[1])["本课学习状态"]

        self.assertEqual(tutor_state()["作答前自己标注的把握"], "有把握")
        self.assertFalse(tutor_state()["当时是否经过讲解或提示"])
        progress["checkpoint"].update(confidence=None, used_help=None)
        self.assertEqual(tutor_state()["作答前自己标注的把握"], "未标注")
        self.assertIsNone(tutor_state()["当时是否经过讲解或提示"])
        progress["checkpoint"]["superseded"] = True
        self.assertNotIn("作答前自己标注的把握", tutor_state())

    def test_authored_exercises_and_valid_transfer_rubrics(self):
        lessons = app.catalog()[1]
        self.assertEqual(set(lessons), set(app.activities()))
        shopping = self.client.get("/api/tutorials").json()["m01-01"]["pedagogy"]
        self.assertEqual(
            [label for label, _ in shopping["walkthrough"]],
            ["写下 a = ['茶']", "执行 b = a", "执行 b.append('糖') 后再打印 a"],
        )
        self.assertEqual(
            len({lesson["transfer"] for lesson in lessons.values()}), len(lessons)
        )
        for key, question in app.activities().items():
            with self.subTest(key=key):
                self.assertEqual(len(set(question["options"])), 2)
                self.assertIn(question["correct"], (0, 1))
                self.assertTrue(
                    all(
                        question[item].strip()
                        for item in ("scene", "prompt", "hint", "why")
                    )
                )
                self.assertTrue(lessons[key]["transfer_points"])
                if key.startswith(("infra-", "app-")):
                    self.assertEqual(lessons[key]["transfer"], question["transfer"])
                    self.assertEqual(
                        lessons[key]["transfer_points"], question["transfer_points"]
                    )
        self.assertEqual(
            self.client.get("/api/learning/does-not-exist").status_code, 404
        )
        self.assertEqual(
            self.client.put("/api/learning/m01-01/step", json={"step": 4}).status_code,
            422,
        )


class LegacyClassroomTests(unittest.TestCase):
    def test_existing_database_migrates_without_inventing_confidence_or_help(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.db"
            event = str(uuid4())
            db = sqlite3.connect(path)
            with db:
                db.execute("""CREATE TABLE classroom_checks (
                    id INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL,
                    lesson_id TEXT NOT NULL, choice INTEGER NOT NULL,
                    correct INTEGER NOT NULL, created_at TEXT NOT NULL)""")
                db.execute(
                    "INSERT INTO classroom_checks VALUES(1,?,'m01-01',0,1,?)",
                    (event, app.now().isoformat()),
                )
            db.close()
            with (
                patch.dict(os.environ, {"STUDY_DB": str(path)}),
                TestClient(app.app) as client,
            ):
                app.init_classroom()
                url = "/api/learning/m01-01"
                check = client.get(url).json()["checkpoint"]
                self.assertEqual(check["event_id"], event)
                self.assertIsNone(check["confidence"])
                self.assertIsNone(check["used_help"])
                retried = client.post(
                    url + "/checkpoint", json={"event_id": event, "choice": 0}
                )
                self.assertEqual(
                    {**retried.json()["submitted"], "superseded": False}, check
                )
