"""Synchronize only this installation's documents with two local RAGFlow datasets."""

import ipaddress
import json
import logging
import os
import re
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

import teacher_index as idx

KINDS = ("memory", "knowledge")


def config():
    path = os.getenv("TEACHER_RAGFLOW_CONFIG")
    if not path and (os.getenv("STUDY_DB") or os.getenv("TEACHER_INDEX_DB")):
        return None
    try:
        obj = json.loads(
            Path(path or idx.DATA / "ragflow-local.json").read_text(
                encoding="utf-8-sig"
            )
        )
        base = obj["base_url"].rstrip("/")
        parsed = urlsplit(base)
        host = parsed.hostname or ""
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            return None
        if host != "localhost" and not ipaddress.ip_address(host).is_loopback:
            return None
        datasets = {k: obj[k + "_dataset_id"] for k in KINDS}
        if (
            not obj["api_key"]
            or any(not re.fullmatch(r"[a-zA-Z0-9_-]+", i) for i in datasets.values())
            or len(set(datasets.values())) != 2
        ):
            return None
        api = base if base.endswith("/api/v1") else base + "/api/v1"
        return {
            "api": api,
            "key": obj["api_key"],
            "datasets": datasets,
            "scope": idx.digest(api + json.dumps(datasets)),
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


class RagError(Exception):
    pass


def client(cfg, timeout):
    return httpx.Client(
        base_url=cfg["api"] + "/",
        headers={"Authorization": "Bearer " + cfg["key"]},
        timeout=timeout,
        trust_env=False,
        follow_redirects=False,
    )


def api(session, method, path, **params):
    resp = session.request(method, path, **params)
    if not resp.is_success:
        raise RagError(f"RAGFlow HTTP {resp.status_code}")
    obj = resp.json()
    if obj.get("code") != 0:
        # Upstream messages may contain user text or internal model configuration.
        raise RagError("RAGFlow API code " + str(obj.get("code"))[:12])
    return obj.get("data")


def remote_hits(cfg, question, limits):
    out = {}
    with idx.db() as con:
        indexed = {
            r[0]
            for r in con.execute(
                "SELECT DISTINCT kind FROM remote WHERE scope=? AND state='ready'",
                (cfg["scope"],),
            )
        }
    ids = [cfg["datasets"][k] for k in KINDS if limits[k] and k in indexed]
    if not ids:
        return out
    try:
        with client(cfg, 2.5) as session:
            for dataset_id in ids:
                require_local_embedding(session, "datasets/" + dataset_id)
            data = api(
                session,
                "POST",
                "retrieval",
                json={
                    "question": question[:600],
                    "dataset_ids": ids,
                    "page": 1,
                    "page_size": min(60, 4 * sum(limits.values())),
                    "similarity_threshold": 0.30,
                },
            )
        for row in data.get("chunks", []):
            kind = next(
                (k for k in KINDS if cfg["datasets"][k] == row.get("dataset_id")), None
            )
            if kind and limits[kind]:
                for marker in idx.MARKER.findall(row.get("content", "")):
                    out.setdefault(kind, []).append(
                        (marker.lower(), row["document_id"])
                    )
    except (httpx.HTTPError, RagError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return out


def require_local_embedding(session, root):
    dataset = api(session, "GET", root)
    if (
        dataset["permission"] != "me"
        or dataset["embedding_model"] != "BAAI/bge-small-zh-v1.5@Builtin"
    ):
        raise RagError(
            "RAGFlow dataset must use the private local embedding configured by deployment"
        )


def stamp():
    return datetime.now(UTC).isoformat(timespec="seconds")


@contextmanager
def lock():
    # An OS lock is released on process death. CLI and web worker can't upload duplicates concurrently.
    file = idx.db_path().with_suffix(".ragflow.lock")
    with file.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
        else:
            import fcntl

            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
        yield True


def remote_documents(session, root, prefix):
    docs, page = {}, 1
    while True:
        data = api(
            session, "GET", root + "/documents", params={"page": page, "page_size": 100}
        )
        batch = data["docs"]
        for doc in batch:
            if doc["name"].startswith(prefix) and re.fullmatch(
                r"[a-f0-9]{32}-[a-f0-9]{64}\.txt", doc["name"][len(prefix) :]
            ):
                docs.setdefault(doc["name"], []).append(doc)
        if len(batch) < 100 or page * 100 >= int(data.get("total", page * 100 + 1)):
            return docs
        page += 1


def state(doc):
    run = str(doc.get("run", "")).upper()
    if run in {"DONE", "SUCCESS", "3"}:
        return (
            "ready"
            if int(doc.get("chunk_count", doc.get("chunk_num", 0))) > 0
            else "failed"
        )
    if run in {"FAIL", "FAILED", "ERROR", "CANCEL", "2", "4"}:
        return "failed"
    if run in {"RUNNING", "1"}:
        return "parsing"
    return "new"


def write_batch(session, root, scope, kind, entries):
    files = []
    submitted = {}
    with idx.db() as con:
        for name, key, version in entries:
            # Source may have changed since the initial listing, especially learner memory.
            chunks = list(
                con.execute(
                    """SELECT marker,title,text FROM chunks JOIN sources USING(kind,key)
               WHERE kind=? AND key=? AND version=? ORDER BY id""",
                    (kind, key, version),
                )
            )
            if chunks:
                content = "\n\n".join(
                    f"BSTUDIO_{r['marker']}\n{r['title']}\n{r['text']}" for r in chunks
                )
                files.append(("file", (name, content.encode("utf-8"), "text/plain")))
                submitted[name] = (scope, kind, key, version)
        con.executemany(
            "INSERT OR REPLACE INTO remote VALUES(?,?,?,?,'','uploading')",
            submitted.values(),
        )
    if not files:
        return []
    added = api(session, "POST", root + "/documents", files=files)
    with idx.db() as con:
        con.executemany(
            "INSERT OR REPLACE INTO remote VALUES(?,?,?,?,?,'new')",
            [(*submitted[d["name"]], d["id"]) for d in added],
        )
    return [d["id"] for d in added]


def sync_kind(session, cfg, kind, max_uploads, retry_failed, stop):
    root = "datasets/" + cfg["datasets"][kind]
    prefix = "studio-" + idx.digest(str(idx.db_path().resolve()).casefold())[:16] + "-"
    with idx.db() as con:
        desired = {
            prefix + idx.digest(k)[:32] + "-" + v + ".txt": (k, v)
            for k, v in con.execute(
                "SELECT key,version FROM sources WHERE kind=?", (kind,)
            )
        }
    listed = remote_documents(session, root, prefix)
    obsolete = []
    snapshot = []
    to_parse = []
    for name, docs in listed.items():
        if name not in desired:
            obsolete.extend(d["id"] for d in docs)
            continue
        docs.sort(key=lambda d: (state(d) != "ready", d["id"]))
        doc = docs[0]
        key, version = desired[name]
        status = state(doc)
        snapshot.append((cfg["scope"], kind, key, version, doc["id"], status))
        if status == "new" or (retry_failed and status == "failed"):
            to_parse.append(doc["id"])
        obsolete.extend(d["id"] for d in docs[1:])
    # Never send an empty ids list: a number of RAGFlow versions interpret it as delete-all.
    for i in range(0, len(obsolete), 50):
        api(session, "DELETE", root + "/documents", json={"ids": obsolete[i : i + 50]})
    if obsolete:
        remaining = {
            d["id"]
            for group in remote_documents(session, root, prefix).values()
            for d in group
        }
        if remaining.intersection(obsolete):
            raise RagError("RAGFlow removal pending confirmation")
    with idx.db() as con:
        con.execute("DELETE FROM remote WHERE scope=? AND kind=?", (cfg["scope"], kind))
        con.executemany("INSERT INTO remote VALUES(?,?,?,?,?,?)", snapshot)
    needed = [
        (name, key, version)
        for name, (key, version) in desired.items()
        if name not in listed
    ][:max_uploads]
    if to_parse or needed:
        require_local_embedding(session, root)
    for i in range(0, len(to_parse), 32):
        group = to_parse[i : i + 32]
        api(
            session,
            "POST",
            root + "/chunks",
            json={"document_ids": group},
        )
        with idx.db() as con:
            con.executemany(
                "UPDATE remote SET state='parsing' WHERE scope=? AND doc_id=?",
                [(cfg["scope"], doc_id) for doc_id in group],
            )
    for i in range(0, len(needed), 16):
        if stop and stop.is_set():
            return
        added = write_batch(session, root, cfg["scope"], kind, needed[i : i + 16])
        if added:
            api(session, "POST", root + "/chunks", json={"document_ids": added})


def sync_once(*, max_uploads=64, retry_failed=False, stop=None):
    idx.init_index()
    cfg = config()
    if not cfg:
        return idx.index_status()
    with lock() as acquired:
        if not acquired:
            return idx.index_status()
        error = ""
        try:
            with client(cfg, 30) as session:
                for kind in KINDS:
                    sync_kind(session, cfg, kind, max_uploads, retry_failed, stop)
                    if stop and stop.is_set():
                        break
        except (
            httpx.HTTPError,
            RagError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as exc:
            error = (
                str(exc)
                if isinstance(exc, RagError)
                else "RAGFlow " + type(exc).__name__
            )
        with idx.db() as con:
            con.execute(
                "INSERT OR REPLACE INTO sync_log VALUES(?,?,?)",
                (cfg["scope"], stamp(), error),
            )
    return idx.index_status()


def start_worker():
    isolated = bool(os.getenv("STUDY_DB") or os.getenv("TEACHER_INDEX_DB"))
    if isolated and not config():
        return None
    stop = threading.Event()

    def run():
        if not isolated:
            try:
                idx.build()
            except (OSError, ValueError) as exc:
                logging.getLogger(__name__).error(
                    "Course indexing failed (%s)", type(exc).__name__
                )
        while not stop.is_set():
            if config():
                sync_once(stop=stop)
            stop.wait(20)

    thread = threading.Thread(target=run, name="teacher-ragflow-sync", daemon=True)
    thread.start()
    return stop, thread
