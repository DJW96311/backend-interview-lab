"""Read the learner's recent, still-visible prediction and card submissions."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Response
from fastapi.responses import FileResponse

from classroom import prediction_result, prediction_rows
from practice_boards import board_placement, by_lesson
from storage import database
from teacher_memory import episode_url, key_for

ROOT = Path(__file__).resolve().parent
PRIORITY = {"retry": 0, "explain": 1, "corrected": 2, "correct": 3}


def replay_router(catalog, activities, clock):
    router = APIRouter()

    @router.get("/replay", include_in_schema=False)
    def page():
        return FileResponse(ROOT / "lesson-replay.html")

    @router.get("/lesson-replay.js", include_in_schema=False)
    def script():
        return FileResponse(ROOT / "lesson-replay.js", media_type="text/javascript")

    @router.get("/lesson-replay.css", include_in_schema=False)
    def styles():
        return FileResponse(ROOT / "lesson-replay.css", media_type="text/css")

    @router.get("/api/replay")
    def read(response: Response):
        response.headers["Cache-Control"] = "no-store"
        now = clock()
        start = now.date() - timedelta(days=29)
        with database() as db:
            db.execute("BEGIN")
            rows = [
                {
                    **prediction_result(row),
                    "lesson_id": row["lesson_id"],
                    "source": "check",
                    "seq": row["seq"],
                    "day": row["day"],
                    "board_id": None,
                }
                for row in prediction_rows(
                    db, from_day=start.isoformat(), through_day=now.date().isoformat()
                )
            ]
            rows.extend(
                db.execute(
                    """SELECT e.lesson AS lesson_id,e.source,e.seq,e.day,e.stamp AS created_at,b.correct,
                          b.board_id,b.placement,b.feedback,NULL AS confidence,NULL AS used_help
                   FROM teacher_events e JOIN teacher_episodes p ON p.lesson=e.lesson AND p.day=e.day
                   JOIN board_answers b ON e.source='board' AND b.id=e.source_id
                   WHERE e.day BETWEEN ? AND ? AND e.seq>p.forgotten
                   """,
                    (start.isoformat(), now.date().isoformat()),
                )
            )
        lessons = catalog()[1]
        questions = activities()
        boards = by_lesson()
        groups = {}
        for row in rows:
            stamp = datetime.fromisoformat(row["created_at"])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=UTC)
            stamp = stamp.astimezone(now.tzinfo)
            if stamp > now:
                continue
            key, source = row["lesson_id"], row["source"]
            board = boards.get(key)
            is_check = source == "check"
            lesson = lessons.get(key)
            if board and row["board_id"] != board["id"]:
                board = None
            if is_check:
                activity = questions.get(key)
                prompt = activity["prompt"] if activity else "课堂预测"
                choices = (
                    [activity["options"][row["choice"]]]
                    if activity
                    else [f"选项 {row['choice'] + 1}"]
                )
                feedback = (
                    (activity["why"] if row["correct"] else activity["hint"])
                    if activity
                    else ""
                )
            else:
                prompt = board["title"] if board else f"操作卡 {row['board_id']}"
                placement = json.loads(row["placement"])
                choices = board_placement(board, placement)
                feedback = row["feedback"]
            group_key = (key, source, row["board_id"])
            if group_key not in groups:
                encoded = quote(key, safe="")
                groups[group_key] = {
                    "lesson_id": key,
                    "title": lesson["title"] if lesson else key,
                    "source": source,
                    "prompt": prompt,
                    "retry_url": (
                        (
                            f"/?redo=prediction#learn/{encoded}"
                            if is_check
                            else f"/boards/{encoded}?retry=1"
                        )
                        if lesson and (is_check or board)
                        else None
                    ),
                    "events": [],
                }
            groups[group_key]["events"].append(
                {
                    "seq": row["seq"],
                    "day": row["day"],
                    "at": stamp.isoformat(timespec="microseconds"),
                    "choices": choices,
                    "correct": bool(row["correct"]),
                    "feedback": feedback,
                    "confidence": row["confidence"],
                    "assisted": row["used_help"],
                }
            )
        items = list(groups.values())
        for item in items:
            events = item["events"]
            events.sort(key=lambda event: (event["at"], event["seq"]))
            last = events[-1]
            if not last["correct"]:
                state = "retry"
            elif any(not event["correct"] for event in events):
                state = "corrected"
            elif last["assisted"] or last["confidence"] == "unsure":
                state = "explain"
            else:
                state = "correct"
            item.update(
                state=state,
                last_at=last["at"],
                memory_url=episode_url(key_for(item["lesson_id"], last["day"])),
            )
        items.sort(
            key=lambda item: (item["last_at"], item["events"][-1]["seq"]), reverse=True
        )
        items.sort(key=lambda item: PRIORITY[item["state"]])
        return {"from": start, "through": now.date(), "items": items}

    return router
