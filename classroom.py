"""Choose the next classroom interaction from saved practice and predictions."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from storage import database


class Prediction(BaseModel):
    event_id: UUID
    choice: int = Field(strict=True, ge=0, le=1)


class ReadingStep(BaseModel):
    step: int = Field(strict=True, ge=0, le=3)


def init_classroom():
    with database() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS classroom_checks (
                id INTEGER PRIMARY KEY,
                event_id TEXT UNIQUE NOT NULL,
                lesson_id TEXT NOT NULL,
                choice INTEGER NOT NULL,
                correct INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS checks_by_lesson ON classroom_checks(lesson_id,id);
            CREATE TABLE IF NOT EXISTS classroom_positions (
                lesson_id TEXT PRIMARY KEY, step INTEGER NOT NULL, updated_at TEXT NOT NULL
            );
        """)


def interaction_signals(db, attempts):
    checks = {}
    for row in db.execute("""
        SELECT lesson_id, choice, correct, created_at, COUNT(*) OVER lesson AS attempts,
            MIN(correct) OVER lesson AS all_correct,
            ROW_NUMBER() OVER (PARTITION BY lesson_id ORDER BY id DESC) AS recent
        FROM classroom_checks WINDOW lesson AS (PARTITION BY lesson_id)
    """):
        if row["recent"] == 1:
            checks[row["lesson_id"]] = {
                "choice": row["choice"],
                "correct": bool(row["correct"]),
                "attempts": row["attempts"],
                "had_error": not bool(row["all_correct"]),
                "created_at": row["created_at"],
            }
    grades = {}
    for attempt in attempts:  # Most recent first.
        grades.setdefault(
            attempt["lesson_id"], (attempt["created_at"], attempt["score"])
        )
    return grades, checks


def evidence(key, grades, checks):
    grade = grades.get(key)
    check = checks.get(key)
    if grade and (not check or grade[0] >= check["created_at"]):
        return grade[0], "grade", grade[1] >= 2
    if check:
        return check["created_at"], "check", check["correct"]
    return None


def interaction(key, siblings, grades, checks):
    current = evidence(key, grades, checks)
    if current:
        _, source, success = current
        if source == "grade":
            return (
                ("challenge", "上次作答已能独立解释，这次先换个场景试试。")
                if success
                else ("remedial", "上次作答还需要提示，这次先拆开看一个例子。")
            )
        if success:
            return (
                "challenge",
                "刚才已经能判断这个例子的结果，接下来试着解释换一个条件会怎样。",
            )
        return "remedial", "上次预测和实际结果不同，先沿着图找出两者从哪一步开始不同。"
    recent = sorted(
        (e for sib in siblings if sib != key if (e := evidence(sib, grades, checks))),
        reverse=True,
    )[:2]
    if len(recent) == 2:
        if all(not item[2] for item in recent):
            return "remedial", "同模块最近两课都需要提示，这一课先把步骤拆小。"
        if all(item[1] == "grade" and item[2] for item in recent):
            return "challenge", "同模块最近两课都能独立解释，这一课先给你一个预测机会。"
    return "guided", "第一次接触这个知识点，先从具体场景看起。"


def module_neighbors(course):
    groups = {}
    for module in course["modules"]:
        keys = [lesson["id"] for lesson in module["lessons"]]
        groups.update(dict.fromkeys(keys, keys))
    return groups


def profile(db, key, siblings):
    attempts = db.execute(
        "SELECT lesson_id,created_at,score FROM attempts ORDER BY id DESC"
    )
    grades, checks = interaction_signals(db, attempts)
    mode, reason = interaction(key, siblings, grades, checks)
    position = db.execute(
        "SELECT step,updated_at FROM classroom_positions WHERE lesson_id=?", (key,)
    ).fetchone()
    grade = grades.get(key)
    step = (
        position["step"]
        if position and (not grade or position["updated_at"] >= grade[0])
        else None
    )
    checkpoint = checks.get(key)
    if checkpoint:
        checkpoint["superseded"] = bool(grade and grade[0] >= checkpoint["created_at"])
        if not checkpoint["superseded"] and (
            not position or position["updated_at"] < checkpoint["created_at"]
        ):
            step = 2  # A prediction in another tab is also a visit to the prediction step.
    return {"mode": mode, "reason": reason, "checkpoint": checkpoint, "step": step}


def classroom_router(get_profile, get_activity, clock):
    router = APIRouter()

    @router.get("/api/learning/{lesson_id}")
    def read(lesson_id: str):
        return get_profile(lesson_id)

    @router.put("/api/learning/{lesson_id}/step")
    def move(lesson_id: str, value: ReadingStep):
        get_activity(lesson_id)
        with database() as db:
            db.execute(
                """INSERT INTO classroom_positions VALUES (?,?,?)
                ON CONFLICT(lesson_id) DO UPDATE SET step=excluded.step, updated_at=excluded.updated_at""",
                (lesson_id, value.step, clock().isoformat(timespec="microseconds")),
            )
        return get_profile(lesson_id)

    @router.post("/api/learning/{lesson_id}/checkpoint")
    def check(lesson_id: str, value: Prediction):
        activity = get_activity(lesson_id)
        correct = value.choice == activity["correct"]
        with database() as db:
            event_id = str(value.event_id)
            db.execute("BEGIN IMMEDIATE")
            saved = db.execute(
                "SELECT lesson_id,choice,correct FROM classroom_checks WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if saved:
                if saved["lesson_id"] != lesson_id or saved["choice"] != value.choice:
                    raise HTTPException(409, "这个提交编号已经记录了另一项选择。")
                correct = bool(saved["correct"])
            else:
                db.execute(
                    """INSERT INTO classroom_checks(event_id,lesson_id,choice,correct,created_at)
                              VALUES (?,?,?,?,?)""",
                    (
                        event_id,
                        lesson_id,
                        value.choice,
                        int(correct),
                        clock().isoformat(timespec="microseconds"),
                    ),
                )
        return {**get_profile(lesson_id), "correct": correct}

    return router
