import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from library import catalog, course_versions, mapped_target, render_document, router
from reference_catalog import doc_root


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

    def test_two_repositories_owned_by_one_account_have_distinct_images(self):
        first = {"repo": "test/one", "storage_key": "test--one"}
        second = {"repo": "test/two", "storage_key": "test--two"}
        root = self.enterContext(TemporaryDirectory())
        bases = {r["repo"]: Path(root) / r["storage_key"] for r in (first, second)}
        images = {}
        for r in (first, second):
            folder = bases[r["repo"]] / "assets"
            folder.mkdir(parents=True)
            images[r["repo"]] = r["repo"].encode()
            (folder / "figure.png").write_bytes(images[r["repo"]])
        self.enterContext(patch("library.doc_root", side_effect=bases.__getitem__))
        self.enterContext(
            patch("library.catalog", return_value=({"repos": [first, second]}, {}, {}))
        )
        self.enterContext(
            patch(
                "library.repo_names",
                return_value={r["repo"]: r["repo"] for r in (first, second)},
            )
        )
        for r in (first, second):
            doc = {"repo": r["repo"], "path": "notes/readme.md"}
            url = mapped_target(doc, "../assets/figure.png", image=True)
            self.assertEqual(
                url, "/library/asset-repo/" + r["repo"] + "/assets/figure.png"
            )
            self.assertEqual(self.client.get(url).content, images[r["repo"]])
        self.assertEqual(
            self.client.get("/library/asset/test/assets/figure.png").status_code, 404
        )

    def test_legacy_owner_asset_still_reads_the_archived_file(self):
        base = doc_root("Snailclimb/JavaGuide")
        image = next(base.rglob("*.png"))
        url = "/library/asset/Snailclimb/" + image.relative_to(base).as_posix()
        legacy = self.client.get(url)
        self.assertEqual(legacy.status_code, 200)
        self.assertTrue(legacy.headers["content-type"].startswith("image/"))

    def test_new_archive_books_resolve_published_links_and_hugo_images(self):
        from archive_figures import representative_urls

        repo = "itwanger/toBeBetterJavaer"
        article = self.by_path[repo, "docs/src/thread/volatile.md"]
        linked = self.by_path[repo, "docs/src/collection/hashmap.md"]
        for url in (
            "https://javabetter.cn/collection/hashmap.html",
            "/collection/hashmap.html",
        ):
            self.assertEqual(
                mapped_target(article, url), "/library/doc/" + linked["id"]
            )
        go = next(
            d
            for (repo, path), d in self.by_path.items()
            if repo == "golang-design/Go-Questions"
            and path.startswith("content/channel/1-")
        )
        image = mapped_target(go, "../assets/0.png", image=True)
        self.assertTrue(self.client.get(image).content.startswith(b"\x89PNG"))
        image_labels = {str(i): f"机制示意图 {i}" for i in range(50)}
        image_labels["cover"] = "面试手册封面"
        sample = representative_urls(image_labels)
        self.assertTrue({"0", "49"} <= set(sample))
        self.assertNotIn("cover", sample)

    def test_printed_book_figure_wrappers_are_hidden_and_literal_html_stays_in_code(
        self,
    ):
        doc = self.by_path["CyC2018/CS-Notes", "notes/Socket.md"]
        html = render_document(
            doc, '<div align="center">\n原文<br>换行\n</div>\n\n`<br>`'
        )
        self.assertNotIn("&lt;div", html)
        self.assertIn("原文<br>换行", html)
        self.assertIn("<code>&lt;br&gt;</code>", html)
