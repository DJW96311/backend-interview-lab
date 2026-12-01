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

    def test_chinese_collection_and_evidence_are_readable(self):
        from reference_catalog import combined_manifest, doc_location

        snapshot = self.client.get("/api/coverage").json()
        original = [d for d in snapshot["documents"] if d["collection"] == "original"]
        chinese = [d for d in snapshot["documents"] if d["collection"] == "cn"]
        self.assertEqual(len(original), 516)
        self.assertEqual(sum(d["language"] == "zh" for d in original), 458)
        self.assertGreaterEqual(len(chinese), 779)
        locations = {d["id"]: d for d in combined_manifest()["documents"]}
        self.assertTrue(
            all(doc_location(locations[d["id"]]).is_file() for d in chinese)
        )
        self.assertEqual(
            {s["repo"] for s in snapshot["chinese_sources"]},
            {d["repo"] for d in chinese},
        )
        for source in snapshot["chinese_sources"]:
            with self.subTest(repo=source["repo"]):
                evidence = source["evidence"]
                row = locations[evidence["doc_id"]]
                self.assertEqual(
                    (row["repo"], row["path"]), (source["repo"], evidence["path"])
                )
                self.assertIn(
                    "reading-controls", self.client.get(evidence["local_url"]).text
                )
                self.assertGreaterEqual(source["stars"], 6000)
        css = self.client.get("/paper.css")
        self.assertEqual(css.status_code, 200)
        for shared_color in ("--canvas:", "--surface:", "--ink:", "--accent:"):
            self.assertIn(shared_color, css.text)
        self.assertEqual(css.headers["cache-control"], "no-cache")
        for path in ("/", "/coverage", "/workshop", "/library"):
            page = self.client.get(path)
            self.assertRegex(page.text, r'href="/paper\.css(?:\?[^"]*)?"')
            self.assertEqual(page.headers["cache-control"], "no-cache")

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
