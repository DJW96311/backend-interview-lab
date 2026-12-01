import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

import app


def lesson(key):
    return {
        "id": key,
        "title": key,
        "question": "什么是事务？",
        "teach": "并发控制",
        "points": ["原子性"],
        "followup": "提交失败会怎样？",
        "transfer": "如何避免重复扣款？",
        "followup_points": ["说明提交失败的三种状态"],
        "transfer_points": ["使用幂等键与唯一约束"],
        "sources": [],
    }


class BackendTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "STUDY_DB": str(Path(temp.name) / "test.sqlite3"),
                    "DEEPSEEK_API_KEY": "",
                },
            )
        )
        lessons = {str(n): lesson(str(n)) for n in range(8)}
        self.enterContext(
            patch.object(
                app,
                "catalog",
                return_value=(
                    {
                        "modules": [{"id": "m", "lessons": list(lessons.values())}],
                        "sources": [],
                    },
                    lessons,
                ),
            )
        )
        self.clock = self.enterContext(patch.object(app, "now"))
        self.clock.return_value = datetime(2026, 12, 1, 12, tzinfo=app.LOCAL_TZ)
        self.client = self.enterContext(TestClient(app.app))

    def submission(self, **changes):
        payload = {
            "lesson_id": "0",
            "answer": "一起提交或回滚",
            "mode": "self",
            "score": 2,
            "request_id": str(uuid4()),
        }
        return payload | changes

    def state(self):
        res = self.client.get("/api/state")
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def test_learning_history_persists_and_mastery_requires_another_day(self):
        data = self.submission(score=3)
        self.assertEqual(self.client.post("/api/attempts", json=data).status_code, 200)
        retry = self.client.post("/api/attempts", json=data)
        self.assertEqual(retry.status_code, 200)
        conflict = self.client.post("/api/attempts", json=data | {"answer": "新答案"})
        self.assertEqual(conflict.status_code, 409)
        self.client.post("/api/attempts", json=self.submission(score=3))
        # Simulate a clean restart of the server's database initialization.
        app.init_db()
        state = self.state()
        self.assertEqual(len(state["attempts"]), 2)
        self.assertEqual(state["progress"]["0"]["stage"], "review")
        self.assertEqual(state["progress"]["0"]["due_date"], "2026-12-08")
        self.clock.return_value = datetime(2026, 12, 8, 12, tzinfo=app.LOCAL_TZ)
        res = self.client.post(
            "/api/attempts", json=self.submission(score=3, prompt="如何避免重复扣款？")
        )
        self.assertEqual(res.json()["attempt"]["prompt"], "如何避免重复扣款？")
        self.assertEqual(self.state()["progress"]["0"]["stage"], "mastered")
        self.client.post("/api/attempts", json=self.submission(score=0))
        self.assertEqual(self.state()["progress"]["0"]["due_date"], "2026-12-09")
        self.assertEqual(self.state()["progress"]["0"]["stage"], "learning")

    def test_weak_answer_and_manual_override(self):
        self.client.post("/api/attempts", json=self.submission(score=0))
        plan = self.state()["plan"]
        self.assertEqual((plan[0]["lesson_id"], plan[0]["date"]), ("0", "2026-12-02"))
        res = self.client.put("/api/schedule/0", json={"date": "2026-12-12"})
        self.assertEqual(res.status_code, 200, res.text)
        move = lambda: next(p for p in self.state()["plan"] if p["lesson_id"] == "0")
        self.assertTrue(move()["manual"])
        self.assertEqual(move()["date"], "2026-12-12")
        self.client.put("/api/schedule/0", json={"date": None})
        self.assertFalse(move()["manual"])
        self.assertEqual(move()["date"], "2026-12-02")

    def test_deadline_budget_and_protected_data(self):
        self.assertEqual(len({x["date"] for x in self.state()["plan"]}), 8)
        self.client.put(
            "/api/settings",
            json={
                "goal_date": "2026-12-02",
                "weekday_minutes": 60,
                "weekend_minutes": 90,
            },
        )
        s = self.state()
        self.assertEqual(len([p for p in s["plan"] if p["date"] == s["today"]]), 2)
        self.assertIn("目标日期后", s["revision_note"])
        self.assertEqual(self.client.get("/.env").status_code, 404)
        self.assertEqual(self.client.get("/data/study.sqlite3").status_code, 404)
        self.assertEqual(
            self.client.get("/api/state", headers={"Host": "other.test"}).status_code,
            400,
        )
        res = self.client.post(
            "/api/attempts",
            json=self.submission(),
            headers={"Origin": "https://other.test"},
        )
        self.assertEqual(res.status_code, 403)

    def test_ai_is_explicit_can_fall_back_and_deduplicates(self):
        payload = self.submission(mode="ai")
        res = self.client.post("/api/attempts", json=payload)
        self.assertEqual(res.status_code, 503)
        self.assertEqual(self.state()["attempts"], [])
        self.assertEqual(
            self.client.post(
                "/api/attempts", json=payload | {"mode": "self"}
            ).status_code,
            200,
        )
        with (
            patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-only"}),
            patch("app.httpx.post") as call,
        ):
            call.return_value.json.return_value = {
                "choices": [
                    {
                        "message": {
                            "content": '{"score":2,"feedback":"能解释原子性，需补充隔离性。","followup":"两个会话同时提交会怎样？"}'
                        }
                    }
                ]
            }
            payload = self.submission(mode="ai", score=None)
            res = self.client.post("/api/attempts", json=payload)
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json()["attempt"]["mode"], "ai")
            self.assertEqual(
                self.client.post("/api/attempts", json=payload).status_code, 200
            )
            call.assert_called_once()
            self.assertEqual(call.call_args.kwargs["json"]["model"], "deepseek-flash")

    def test_followup_and_transfer_use_their_own_rubrics(self):
        card = lesson("0")
        with patch.object(
            app,
            "request_coach",
            return_value=app.Grade(score=2, feedback="反馈", followup="追问"),
        ) as call:
            for field in ("followup", "transfer"):
                res = self.client.post(
                    "/api/attempts", json=self.submission(mode="ai", prompt=card[field])
                )
                self.assertEqual(res.status_code, 200, res.text)
                self.assertEqual(
                    call.call_args.args[1]["本轮评分要点"], card[field + "_points"]
                )
            self.client.post(
                "/api/attempts",
                json=self.submission(mode="ai", prompt="模型生成的追问"),
            )
            self.assertNotIn("本轮评分要点", call.call_args.args[1])
            self.assertEqual(
                call.call_args.args[1]["原题背景（供理解主题）"], card["points"]
            )
        res = self.client.post(
            "/api/attempts", json=self.submission(prompt=card["followup"])
        )
        self.assertEqual(res.json()["attempt"]["followup"], card["transfer"])

    def test_reload_env_and_extreme_future_date(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(app, "ROOT", Path(folder)),
            patch.dict(os.environ),
        ):
            os.environ.pop("DEEPSEEK_API_KEY", None)
            self.assertFalse(self.state()["ai"]["configured"])
            (Path(folder) / ".env").write_text(
                "DEEPSEEK_API_KEY=unit-test-key", encoding="utf-8-sig"
            )
            state = self.state()
            self.assertTrue(state["ai"]["configured"])
            self.assertNotIn("unit-test-key", str(state))
            os.environ["DEEPSEEK_API_KEY"] = ""
            self.assertFalse(self.state()["ai"]["configured"])
        result = self.client.put("/api/schedule/0", json={"date": "9999-12-31"})
        self.assertEqual(result.status_code, 200)
        self.client.put(
            "/api/settings",
            json={
                "goal_date": "9999-12-31",
                "weekday_minutes": 30,
                "weekend_minutes": 30,
            },
        )
        self.assertEqual(self.state()["plan"][-1]["date"], "9999-12-31")

    def test_coach_plan_respects_schedule_and_minimizes_fields(self):
        self.assertEqual(self.client.post("/api/coach-plan").status_code, 503)
        self.client.post(
            "/api/attempts", json=self.submission(score=0, answer="仅本机可见的原答案")
        )
        before = self.state()
        planned_date = next(p["date"] for p in before["plan"] if p["lesson_id"] == "0")
        with (
            patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-only"}),
            patch("app.httpx.post") as call,
        ):
            call.return_value.json.return_value = {
                "choices": [
                    {
                        "message": {
                            "content": '{"items":[{"lesson_id":"0","reason":"先复述事务边界，再举例。"}]}'
                        }
                    }
                ]
            }
            res = self.client.post("/api/coach-plan")
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json()["items"][0]["date"], planned_date)
            self.assertNotIn("仅本机可见的原答案", str(call.call_args.kwargs["json"]))
            self.assertEqual(self.state()["plan"], before["plan"])
            call.return_value.json.return_value = {
                "choices": [
                    {
                        "message": {
                            "content": '{"items":[{"lesson_id":"another-lesson","reason":"随意添加"}]}'
                        }
                    }
                ]
            }
            self.assertEqual(self.client.post("/api/coach-plan").status_code, 503)

    def test_ai_malformed_feedback_keeps_db_clean(self):
        with (
            patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-only"}),
            patch("app.httpx.post") as call,
        ):
            call.return_value.json.return_value = {
                "choices": [{"message": {"content": '{"score":99}'}}]
            }
            res = self.client.post(
                "/api/attempts", json=self.submission(mode="ai", score=None)
            )
            self.assertEqual(res.status_code, 503)
            self.assertEqual(self.state()["attempts"], [])


if __name__ == "__main__":
    unittest.main()
