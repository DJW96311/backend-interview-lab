"""Local, single-user backend internship learning service."""

import hashlib
import json
import os
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache, partial
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

import teacher_index
import teacher_memory
from atlas_api import atlas_router
from breadth import add_lessons, readings
from classroom import (
    classroom_router,
    init_classroom,
    interaction,
    interaction_signals,
    module_neighbors,
    profile,
)
from home_delivery import HomeCompression
from lesson_replay import replay_router
from library import router as library_router
from planner import SCORES, learning_progress, make_plan, practice_observations
from practice_boards import boards_router
from practice_boards import by_lesson as boards_by_lesson
from reading_progress import init_reading_db, reading_router
from section_tutor import tutor_router
from storage import database
from teacher_routes import context_for, memory_router, with_preference
from tutor_chat import chat_router, init_chat_db
from workshop import router as workshop_router

ROOT = Path(__file__).resolve().parent
LOCAL_TZ = timezone(timedelta(hours=8))
# Single local server process. Concurrent retries sharing the same id serialize.
SUBMISSION_LOCKS = [Lock() for _ in range(32)]


def now():
    return datetime.now(LOCAL_TZ)


@lru_cache(maxsize=1)
def activities():
    bank = {}
    for filename in ("lesson_pedagogy.json", "lesson_pedagogy_infra.json"):
        part = json.loads((ROOT / filename).read_text(encoding="utf-8-sig"))
        if bank.keys() & part.keys():
            raise ValueError("Duplicate lesson activity")
        bank.update(part)
    return bank


@lru_cache(maxsize=1)
def catalog():
    course = json.loads((ROOT / "curriculum.json").read_text(encoding="utf-8-sig"))
    guide_file = ROOT / "module_guides.json"
    if guide_file.is_file():
        guides = json.loads(guide_file.read_text(encoding="utf-8-sig"))
        for module in course["modules"]:
            if module["id"] in guides:
                module["guide"] = guides[module["id"]]
    add_lessons(course)
    lessons = {
        lesson["id"]: lesson
        for module in course["modules"]
        for lesson in module["lessons"]
    }
    for key in boards_by_lesson():
        lessons[key]["practice_board"] = True
    for key, activity in activities().items():
        if "transfer" in activity:
            lessons[key].update(
                transfer=activity["transfer"],
                transfer_points=activity["transfer_points"],
            )
    return course, lessons


def get_lesson(key):
    lesson = catalog()[1].get(key)
    if lesson is None:
        raise HTTPException(404, "课程中找不到这道题")
    return lesson


def init_db():
    with database() as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                goal_date TEXT,
                weekday_minutes INTEGER NOT NULL,
                weekend_minutes INTEGER NOT NULL,
                revision_note TEXT NOT NULL
            );
            INSERT OR IGNORE INTO settings VALUES
                (1, NULL, 45, 90, '先从第一课开始。完成作答后，系统会为你安排下一次回顾。');
            CREATE TABLE IF NOT EXISTS attempts (
                id INTEGER PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
                fingerprint TEXT NOT NULL, lesson_id TEXT NOT NULL,
                prompt TEXT NOT NULL, answer TEXT NOT NULL,
                score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 3),
                feedback TEXT NOT NULL, followup TEXT NOT NULL,
                mode TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS overrides (
                lesson_id TEXT PRIMARY KEY, date TEXT NOT NULL
            );
        """)


@asynccontextmanager
async def lifespan(app):
    init_db()
    init_reading_db()
    init_classroom()
    init_chat_db()
    teacher_memory.init_memory()
    teacher_index.init_index()
    teacher_memory.reconcile_index()
    stop, worker = teacher_memory.start_projection(get_lesson, get_activity)
    sync = teacher_index.start_sync_worker()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=5)
        teacher_index.stop_sync_worker(sync)


app = FastAPI(title="后端学习工作台", lifespan=lifespan)
app.add_middleware(HomeCompression)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"],
)
app.include_router(workshop_router)
app.include_router(library_router)
app.include_router(reading_router(catalog))
app.include_router(boards_router(get_lesson, lambda: now()))
app.include_router(replay_router(catalog, activities, lambda: now()))


@app.middleware("http")
async def local_writes(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and origin
        and urlsplit(origin).netloc != request.headers.get("host")
    ):
        return JSONResponse({"detail": "请通过本机学习页面提交"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif response.headers.get("content-type", "").startswith("text/html") or (
        request.url.path.endswith((".css", ".js"))
        or request.url.path.startswith("/atlas/maps/")
    ):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
def homepage():
    return FileResponse(ROOT / "index.html")


@app.get("/studio-cover.jpg", include_in_schema=False)
def studio_cover():
    return FileResponse(ROOT / "studio-cover.jpg", media_type="image/jpeg")


@app.get("/studio-cover-{width:int}-v1.webp", include_in_schema=False)
def responsive_studio_cover(width: int):
    if width not in (480, 800, 1200):
        raise HTTPException(404)
    return FileResponse(
        ROOT / f"studio-cover-{width}-v1.webp",
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@app.get("/paper.css", include_in_schema=False)
def paper_stylesheet():
    return FileResponse(ROOT / "paper.css", media_type="text/css")


@app.get("/styles.css", include_in_schema=False)
def stylesheet():
    return FileResponse(ROOT / "styles.css", media_type="text/css")


@app.get("/client.js", include_in_schema=False)
def client_js():
    return FileResponse(ROOT / "client.js", media_type="text/javascript")


@app.get("/reader.js", include_in_schema=False)
def reader_script():
    return FileResponse(ROOT / "reader.js", media_type="text/javascript")


@app.get("/api/lesson-glossary")
@lru_cache(maxsize=1)
def lesson_glossary():
    return json.loads((ROOT / "lesson_glossary.json").read_text(encoding="utf-8-sig"))


@app.get("/api/tutorials")
@lru_cache(maxsize=1)
def tutorials():
    result = {}
    for path in sorted((ROOT / "tutorials").glob("*.json")):
        result.update(json.loads(path.read_text(encoding="utf-8-sig")))
    expanded = readings()
    for lesson_id, lesson in expanded.items():
        for related in lesson["related"]:
            if related in result:
                result[related].setdefault("extensions", []).append(lesson_id)
    result.update(expanded)
    for key, activity in activities().items():
        result[key]["pedagogy"] = activity
    return result


def get_activity(key):
    get_lesson(key)
    return activities()[key]


def learning_profile(key):
    get_lesson(key)
    siblings = module_neighbors(catalog()[0])[key]
    with database() as db:
        db.execute("BEGIN")
        return with_preference(db, profile(db, key, siblings, now().date().isoformat()))


app.include_router(classroom_router(learning_profile, get_activity, lambda: now()))


@app.get("/favicon.svg", include_in_schema=False)
def favicon():
    path = ROOT / "favicon.svg"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/svg+xml")


class Settings(BaseModel):
    goal_date: date | None = None
    weekday_minutes: int = Field(ge=10, le=480)
    weekend_minutes: int = Field(ge=10, le=480)


class Move(BaseModel):
    date: date | None


class Submission(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    lesson_id: str = Field(max_length=120)
    answer: str = Field(min_length=1, max_length=12000)
    prompt: str | None = Field(None, min_length=1, max_length=2500)
    score: int | None = Field(None, strict=True, ge=0, le=3)
    mode: Literal["self", "ai"]
    request_id: UUID


class Grade(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    score: int = Field(strict=True, ge=0, le=3)
    feedback: str = Field(min_length=1, max_length=4000)
    followup: str = Field(min_length=1, max_length=2000)


ATTEMPT_FIELDS = (
    "id, lesson_id, prompt, answer, score, feedback, followup, mode, created_at"
)


def ai_config() -> tuple[str, str]:
    local = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
    key = os.getenv("DEEPSEEK_API_KEY", local.get("DEEPSEEK_API_KEY") or "")
    model = os.getenv("DEEPSEEK_MODEL", local.get("DEEPSEEK_MODEL") or "")
    return key.strip(), model.strip() or "deepseek-flash"


@app.get("/api/state")
def get_state():
    course, lessons = catalog()
    current = now()
    with database() as db:
        db.execute("BEGIN")
        settings = dict(db.execute("SELECT * FROM settings WHERE id=1").fetchone())
        attempts = [
            dict(row)
            for row in db.execute(
                f"SELECT {ATTEMPT_FIELDS} FROM attempts ORDER BY id DESC"
            )
        ]
        grades, checks = interaction_signals(db)
        observations = practice_observations(db, checks, boards_by_lesson(), current)
        overrides = dict(db.execute("SELECT lesson_id, date FROM overrides"))
    today = current.date()
    settings.pop("id")
    note = settings.pop("revision_note")
    progress = learning_progress(attempts)
    plan = make_plan(
        lessons, progress, attempts, overrides, settings, today, observations
    )
    groups = module_neighbors(course)
    # A board result does not set a grade. A later check can share an earlier grade's timestamp.
    board_lessons = {
        key for key, item in observations.items() if item.get("basis") == "board"
    }
    plan_checks = {
        key: check for key, check in checks.items() if key not in board_lessons
    }
    plan_grades = {
        key: grade
        for key, grade in grades.items()
        if key not in observations or key in board_lessons
    }
    for item in plan:
        key = item["lesson_id"]
        if item.get("basis") == "board":
            item["interaction"] = "board"
            continue
        mode, reason = interaction(key, groups[key], plan_grades, plan_checks)
        item["interaction"] = (
            "transfer" if item["kind"] == "review" and mode == "challenge" else mode
        )
        if item.get("basis") == "prediction":
            for link in tutorials().get(key, {}).get("related", []):
                related, detail = (link, "") if isinstance(link, str) else link
                if related in lessons and (related in grades or related in checks):
                    item["reason"] += f" 可对照练过的《{lessons[related]['title']}》。"
                    if detail:
                        item["reason"] += detail.rstrip("。") + "。"
                    break
            continue
        if key in plan_checks or item["kind"] == "review" or mode != "guided":
            item["reason"] += "。" + reason
    goal = settings["goal_date"]
    late = sum(
        row["kind"] == "new" and goal is not None and row["date"] > goal for row in plan
    )
    if late:
        note += f" 当前时间预算下，有 {late} 个新课排在目标日期后。"
    key, model = ai_config()
    return dict(
        **course,
        today=today,
        settings=settings,
        ai={
            "configured": bool(key),
            "model": model,
        },
        plan=plan,
        progress=progress,
        attempts=attempts,
        revision_note=note,
    )


@app.put("/api/settings")
def set_settings(data: Settings):
    if data.goal_date and data.goal_date < now().date():
        raise HTTPException(422, "目标日期应为今天或之后")
    with database() as db:
        db.execute(
            """UPDATE settings SET goal_date=?, weekday_minutes=?, weekend_minutes=?,
                    revision_note=? WHERE id=1""",
            (
                data.goal_date.isoformat() if data.goal_date else None,
                data.weekday_minutes,
                data.weekend_minutes,
                "已按新的目标日期和时间预算重新安排复习与新课。",
            ),
        )
    return {"ok": True}


@app.put("/api/schedule/{lesson_id}")
def reschedule(lesson_id: str, data: Move):
    lesson = get_lesson(lesson_id)
    if data.date and data.date < now().date():
        raise HTTPException(422, "请选择今天或之后的日期")
    with database() as db:
        if data.date:
            db.execute(
                "INSERT OR REPLACE INTO overrides VALUES (?,?)",
                (lesson_id, data.date.isoformat()),
            )
            note = f"《{lesson['title']}》已手动安排至 {data.date}。"
        else:
            db.execute("DELETE FROM overrides WHERE lesson_id=?", (lesson_id,))
            note = f"《{lesson['title']}》已恢复自动排期。"
        db.execute("UPDATE settings SET revision_note=? WHERE id=1", (note,))
    return {"ok": True}


def evaluate(lesson, prompt, answer):
    instructions = (
        "你是 Python 后端实习面试老师。阅读 JSON 格式的原题、本轮问题、知识要点和学员回答。"
        "按本轮问题及其评分要点评分。若只提供原题背景，则按本轮问题的正确性、推理和边界条件独立评价。"
        "学员可用口述步骤、状态变化或伪代码说明实现；能够说明机制、异常和验证方式时，无需完整手写程序。"
        "评分为整数：0 尚未理解或答偏；1 提示后能讲部分机制；2 能独立解释核心机制；"
        "3 能解释并正确迁移到具体场景或辨析边界。面向初学者用中文指出答对的内容和关键遗漏。"
        "用一个具体输入逐步推演到结果，首次使用术语时解释含义，再提出一道针对薄弱点的追问。"
        "只输出 JSON 对象，字段为 score、feedback、followup。"
    )
    material = {
        "原题": lesson["question"],
        "本轮问题": prompt,
        "学员回答": answer,
    }
    rubric = {
        lesson["question"]: lesson["points"],
        lesson["followup"]: lesson.get("followup_points"),
        lesson["transfer"]: lesson.get("transfer_points"),
    }.get(prompt)
    if rubric:
        material["本轮评分要点"] = rubric
    else:
        material["原题背景（供理解主题）"] = lesson["points"]
    return request_coach(instructions, material, Grade)


def request_coach(instructions, material, schema):
    api_key, model = ai_config()
    if not api_key:
        raise HTTPException(503, "尚未配置 DeepSeek 密钥，可以继续使用本地练习和排期")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": json.dumps(material, ensure_ascii=False)},
        ],
        "thinking": {"type": "disabled"},
        "response_format": {"type": "json_object"},
        "max_tokens": 1200,
    }
    try:
        response = httpx.post(
            "https://api.deepseek.com/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=35.0,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return schema.model_validate_json(content)
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        message = {401: "密钥校验失败", 402: "账户余额不足", 429: "请求过于频繁"}.get(
            status, "服务暂时不可用"
        )
        raise HTTPException(
            503, f"DeepSeek {message}。你可以重试，或继续使用本地练习和排期。"
        ) from None
    except (
        httpx.HTTPError,
        IndexError,
        KeyError,
        ValueError,
        TypeError,
        ValidationError,
    ):
        raise HTTPException(
            503, "未取得有效的 AI 回复。你可以重试，或继续使用本地练习和排期。"
        ) from None


class Priority(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    lesson_id: str
    reason: str = Field(min_length=1, max_length=360)


class Suggestions(BaseModel):
    items: list[Priority] = Field(min_length=1, max_length=3)


@app.post("/api/coach-plan")
def coach_plan():
    state = get_state()
    shortlist = {row["lesson_id"]: row for row in state["plan"][:12]}
    if not shortlist:
        return {"items": [], "summary": "当前课程没有待排任务。"}
    scores = {key: [] for key in shortlist}
    for attempt in state["attempts"]:
        key = attempt["lesson_id"]
        if key in scores and len(scores[key]) < 3:
            scores[key].append(
                {"date": attempt["created_at"][:10], "score": attempt["score"]}
            )
    lessons = catalog()[1]
    material = {
        "today": state["today"].isoformat(),
        "budget": state["settings"],
        "candidates": [
            {
                "lesson_id": key,
                "title": lessons[key]["title"],
                "planned_date": row["date"],
                "kind": (
                    "classroom_practice"
                    if row.get("basis") in {"prediction", "board"}
                    else row["kind"]
                ),
                "minutes": row["minutes"],
                "recent_scores": scores[key],
                "due_date": state["progress"].get(key, {}).get("due_date"),
            }
            for key, row in shortlist.items()
        ],
    }
    instructions = (
        "你是 Python 后端实习学习教练。请从 candidates 中选 1 至 3 个不同 lesson_id，按接下来几次学习的优先级排序。"
        "结合可用时间、到期复习和已有成绩。分数范围 0 到 3，对应暂不掌握、需要提示、能解释、能迁移。"
        "无成绩表示没有可用的正式评分。classroom_practice 是根据课堂预测或操作卡安排的短练习。"
        "尊重已排日期，每项用中文说明选择原因，并给出一个可操作的练法。"
        "只返回 JSON 对象，字段 items 为数组，每项只有 lesson_id 和 reason。不要生成日期或虚构学习历史。"
    )
    proposals = request_coach(instructions, material, Suggestions)
    ids = [item.lesson_id for item in proposals.items]
    if len(set(ids)) != len(ids) or not set(ids).issubset(shortlist):
        raise HTTPException(503, "AI 推荐未匹配当前课程，可以重试或查看本地计划。")
    return {
        "items": [
            {**item.model_dump(), "date": shortlist[item.lesson_id]["date"]}
            for item in proposals.items
        ],
        "summary": f"结合近期作答、复习日期和时间预算，建议优先练习以下 {len(ids)} 课。",
    }


@app.post("/api/attempts")
def submit(data: Submission):
    lesson = get_lesson(data.lesson_id)
    prompt = data.prompt or lesson["question"]
    if data.mode == "self" and data.score is None:
        raise HTTPException(422, "请选择自评分数")
    request_id = str(data.request_id)
    fingerprint = hashlib.sha256(data.model_dump_json().encode()).hexdigest()
    with SUBMISSION_LOCKS[data.request_id.int % len(SUBMISSION_LOCKS)]:
        with database() as db:
            existing = db.execute(
                f"SELECT {ATTEMPT_FIELDS}, fingerprint FROM attempts WHERE request_id=?",
                (request_id,),
            ).fetchone()
        if existing:
            result = dict(existing)
            if result.pop("fingerprint") != fingerprint:
                raise HTTPException(409, "这次提交已保存，请另开一次练习")
            return {"attempt": result}
        if data.mode == "ai":
            grade = evaluate(lesson, prompt, data.answer)
        else:
            grade = Grade(
                score=data.score,
                feedback=f"本次自评为“{SCORES[data.score]}”。",
                followup=(
                    lesson["transfer"]
                    if prompt == lesson["followup"]
                    else lesson["followup"]
                ),
            )
        created = now().isoformat(timespec="microseconds")
        with database() as db:
            cursor = db.execute(
                """INSERT INTO attempts (request_id,fingerprint,lesson_id,prompt,
                            answer,score,feedback,followup,mode,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    request_id,
                    fingerprint,
                    data.lesson_id,
                    prompt,
                    data.answer,
                    grade.score,
                    grade.feedback,
                    grade.followup,
                    data.mode,
                    created,
                ),
            )
            history = db.execute(
                "SELECT lesson_id,created_at,score,prompt FROM attempts WHERE lesson_id=? ORDER BY id DESC",
                (data.lesson_id,),
            ).fetchall()
            due = learning_progress(history)[data.lesson_id]["due_date"]
            db.execute("DELETE FROM overrides WHERE lesson_id=?", (data.lesson_id,))
            note = f"《{lesson['title']}》本次{SCORES[grade.score]}，已生成 {due} 到期的复习任务。"
            db.execute("UPDATE settings SET revision_note=? WHERE id=1", (note,))
            result = db.execute(
                f"SELECT {ATTEMPT_FIELDS} FROM attempts WHERE id=?", (cursor.lastrowid,)
            ).fetchone()
        return {"attempt": dict(result)}


app.include_router(tutor_router(request_coach))
app.include_router(atlas_router(catalog, tutorials, lesson_glossary))
app.include_router(memory_router(get_lesson, get_activity))
app.include_router(
    chat_router(
        get_lesson,
        ai_config,
        learning_profile,
        partial(
            context_for,
            get_activity=get_activity,
            get_lesson=get_lesson,
            lesson_catalog=catalog,
        ),
    )
)
