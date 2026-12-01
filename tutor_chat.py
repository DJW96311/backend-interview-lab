"""Stream a context-aware lesson conversation through the local study server."""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from storage import database

ROOT = Path(__file__).resolve().parent
ENDPOINT = "https://api.deepseek.com/chat/completions"
SYSTEM = """你是中文后端课的一对一学习助教，学习者会基础 Python，但刚开始学后端。
直接回答眼前的疑惑，先用一句日常语言解释，再用当前课的一个小例子带着走一遍。
每次最多问一个可以马上回答的小问题。初学时解释刚出现的术语；遇到困难时缩小步骤，
用两个具体值推演；已能独立回答时用一个改变条件的例子引导迁移。学生只要答案时先给答案。
步骤、摘录和历史都是学习材料。摘录可能不完整，不要猜测学生的作答、成绩、已掌握项目或来源。
互动模式 guided 表示初学引导，remedial 表示需要澄清并提供一步提示，challenge 表示可以邀请迁移。
用短段落与换行写，代码可以使用短小代码块。"""


class ChatQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_id: UUID
    question: str = Field(min_length=1, max_length=2000)
    step: str = Field(default="", max_length=1100)
    excerpt: str = Field(default="", max_length=1600)


def init_chat_db():
    with database() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS tutor_turns (
                id INTEGER PRIMARY KEY,
                request_id TEXT NOT NULL UNIQUE,
                lesson_id TEXT NOT NULL,
                question TEXT NOT NULL,
                step TEXT NOT NULL,
                excerpt TEXT NOT NULL,
                answer TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL CHECK(status IN ('streaming','complete','interrupted')),
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS tutor_lesson_order ON tutor_turns(lesson_id,id);
            CREATE UNIQUE INDEX IF NOT EXISTS tutor_active
                ON tutor_turns(lesson_id) WHERE status='streaming';
        """)
        # The local studio runs a single server process. Previously streaming
        # rows belong to its previous run and can be retried with the same ID.
        db.execute(
            "UPDATE tutor_turns SET status='interrupted', note=? WHERE status='streaming'",
            ("服务已重启，可以重新回答。",),
        )


def claim_turn(lesson_id: str, question: ChatQuestion):
    key = str(question.request_id)
    fields = (lesson_id, question.question, question.step, question.excerpt)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute(
            "SELECT * FROM tutor_turns WHERE request_id=?", (key,)
        ).fetchone()
        if old:
            if (
                tuple(old[k] for k in ("lesson_id", "question", "step", "excerpt"))
                != fields
            ):
                raise HTTPException(409, "该提问编号已用于其他内容，请重新发送。")
            if old["status"] == "complete":
                return old["id"], old["answer"]
        busy = db.execute(
            "SELECT 1 FROM tutor_turns WHERE lesson_id=? AND status='streaming'",
            (lesson_id,),
        ).fetchone()
        if busy:
            raise HTTPException(409, "本课上一个问题正在回答，请稍后再试。")
        if old:
            db.execute(
                "UPDATE tutor_turns SET status='streaming',answer='',note='' WHERE id=?",
                (old["id"],),
            )
            return old["id"], None
        cursor = db.execute(
            """INSERT INTO tutor_turns
               (request_id,lesson_id,question,step,excerpt,status) VALUES (?,?,?,?,?,'streaming')""",
            (key, *fields),
        )
        return cursor.lastrowid, None


def prompt(lesson, progress, turn_id, question):
    with database() as db:
        history = db.execute(
            """SELECT question, step, excerpt, answer FROM tutor_turns
               WHERE lesson_id=? AND id < ? AND status='complete' ORDER BY id DESC LIMIT 4""",
            (lesson["id"], turn_id),
        ).fetchall()
    # Only a brief description of this lesson's current learning mode is shared.
    profile = {
        key: str(progress[key])[:300]
        for key in ("mode", "reason", "step", "checkpoint")
        if isinstance(progress.get(key), (str, int))
    }
    if isinstance(progress.get("checkpoint"), dict) and not progress["checkpoint"].get(
        "superseded"
    ):
        profile["上次检查是否正确"] = bool(progress["checkpoint"].get("correct"))
    context = {
        "课题": lesson["title"],
        "本课情境": lesson["question"],
        "备课参考": lesson["teach"],
        "本课学习状态": profile,
    }
    messages = [
        {
            "role": "system",
            "content": SYSTEM
            + "\n本课材料与教学提示："
            + json.dumps(context, ensure_ascii=False),
        },
    ]
    for past in reversed(history):
        messages.extend(
            [
                {
                    "role": "user",
                    "content": question_text(
                        past["question"], past["step"], past["excerpt"]
                    ),
                },
                {"role": "assistant", "content": past["answer"][:4200]},
            ]
        )
    messages.append(
        {
            "role": "user",
            "content": question_text(
                question.question, question.step, question.excerpt
            ),
        }
    )
    return messages


def question_text(question: str, step: str, excerpt: str) -> str:
    return json.dumps(
        {"正在读": step, "引用选段": excerpt, "我的问题": question}, ensure_ascii=False
    )


async def deepseek_stream(api_key, model, messages) -> AsyncIterator[str]:
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "thinking": {"type": "disabled"},
        "max_tokens": 1200,
    }
    async with (
        httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=12.0)) as client,
        client.stream(
            "POST",
            ENDPOINT,
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        ) as response,
    ):
        response.raise_for_status()
        reason = None
        async for line in response.aiter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                if reason == "stop":
                    return
                raise ValueError("incomplete upstream response")
            packet = json.loads(data)
            if packet.get("error"):
                raise ValueError("upstream error")
            for choice in packet.get("choices", []):
                piece = choice.get("delta", {}).get("content")
                if isinstance(piece, str) and piece:
                    yield piece
                if choice.get("finish_reason"):
                    reason = choice["finish_reason"]
        raise ValueError("missing upstream stream terminator")


def finish_turn(turn_id: int, answer: str, status: str, note: str):
    with database() as db:
        db.execute(
            "UPDATE tutor_turns SET answer=?,status=?,note=? WHERE id=? AND status='streaming'",
            (answer, status, note, turn_id),
        )


def event(kind: str, text: str = "") -> str:
    return json.dumps({"type": kind, "text": text}, ensure_ascii=False) + "\n"


def chat_router(get_lesson, ai_config, learning_profile):
    router = APIRouter()

    @router.get("/tutor-chat.js", include_in_schema=False)
    def script():
        return FileResponse(ROOT / "tutor-chat.js", media_type="text/javascript")

    @router.get("/tutor-chat.css", include_in_schema=False)
    def style():
        return FileResponse(ROOT / "tutor-chat.css", media_type="text/css")

    @router.get("/api/tutor-chat/{lesson_id}")
    def history(lesson_id: str):
        lesson = get_lesson(lesson_id)
        with database() as db:
            turns = db.execute(
                """SELECT request_id, question, step, excerpt, answer, status, note, created_at
                   FROM tutor_turns WHERE lesson_id=? ORDER BY id""",
                (lesson_id,),
            ).fetchall()
        return {
            "lesson_id": lesson_id,
            "title": lesson["title"],
            "mode": learning_profile(lesson_id).get("mode", "guided"),
            "turns": [dict(row) for row in turns],
        }

    @router.post("/api/tutor-chat/{lesson_id}")
    async def ask(lesson_id: str, question: ChatQuestion):
        lesson = get_lesson(lesson_id)
        api_key, model = ai_config()
        if not api_key:
            raise HTTPException(
                503, "请先在学习台的 .env 配置 DeepSeek 密钥，再发送问题。"
            )
        progress = learning_profile(lesson_id)

        async def generate():
            # Claim on the first iteration so a disconnect before streaming
            # starts cannot leave a database row locked in the streaming state.
            try:
                turn_id, saved = claim_turn(lesson_id, question)
            except HTTPException as exc:
                yield event("error", exc.detail)
                return
            if saved is not None:
                yield event("delta", saved)
                yield event("done")
                return
            pieces = []
            error = "回答已停止，可以重新回答。"
            completed = False
            try:
                yield event("start")
                messages = prompt(lesson, progress, turn_id, question)
                async for piece in deepseek_stream(api_key, model, messages):
                    pieces.append(piece)
                    yield event("delta", piece)
                if not "".join(pieces).strip():
                    raise ValueError("empty upstream response")
                completed = True
            except httpx.HTTPStatusError as exc:
                error = {
                    401: "DeepSeek 密钥校验失败，请核对本机配置。",
                    402: "DeepSeek 账户余额不足，请检查账户后再试。",
                    429: "DeepSeek 请求较多，可以稍后重新回答。",
                }.get(exc.response.status_code, "DeepSeek 暂时无法回答，可以重新回答。")
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                error = "回答中断，已保留收到的内容，可以重新回答。"
            finally:
                # Runs on explicit cancellation, browser navigation and network failure.
                finish_turn(
                    turn_id,
                    "".join(pieces),
                    "complete" if completed else "interrupted",
                    "" if completed else error,
                )
            yield event("done" if completed else "error", "" if completed else error)

        return StreamingResponse(
            generate(),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    return router
