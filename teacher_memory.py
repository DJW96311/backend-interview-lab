"""Local learning episodes, correctable preferences and retrieval for the tutor."""

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from threading import Event, Lock, Thread
from urllib.parse import quote

from fastapi import HTTPException

import teacher_index
from classroom import CONFIDENCE_LABELS
from practice_boards import arrangement_summary, init_boards
from storage import database

TZ = timezone(timedelta(hours=8))
DRAIN_LOCK = Lock()
LABELS = {
    "predict": "先让我猜，再讲原因",
    "diagram": "先看图解，再分步推演",
    "hint": "卡住时先给我一条线索",
    "auto": "根据近期学习情况安排",
}
DIRECT_REQUESTS = {
    "predict": r"(?:以后|今后|接下来的课|下次上课|请记住[，,：:]?)\s*(?:请|都)?先让我(?:自己)?(?:猜|预测|试一试)",
    "diagram": r"(?:以后|今后|接下来的课|下次上课|请记住[，,：:]?)\s*(?:请|都)?先(?:给我)?(?:用图|看图|画图)",
    "hint": r"(?:以后|今后|接下来的课|下次上课|请记住[，,：:]?)\s*(?:卡住时|答错时)?(?:请|都)?先给我(?:一点|一个|一条)?(?:提示|线索)",
}


def compact(value, limit=260):
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    text = re.sub(
        r"(?i)\b(?:sk-[a-z0-9_-]{12,}|Bearer\s+[a-z0-9._=-]{8,})", "[已隐去]", text
    )
    return text[:limit]


def init_memory():
    with database() as db:
        init_boards(db)
        db.executescript("""
        CREATE TABLE IF NOT EXISTS teacher_help (
            id INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, lesson_id TEXT NOT NULL,
            created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS teacher_events (
            seq INTEGER PRIMARY KEY, source TEXT NOT NULL, source_id INTEGER NOT NULL,
            lesson TEXT NOT NULL, day TEXT NOT NULL, stamp TEXT NOT NULL, UNIQUE(source,source_id));
        CREATE INDEX IF NOT EXISTS teacher_timeline ON teacher_events(lesson,day,seq);
        CREATE TABLE IF NOT EXISTS teacher_episodes (
            lesson TEXT NOT NULL, day TEXT NOT NULL, revision INTEGER NOT NULL,
            forgotten INTEGER NOT NULL DEFAULT 0, indexed INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(lesson,day));
        CREATE TABLE IF NOT EXISTS teacher_preferences (
            id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL, origin TEXT NOT NULL,
            ignore_before INTEGER NOT NULL, updated_at TEXT NOT NULL);
        INSERT OR IGNORE INTO teacher_preferences VALUES(1,'auto','default',0,'');
        CREATE TABLE IF NOT EXISTS teacher_history_boundary (
            id INTEGER PRIMARY KEY CHECK(id=1), turn_id INTEGER NOT NULL);
        INSERT OR IGNORE INTO teacher_history_boundary VALUES(1,0);
        CREATE TRIGGER IF NOT EXISTS teacher_episode_changed AFTER INSERT ON teacher_events BEGIN
            INSERT INTO teacher_episodes(lesson,day,revision) VALUES(new.lesson,new.day,new.seq)
            ON CONFLICT(lesson,day) DO UPDATE SET revision=excluded.revision;
        END;
        """)
        if "kind" not in {
            r["name"] for r in db.execute("PRAGMA table_info(teacher_help)")
        }:
            db.execute(
                "ALTER TABLE teacher_help ADD COLUMN kind TEXT NOT NULL DEFAULT 'hint'"
            )
        # Chat timestamps are UTC from SQLite. Classroom and formal answers carry offsets.
        for source, table in (
            ("check", "classroom_checks"),
            ("grade", "attempts"),
            ("board", "board_answers"),
            ("help", "teacher_help"),
            ("chat", "tutor_turns"),
        ):
            is_chat = source == "chat"
            mutation = "UPDATE OF status" if is_chat else "INSERT"
            condition = (
                "WHEN new.status='complete' AND old.status!='complete'"
                if is_chat
                else ""
            )
            db.execute(
                f"""CREATE TRIGGER IF NOT EXISTS teacher_capture_{source} AFTER {mutation} ON {table}
                {condition} BEGIN INSERT OR IGNORE INTO teacher_events(source,source_id,lesson,day,stamp)
                VALUES('{source}',new.id,new.lesson_id,date(new.created_at,'+8 hours'),new.created_at); END"""
            )
            eligible = "WHERE status='complete'" if is_chat else ""
            db.execute(
                f"""INSERT OR IGNORE INTO teacher_events(source,source_id,lesson,day,stamp)
                SELECT '{source}',id,lesson_id,date(created_at,'+8 hours'),created_at FROM {table} {eligible}"""
            )


def key_for(lesson, day):
    return f"{lesson}@{day}"


def episode_url(key):
    return "/memory?episode=" + quote(key, safe="")


def recent_events(db, row):
    return db.execute(
        """SELECT e.source,e.source_id,e.stamp,c.choice,c.correct,c.confidence,
          a.prompt,a.answer AS written,a.score,a.mode,t.question,h.kind,
          b.board_id,b.placement,b.correct AS board_correct,b.feedback AS board_feedback
        FROM teacher_events e
        LEFT JOIN classroom_checks c ON e.source='check' AND c.id=e.source_id
        LEFT JOIN teacher_help h ON e.source='help' AND h.id=e.source_id
        LEFT JOIN board_answers b ON e.source='board' AND b.id=e.source_id
        LEFT JOIN attempts a ON e.source='grade' AND a.id=e.source_id
        LEFT JOIN tutor_turns t ON e.source='chat' AND t.id=e.source_id
        WHERE e.lesson=? AND e.day=? AND e.seq>?
        ORDER BY julianday(e.stamp) DESC,e.seq DESC LIMIT 10""",
        (row["lesson"], row["day"], row["forgotten"]),
    ).fetchall()[::-1]


def episode(db, row, get_lesson, get_activity):
    lesson_id, day = row["lesson"], row["day"]
    lesson = get_lesson(lesson_id)
    activity = None
    lines = []
    for event in recent_events(db, row):
        source = event["source"]
        if source in {"check", "help"} and activity is None:
            activity = get_activity(lesson_id)
        if source == "check":
            selection = activity["options"][event["choice"]]
            outcome = "判断正确" if event["correct"] else "判断有误，系统给出线索"
            label = CONFIDENCE_LABELS.get(event["confidence"])
            confidence = f"作答前标了「{label}」，" if label else ""
            lines.append(
                f"预测「{activity['prompt']}」{confidence}选了「{selection}」，{outcome}。"
            )
        elif source == "help":
            if event["kind"] == "walk":
                lines.append("看过本课分步推演和示例。")
            else:
                lines.append(f"主动打开线索：{activity['hint']}")
        elif source == "board":
            title, arrangement = arrangement_summary(
                lesson_id, event["board_id"], json.loads(event["placement"])
            )
            outcome = "核对通过" if event["board_correct"] else "需调整"
            lines.append(
                f"操作卡「{title}」{outcome}。我的安排：{arrangement}。反馈：{event['board_feedback']}"
            )
        elif source == "grade":
            assessor = "自评" if event["mode"] == "self" else "AI 评阅"
            lines.append(
                f"口述题「{compact(event['prompt'],120)}」；回答「{compact(event['written'])}」；{assessor} {event['score']}/3 分。"
            )
        else:
            lines.append(f"随课追问「{compact(event['question'],170)}」。")
    key = key_for(lesson_id, day)
    return {
        "key": key,
        "lesson_id": lesson_id,
        "title": lesson["title"],
        "day": day,
        "url": episode_url(key),
        "lines": lines,
        "text": "\n".join(lines),
    }


def drain(get_lesson, get_activity, limit=24):
    # A revision is acknowledged only after its projection reaches the separate search database.
    with DRAIN_LOCK:
        with database() as db:
            rows = db.execute(
                """SELECT * FROM teacher_episodes WHERE indexed!=revision
                ORDER BY (revision=forgotten) DESC, revision LIMIT ?""",
                (limit,),
            ).fetchall()
        for row in rows:
            key = key_for(row["lesson"], row["day"])
            if row["revision"] <= row["forgotten"]:
                teacher_index.forget_memory(key)
            else:
                with database() as db:
                    doc = episode(db, row, get_lesson, get_activity)
                teacher_index.upsert_memory(
                    key,
                    doc["title"] + " · " + doc["day"],
                    doc["text"],
                    doc["url"],
                    lesson_id=doc["lesson_id"],
                )
            with database() as db:
                db.execute(
                    "UPDATE teacher_episodes SET indexed=? WHERE lesson=? AND day=? AND revision=? AND forgotten=?",
                    (
                        row["revision"],
                        row["lesson"],
                        row["day"],
                        row["revision"],
                        row["forgotten"],
                    ),
                )
        return len(rows)


def reconcile_index():
    indexed = teacher_index.memory_keys()
    with database() as db:
        rows = db.execute(
            "SELECT lesson,day FROM teacher_episodes WHERE revision>forgotten"
        ).fetchall()
        live = {key_for(r["lesson"], r["day"]): (r["lesson"], r["day"]) for r in rows}
        db.executemany(
            "UPDATE teacher_episodes SET indexed=-1 WHERE lesson=? AND day=?",
            (live[key] for key in live.keys() - indexed),
        )
    for key in indexed - live.keys():
        teacher_index.forget_memory(key)


def start_projection(get_lesson, get_activity):
    stop = Event()

    def work():
        while not stop.is_set():
            try:
                count = drain(get_lesson, get_activity)
            except (sqlite3.Error, OSError, ValueError, KeyError, HTTPException):
                count = 0  # Unacknowledged revisions retry on the next pass.
            if not count:
                stop.wait(3)

    thread = Thread(target=work, name="teacher-episodes", daemon=True)
    thread.start()
    return stop, thread


def set_preference(value, origin="settings"):
    with database() as db:
        cutoff = db.execute(
            "SELECT COALESCE(MAX(seq),0) FROM teacher_events"
        ).fetchone()[0]
        db.execute(
            """UPDATE teacher_preferences SET value=?,origin=?,ignore_before=?,updated_at=?
                      WHERE id=1""",
            (value, origin, cutoff, datetime.now(TZ).isoformat(timespec="seconds")),
        )


def accept_request(text):
    if "？" in text or "?" in text or "不要记" in text:
        return False
    for value, pattern in DIRECT_REQUESTS.items():
        if re.match(pattern, text.strip()):
            set_preference(value, "chat")
            return True
    return False


def preference(db):
    row = db.execute("SELECT * FROM teacher_preferences WHERE id=1").fetchone()
    if row["value"] != "auto":
        return {
            "value": row["value"],
            "label": LABELS[row["value"]],
            "origin": row["origin"],
            "reason": "你明确设置了这个偏好。",
            "date": row["updated_at"][:10],
            "evidence": [],
        }
    # Only explicit help requests on distinct lessons count. A single click never establishes a habit.
    observations = db.execute(
        """SELECT e.lesson,MAX(e.day) AS day FROM teacher_events e
         JOIN teacher_episodes p ON p.day=e.day AND p.lesson=e.lesson
         JOIN teacher_help h ON h.id=e.source_id AND h.kind='hint'
         WHERE e.source='help' AND e.seq>p.forgotten AND e.seq>? AND e.day>=?
         GROUP BY e.lesson ORDER BY day DESC, MAX(e.seq) DESC LIMIT 2""",
        (
            row["ignore_before"],
            (datetime.now(TZ).date() - timedelta(days=21)).isoformat(),
        ),
    ).fetchall()
    if len(observations) == 2:
        return {
            "value": "hint",
            "label": LABELS["hint"],
            "origin": "inferred",
            "reason": "最近 21 天你在两门不同的课主动点过提示，下次预测时先备一条线索。可以随时纠正。",
            "date": observations[0]["day"],
            "evidence": [
                episode_url(key_for(r["lesson"], r["day"])) for r in observations
            ],
        }
    return {
        "value": "auto",
        "label": LABELS["auto"],
        "origin": "default",
        "reason": "按每课的实际作答调整。",
        "date": "",
        "evidence": [],
    }


def live_episode(db, key, synced=False):
    lesson, sep, day = key.rpartition("@")
    if not sep:
        return None
    row = db.execute(
        "SELECT * FROM teacher_episodes WHERE lesson=? AND day=? AND revision>forgotten",
        (lesson, day),
    ).fetchone()
    if row and (not synced or row["indexed"] == row["revision"]):
        return row
    return None


def forget(key):
    with DRAIN_LOCK:
        with database() as db:
            row = live_episode(db, key)
            if not row:
                return False
            # An earlier answer may quote another turn which drew on this episode.
            db.execute(
                "UPDATE teacher_history_boundary SET turn_id=(SELECT COALESCE(MAX(id),0) FROM tutor_turns) WHERE id=1"
            )
            db.execute(
                "UPDATE teacher_episodes SET forgotten=revision,indexed=-1 WHERE lesson=? AND day=?",
                (row["lesson"], row["day"]),
            )
        teacher_index.forget_memory(key)
    return True
