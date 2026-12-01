"""Formative card exercises with explicit prerequisites and local, replayable feedback."""

import json
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from storage import database

ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def by_lesson():
    with (ROOT / "practice_boards.json").open(encoding="utf8") as stream:
        boards = json.load(stream)
    return {lesson: board for board in boards for lesson in board["lessons"]}


def init_boards(db):
    db.execute("""CREATE TABLE IF NOT EXISTS board_answers (
        id INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, lesson_id TEXT NOT NULL,
        board_id TEXT NOT NULL, placement TEXT NOT NULL, correct INTEGER NOT NULL,
        feedback TEXT NOT NULL, marked TEXT NOT NULL, created_at TEXT NOT NULL)""")
    db.execute(
        "CREATE INDEX IF NOT EXISTS board_by_lesson ON board_answers(lesson_id,id)"
    )


def check_placement(board, placement):
    cards = board["cards"]
    if len(placement) != len(cards):
        raise HTTPException(422, "请先放好每张卡。")
    if "rules" in board:
        if set(placement) != set(cards):
            raise HTTPException(422, "每张卡应该恰好出现一次。")
        for before, after, why in board["rules"]:
            if placement.index(before) > placement.index(after):
                return False, why, [before, after]
    else:
        if any(bin_id not in {"0", "1"} for bin_id in placement):
            raise HTTPException(422, "请选择本题给出的两类之一。")
        missed = [
            key
            for key, value in zip(cards, placement, strict=True)
            if board["answers"][key][0] != int(value)
        ]
        if missed:
            key = missed[0]
            return False, board["answers"][key][1], [key]
    return True, board["explain"], []


def board_placement(board, placement):
    if not board:
        return placement
    if "bins" in board:
        return [
            f"{title} → {board['bins'][int(group)]}"
            for title, group in zip(board["cards"].values(), placement, strict=True)
        ]
    return [board["cards"][key] for key in placement]


def arrangement_summary(lesson_id, board_id, placement):
    board = by_lesson().get(lesson_id)
    if not board or board["id"] != board_id:
        return board_id, "已保存当时的操作"
    return board["title"], " ｜ ".join(board_placement(board, placement))


def public_result(row):
    return {
        "placement": json.loads(row["placement"]),
        "correct": bool(row["correct"]),
        "feedback": row["feedback"],
        "marked": json.loads(row["marked"]),
        "created_at": row["created_at"],
    }


class Arrangement(BaseModel):
    event_id: UUID
    board_id: str = Field(min_length=1, max_length=80)
    placement: list[str] = Field(min_length=1, max_length=16)


def boards_router(get_lesson, clock):
    router = APIRouter()

    def board_for(lesson):
        board = by_lesson().get(lesson)
        if board is None:
            raise HTTPException(404, "这节课暂时没有操作卡。")
        return board

    @router.get("/boards", include_in_schema=False)
    def catalogue_page():
        return FileResponse(ROOT / "practice-boards.html")

    @router.get("/api/boards")
    def catalogue():
        boards = {board["id"]: board for board in by_lesson().values()}
        return [
            {
                "lesson_id": b["lessons"][0],
                "title": b["title"],
                "scene": b["scene"],
                "kind": "分类" if "bins" in b else "排序",
                "count": len(b["cards"]),
                "lesson_title": get_lesson(b["lessons"][0])["title"],
            }
            for b in boards.values()
        ]

    @router.get("/boards/{lesson_id}", include_in_schema=False)
    def page(lesson_id: str):
        board_for(lesson_id)
        return FileResponse(ROOT / "practice-boards.html")

    @router.get("/practice-boards.js", include_in_schema=False)
    def script():
        return FileResponse(ROOT / "practice-boards.js", media_type="text/javascript")

    @router.get("/practice-boards.css", include_in_schema=False)
    def styles():
        return FileResponse(ROOT / "practice-boards.css", media_type="text/css")

    @router.get("/api/boards/{lesson_id}")
    def read(lesson_id: str):
        board = board_for(lesson_id)
        with database() as db:
            last = db.execute(
                """SELECT b.* FROM board_answers b
                JOIN teacher_events e ON e.source='board' AND e.source_id=b.id
                JOIN teacher_episodes p ON p.lesson=e.lesson AND p.day=e.day
                WHERE b.lesson_id=? AND b.board_id=? AND e.seq>p.forgotten
                ORDER BY b.id DESC LIMIT 1""",
                (lesson_id, board["id"]),
            ).fetchone()
        return {
            "board_id": board["id"],
            "title": board["title"],
            "scene": board["scene"],
            "lesson_title": get_lesson(lesson_id)["title"],
            "cards": board["cards"],
            "bins": board.get("bins"),
            "latest": public_result(last) if last else None,
        }

    @router.post("/api/boards/{lesson_id}")
    def submit(lesson_id: str, response: Arrangement):
        board = board_for(lesson_id)
        if response.board_id != board["id"]:
            raise HTTPException(409, "题面已更新，请重新打开本题。")
        correct, feedback, marked = check_placement(board, response.placement)
        encoded = json.dumps(response.placement)
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            event = str(response.event_id)
            db.execute(
                """INSERT INTO board_answers(event_id,lesson_id,board_id,placement,correct,
                feedback,marked,created_at) VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(event_id) DO NOTHING""",
                (
                    event,
                    lesson_id,
                    board["id"],
                    encoded,
                    int(correct),
                    feedback,
                    json.dumps(marked),
                    clock().isoformat(timespec="microseconds"),
                ),
            )
            row = db.execute(
                "SELECT * FROM board_answers WHERE event_id=?", (event,)
            ).fetchone()
            if (row["lesson_id"], row["board_id"], row["placement"]) != (
                lesson_id,
                board["id"],
                encoded,
            ):
                raise HTTPException(409, "同一提交编号已经保存了另一份排列。")
        return public_result(row)

    return router
