import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from library import catalog, course_versions, mapped_target, router


class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = FastAPI()
        app.include_router(router)
        cls.client = TestClient(app)
        cls.by_path = catalog()[2]

    def test_relative_document_and_heading_resolve_locally(self):
        repo = "pkdubey/python-backend-interview-prep"
        source = self.by_path[repo, "module-4-mysql-sql.md"]
        target = self.by_path[repo, "README.md"]
        url = mapped_target(source, "./README.md")
        self.assertEqual(url, "/library/doc/" + target["id"])
        self.assertIn('id="s1"', self.client.get(url).text)

    def test_original_version_and_raw_notebook_are_readable(self):
        version = course_versions()["api"]
        r = self.client.get("/library/source/api")
        self.assertEqual(r.status_code, 200)
        self.assertIn(version["date"], r.text)
        notebook = next(
            d for d in self.by_path.values() if d["path"].endswith(".ipynb")
        )
        r = self.client.get("/library/text/" + notebook["id"])
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.headers["content-type"].startswith("text/plain"))
        self.assertIn('"cells"', r.text)

    def test_search_uses_body_and_repo(self):
        r = self.client.get(
            "/library", params={"q": "CLOSE_WAIT", "repo": "Snailclimb/JavaGuide"}
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn('href="/library/doc/', r.text)
        self.assertNotIn("找到 0 篇", r.text)
