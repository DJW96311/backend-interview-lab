"""Teacher evidence and preference controls for a single local learner."""

import re
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

import teacher_index
import teacher_memory as memory
from storage import database

ROOT = Path(__file__).resolve().parent


class PreferenceInput(BaseModel):
    value: Literal["auto", "diagram", "predict", "hint"]


class HelpRequest(BaseModel):
    event_id: UUID
    kind: Literal["hint", "walk"] = "hint"


def with_preference(db, record):
    pref = memory.preference(db)
    return {
        **record,
        "teacher_preference": pref,
        "preferred_step": {"predict": 2, "diagram": 1, "hint": 2}.get(pref["value"]),
    }


def history_scope(question, catalog):
    course, lessons = catalog()
    words = question.casefold()
    labels = [c for c in lessons.values() if c["title"].casefold() in words]
    if labels:
        return {max(labels, key=lambda c: len(c["title"]))["id"]}
    match = re.search(
        r"(?:在|关于)\s*(.{1,24}?)\s*(?:那道题|那一题|那节课|那门课|这门课|那次|这道题|那题)",
        words,
    )
    if match:
        topic = match.group(1).strip()
    else:
        # A named technology in a short recall question may stand for an entire module.
        topic = next(
            (
                w
                for w in re.findall(r"[a-z][a-z0-9.+#/-]+", words)
                if any(w in mod["title"].casefold() for mod in course["modules"])
            ),
            None,
        )
    if not topic:
        return None
    return {
        c["id"]
        for mod in course["modules"]
        for c in mod["lessons"]
        if topic in mod["title"].casefold() or topic in c["title"].casefold()
    }


def context_for(
    lesson, question, progress, *, get_lesson, get_activity, lesson_catalog
):
    wants_history = bool(
        re.search(
            r"(上次|之前|以前|刚才|昨天|我曾|我的错题|我的记录).{0,26}(选|答|错|学|问|记录|做|练|摆|排|放|分)|我.{0,10}(选过|答过|错过|做过|怎么答的)",
            question.question,
        )
    )
    scope = history_scope(question.question, lesson_catalog) if wants_history else None
    target = next(iter(scope)) if scope and len(scope) == 1 else lesson["id"]
    hits = teacher_index.retrieve(
        question.question + " " + question.excerpt[:260],
        lesson_id=target,
        knowledge_limit=3,
        memory_limit=4,
    )
    snippets = []
    with database() as db:
        pref = memory.preference(db)
        evidence_prefix = None
        if re.search(r"操作卡|摆卡|卡片", question.question):
            evidence_prefix = "操作卡「"
        elif re.search(r"选了|选错|怎么选|哪个选项|预测", question.question):
            evidence_prefix = "预测「"
        ranked_memory = hits["memory"]
        other_topic = bool(
            ranked_memory
            and ranked_memory[0]["lesson_id"] != lesson["id"]
            and not re.search(r"本课|这节课|刚才", question.question)
        )
        if wants_history and (scope is not None or not other_topic):
            # A fresh checkpoint is available even before the search worker indexes it.
            scoped_ids = tuple(scope) if scope is not None else (target,)
            placeholders = ",".join("?" for _ in scoped_ids)
            current_rows = (
                db.execute(
                    f"""SELECT * FROM teacher_episodes WHERE lesson IN ({placeholders}) AND revision>forgotten
                ORDER BY day DESC,revision DESC LIMIT 20""",
                    scoped_ids,
                ).fetchall()
                if scoped_ids
                else []
            )
            current = []
            for row in current_rows:
                doc = memory.episode(db, row, get_lesson, get_activity)
                if evidence_prefix:
                    matching = [
                        line
                        for line in doc["lines"]
                        if line.startswith(evidence_prefix)
                    ]
                    if not matching:
                        continue
                    doc["text"] = "\n".join(matching[-2:])
                if doc["lines"]:
                    current.append(doc)
            if scope is not None or re.search(r"本课|这节课|刚才", question.question):
                hits["memory"] = current
            else:
                hits["memory"] = current + [
                    h for h in hits["memory"] if h["lesson_id"] != target
                ]
        for kind, label, max_count, limit in (
            ("knowledge", "资料", 3, 450),
            ("memory", "经历", 2, 300),
        ):
            n = 0
            for hit in hits[kind]:
                revision = None
                if kind == "memory":
                    own_record = hit["lesson_id"] == target or (
                        scope is not None and hit["lesson_id"] in scope
                    )
                    if own_record and not wants_history:
                        continue
                    row = memory.live_episode(db, hit["key"], synced=not own_record)
                    if not row:
                        continue
                    current_doc = memory.episode(db, row, get_lesson, get_activity)
                    if (
                        not own_record
                        and hit["text"].strip() not in current_doc["text"]
                    ):
                        continue
                    if (
                        wants_history
                        and evidence_prefix
                        and evidence_prefix not in hit["text"]
                    ):
                        continue
                    revision = row["revision"]
                n += 1
                snippets.append(
                    {
                        "label": f"{label}{n}",
                        "kind": kind,
                        "key": hit["key"],
                        "title": hit["title"],
                        "url": hit["url"],
                        "revision": revision,
                        "text": memory.compact(hit["text"], limit),
                    }
                )
                if n == max_count:
                    break
    activity = get_activity(target)
    hint_requested = any(word in question.question for word in ("提示", "线索", "先猜"))
    explanation = activity["hint"] if hint_requested else activity["why"]
    local_teaching = (
        activity["scene"] + "\n\n" + explanation + "\n\n回到题目：" + activity["prompt"]
    )
    if wants_history:
        remembered = [
            f"[{s['label']}] {s['text']}" for s in snippets if s["kind"] == "memory"
        ]
        local_teaching = (
            (
                "\n\n".join(remembered)
                + "\n\n对应课程的解释："
                + get_activity(
                    next(
                        s["key"].rpartition("@")[0]
                        for s in snippets
                        if s["kind"] == "memory"
                    )
                )["why"]
            )
            if remembered
            else "目前找不到与这次提问对应的学习经历。可以到学习记忆页查看已记录的原话。"
        )
    return {
        "engine": hits["engine"],
        "sources": snippets,
        "preference": pref["label"],
        "local_teaching": local_teaching,
        "missing_history": wants_history and not remembered,
    }


def memory_router(get_lesson, get_activity):
    router = APIRouter()

    @router.get("/memory", include_in_schema=False)
    def page():
        return FileResponse(ROOT / "teacher-memory.html")

    @router.get("/teacher-memory.js", include_in_schema=False)
    def script():
        return FileResponse(ROOT / "teacher-memory.js", media_type="text/javascript")

    @router.get("/api/teacher-memory")
    def state(offset: int = Query(default=0, ge=0)):
        with database() as db:
            total = db.execute(
                "SELECT COUNT(*) FROM teacher_episodes WHERE revision>forgotten"
            ).fetchone()[0]
            rows = db.execute(
                """SELECT * FROM teacher_episodes WHERE revision>forgotten
                ORDER BY day DESC, revision DESC LIMIT 15 OFFSET ?""",
                (offset,),
            ).fetchall()
            return {
                "episodes": [
                    memory.episode(db, row, get_lesson, get_activity) for row in rows
                ],
                "total": total,
                "offset": offset,
                "preference": memory.preference(db),
                "index": teacher_index.index_status(),
            }

    @router.get("/api/teacher-memory/episode/{key}")
    def detail(key: str):
        with database() as db:
            row = memory.live_episode(db, key)
            if not row:
                raise HTTPException(404, "这段学习经历已不在老师的记忆中。")
            return memory.episode(db, row, get_lesson, get_activity)

    @router.delete("/api/teacher-memory/episode/{key}")
    def remove(key: str):
        if not memory.forget(key):
            raise HTTPException(404, "这段学习经历已不在老师的记忆中。")
        return {"forgotten": True}

    @router.put("/api/teacher-memory/preference")
    def correct(value: PreferenceInput):
        memory.set_preference(value.value)
        with database() as db:
            return memory.preference(db)

    @router.post("/api/teacher-memory/help/{lesson_id}")
    def help_event(lesson_id: str, request: HelpRequest):
        get_activity(lesson_id)
        with database() as db:
            key = str(request.event_id)
            db.execute(
                "INSERT OR IGNORE INTO teacher_help(event_id,lesson_id,created_at,kind) VALUES(?,?,?,?)",
                (
                    key,
                    lesson_id,
                    datetime.now(memory.TZ).isoformat(timespec="microseconds"),
                    request.kind,
                ),
            )
            saved = db.execute(
                "SELECT lesson_id,kind FROM teacher_help WHERE event_id=?", (key,)
            ).fetchone()
            if saved["lesson_id"] != lesson_id or saved["kind"] != request.kind:
                raise HTTPException(409, "同一个提示记录编号已用于另一课。")
        return {"saved": True}

    return router
