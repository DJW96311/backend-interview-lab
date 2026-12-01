import os
import tempfile
import unittest
from collections import Counter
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


class PredictionPlanTests(unittest.TestCase):
    key = "m05-01"
    board_key = "m05-02"

    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        path = str(Path(directory) / "study.db")
        self.enterContext(patch.dict(os.environ, STUDY_DB=path))
        # An installation predating assistance tracking can have correct predictions.
        with app.database() as db:
            db.execute(
                """CREATE TABLE classroom_checks (
                id INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL, lesson_id TEXT NOT NULL,
                choice INTEGER NOT NULL, correct INTEGER NOT NULL, created_at TEXT NOT NULL)"""
            )
            db.execute(
                "INSERT INTO classroom_checks VALUES (1,?,?,?,1,?)",
                (
                    str(uuid4()),
                    "m04-01",
                    app.activities()["m04-01"]["correct"],
                    "2026-11-30T15:00:00+08:00",
                ),
            )
        self.clock = self.enterContext(patch.object(app, "now"))
        self.day(1)
        self.client = self.enterContext(TestClient(app.app))

    def day(self, day, hour=12):
        self.clock.return_value = datetime(2026, 12, day, hour, tzinfo=app.LOCAL_TZ)

    def predict(self, key, right, **fields):
        answer = app.activities()[key]["correct"]
        self.client.post(
            f"/api/learning/{key}/checkpoint",
            json={"event_id": str(uuid4()), "choice": answer if right else 1 - answer}
            | fields,
        ).raise_for_status()

    def grade(self, key, score):
        self.client.post(
            "/api/attempts",
            json={
                "request_id": str(uuid4()),
                "lesson_id": key,
                "answer": "测试回答",
                "mode": "self",
                "score": score,
            },
        ).raise_for_status()

    def arrange_handshake(self, correct, event_id=None):
        placement = (
            ["start", "reply", "finish"] if correct else ["finish", "start", "reply"]
        )
        response = self.client.post(
            f"/api/boards/{self.board_key}",
            json={
                "event_id": event_id or str(uuid4()),
                "board_id": "handshake-v1",
                "placement": placement,
            },
        )
        response.raise_for_status()
        result = response.json()
        self.assertEqual(result["correct"], correct)
        return result

    def plan(self):
        state = self.client.get("/api/state").json()
        rows = {row["lesson_id"]: row for row in state["plan"]}
        self.assertEqual(len(rows), len(state["plan"]))
        self.assertEqual(set(rows), set(app.catalog()[1]))
        return state, rows

    def test_real_lesson_error_correction_retry_and_newer_grade(self):
        _, baseline = self.plan()
        self.assertGreater(baseline[self.key]["date"], "2026-12-03")
        self.client.put(
            f"/api/learning/{self.key}/step", json={"step": 1}
        ).raise_for_status()
        self.assertEqual(baseline, self.plan()[1])
        event = str(uuid4())
        for _ in range(2):
            self.predict(self.key, False, event_id=event)
        state, rows = self.plan()
        row = rows[self.key]
        self.assertEqual(
            (row["basis"], row["date"], row["interaction"], row["minutes"]),
            ("prediction", "2026-12-02", "remedial", 10),
        )
        self.assertIn("还没改对", row["reason"])
        self.assertEqual((state["attempts"], state["progress"]), ([], {}))
        self.predict(self.key, True)
        _, rows = self.plan()
        self.assertEqual(rows[self.key]["date"], "2026-12-03")
        self.assertIn("后来改对", rows[self.key]["reason"])
        self.day(2)
        self.assertEqual(self.plan()[1][self.key]["date"], "2026-12-03")
        self.grade(self.key, 3)
        state, rows = self.plan()
        self.assertNotIn("basis", rows[self.key])
        self.assertEqual(rows[self.key]["date"], "2026-12-09")
        self.assertEqual(rows[self.key]["interaction"], "transfer")
        self.assertEqual(state["progress"][self.key]["stage"], "review")
        self.day(3)
        self.predict(self.key, False)
        state, rows = self.plan()
        self.assertEqual(rows[self.key]["date"], "2026-12-04")
        self.assertEqual(state["progress"][self.key]["due_date"], "2026-12-09")

    def test_assisted_independent_legacy_and_expired_checks(self):
        self.predict(self.key, True, assisted=True)
        self.predict("m05-02", True)
        state, rows = self.plan()
        self.assertEqual(rows[self.key]["date"], "2026-12-03")
        self.assertIn("提示", rows[self.key]["reason"])
        self.assertIn("《握手与断连》", rows[self.key]["reason"])
        self.assertIn("TCP", rows[self.key]["reason"])
        self.assertNotIn("basis", rows["m05-02"])
        self.assertNotIn("basis", rows["m04-01"])
        self.assertIsNone(
            self.client.get("/api/learning/m04-01").json()["checkpoint"]["used_help"]
        )
        self.assertEqual(state["progress"], {})
        self.day(3)
        self.predict(self.key, True)
        self.assertNotIn("basis", self.plan()[1][self.key])
        self.predict("m05-03", False)
        self.day(11)
        _, rows = self.plan()
        self.assertNotIn("basis", rows["m05-03"])
        self.assertEqual(rows["m05-03"]["kind"], "new")

    def test_uncertain_correct_prediction_gets_a_brief_explanation_check(self):
        self.predict(self.key, True, confidence="unsure")
        self.predict("m05-02", True, confidence="sure")
        state, rows = self.plan()
        self.assertEqual(rows[self.key]["date"], "2026-12-03")
        self.assertEqual(rows[self.key]["minutes"], 10)
        self.assertEqual(rows[self.key]["basis"], "prediction")
        self.assertIn("不确定", rows[self.key]["reason"])
        self.assertIn("理由", rows[self.key]["reason"])
        self.assertNotIn("basis", rows["m05-02"])
        self.assertEqual((state["attempts"], state["progress"]), ([], {}))

    def test_board_error_and_correction_generate_one_short_practice(self):
        key = self.board_key
        self.arrange_handshake(True)
        self.assertNotIn("basis", self.plan()[1][key])
        self.day(1, 13)
        event = str(uuid4())
        wrong = self.arrange_handshake(False, event)
        self.arrange_handshake(False, event)
        board = next(
            item
            for item in self.client.get("/api/replay").json()["items"]
            if item["lesson_id"] == key and item["source"] == "board"
        )
        self.assertEqual([entry["correct"] for entry in board["events"]], [True, False])
        _, rows = self.plan()
        row = rows[key]
        self.assertEqual(
            (row.get("basis"), row["interaction"], row["date"], row["minutes"]),
            ("board", "board", "2026-12-02", 10),
        )
        self.assertIn(wrong["feedback"], row["reason"])
        self.day(1, 14)
        self.arrange_handshake(True)
        state, rows = self.plan()
        self.assertEqual(
            (rows[key]["basis"], rows[key]["date"]), ("board", "2026-12-03")
        )
        self.assertEqual((state["attempts"], state["progress"]), ([], {}))

    def test_recent_board_check_and_grade_take_precedence_in_turn(self):
        key = self.board_key
        self.grade(key, 3)
        self.day(1, 13)
        self.arrange_handshake(False)
        state, rows = self.plan()
        self.assertEqual(rows[key].get("basis"), "board")
        self.assertEqual(state["progress"][key]["due_date"], "2026-12-08")
        self.day(1, 14)
        self.predict(key, False)
        self.assertEqual(self.plan()[1][key].get("basis"), "prediction")
        self.day(1, 15)
        self.arrange_handshake(False)
        self.assertEqual(self.plan()[1][key].get("basis"), "board")
        self.day(1, 16)
        self.grade(key, 2)
        state, rows = self.plan()
        self.assertNotIn("basis", rows[key])
        self.assertEqual(
            (rows[key]["interaction"], rows[key]["date"]), ("transfer", "2026-12-04")
        )
        self.assertEqual(len(state["attempts"]), 2)

    def test_board_practice_respects_manual_date_budget_expiry_and_forgetting(self):
        key = self.board_key
        self.client.put(
            "/api/settings",
            json={"weekday_minutes": 10, "weekend_minutes": 10, "goal_date": None},
        ).raise_for_status()
        self.arrange_handshake(False)
        self.client.put(
            f"/api/schedule/{key}", json={"date": "2026-12-05"}
        ).raise_for_status()
        _, rows = self.plan()
        self.assertEqual((rows[key]["manual"], rows[key]["date"]), (True, "2026-12-05"))
        self.client.put(f"/api/schedule/{key}", json={"date": None}).raise_for_status()
        _, rows = self.plan()
        self.assertEqual(rows[key].get("basis"), "board")
        used = Counter()
        for row in rows.values():
            used[row["date"]] += row["minutes"]
        self.assertLessEqual(max(used.values()), 10)
        self.day(10)
        self.assertNotIn("basis", self.plan()[1][key])
        self.arrange_handshake(False)
        self.assertEqual(self.plan()[1][key].get("basis"), "board")
        self.client.delete(
            f"/api/teacher-memory/episode/{key}@2026-12-10"
        ).raise_for_status()
        state, rows = self.plan()
        self.assertNotIn("basis", rows[key])
        self.assertEqual((state["attempts"], state["progress"]), ([], {}))

    def test_equal_timestamps_follow_actual_cross_source_submission_order(self):
        key = self.board_key
        self.grade(key, 3)
        self.arrange_handshake(False)
        board = self.plan()[1][key]
        self.assertEqual((board.get("basis"), board["interaction"]), ("board", "board"))
        self.predict(key, False)
        prediction = self.plan()[1][key]
        self.assertEqual(
            (prediction.get("basis"), prediction["interaction"]),
            ("prediction", "remedial"),
        )
        self.grade(key, 2)
        reviewed = self.plan()[1][key]
        self.assertNotIn("basis", reviewed)
        self.assertEqual(
            (reviewed["date"], reviewed["interaction"]), ("2026-12-04", "transfer")
        )

    def test_automatic_practice_shares_budget_with_manual_dates_and_formal_reviews(
        self,
    ):
        self.client.put(
            "/api/settings",
            json={"weekday_minutes": 10, "weekend_minutes": 10, "goal_date": None},
        ).raise_for_status()
        for key in ("m05-01", "m05-02", "m05-03", "m05-04", "m05-05"):
            self.predict(key, False)
        self.grade("m01-01", 0)
        self.client.put(
            f"/api/schedule/{self.key}", json={"date": "2026-12-03"}
        ).raise_for_status()
        _, rows = self.plan()
        self.assertEqual(rows["m01-01"]["date"], "2026-12-02")
        self.assertEqual(
            (rows[self.key]["manual"], rows[self.key]["date"]), (True, "2026-12-03")
        )
        used = Counter()
        for row in rows.values():
            used[row["date"]] += row["minutes"]
        self.assertLessEqual(max(used.values()), 10)
        practice_days = [row["date"] for row in rows.values() if row.get("basis")]
        self.assertTrue(practice_days)
        self.assertEqual(len(set(practice_days)), len(practice_days))
        self.assertLessEqual(max(practice_days), "2026-12-08")
        self.assertTrue(
            any(
                row["kind"] == "new"
                and not row["manual"]
                and row["date"] <= "2026-12-08"
                for row in rows.values()
            )
        )
        self.client.put(
            f"/api/schedule/{self.key}", json={"date": None}
        ).raise_for_status()
        self.assertEqual(self.plan()[1][self.key]["basis"], "prediction")


if __name__ == "__main__":
    unittest.main()
