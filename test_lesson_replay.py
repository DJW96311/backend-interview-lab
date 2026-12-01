"""Visible submissions drive replay independently of the formal review calendar."""

import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

import app
from practice_boards import by_lesson
from storage import database


class ReplayTests(unittest.TestCase):
    lesson = "m01-01"

    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, STUDY_DB=str(Path(folder) / "study.db"))
        )
        self.clock = self.enterContext(patch.object(app, "now"))
        self.at("2026-12-01T12:00:00+08:00")
        self.client = self.enterContext(TestClient(app.app))

    def at(self, stamp):
        self.clock.return_value = datetime.fromisoformat(stamp)

    def predict(self, correct, key=None, **fields):
        key = key or self.lesson
        answer = app.activities()[key]["correct"]
        self.client.post(
            f"/api/learning/{key}/checkpoint",
            json={"choice": answer if correct else 1 - answer, "event_id": str(uuid4())}
            | fields,
        ).raise_for_status()

    def board(self, correct, **fields):
        board = by_lesson()[self.lesson]
        placement = [str(board["answers"][card][0]) for card in board["cards"]]
        if not correct:
            placement[0] = str(1 - int(placement[0]))
        response = self.client.post(
            f"/api/boards/{self.lesson}",
            json={
                "board_id": board["id"],
                "placement": placement,
                "event_id": str(uuid4()),
            }
            | fields,
        )
        response.raise_for_status()
        return response.json()

    def items(self):
        response = self.client.get("/api/replay")
        response.raise_for_status()
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.json()["items"]

    def test_empty_and_read_only(self):
        for url in ("/replay", "/lesson-replay.css", "/lesson-replay.js"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        with database() as db:
            db.execute(
                "INSERT INTO classroom_positions VALUES (?,?,?)",
                (self.lesson, 2, self.clock.return_value.isoformat()),
            )
        self.assertEqual(self.items(), [])
        with database() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 0
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM teacher_events").fetchone()[0], 0
            )

    def test_interleaved_sources_correct_retries_and_feedback(self):
        self.predict(False)
        identifier = str(uuid4())
        self.board(True, event_id=identifier)
        self.board(True, event_id=identifier)
        first, second = self.items()
        self.assertEqual((first["source"], first["state"]), ("check", "retry"))
        self.assertEqual((second["source"], second["state"]), ("board", "correct"))
        self.assertEqual(len(second["events"]), 1)
        self.assertEqual(second["retry_url"], "/boards/m01-01?retry=1")
        self.assertEqual(second["memory_url"], "/memory?episode=m01-01%402026-12-01")
        self.predict(True)
        miss = self.board(False)
        first, second = self.items()
        self.assertEqual((first["source"], first["state"]), ("board", "retry"))
        self.assertEqual(first["events"][-1]["feedback"], miss["feedback"])
        self.assertIn(" → ", first["events"][-1]["choices"][0])
        self.assertEqual((second["source"], second["state"]), ("check", "corrected"))
        self.assertEqual(second["retry_url"], "/?redo=prediction#learn/m01-01")
        self.assertEqual(
            [event["correct"] for event in second["events"]], [False, True]
        )
        self.board(True)
        self.assertEqual(
            [row["state"] for row in self.items()], ["corrected", "corrected"]
        )
        self.predict(True, "m01-02", confidence="unsure")
        self.assertEqual(self.items()[0]["state"], "explain")
        self.assertEqual(self.client.get("/api/state").json()["attempts"], [])

    def test_assistance_matches_classroom_across_tabs_and_legacy_unknown(self):
        with patch("teacher_routes.datetime") as clock:
            clock.now.return_value = self.clock.return_value
            self.client.post(
                f"/api/teacher-memory/help/{self.lesson}",
                json={"event_id": str(uuid4()), "kind": "hint"},
            ).raise_for_status()
        self.at("2026-12-01T12:05:00+08:00")
        self.predict(True)  # A new tab can submit without setting assisted itself.
        check = self.client.get(f"/api/learning/{self.lesson}").json()["checkpoint"]
        self.assertTrue(check["used_help"])
        self.assertEqual(self.items()[0]["events"][0]["assisted"], check["used_help"])
        self.assertEqual(self.items()[0]["state"], "explain")
        with database() as db:
            db.execute(
                """INSERT INTO classroom_checks(event_id,lesson_id,choice,correct,created_at)
                   VALUES(?,?,?,1,?)""",
                (
                    str(uuid4()),
                    "m01-02",
                    app.activities()["m01-02"]["correct"],
                    self.clock.return_value.isoformat(),
                ),
            )
        old = next(item for item in self.items() if item["lesson_id"] == "m01-02")
        self.assertIsNone(old["events"][0]["assisted"])
        self.assertEqual(old["state"], "correct")

    def test_forgetting_boundary_removes_even_previously_corrected_errors(self):
        self.predict(False)
        self.board(False)
        self.client.delete(
            f"/api/teacher-memory/episode/{self.lesson}@2026-12-01"
        ).raise_for_status()
        self.assertEqual(self.items(), [])
        self.predict(True)
        self.at("2026-12-02T10:00:00+08:00")
        self.board(True)
        items = self.items()
        self.assertEqual([item["state"] for item in items], ["correct", "correct"])
        self.assertEqual([len(item["events"]) for item in items], [1, 1])

    def test_30_local_days_future_filter_and_time_order(self):
        # Captured late: submission IDs and teacher seq can disagree with event time.
        self.at("2026-12-01T10:00:00.000002+08:00")
        self.predict(True)
        self.at("2026-12-01T02:00:00.000001+00:00")
        self.predict(False)
        self.at("2026-11-01T15:59:59+00:00")  # Nov 1, 23:59 local: outside.
        self.predict(False, "m05-01")
        self.at("2026-11-01T16:00:00+00:00")  # Nov 2, 00:00 local: inside.
        self.predict(True, "m05-02")
        self.at("2026-12-01T16:00:01+08:00")
        self.predict(False, "m05-03")
        self.at("2026-12-01T10:01:00+08:00")
        items = self.items()
        self.assertEqual(
            [(item["lesson_id"], item["state"]) for item in items],
            [(self.lesson, "corrected"), ("m05-02", "correct")],
        )
        self.assertEqual(
            [event["correct"] for event in items[0]["events"]], [False, True]
        )


if __name__ == "__main__":
    unittest.main()
