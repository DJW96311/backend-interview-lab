import json
import os
import tempfile
import unittest
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch

import httpx

import teacher_index as index
import teacher_ragflow as rag


class RagFlowAPI:
    """An isolated transport with multipart uploads and asynchronous parse status."""

    def __init__(self):
        self.documents = {"km": {}, "mem": {}}
        self.upload_count = 0
        self.lose_upload_response = False
        self.hits = []
        self.embedding = "BAAI/bge-small-zh-v1.5@Builtin"

    def request(self, req):
        path = req.url.path.removeprefix("/api/v1/").split("/")
        if path == ["retrieval"]:
            data = {"chunks": self.hits}
        elif path[0] == "datasets" and len(path) == 2 and req.method == "GET":
            data = {
                "id": path[1],
                "permission": "me",
                "embedding_model": self.embedding,
            }
        else:
            _, dataset, resource = path
            docs = self.documents[dataset]
            if resource == "documents" and req.method == "GET":
                rows = [dict(d) for d in docs.values()]
                data = {"total": len(rows), "docs": rows}
            elif resource == "documents" and req.method == "POST":
                email = BytesParser(policy=policy.default).parsebytes(
                    (
                        "Content-Type: " + req.headers["Content-Type"] + "\r\n\r\n"
                    ).encode()
                    + req.read()
                )
                data = []
                for f in email.iter_parts():
                    assert f.get_param("name", header="Content-Disposition") == "file"
                    self.upload_count += 1
                    doc_id = str(self.upload_count)
                    doc = {
                        "id": doc_id,
                        "name": f.get_filename(),
                        "run": "UNSTART",
                        "chunk_count": 0,
                        "body": f.get_payload(decode=True).decode("utf-8"),
                    }
                    docs[doc_id] = doc
                    data.append(dict(doc))
                if self.lose_upload_response:
                    self.lose_upload_response = False
                    raise httpx.ReadError("lost after accepted", request=req)
            elif resource == "chunks" and req.method == "POST":
                for doc_id in json.loads(req.content)["document_ids"]:
                    docs[doc_id].update(run="RUNNING")
                data = True
            elif resource == "documents" and req.method == "DELETE":
                ids = json.loads(req.content)["ids"]
                assert ids
                for doc_id in ids:
                    docs.pop(doc_id)
                data = True
            else:
                raise AssertionError((path, req.method))
        return httpx.Response(200, json={"code": 0, "data": data})

    def session(self, cfg, timeout):
        return httpx.Client(
            base_url=cfg["api"] + "/", transport=httpx.MockTransport(self.request)
        )


class TeacherIndexTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(
            os.environ,
            {
                "TEACHER_INDEX_DB": str(self.root / "index.sqlite3"),
                "TEACHER_RAGFLOW_CONFIG": str(self.root / "ragflow.json"),
            },
        )
        env.start()
        self.addCleanup(env.stop)
        index.init_index()

    def seed(self):
        index.upsert_memory(
            "event:382",
            "当时没想通共享引用",
            "以为列表是每次调用新建的。",
            "/#learn/m01-01",
            "m01-01",
        )
        with index.db() as con:
            index.replace(
                con,
                "knowledge",
                "lesson:sql",
                index.digest("rev1"),
                [
                    (
                        "SQL 索引与慢查询",
                        "用执行计划解释扫描成本。",
                        "/#learn/sql",
                        "sql",
                    )
                ],
            )
            index.replace(
                con,
                "knowledge",
                "doc:slow",
                index.digest("rev2"),
                [("定位慢查询", "从索引和统计信息入手。", "/library/doc/slow#s2", "")],
            )

    def test_chinese_queries_and_forgetting(self):
        self.seed()
        got = index.retrieve("查数据很慢", lesson_id="m01-01")
        self.assertEqual(
            {r["key"] for r in got["knowledge"]}, {"lesson:sql", "doc:slow"}
        )
        self.assertEqual(got["memory"], [])
        self.assertEqual(index.retrieve("什么是索引")["memory"], [])
        self.assertEqual(index.retrieve("我不懂这个")["memory"], [])
        self.assertEqual(
            index.retrieve("同一个列表", lesson_id="sql")["memory"][0]["key"],
            "event:382",
        )
        index.upsert_memory(
            "event:382", "死锁", "正在复习事务互相等待。", "/#learn/db", "db"
        )
        self.assertFalse(index.retrieve("共享引用")["memory"])
        self.assertEqual(index.index_status()["memory"]["documents"], 1)
        self.assertEqual(index.retrieve("死锁")["memory"][0]["lesson_id"], "db")
        index.forget_memory("event:382")
        index.forget_memory("event:382")
        self.assertFalse(index.retrieve("死锁")["memory"])
        self.assertEqual(index.memory_keys(), set())

    def test_exact_archive_anchors_and_limits(self):
        path = self.root / "article.md"
        path.write_text(
            "# 示例\n起因\n## 原理\n" + "读取页面。" * 385 + "\n### 应用\n校验边界。\n",
            encoding="utf8",
        )
        doc = {"id": "article", "path": "article.md", "title": "示例"}
        with patch.object(index, "doc_location", return_value=path), index.db() as con:
            index.replace(
                con, "knowledge", "doc:article", "rev", index.archive_sections(doc)
            )
            rows = list(con.execute("SELECT url,text FROM chunks ORDER BY id"))
        self.assertEqual(
            {r["url"] for r in rows},
            {
                "/library/doc/article#s1",
                "/library/doc/article#s2",
                "/library/doc/article#s3",
            },
        )
        self.assertGreater(len(rows), 3)
        self.assertTrue(all(len(r["text"]) <= index.MAX_CHARS for r in rows))
        self.assertTrue(
            index.retrieve("读取页面")["knowledge"][0]["url"].endswith("#s2")
        )

    def test_classroom_questions_stay_with_the_actual_scene(self):
        from app import catalog, tutorials

        with index.db() as con:
            for key in ("m01-04", "app-python-02"):
                index.replace(
                    con,
                    "knowledge",
                    "lesson:" + key,
                    index.digest(key),
                    index.lesson_sections(catalog()[1][key], tutorials()[key]),
                )
            index.replace(
                con,
                "knowledge",
                "doc:irrelevant",
                index.digest("mail"),
                [
                    (
                        "邮件证据与图片送达率",
                        "哪条证据能说明图片还在？给我一点提示，让我先猜。",
                        "/library/doc/mail",
                        "",
                    )
                ],
            )
        index.upsert_memory(
            "event:unrelated",
            "邮件送达率与证据",
            "这条证据能说明图片还在吗？",
            "/#learn/mail",
            "mail",
        )
        for question in (
            "哪条证据能说明图片还在？",
            "哪条证据能说明图片还在？ 此时这张图片的数据能被自动回收吗？",
        ):
            hit = index.retrieve(question, lesson_id="m01-04")
            self.assertEqual([r["url"] for r in hit["knowledge"]], ["/#learn/m01-04"])
            self.assertIn("从缓存", hit["knowledge"][0]["text"])
            self.assertFalse(hit["memory"])
        hit = index.retrieve("给我一点提示，让我先猜", lesson_id="app-python-02")
        self.assertEqual(
            [r["url"] for r in hit["knowledge"]], ["/#learn/app-python-02"]
        )
        self.assertIn("见过没有", hit["knowledge"][0]["text"])
        self.assertNotIn("8、3、2", hit["knowledge"][0]["text"])
        pinned = index.retrieve("邮件证据", lesson_id="m01-04", prefer_lesson=True)
        self.assertEqual(pinned["knowledge"][0]["lesson_id"], "m01-04")
        self.assertFalse(pinned["memory"])

    def test_defensive_section_inherits_heading_and_preserves_sibling(self):
        path = self.root / "outline.md"
        path.write_text(
            "# 课程\n## 安全攻击\n### 步骤一\n示范细节不入库\n## 服务端校验\n验证请求来源。\n",
            encoding="utf8",
        )
        doc = {"id": "outline", "path": "outline.md", "title": "课程"}
        with patch.object(index, "doc_location", return_value=path):
            sections = list(index.archive_sections(doc))
        self.assertNotIn("示范细节", " ".join(s[1] for s in sections))
        self.assertTrue(any("#s4" in s[2] and "验证请求来源" in s[1] for s in sections))

    def test_offline_and_nonlocal_config(self):
        self.assertFalse(index.index_status()["ragflow"]["configured"])
        obj = {
            "api_key": "fake",
            "base_url": "https://example.invalid",
            "knowledge_dataset_id": "km",
            "memory_dataset_id": "mem",
        }
        (self.root / "ragflow.json").write_text(json.dumps(obj))
        self.assertIsNone(rag.config())
        self.assertFalse(index.sync_once()["ragflow"]["checked"])

    def test_recovery_and_stale_remote_memory(self):
        self.seed()
        obj = {
            "api_key": "test-only",
            "base_url": "http://127.0.0.1:12345",
            "knowledge_dataset_id": "km",
            "memory_dataset_id": "mem",
        }
        (self.root / "ragflow.json").write_text(json.dumps(obj))
        mock = RagFlowAPI()
        mock.lose_upload_response = True
        mock.documents["mem"]["other"] = {
            "id": "other",
            "name": "unmanaged.txt",
            "run": "DONE",
            "chunk_count": 2,
        }
        with patch.object(rag, "client", side_effect=mock.session):
            first = index.sync_once()
            self.assertTrue(first["ragflow"]["error"])
            self.assertEqual(mock.upload_count, 1)
            recovered = index.sync_once()
            self.assertFalse(recovered["ragflow"]["error"])
            self.assertEqual(mock.upload_count, 3)
            self.assertEqual(recovered["memory"]["synced"], 0)
            for docs in mock.documents.values():
                for doc in docs.values():
                    doc.update(run="DONE", chunk_count=1)
            ready = index.sync_once()
            self.assertEqual(ready["memory"]["synced"], 1)
            self.assertEqual(ready["knowledge"]["synced"], 2)
            doc = next(d for d in mock.documents["mem"].values() if d["id"] != "other")
            mock.hits = [
                {
                    "dataset_id": "mem",
                    "document_id": doc["id"],
                    "content": doc["body"] + "\nremote fabricated text",
                }
            ]
            result = index.retrieve("共享引用", knowledge_limit=0)
            self.assertEqual(result["engine"], "ragflow")
            self.assertEqual(result["memory"][0]["key"], "event:382")
            self.assertNotIn("fabricated", result["memory"][0]["text"])
            original_model = mock.embedding
            mock.embedding = "cloud-model"
            self.assertEqual(
                index.retrieve("共享引用", knowledge_limit=0)["engine"], "local"
            )
            mock.embedding = original_model
            self.assertFalse(index.retrieve("SQL 索引", knowledge_limit=0)["memory"])
            index.upsert_memory(
                "event:382", "复习缓存", "我懂了缓存击穿", "/#learn/redis", "redis"
            )
            self.assertFalse(index.retrieve("共享引用", knowledge_limit=0)["memory"])
            index.forget_memory("event:382")
            self.assertFalse(index.retrieve("共享引用", knowledge_limit=0)["memory"])
            self.assertEqual(index.index_status()["memory"]["pending_removal"], 1)
            index.sync_once()
            self.assertEqual(set(mock.documents["mem"]), {"other"})
            self.assertEqual(index.index_status()["memory"]["pending_removal"], 0)
            self.assertEqual(mock.upload_count, 3)


if __name__ == "__main__":
    unittest.main()
