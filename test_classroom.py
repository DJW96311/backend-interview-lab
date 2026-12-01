"""Interaction modes follow actual classroom and graded evidence across visits."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

import app


class ClassroomTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, {"STUDY_DB": str(Path(folder) / "class.db")})
        )
        self.client = self.enterContext(TestClient(app.app))

    def predict(self, key, success, identifier=None):
        right = app.activities()[key]["correct"]
        return self.client.post(
            f"/api/learning/{key}/checkpoint",
            json={
                "event_id": identifier or str(uuid4()),
                "choice": right if success else 1 - right,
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
        self.assertEqual((retry["mode"], retry["correct"]), ("challenge", True))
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

    def test_authored_exercises_and_valid_transfer_rubrics(self):
        lessons = app.catalog()[1]
        self.assertEqual(set(lessons), set(app.activities()))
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
