import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

import app
import teacher_index
import teacher_memory as memory
from planner import learning_progress
from storage import database


class TeacherMemoryTests(unittest.TestCase):
    def setUp(self):
        base = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(
                os.environ,
                {"STUDY_DB": str(Path(base) / "study.db"), "DEEPSEEK_API_KEY": ""},
            )
        )
        self.client = self.enterContext(TestClient(app.app))
        self.first, self.next = "m01-01", "m01-02"
        self.path = "/api/teacher-memory"

    def state(self):
        result = self.client.get(self.path)
        result.raise_for_status()
        return result.json()

    def help(self, lesson, key=None):
        return self.client.post(
            self.path + "/help/" + lesson, json={"event_id": key or str(uuid4())}
        )

    def check(self, correct):
        right = app.get_activity(self.first)["correct"]
        return self.client.post(
            "/api/learning/" + self.first + "/checkpoint",
            json={"event_id": str(uuid4()), "choice": right if correct else 1 - right},
        ).json()

    def chat(self, lesson, question, key=None):
        response = self.client.post(
            "/api/tutor-chat/" + lesson,
            json={"question": question, "request_id": key or str(uuid4())},
        )
        response.raise_for_status()
        return [json.loads(line) for line in response.iter_lines() if line]

    def drain(self):
        memory.drain(app.get_lesson, app.get_activity)

    def test_observed_help_is_a_teaching_signal_with_reversible_evidence(self):
        self.assertEqual(self.state()["total"], 0)
        event = str(uuid4())
        self.help(self.first, event).raise_for_status()
        self.help(self.first, event).raise_for_status()
        self.assertEqual(self.help(self.next, event).status_code, 409)
        self.assertEqual(self.state()["preference"]["value"], "auto")
        self.check(False)
        correct = self.check(True)
        self.assertTrue(correct["checkpoint"]["used_help"])
        self.assertEqual(correct["mode"], "guided")
        self.help(self.next).raise_for_status()
        state = self.state()
        self.assertEqual(
            (state["preference"]["origin"], len(state["preference"]["evidence"])),
            ("inferred", 2),
        )
        old = next(e for e in state["episodes"] if e["lesson_id"] == self.first)
        self.assertEqual(len(old["lines"]), 3)
        self.drain()
        memory.init_memory()
        self.assertEqual(
            len(self.client.get(self.path + "/episode/" + old["key"]).json()["lines"]),
            3,
        )
        self.client.delete(self.path + "/episode/" + old["key"]).raise_for_status()
        self.assertEqual(self.state()["preference"]["value"], "auto")
        self.assertEqual(
            self.client.get(self.path + "/episode/" + old["key"]).status_code, 404
        )
        self.assertIsNone(
            self.client.get("/api/learning/" + self.first).json()["checkpoint"]
        )
        self.help(self.first).raise_for_status()
        self.drain()
        self.assertEqual(
            len(self.client.get(self.path + "/episode/" + old["key"]).json()["lines"]),
            1,
        )
        self.client.put(
            self.path + "/preference", json={"value": "auto"}
        ).raise_for_status()
        self.assertEqual(self.state()["preference"]["value"], "auto")

    def test_preference_is_explicit_and_survives_replay_and_restart(self):
        key = str(uuid4())
        packets = self.chat(self.first, "以后先让我猜，再讲原因。", key)
        self.assertEqual(packets[-1]["type"], "done")
        state = self.state()
        self.assertEqual(state["preference"]["origin"], "chat")
        self.assertEqual(
            self.client.get("/api/learning/" + self.next).json()["preferred_step"], 2
        )
        self.client.put(
            self.path + "/preference", json={"value": "diagram"}
        ).raise_for_status()
        self.chat(self.first, "以后先让我猜，再讲原因。", key)
        memory.init_memory()
        self.assertEqual(
            self.client.get("/api/learning/" + self.next).json()["preferred_step"], 1
        )
        self.assertFalse(memory.accept_request("我在想，如果以后先让我猜，会怎样？"))

    def test_local_retrieval_cross_lesson_and_forgetting_with_stale_hit(self):
        self.chat(self.first, "我做的列表出现共享引用，第二个请求也变了")
        self.drain()
        episode = self.state()["episodes"][0]
        hits = teacher_index.retrieve("共享引用和列表", lesson_id=self.next)
        self.assertIn(episode["key"], [r["key"] for r in hits["memory"]])
        calls = []

        async def vendor(_key, _model, messages):
            calls.append(json.dumps(messages, ensure_ascii=False))
            yield "先从列表的引用看起。"

        with (
            patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-only"}),
            patch("tutor_chat.deepseek_stream", vendor),
        ):
            packets = self.chat(self.next, "共享引用和列表是怎么回事")
            self.assertIn(
                "memory",
                [
                    s["kind"]
                    for e in packets
                    if e["type"] == "evidence"
                    for s in e["sources"]
                ],
            )
            self.assertIn("第二个请求也变了", calls[-1])
            self.client.delete(
                self.path + "/episode/" + episode["key"]
            ).raise_for_status()
            with patch("teacher_index.retrieve", return_value=hits):
                packets = self.chat(self.next, "继续阐述这件事")
            self.assertNotIn("第二个请求也变了", calls[-1])
            self.assertNotIn("先从列表的引用看起", calls[-1])
            self.assertFalse(
                [
                    s
                    for e in packets
                    if e["type"] == "evidence"
                    for s in e["sources"]
                    if s["kind"] == "memory"
                ]
            )
        history = self.client.get("/api/tutor-chat/" + self.next).json()["turns"]
        self.assertFalse([s for s in history[0]["evidence"] if s["kind"] == "memory"])

    def test_offline_tutor_remembers_the_choice_and_gives_the_authored_hint(self):
        self.check(False)
        self.check(True)
        packets = self.chat(
            self.first, "我上次在共享引用选错了哪个选项？请引用我的学习经历。"
        )
        self.assertTrue(
            any(
                s["kind"] == "memory"
                for p in packets
                if p["type"] == "evidence"
                for s in p["sources"]
            )
        )
        answer = "".join(p["text"] for p in packets if p["type"] == "delta")
        self.assertIn("判断有误", answer)
        self.assertIn("判断正确", answer)
        lesson = "app-python-02"
        packets = self.chat(lesson, "给我一点提示，让我先猜")
        answer = "".join(p["text"] for p in packets if p["type"] == "delta")
        self.assertIn(app.get_activity(lesson)["hint"], answer)
        result = self.client.post(
            "/api/learning/" + lesson + "/checkpoint",
            json={
                "event_id": str(uuid4()),
                "choice": app.get_activity(lesson)["correct"],
            },
        ).json()
        self.assertTrue(result["checkpoint"]["used_help"])
        self.assertEqual(result["mode"], "guided")

    def test_walkthrough_counts_as_support_but_does_not_infer_hint_preference(self):
        for lesson in [self.first, self.next]:
            self.client.post(
                self.path + "/help/" + lesson,
                json={"event_id": str(uuid4()), "kind": "walk"},
            ).raise_for_status()
        self.assertEqual(self.state()["preference"]["value"], "auto")
        result = self.check(True)
        self.assertTrue(result["checkpoint"]["used_help"])
        self.assertEqual(result["mode"], "guided")

    def test_forgotten_grade_used_only_in_calendar_and_partial_course_name(self):
        self.check(False)
        packets = self.chat(self.first, "我上次在 Redis 那道题里选了哪个选项？")
        self.assertTrue(any("找不到" in p.get("text", "") for p in packets))
        sources = next(p["sources"] for p in packets if p["type"] == "evidence")
        self.assertFalse(any(s["kind"] == "memory" for s in sources))
        self.client.post(
            "/api/attempts",
            json={
                "lesson_id": self.first,
                "answer": "需要复习",
                "mode": "self",
                "score": 0,
                "request_id": str(uuid4()),
            },
        ).raise_for_status()
        self.assertEqual(
            self.client.get("/api/learning/" + self.first).json()["mode"], "remedial"
        )
        self.client.delete(
            self.path + "/episode/" + self.state()["episodes"][0]["key"]
        ).raise_for_status()
        self.assertEqual(
            self.client.get("/api/learning/" + self.first).json()["mode"], "guided"
        )
        self.assertIn(self.first, self.client.get("/api/state").json()["progress"])

    def test_named_lesson_limits_history_and_explanation(self):
        target = self.first
        self.check(False)
        self.check(True)
        ask = "之前的共享引用例子，我对茶和糖做过怎样的预测？"
        self.chat("app-python-03", ask)
        self.drain()
        packets = self.chat("app-python-03", ask)
        answer = "".join(p["text"] for p in packets if p["type"] == "delta")
        self.assertIn(app.get_activity(target)["why"], answer)
        self.assertNotIn(app.get_activity("app-python-03")["why"], answer)
        cited = [
            s["key"]
            for p in packets
            if p["type"] == "evidence"
            for s in p["sources"]
            if s["kind"] == "memory"
        ]
        self.assertTrue(cited and all(key.startswith(target + "@") for key in cited))
        key = next(
            e["key"] for e in self.state()["episodes"] if e["lesson_id"] == target
        )
        self.client.delete(self.path + "/episode/" + key).raise_for_status()
        answer = "".join(
            p["text"] for p in self.chat("app-python-03", ask) if p["type"] == "delta"
        )
        self.assertIn("找不到", answer)
        self.assertNotIn("选了", answer)

    def test_previous_day_help_and_legacy_prediction(self):
        yesterday = (datetime.now(memory.TZ) - timedelta(days=1)).isoformat()
        with database() as db:
            db.execute(
                "INSERT INTO teacher_help(event_id,lesson_id,created_at,kind) VALUES(?,?,?,'hint')",
                (str(uuid4()), self.first, yesterday),
            )
            db.execute(
                "INSERT INTO classroom_checks(event_id,lesson_id,choice,correct,created_at) VALUES(?,?,0,1,?)",
                (str(uuid4()), self.next, yesterday),
            )
        self.assertFalse(self.check(True)["checkpoint"]["used_help"])
        old = self.client.get("/api/learning/" + self.next).json()
        self.assertIsNone(old["checkpoint"]["used_help"])
        self.assertTrue(old["checkpoint"]["superseded"])

    def test_missing_episode_rebuilt_after_index_loss(self):
        self.help(self.first).raise_for_status()
        self.drain()
        key = self.state()["episodes"][0]["key"]
        teacher_index.forget_memory(key)
        teacher_index.upsert_memory("old-test-key", "obsolete", "无效经历", "/memory")
        memory.reconcile_index()
        self.drain()
        self.assertEqual(teacher_index.memory_keys(), {key})

    def test_same_question_next_day_is_recall_not_transfer(self):
        rows = [
            {"lesson_id": "a", "score": 3, "prompt": "相同情境", "created_at": day}
            for day in ("2026-12-01", "2026-11-30")
        ]
        self.assertEqual(learning_progress(rows)["a"]["stage"], "review")
        rows[0]["prompt"] = "换条件解释"
        self.assertEqual(learning_progress(rows)["a"]["stage"], "mastered")
