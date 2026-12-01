"""Exercise the full reference-to-course reading flow in an isolated database."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from section_tutor import Guide


class LibraryStudyTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(
            patch.dict(os.environ, {"STUDY_DB": str(Path(temp.name) / "study.db")})
        )
        self.client = self.enterContext(TestClient(app.app))

    def test_archive_scope_and_persistent_bookmark(self):
        snapshot = self.client.get("/api/coverage").json()
        documents = snapshot["documents"]
        self.assertEqual(len(documents), len({doc["id"] for doc in documents}))
        self.assertEqual({d["window"] for d in documents}, {"added", "changed", "same"})
        self.assertTrue(any(not d["lessons"] for d in documents))
        doc = next(d for d in documents if not d["lessons"] and d["headings"])
        path = "/api/reading/" + doc["id"]
        self.assertEqual(
            self.client.put(path, json={"section": 1, "complete": False}).status_code,
            200,
        )
        self.assertEqual(self.client.get(path).json()["bookmark"]["section"], 1)
        self.assertEqual(
            self.client.put(
                path, json={"section": len(doc["headings"]) + 1, "complete": True}
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.put(path, json={"section": 1, "complete": True}).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/coverage").json()["state"][doc["id"]]["complete"], 1
        )
        self.assertEqual(self.client.get("/api/state").json()["attempts"], [])

    def test_section_guides_use_selected_source_and_reuse_cache(self):
        doc = next(
            d
            for d in self.client.get("/api/coverage").json()["documents"]
            if len(d["headings"]) > 2
        )
        output = Guide(
            concept="解释",
            strategy="实现",
            handling="处理",
            check="检查",
            answer="答案",
        )
        path = "/api/reading/" + doc["id"] + "/explain/2"
        with (
            patch("app.httpx.post") as post,
            patch.dict(os.environ, {"DEEPSEEK_API_KEY": "offline-test-key"}),
        ):
            post.return_value.json.return_value = {
                "choices": [{"message": {"content": output.model_dump_json()}}]
            }
            one = self.client.post(path)
            self.assertEqual(one.status_code, 200)
            self.assertFalse(one.json()["cached"])
            sent = post.call_args.kwargs["json"]["messages"][1]["content"]
            self.assertIn(doc["headings"][1], sent)
            self.assertTrue(self.client.post(path).json()["cached"])
            post.assert_called_once()
