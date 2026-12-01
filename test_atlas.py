"""Keep the published knowledge map, review links, and library counts in step with the course."""

import unittest
from collections import Counter

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import catalog, lesson_glossary, tutorials
from atlas_api import atlas_router
from reference_catalog import combined_manifest


class AtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        service = FastAPI()
        service.include_router(atlas_router(catalog, tutorials, lesson_glossary))
        cls.client = TestClient(service)
        cls.addClassCleanup(cls.client.close)
        cls.model = cls.client.get("/api/atlas").json()

    def test_hierarchy_is_a_partition_of_the_published_curriculum(self):
        course, lessons = catalog()
        grouped = [mid for domain in self.model["domains"] for mid in domain["modules"]]
        self.assertCountEqual(grouped, [module["id"] for module in course["modules"]])
        self.assertEqual(set(self.model["topics"]), set(lessons))

    def test_mobile_groups_preserve_all_desktop_nodes(self):
        course, _ = catalog()
        domains = self.model["domains"]
        targets = {"overview": [domain["id"] for domain in domains]}
        targets.update({domain["id"]: domain["modules"] for domain in domains})
        targets.update(
            {m["id"]: [l["id"] for l in m["lessons"]] for m in course["modules"]}
        )
        for tree, groups in self.model["groups"].items():
            with self.subTest(tree=tree):
                self.assertCountEqual(
                    [child for group in groups for child in group["children"]],
                    targets[tree],
                )
        self.assertIn("overview", self.model["groups"])

    def test_terms_and_study_links_resolve(self):
        topics = self.model["topics"]
        for lesson, topic in topics.items():
            with self.subTest(lesson=lesson):
                for term in topic["terms"]:
                    self.assertTrue(
                        topic["definitions"].get(term) or self.model["glossary"][term]
                    )
                for other, label in topic["related"]:
                    self.assertIn(other, topics)
                    self.assertTrue(label)
                self.assertLessEqual(set(topic["extensions"]), topics.keys())

    def test_archive_chart_counts_every_document_once(self):
        documents = combined_manifest()["documents"]
        self.assertEqual(
            self.model["archives"], Counter(doc["repo"] for doc in documents)
        )
        self.assertEqual(
            self.model["categories"], len({doc["category"] for doc in documents})
        )

    def test_only_local_published_maps_are_served(self):
        response = self.client.get("/atlas/maps/overview.svg")
        self.assertEqual(response.status_code, 200)
        self.assertIn("image/svg+xml", response.headers["content-type"])
        for invalid in ["missing", "..", "domains.json", "a" * 49]:
            with self.subTest(invalid=invalid):
                self.assertEqual(
                    self.client.get(f"/atlas/maps/{invalid}.svg").status_code, 404
                )
