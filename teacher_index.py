"""Local Chinese course/source retrieval and the learner memory projection."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from reference_catalog import combined_manifest, doc_location
from reference_text import PARSER, heading_text, source_text

DATA = Path(__file__).resolve().parent / "data"
FORMAT = "teacher-cn-5"
MAX_CHARS = 850
LEXEMES = re.compile(r"[\u3400-\u9fff]+|[a-z0-9]+(?:[._+#-][a-z0-9]+)*", re.IGNORECASE)
FILLERS = re.compile(
    "这是什么意思|为什么要|为什么|怎么办|怎么|什么是|是什么|什么|请问|请帮我|可不可以|能不能|可以|如何|这一步|这个|这里|我不懂|还是|请解释|再解释|一下|我的|老师|讲讲|的问题|的时候|我想知道|the |what |about |how "
)
TECH_TERMS = {
    "索引",
    "查询",
    "缓存",
    "击穿",
    "雪崩",
    "死锁",
    "阻塞",
    "回滚",
    "队列",
    "并发",
    "进程",
    "线程",
    "协程",
    "超时",
    "重试",
    "列表",
    "引用",
    "复制",
    "幂等",
    "回调",
    "事务",
    "连接",
    "分片",
    "锁",
    "栈",
    "堆",
    "表",
    "树",
}
ALIASES = {
    "查得慢": "慢查询 索引",
    "查数据很慢": "慢查询 索引",
    "查起来慢": "慢查询 索引",
    "查东西慢": "慢查询 索引",
    "数据库很慢": "慢查询 索引",
    "同一份列表": "共享引用",
    "同一个列表": "共享引用",
    "串数据": "共享引用 请求隔离",
    "共用一个": "共享引用",
    "消息发了两次": "重复投递 幂等",
    "消息发两次": "重复投递 幂等",
    "同一笔订单": "幂等 重试",
    "一直卡住": "阻塞 等待",
    "一起修改": "并发 竞态",
    "拷贝": "复制",
    "一窝蜂": "缓存击穿",
    "连不上": "连接 超时",
}
# Exclude procedural attack sections from the teaching projection. The archive stays intact.
RISK = re.compile(
    r"攻击|漏洞利用|渗透|恶意|提权|绕过鉴权|(?<!依赖)注入|木马|反弹.shell|免杀|口令爆破|"
    r"exploit|attack|payload|injection|cross.site|shellcode|reverse.shell|credential.dump|"
    r"\b(?:xss|csrf|ssrf|xxe|rce|cve-\d+|metasploit|sqlmap|hydra|nmap)\b|"
    r"<script|javascript:|onerror\s*=|union\s+select|/etc/(?:passwd|shadow)|"
    r"powershell.{0,25}encodedcommand|cmd\.exe|/bin/(?:ba)?sh",
    re.IGNORECASE,
)
DEFENSE = "处理不可信输入时，在服务端检查权限与数据边界，使用参数化查询与上下文转义，遵循最小权限，并记录和核查异常。"
TAG = re.compile(r"<[^>\n]{1,180}>")
MARKER = re.compile(r"BSTUDIO_([a-f0-9]{40})", re.IGNORECASE)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def db_path():
    if os.getenv("TEACHER_INDEX_DB"):
        return Path(os.environ["TEACHER_INDEX_DB"])
    if os.getenv("STUDY_DB"):
        study = Path(os.environ["STUDY_DB"])
        return study.with_name(study.stem + "-teacher-index.sqlite3")
    return DATA / "teacher-index.sqlite3"


@contextmanager
def db():
    path = db_path()
    path.parent.mkdir(exist_ok=True, parents=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        with con:
            yield con
    finally:
        con.close()


def init_index():
    path = db_path().resolve()
    if not path.exists():
        _schema.cache_clear()
    _schema(path)


@lru_cache(maxsize=32)
def _schema(path):
    with db() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
            kind TEXT, key TEXT, version TEXT NOT NULL, PRIMARY KEY(kind,key));
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY, kind TEXT NOT NULL, key TEXT NOT NULL,
            marker TEXT NOT NULL UNIQUE, title TEXT NOT NULL, text TEXT NOT NULL,
            url TEXT NOT NULL, lesson_id TEXT NOT NULL,
            FOREIGN KEY(kind,key) REFERENCES sources(kind,key) ON DELETE CASCADE);
        CREATE INDEX IF NOT EXISTS chunk_source ON chunks(kind,key);
        CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(title,body);
        CREATE TRIGGER IF NOT EXISTS remove_terms BEFORE DELETE ON chunks BEGIN
            DELETE FROM terms WHERE rowid=old.id;
        END;
        CREATE TABLE IF NOT EXISTS remote (
            scope TEXT, kind TEXT, key TEXT, version TEXT, doc_id TEXT, state TEXT,
            PRIMARY KEY(scope,kind,key));
        CREATE TABLE IF NOT EXISTS sync_log (
            scope TEXT PRIMARY KEY, checked TEXT, error TEXT);
        """)


def words(text):
    for match in LEXEMES.findall(text.casefold()):
        if "\u3400" <= match[0] <= "\u9fff":
            if len(match) == 1:
                yield match
            else:
                yield from (match[i : i + 2] for i in range(len(match) - 1))
        else:
            yield match


def query_words(text):
    text = text[:450].casefold()
    for phrase, concepts in ALIASES.items():
        text = text.replace(phrase, " " + concepts + " ")
    text = FILLERS.sub(" ", text)
    return list(dict.fromkeys(w for w in words(text) if len(w) > 1 or w in TECH_TERMS))[
        :40
    ]


def matches_memory(row, query):
    # A coincidental syllable pair in a long question is weak evidence about this learner.
    content = (row["title"] + " " + row["text"]).casefold()
    overlap = {w for w in query if w in content}
    return (
        len(overlap) >= 2
        or any(w in TECH_TERMS or w.isascii() and len(w) >= 2 for w in overlap)
        or bool(len(query) == 1 and overlap)
    )


def segments(text):
    remaining = text.strip()
    while len(remaining) > MAX_CHARS:
        cut = max(
            (
                remaining.rfind(char, MAX_CHARS // 2, MAX_CHARS)
                for char in "\n。！？；. "
            ),
            default=-1,
        )
        cut = cut + 1 if cut >= 0 else MAX_CHARS
        yield remaining[:cut].strip()
        remaining = remaining[cut:].lstrip()
    if remaining:
        yield remaining


def flatten(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "\n".join(filter(None, (flatten(x) for x in value)))
    if isinstance(value, dict):
        return flatten(list(value.values()))
    return ""


def archive_sections(doc):
    url = "/library/doc/" + doc["id"]
    title = doc["title"]
    if RISK.search(doc["path"] + " " + title):
        yield ("安全防护 · " + re.sub(r"<[^>]*>", "", title)[:80], DEFENSE, url, "")
        return
    text = source_text(doc_location(doc))[1]
    if doc.get("local_navigation"):
        text = text.replace("<!-- backend-studio-navigation -->", "")
    tokens = PARSER.parse(text)
    heading, buffer, seq, emitted, unsafe = "", [], 0, False, False
    restricted_level = None
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            if buffer:
                yield (
                    title + (" · " + heading if heading else ""),
                    "\n".join(buffer),
                    url + (f"#s{seq}" if seq else ""),
                    "",
                )
                emitted = True
            seq += 1
            heading = heading_text(tokens[i + 1]).strip()
            level = int(token.tag[1:])
            if restricted_level is not None and level <= restricted_level:
                restricted_level = None
            if restricted_level is None and RISK.search(heading):
                restricted_level = level
            unsafe = restricted_level is not None
            buffer = [DEFENSE] if unsafe else []
        elif token.type in {"fence", "code_block"} and RISK.search(token.content):
            unsafe, buffer = True, [DEFENSE]
        elif (
            token.type == "inline"
            and not unsafe
            and (not i or tokens[i - 1].type != "heading_open")
        ):
            line = "".join(
                (
                    child.content
                    if child.type in {"text", "code_inline"}
                    else "\n" if child.type in {"hardbreak", "softbreak"} else ""
                )
                for child in token.children or []
            ).strip()
            if RISK.search(line):
                unsafe, buffer = True, [DEFENSE]
            elif line:
                line = TAG.sub(" ", line).strip()
                if line:
                    buffer.append(line)
    if buffer or not emitted:
        yield (
            title + (" · " + heading if heading else ""),
            "\n".join(buffer) or title,
            url + (f"#s{seq}" if seq else ""),
            "",
        )


def lesson_sections(lesson, tutorial):
    pedagogy = tutorial.get("pedagogy", {})
    fields = [
        ("随堂推演", [pedagogy.get(k) for k in ("scene", "prompt", "hint")]),
        (
            "从一个场景开始",
            [
                tutorial.get("pedagogy", {}).get("scene"),
                lesson.get("question"),
                tutorial.get("intro"),
            ],
        ),
        (
            "基本概念",
            [tutorial.get("concept"), tutorial.get("terms"), lesson.get("teach")],
        ),
        (
            "实现策略",
            [
                tutorial.get("steps"),
                tutorial.get("strategy"),
                tutorial.get("diagram", {}).get("nodes"),
                tutorial.get("visual"),
            ],
        ),
        (
            "常见情况",
            [
                tutorial.get("handling"),
                tutorial.get("explain"),
                tutorial.get("example"),
            ],
        ),
        (
            "练习与迁移",
            [tutorial.get("check"), lesson.get("followup"), lesson.get("transfer")],
        ),
    ]
    for section, values in fields:
        text = flatten(values)
        if text:
            yield lesson["title"] + " · " + section, (
                DEFENSE if RISK.search(text) else text
            ), "/#learn/" + lesson["id"], lesson["id"]


def replace(con, kind, key, version, sections):
    if con.execute(
        "SELECT 1 FROM sources WHERE kind=? AND key=? AND version=?",
        (kind, key, version),
    ).fetchone():
        return
    con.execute("DELETE FROM sources WHERE kind=? AND key=?", (kind, key))
    con.execute("INSERT INTO sources VALUES(?,?,?)", (kind, key, version))
    ordinal = 0
    for title, text, url, lesson in sections:
        for part in segments(text):
            marker = digest(f"{kind}/{key}/{version}/{ordinal}")[:40]
            cursor = con.execute(
                "INSERT INTO chunks(kind,key,marker,title,text,url,lesson_id) VALUES(?,?,?,?,?,?,?)",
                (kind, key, marker, title, part, url, lesson),
            )
            con.execute(
                "INSERT INTO terms(rowid,title,body) VALUES(?,?,?)",
                (cursor.lastrowid, " ".join(words(title)), " ".join(words(part))),
            )
            ordinal += 1


def upsert_memory(key, title, text, url, lesson_id=""):
    init_index()
    version = digest(json.dumps([title, text, url, lesson_id], ensure_ascii=False))
    with db() as con:
        replace(con, "memory", str(key), version, [(title, text, url, lesson_id)])


def forget_memory(key):
    init_index()
    with db() as con:
        con.execute("DELETE FROM sources WHERE kind='memory' AND key=?", (str(key),))


def memory_keys() -> set[str]:
    init_index()
    with db() as con:
        return {
            row[0] for row in con.execute("SELECT key FROM sources WHERE kind='memory'")
        }


def build():
    from app import catalog, tutorials

    init_index()
    ids = set()
    guides = tutorials()

    def ingest(key, version, sections):
        ids.add(key)
        with db() as con:
            replace(con, "knowledge", key, version, sections)

    for key, lesson in catalog()[1].items():
        sections = list(lesson_sections(lesson, guides[key]))
        version = digest(FORMAT + json.dumps(sections, ensure_ascii=False))
        ingest("lesson:" + key, version, sections)
    for doc in combined_manifest()["documents"]:
        file_hash = hashlib.sha256(doc_location(doc).read_bytes()).hexdigest()
        version = digest(
            FORMAT + doc["title"] + str(doc.get("local_navigation", False)) + file_hash
        )
        ingest("doc:" + doc["id"], version, archive_sections(doc))
    with db() as con:
        known = {
            r[0] for r in con.execute("SELECT key FROM sources WHERE kind='knowledge'")
        }
        con.executemany(
            "DELETE FROM sources WHERE kind='knowledge' AND key=?",
            [(k,) for k in known - ids],
        )
    return index_status()


COLS = "c.kind,c.key,c.marker AS chunk_key,c.title,c.text,c.url,c.lesson_id"


def local_search(con, question, lesson_id, kind, limit):
    if (
        limit <= 0
        or not con.execute(
            "SELECT 1 FROM sources WHERE kind=? LIMIT 1", (kind,)
        ).fetchone()
    ):
        return []
    query = query_words(question)
    candidates = []
    if query:
        match = " OR ".join('"' + word + '"' for word in query)
        candidates = list(
            con.execute(
                f"""
            SELECT {COLS},bm25(terms,5,1) AS score FROM terms
            JOIN chunks c ON c.id=terms.rowid WHERE terms MATCH ? AND c.kind=?
            ORDER BY score LIMIT 100""",
                (match, kind),
            )
        )
        if kind == "memory":
            candidates = [r for r in candidates if matches_memory(r, query)]
        candidates.sort(
            key=lambda r: r["score"]
            * (1.5 if lesson_id and r["lesson_id"] == lesson_id else 1),
            reverse=False,
        )
    return choose([dict(r) for r in candidates], limit)


def choose(rows, limit):
    seen, out = set(), []
    for r in rows:
        if len(out) >= limit:
            break
        if r["key"] not in seen:
            seen.add(r["key"])
            out.append(
                {
                    k: r[k]
                    for k in ("key", "chunk_key", "title", "text", "url", "lesson_id")
                }
            )
    return out


CONTEXT_WORDS = re.compile(
    "这[步题段条张个种里时]|本课|此时|上面|前面|刚才|上一[步题]|哪条证据|给我.{0,5}提示|先猜|换个条件|追问我的理由|只走第一步|用两个具体值|用日常例子|举个例子|再讲|换个例子|还在吗"
)


def current_section(question, lesson_id, prefer_lesson):
    if not lesson_id or prefer_lesson is False:
        return None
    tokens = query_words(question)
    if prefer_lesson is None and tokens and not CONTEXT_WORDS.search(question):
        return None
    with db() as con:
        sections = con.execute(
            f"SELECT {COLS} FROM chunks c WHERE kind='knowledge' AND key=? ORDER BY id",
            ("lesson:" + lesson_id,),
        ).fetchall()
    if not sections:
        return None
    guided = bool(re.search("给我.{0,5}提示|先猜|只走第一步", question))

    # The scene, prediction and first hint stay together without the answer key.
    def relevance(row):
        body = row["text"].casefold()
        scenario = row["title"].endswith("随堂推演")
        return (guided and scenario, sum(w in body for w in tokens), scenario)

    return dict(max(sections, key=relevance))


def retrieve(
    question, *, lesson_id="", knowledge_limit=3, memory_limit=2, prefer_lesson=None
):
    import teacher_ragflow as rag

    init_index()
    limits = {
        "knowledge": max(0, min(10, knowledge_limit)),
        "memory": max(0, min(10, memory_limit)),
    }
    current = current_section(question, lesson_id, prefer_lesson)
    memory_query = current["title"].partition(" · ")[0] if current else question
    remote_limits = {**limits, "knowledge": 0} if current else limits
    config = rag.config()
    hits = (
        rag.remote_hits(config, memory_query, remote_limits)
        if config and query_words(memory_query) and any(remote_limits.values())
        else {}
    )
    result = {}
    used = set()
    with db() as con:
        for kind, limit in limits.items():
            if current and kind == "knowledge":
                result[kind] = choose([current], limit)
                if result[kind]:
                    used.add("local")
                continue
            remote = []
            for marker, doc in hits.get(kind, []):
                # Never return remote text. The document version and live marker must both match.
                row = con.execute(
                    f"""SELECT {COLS} FROM chunks c JOIN sources s USING(kind,key)
                    JOIN remote r USING(kind,key,version) WHERE r.scope=? AND r.doc_id=?
                    AND c.kind=? AND c.marker=?""",
                    (config["scope"], doc, kind, marker),
                ).fetchone()
                if row and (
                    kind != "memory" or matches_memory(row, query_words(memory_query))
                ):
                    remote.append(dict(row))
            local = local_search(
                con,
                memory_query if kind == "memory" else question,
                lesson_id,
                kind,
                limit,
            )
            merged = choose(remote + local, limit)
            remote_keys = {x["chunk_key"] for x in remote}
            if any(r["chunk_key"] in remote_keys for r in merged):
                used.add("ragflow")
            if any(r["chunk_key"] not in remote_keys for r in merged):
                used.add("local")
            result[kind] = merged
    result["engine"] = "hybrid" if len(used) == 2 else next(iter(used), "local")
    return result


def index_status():
    import teacher_ragflow as rag

    init_index()
    cfg = rag.config()
    with db() as con:
        result = {}
        for kind in ("knowledge", "memory"):
            docs = con.execute(
                "SELECT count(*) FROM sources WHERE kind=?", (kind,)
            ).fetchone()[0]
            chunks = con.execute(
                "SELECT count(*) FROM chunks WHERE kind=?", (kind,)
            ).fetchone()[0]
            synced = con.execute(
                "SELECT count(*) FROM remote JOIN sources USING(kind,key,version) WHERE scope=? AND kind=? AND state='ready'",
                (cfg["scope"] if cfg else "", kind),
            ).fetchone()[0]
            result[kind] = {
                "documents": docs,
                "chunks": chunks,
                "synced": synced,
                "pending": docs - synced,
                "failed": con.execute(
                    "SELECT count(*) FROM remote JOIN sources USING(kind,key,version) WHERE scope=? AND kind=? AND state='failed'",
                    (cfg["scope"] if cfg else "", kind),
                ).fetchone()[0],
                "pending_removal": con.execute(
                    "SELECT count(*) FROM remote r WHERE r.scope=? AND r.kind=? AND NOT EXISTS(SELECT 1 FROM sources s WHERE s.kind=r.kind AND s.key=r.key AND s.version=r.version)",
                    (cfg["scope"] if cfg else "", kind),
                ).fetchone()[0],
            }
        result["knowledge"]["lessons"] = con.execute(
            "SELECT count(*) FROM sources WHERE kind='knowledge' AND key LIKE 'lesson:%'"
        ).fetchone()[0]
        result["knowledge"]["archives"] = (
            result["knowledge"]["documents"] - result["knowledge"]["lessons"]
        )
        log = con.execute(
            "SELECT checked,error FROM sync_log WHERE scope=?",
            (cfg["scope"] if cfg else "",),
        ).fetchone()
        result["ragflow"] = {
            "configured": bool(cfg),
            "checked": log["checked"] if log else None,
            "error": log["error"] if log else None,
        }
    return result


def sync_once(**kwargs):
    import teacher_ragflow as rag

    return rag.sync_once(**kwargs)


def start_sync_worker():
    import teacher_ragflow as rag

    return rag.start_worker()


def stop_sync_worker(handle):
    if handle:
        handle[0].set()
        handle[1].join(timeout=1)


def sync_cli(wait):
    # A pass can submit the complete archive. Parsing is asynchronous on RAGFlow.
    result = sync_once(max_uploads=None, retry_failed=True)
    while wait and result["ragflow"]["configured"] and not result["ragflow"]["error"]:
        if any(result[k]["failed"] for k in ("knowledge", "memory")) or not any(
            result[k]["pending"] + result[k]["pending_removal"]
            for k in ("knowledge", "memory")
        ):
            break
        time.sleep(10)
        result = sync_once(max_uploads=None)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["build", "status", "sync", "search"])
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument(
        "--wait", action="store_true", help="wait until RAGFlow confirms parsing"
    )
    args = parser.parse_args()
    actions = {
        "build": build,
        "status": index_status,
        "sync": lambda: sync_cli(args.wait),
        "search": lambda: retrieve(args.query),
    }
    result = actions[args.operation]()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.operation == "sync" and (
        not result["ragflow"]["configured"]
        or result["ragflow"]["error"]
        or any(result[k]["failed"] for k in ("knowledge", "memory"))
    ):
        raise SystemExit(1)
