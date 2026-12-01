"""本机实战练习。SQL 练习与学习数据库使用独立连接。"""

import json
import math
import sqlite3
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from storage import database

router = APIRouter()
ROOT = Path(__file__).resolve().parent
SQL_TASKS = [
    {
        "id": "counts",
        "title": "每个用户完成了几项任务？",
        "goal": "按 user_id 升序返回所有用户的 id 和成功任务数。零任务用户以及仅有失败任务的用户也要保留。",
        "hint": "从 users 出发，考虑 LEFT JOIN 后 COUNT(*) 与 COUNT(t.id) 的区别。过滤成功状态时，请观察条件放在 ON 或 WHERE 的差异。",
        "solution": "SELECT u.id, COUNT(t.id) FROM users u LEFT JOIN tasks t ON u.id=t.user_id AND t.status='done' GROUP BY u.id ORDER BY u.id",
    },
    {
        "id": "latest",
        "title": "找出每位用户最近的一次请求",
        "goal": "对有任务的用户返回 user_id、最近一条任务的 id、status。按 user_id 升序。同一用户时间相同时取 id 较大的任务。",
        "hint": "构造按用户分区的 ROW_NUMBER()。在分区中同时指定 created_at 和 id 的排序，然后从外层过滤第一行。",
        "solution": "WITH r AS (SELECT *, ROW_NUMBER() OVER(PARTITION BY user_id ORDER BY created_at DESC,id DESC) n FROM tasks) SELECT user_id,id,status FROM r WHERE n=1 ORDER BY user_id",
    },
    {
        "id": "page",
        "title": "为任务列表写稳定的游标分页",
        "goal": "全局任务按 created_at 降序、id 降序排列。上一页末行的 (created_at,id) 是 (102,4)，返回下一页最多 3 行的 id 和 created_at。边界上可能有多条同时间任务。",
        "hint": "先判断时间更早，再考虑时间相等且 id 更小。结果的排序应和游标使用同一组键。",
        "solution": "SELECT id,created_at FROM tasks WHERE (created_at,id)<(102,4) ORDER BY created_at DESC,id DESC LIMIT 3",
    },
]
SEEDS = [
    [
        (1, 1, "done", 100),
        (2, 1, "failed", 101),
        (3, 2, "failed", 102),
        (4, 2, "done", 102),
        (5, 3, "failed", 103),
        (6, 1, "done", 104),
    ],
    [
        (1, 3, "failed", 97),
        (2, 1, "done", 101),
        (3, 1, "done", 102),
        (4, 1, "failed", 102),
        (5, 4, "done", 102),
        (6, 4, "done", 101),
        (7, 2, "failed", 99),
    ],
]
PROJECT = [
    {
        "id": "api",
        "title": "让重复提交得到同一个任务",
        "brief": "为你熟悉的 Agent 操作设计 POST /runs 和 GET /runs/{id}。写出请求、响应与状态转换，再用相同幂等键并发提交两次。",
        "check": "交付表结构或迁移、唯一约束、两次响应及数据库行数。说明键相同而请求体不同应如何处理。",
    },
    {
        "id": "sql",
        "title": "用执行计划解释一次优化",
        "brief": "在任务历史表写按用户分页的查询。固定同一批数据和参数，比较建立联合索引前后的执行计划，并记录写入代价。",
        "check": "交付查询、索引列序、两次执行计划和测试数据量。标出实际扫描行数或访问路径，解释相同时间戳的边界。",
    },
    {
        "id": "worker",
        "title": "复现一次重复投递",
        "brief": "让 worker 完成一次可逆的本地业务写入，在确认消息前停止进程，再恢复消费。区分任务日志的次数和业务结果的次数。",
        "check": "交付一段时间线、恢复后的业务结果和防重约束。说明外部服务不提供幂等键时仍存在的边界。",
    },
    {
        "id": "observe",
        "title": "讲清一个慢请求",
        "brief": "在自己的练习项目中分别记录排队、数据库访问、模型调用和流式首包的耗时。只调整一个变量，再用同一组输入比较。",
        "check": "交付采样口径、实测耗时和取舍，用 90 秒介绍背景、你的改动、结果和仍需验证的假设。",
    },
]


def practice_db(seed):
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        "CREATE TABLE users(id INTEGER PRIMARY KEY); CREATE TABLE tasks(id INTEGER PRIMARY KEY,user_id INTEGER,status TEXT,created_at INTEGER);"
    )
    conn.executemany("INSERT INTO users VALUES(?)", [(i,) for i in range(1, 5)])
    conn.executemany("INSERT INTO tasks VALUES(?,?,?,?)", seed)
    conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 100_000)
    conn.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 40)
    conn.setlimit(sqlite3.SQLITE_LIMIT_LIKE_PATTERN_LENGTH, 500)
    conn.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 60)

    def authorize(op, name, arg, *_):
        if op in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        if op == sqlite3.SQLITE_READ and name in ("users", "tasks"):
            return sqlite3.SQLITE_OK
        funcs = {
            "count",
            "sum",
            "min",
            "max",
            "avg",
            "coalesce",
            "ifnull",
            "row_number",
            "rank",
            "dense_rank",
            "iif",
            "round",
            "cast",
            "nullif",
            "total",
        }
        if op == sqlite3.SQLITE_FUNCTION and arg in funcs:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    conn.set_authorizer(authorize)
    ticks = iter(range(500))

    def interrupt_long_query():
        return int(next(ticks, None) is None)

    conn.set_progress_handler(interrupt_long_query, 1000)
    return conn


class SqlInput(BaseModel):
    sql: str = Field(min_length=1, max_length=5000)


class Evidence(BaseModel):
    text: str = Field(min_length=1, max_length=9000)


def log_entry(kind, item, payload):
    with database() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS workshop_log(id INTEGER PRIMARY KEY, kind TEXT, item TEXT, payload TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS workshop_round ON workshop_log(item) WHERE kind='mock'"
        )
        conn.execute(
            "INSERT OR IGNORE INTO workshop_log(kind,item,payload) VALUES(?,?,?)",
            (kind, item, json.dumps(payload, ensure_ascii=False)),
        )


@router.get("/workshop")
def page():
    return FileResponse(ROOT / "workshop.html")


@router.get("/workshop.js")
def script():
    return FileResponse(ROOT / "workshop.js", media_type="text/javascript")


@router.get("/api/workshop")
def workshop_state():
    with database() as conn:
        has_log = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='workshop_log'"
        ).fetchone()
        records = (
            conn.execute("SELECT * FROM workshop_log ORDER BY id DESC").fetchall()
            if has_log
            else []
        )
    return {
        "sql": [{k: v for k, v in t.items() if k != "solution"} for t in SQL_TASKS],
        "seed": SEEDS[0],
        "project": PROJECT,
        "history": [
            {**dict(row), "payload": json.loads(row["payload"])} for row in records
        ],
    }


def preview_value(value):
    if isinstance(value, bytes):
        return "0x" + value[:64].hex()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, str) and len(value) > 200:
        return value[:200] + "…"
    return value


@router.post("/api/workshop/sql/{item}")
def run_sql(item: str, body: SqlInput):
    task = next((t for t in SQL_TASKS if t["id"] == item), None)
    if task is None:
        raise HTTPException(404, "未找到练习")
    passed, preview, columns = True, [], []
    for i, seed in enumerate(SEEDS):
        conn = practice_db(seed)
        try:
            expected = conn.execute(task["solution"]).fetchall()
            cursor = conn.execute(body.sql)
            actual = cursor.fetchmany(51)
            if i == 0:
                columns = [c[0] for c in cursor.description or []]
                preview = [[preview_value(v) for v in row] for row in actual[:50]]
            passed = passed and actual == expected
        except sqlite3.Error as exc:
            raise HTTPException(422, f"练习库执行失败：{exc}") from None
        finally:
            conn.close()
    result = {"passed": passed, "rows": preview, "columns": columns, "sql": body.sql}
    log_entry("sql", item, result)
    return result


@router.post("/api/workshop/project/{item}")
def save_evidence(item: str, body: Evidence):
    if item not in {x["id"] for x in PROJECT} or not body.text.strip():
        raise HTTPException(422, "请填写有效的实践记录")
    log_entry("project", item, {"text": body.text.strip()})
    return {"saved": True}


class MockResult(BaseModel):
    attempts: list[int] = Field(min_length=3, max_length=3)


@router.post("/api/workshop/mock")
def save_mock(body: MockResult):
    if len(set(body.attempts)) != 3:
        raise HTTPException(422, "需要三条独立作答")
    with database() as conn:
        found = conn.execute(
            "SELECT COUNT(*) FROM attempts WHERE id IN (?,?,?)", body.attempts
        ).fetchone()[0]
    if found != 3:
        raise HTTPException(422, "作答记录不完整")
    log_entry("mock", ",".join(map(str, body.attempts)), {"attempts": body.attempts})
    return {"saved": True}
