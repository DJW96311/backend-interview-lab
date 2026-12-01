import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from tutor_chat import ChatQuestion, chat_router, deepseek_stream, init_chat_db


def lookup(lesson_id):
    if lesson_id not in {"one", "two"}:
        raise HTTPException(404, "课程不存在")
    return {
        "id": lesson_id,
        "title": lesson_id,
        "question": "两次调用发生了什么？",
        "teach": "看两次参数引用",
    }


def profile(_lesson_id):
    return {
        "mode": "remedial",
        "reason": "先推演一个值",
        "checkpoint": {"correct": False},
        "secret": "private diary",
    }


class TutorChatTests(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory()
        self.addCleanup(stage.cleanup)
        self.enterContext(
            patch.dict(os.environ, {"STUDY_DB": str(Path(stage.name) / "chat.sqlite3")})
        )
        init_chat_db()
        self.router = chat_router(
            lookup, lambda: ("local-test", "deepseek-flash"), profile
        )
        api = FastAPI()
        api.include_router(self.router)
        self.client = self.enterContext(TestClient(api))
        self.url = "/api/tutor-chat/one"
        self.question = {
            "request_id": str(uuid4()),
            "question": "我看不懂第二次调用",
            "step": "猜一下",
            "excerpt": "返回列表",
        }

    @staticmethod
    def packets(response):
        return [json.loads(line) for line in response.iter_lines() if line]

    def test_save_partial_retry_and_idempotency(self):
        calls = []

        async def provider(_key, _model, messages):
            calls.append(messages)
            yield "第一个值"
            if len(calls) == 1:
                raise httpx.ReadTimeout("provider timed out")
            yield "，第二个值。"

        with patch("tutor_chat.deepseek_stream", provider):
            events = self.packets(self.client.post(self.url, json=self.question))
            self.assertEqual([e["type"] for e in events], ["start", "delta", "error"])
            one = self.client.get(self.url).json()["turns"][0]
            self.assertEqual(
                (one["status"], one["answer"]), ("interrupted", "第一个值")
            )
            events = self.packets(self.client.post(self.url, json=self.question))
            self.assertEqual(
                [e["type"] for e in events], ["start", "delta", "delta", "done"]
            )
            self.assertEqual(
                self.packets(self.client.post(self.url, json=self.question))[-1][
                    "type"
                ],
                "done",
            )
            self.assertEqual(len(calls), 2)
            init_chat_db()
            history = self.client.get(self.url).json()
            self.assertEqual(history["mode"], "remedial")
            self.assertEqual(len(history["turns"]), 1)
            self.assertEqual(history["turns"][0]["answer"], "第一个值，第二个值。")
            altered = {**self.question, "question": "另一件事"}
            self.assertEqual(
                self.packets(self.client.post(self.url, json=altered))[0]["type"],
                "error",
            )
            next_question = {**altered, "request_id": str(uuid4())}
            self.client.post(self.url, json=next_question)
            self.assertTrue(
                any(message["role"] == "assistant" for message in calls[-1])
            )
            self.assertEqual(self.client.get("/api/tutor-chat/two").json()["turns"], [])
            prompt = json.dumps(calls[-1], ensure_ascii=False)
            for value in ["先推演一个值", "remedial", "猜一下", "返回列表"]:
                self.assertIn(value, prompt)
            self.assertNotIn("private diary", prompt)

    def test_close_generator_releases_lesson_and_keeps_partial_answer(self):
        async def provider(*_):
            yield "到这里"
            yield "后续"

        async def cancel():
            ask = next(
                route.endpoint
                for route in self.router.routes
                if "POST" in route.methods
            )
            response = await ask("one", ChatQuestion(**self.question))
            iterator = response.body_iterator
            self.assertEqual(json.loads(await anext(iterator))["type"], "start")
            self.assertEqual(json.loads(await anext(iterator))["text"], "到这里")
            other = {**self.question, "request_id": str(uuid4())}
            busy = await ask("one", ChatQuestion(**other))
            self.assertEqual(
                json.loads(await anext(busy.body_iterator))["type"], "error"
            )
            await busy.body_iterator.aclose()
            await iterator.aclose()

        with patch("tutor_chat.deepseek_stream", provider):
            asyncio.run(cancel())
            turn = self.client.get(self.url).json()["turns"][0]
            self.assertEqual(
                (turn["status"], turn["answer"]), ("interrupted", "到这里")
            )
            self.assertEqual(
                self.packets(self.client.post(self.url, json=self.question))[-1][
                    "type"
                ],
                "done",
            )

    def test_real_decoder_ignores_keepalive_and_rejects_incomplete_stream(self):
        async def consume(raw):
            def upstream(request):
                payload = json.loads(request.content)
                self.assertTrue(payload["stream"])
                self.assertEqual(request.headers["authorization"], "Bearer local-test")
                return httpx.Response(200, text=raw)

            client = httpx.AsyncClient(transport=httpx.MockTransport(upstream))
            with patch("tutor_chat.httpx.AsyncClient", return_value=client):
                return [
                    text
                    async for text in deepseek_stream(
                        "local-test", "deepseek-flash", []
                    )
                ]

        parts = (
            ': keepalive\n\ndata: {"choices":[{"delta":{"content":"看一个值"}}]}\n\n'
        )
        tail = 'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
        self.assertEqual(asyncio.run(consume(parts + tail)), ["看一个值"])
        with self.assertRaises(ValueError):
            asyncio.run(consume(parts))
        with self.assertRaises(ValueError):
            asyncio.run(consume(parts + tail.replace("stop", "length")))

    def test_validation_and_missing_key_do_not_call_provider(self):
        self.assertEqual(self.client.get("/api/tutor-chat/missing").status_code, 404)
        self.assertEqual(
            self.client.post(
                self.url, json={**self.question, "question": " "}
            ).status_code,
            422,
        )
        other = FastAPI()
        other.include_router(
            chat_router(lookup, lambda: ("", "deepseek-flash"), profile)
        )
        with TestClient(other) as client:
            self.assertEqual(client.post(self.url, json=self.question).status_code, 503)
        self.assertEqual(self.client.get(self.url).json()["turns"], [])
