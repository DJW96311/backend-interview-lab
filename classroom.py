"""Choose the next classroom interaction from saved practice and predictions."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from storage import database


class Prediction(BaseModel):
    event_id: UUID
    choice: int = Field(strict=True, ge=0, le=1)
    assisted: bool = False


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
        if "assisted" not in {
            r["name"] for r in db.execute("PRAGMA table_info(classroom_checks)")
        }:
            db.execute(
                "ALTER TABLE classroom_checks ADD COLUMN assisted INTEGER NOT NULL DEFAULT 0"
            )
        if "support_tracked" not in {
            r["name"] for r in db.execute("PRAGMA table_info(classroom_checks)")
        }:
            db.execute(
                "ALTER TABLE classroom_checks ADD COLUMN support_tracked INTEGER NOT NULL DEFAULT 0"
            )


def interaction_signals(db):
    checks = {}
    for row in db.execute("""
        SELECT c.lesson_id, choice, correct, created_at, support_tracked, COUNT(*) OVER lesson AS attempts,
            (EXISTS(SELECT 1 FROM teacher_help h JOIN teacher_events he ON he.source='help' AND he.source_id=h.id
                JOIN teacher_episodes hp ON hp.lesson=he.lesson AND hp.day=he.day
                WHERE he.seq>hp.forgotten AND he.day=date(c.created_at,'+8 hours') AND h.lesson_id=c.lesson_id AND julianday(h.created_at)<=julianday(c.created_at)) OR EXISTS(
                SELECT 1 FROM tutor_turns t JOIN teacher_events te ON te.source='chat' AND te.source_id=t.id
                JOIN teacher_episodes tp ON tp.lesson=te.lesson AND tp.day=te.day
                WHERE t.lesson_id=c.lesson_id AND te.day=date(c.created_at,'+8 hours') AND te.seq>tp.forgotten AND julianday(t.created_at)<=julianday(c.created_at)
                AND (t.question LIKE '%提示%' OR t.question LIKE '%先猜%' OR t.question LIKE '%线索%' OR t.question LIKE '%带我推演%')
                ) OR c.assisted OR COALESCE(MIN(correct) OVER (
                    PARTITION BY c.lesson_id,date(c.created_at,'+8 hours') ORDER BY c.id ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                ),1)=0) AS used_help,
            MIN(correct) OVER lesson AS all_correct,
            ROW_NUMBER() OVER (PARTITION BY lesson_id ORDER BY id DESC) AS recent
        FROM classroom_checks c WHERE EXISTS(SELECT 1 FROM teacher_events e JOIN teacher_episodes p
            ON p.lesson=e.lesson AND p.day=e.day WHERE e.source='check' AND e.source_id=c.id AND e.seq>p.forgotten)
        WINDOW lesson AS (PARTITION BY c.lesson_id,date(c.created_at,'+8 hours'))
    """):
        if row["recent"] == 1:
            checks[row["lesson_id"]] = {
                "choice": row["choice"],
                "correct": bool(row["correct"]),
                "attempts": row["attempts"],
                "used_help": (
                    bool(row["used_help"])
                    if row["support_tracked"] or row["used_help"]
                    else None
                ),
                "had_error": not bool(row["all_correct"]),
                "created_at": row["created_at"],
            }
    grades = {}
    for attempt in db.execute("""SELECT a.lesson_id,a.created_at,a.score FROM attempts a
            JOIN teacher_events e ON e.source='grade' AND e.source_id=a.id
            JOIN teacher_episodes p ON p.lesson=e.lesson AND p.day=e.day
            WHERE e.seq>p.forgotten ORDER BY a.id DESC"""):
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
                ("challenge", "上次正式作答的评分达到「能解释」，这次换个条件检验。")
                if success
                else ("remedial", "上次作答还需要提示，这次先拆开看一个例子。")
            )
        if success and (checks[key]["had_error"] or checks[key].get("used_help")):
            return (
                "guided",
                "经过讲解或提示后判断正确。接下来试着用自己的话解释，再换条件检验。",
            )
        if success and checks[key].get("used_help") is None:
            return (
                "guided",
                "早期记录显示选对了这个例子，当时是否使用提示未记录。可以再预测一次。",
            )
        if success:
            return (
                "challenge",
                "上次判断对了这个例子的结果，接下来试着解释换一个条件会怎样。",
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
            return (
                "challenge",
                "同模块最近两课的正式作答都达到「能解释」，这一课先试着预测。",
            )
    return "guided", "第一次接触这个知识点，先从具体场景看起。"


def module_neighbors(course):
    groups = {}
    for module in course["modules"]:
        keys = [lesson["id"] for lesson in module["lessons"]]
        groups.update(dict.fromkeys(keys, keys))
    return groups


def profile(db, key, siblings, today=None):
    grades, checks = interaction_signals(db)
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
        checkpoint["superseded"] = bool(
            (grade and grade[0] >= checkpoint["created_at"])
            or (today and checkpoint["created_at"][:10] < today)
        )
        if not checkpoint["superseded"] and (
            not position or position["updated_at"] < checkpoint["created_at"]
        ):
            step = (
                2  # A prediction in another tab is also a visit to the prediction step.
            )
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
                    """INSERT INTO classroom_checks(event_id,lesson_id,choice,correct,created_at,assisted,support_tracked)
                              VALUES (?,?,?,?,?,?,1)""",
                    (
                        event_id,
                        lesson_id,
                        value.choice,
                        int(correct),
                        clock().isoformat(timespec="microseconds"),
                        int(value.assisted),
                    ),
                )
        return {**get_profile(lesson_id), "correct": correct}

    return router
