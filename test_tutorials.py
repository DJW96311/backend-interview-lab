"""Keep published lessons and their knowledge links navigable as the course changes."""
import unittest

from app import catalog, tutorials


class TutorialTests(unittest.TestCase):
    def test_every_lesson_has_a_complete_reading_and_valid_links(self):
        lessons = catalog()[1]
        readings = tutorials()
        self.assertEqual(set(readings), set(lessons))
        for key, text in readings.items():
            with self.subTest(key=key):
                if text.get("format") == "concept":
                    for field in ("concept", "strategy", "handling", "check", "answer"):
                        self.assertTrue(text[field].strip())
                    self.assertGreaterEqual(len(text["visual"]), 2)
                    self.assertTrue(all(label.strip() for label in text["visual"]))
                    self.assertTrue(lessons[key]["sources"])
                    self.assertTrue(text["related"])
                    self.assertNotIn(key, text["related"])
                    self.assertTrue(set(text["related"]).issubset(lessons))
                    continue
                for field in ("intro", "example", "explain", "check", "answer"):
                    self.assertTrue(text[field].strip())
                diagram = text["diagram"]
                self.assertIn(diagram["kind"], {"flow", "timeline", "layers", "comparison"})
                self.assertTrue(diagram["caption"].strip())
                for rows in (text["terms"], text["steps"], diagram["nodes"]):
                    self.assertGreaterEqual(len(rows), 2)
                    for label, detail in rows:
                        self.assertTrue(label.strip() and detail.strip())
                neighbors = {other for other, reason in text["related"] if reason.strip()}
                self.assertEqual(len(neighbors), len(text["related"]))
                self.assertGreaterEqual(len(neighbors), 2)
                self.assertNotIn(key, neighbors)
                self.assertTrue(neighbors.issubset(lessons))
