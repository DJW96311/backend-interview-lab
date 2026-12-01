"""Exercise the visible board, grading boundaries, retry and memory lifecycle."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

import app
import practice_boards
from storage import database


class PracticeBoardTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "STUDY_DB": str(folder / "study.db"),
                    "TEACHER_INDEX_DB": str(folder / "index.db"),
                },
            )
        )
        self.client = self.enterContext(TestClient(app.app))

    def submit(self, key, placement, event=None):
        return self.client.post(
            "/api/boards/" + key,
            json={
                "board_id": practice_boards.by_lesson()[key]["id"],
                "placement": placement,
                "event_id": event or str(uuid4()),
            },
        )

    def test_bank_and_unanswered_view(self):
        courses = app.catalog()[1]
        for lesson, board in practice_boards.by_lesson().items():
            self.assertTrue(courses[lesson]["practice_board"])
            state = self.client.get("/api/boards/" + lesson).json()
            self.assertEqual(state["cards"], board["cards"])
            self.assertFalse({"answers", "rules", "explain"} & state.keys())
            self.assertIsNone(state["latest"])
        self.assertEqual(len(self.client.get("/api/boards").json()), 8)
        self.assertEqual(self.client.get("/api/boards/bad").status_code, 404)

    def test_transfer_accepts_both_orders_and_highlights_broken_edge(self):
        key = "m07-04"
        for test in (
            ["begin", "debit", "credit", "commit"],
            ["begin", "credit", "debit", "commit"],
        ):
            self.assertTrue(self.submit(key, test).json()["correct"])
        wrong = self.submit(key, ["begin", "credit", "commit", "debit"]).json()
        self.assertFalse(wrong["correct"])
        self.assertEqual(set(wrong["marked"]), {"commit", "debit"})
        for invalid in (
            ["begin"],
            ["begin", "debit", "debit", "commit"],
            ["begin", "credit", "other", "commit"],
        ):
            self.assertEqual(self.submit(key, invalid).status_code, 422)

    def test_tutor_recalls_the_board_rather_than_the_prediction(self):
        key = "m01-01"
        self.client.post(
            "/api/learning/" + key + "/checkpoint",
            json={"event_id": str(uuid4()), "choice": 0},
        ).raise_for_status()
        self.submit(key, ["0", "0", "1", "0"]).raise_for_status()
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": " "}):
            response = self.client.post(
                "/api/tutor-chat/" + key,
                json={
                    "request_id": str(uuid4()),
                    "question": "刚才这节课的操作卡怎么摆的？",
                },
            )
        response.raise_for_status()
        records = [json.loads(line) for line in response.iter_lines() if line]
        encoded = json.dumps(records, ensure_ascii=False)
        self.assertIn("b.append", encoded)
        self.assertIn("需调整", encoded)
        self.assertNotIn("预测「", encoded)

    def test_classification_retries_and_forgetting(self):
        key = "m01-01"
        event = str(uuid4())
        place = ["0", "0", "1", "0"]
        original = self.submit(key, place, event).json()
        self.assertEqual(original["marked"], ["join"])
        self.assertEqual(original, self.submit(key, place, event).json())
        self.assertEqual(self.submit(key, ["1", "0", "1", "0"], event).status_code, 409)
        self.assertEqual(self.submit(key, ["1", "0", "1", "X"]).status_code, 422)
        self.assertTrue(self.submit(key, ["1", "0", "1", "0"]).json()["correct"])
        with database() as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM board_answers").fetchone()[0], 2
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM attempts").fetchone()[0], 0
            )
        ep = self.client.get("/api/teacher-memory").json()["episodes"][0]
        self.assertIn("b.append", ep["text"])
        self.assertIn("需调整", ep["text"])
        self.assertIn("核对通过", ep["text"])
        self.assertEqual(
            self.client.delete("/api/teacher-memory/episode/" + ep["key"]).status_code,
            200,
        )
        self.assertIsNone(self.client.get("/api/boards/" + key).json()["latest"])
