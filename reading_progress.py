"""Reference coverage and per-document reading bookmarks in the learning database."""

from functools import lru_cache

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from breadth import ROOT, documents, read_json
from reference_catalog import CN, REFERENCES, load_json, repo_info
from storage import database


class Bookmark(BaseModel):
    section: int = Field(ge=0)
    complete: bool


def init_reading_db():
    with database() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS source_guides (doc_id TEXT, version TEXT, section INTEGER, guide TEXT NOT NULL, PRIMARY KEY(doc_id,version,section))"""
        )
        db.execute("""CREATE TABLE IF NOT EXISTS reference_reading (
            doc_id TEXT PRIMARY KEY, section INTEGER NOT NULL, complete INTEGER NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")


def reading_router(catalog):
    router = APIRouter()

    @lru_cache(maxsize=1)
    def index():
        docs = documents()
        evidence = read_json(ROOT / "references" / "window.json")["repos"]
        if (CN / "window.json").exists():
            evidence.update(load_json(CN / "window.json")["repos"])
        languages = load_json(REFERENCES / "languages.json")
        course, items = catalog()
        sources = {s["id"]: s.get("doc_id") for s in course["sources"]}
        links = {}
        for key, item in items.items():
            for source in item["sources"]:
                doc_id = sources.get(source)
                if doc_id:
                    links.setdefault(doc_id, []).append(
                        {"id": key, "title": item["title"]}
                    )
        rows = {}
        for key, d in docs.items():
            row = {
                k: d[k] for k in ("id", "repo", "path", "title", "category", "headings")
            }
            row["window"] = (
                evidence.get(d["repo"], {}).get("paths", {}).get(d["path"], "unknown")
            )
            row["language"] = languages.get(key, "mixed")
            row["collection"] = (
                "cn" if repo_info()[d["repo"]].get("storage_key") else "original"
            )
            row["local_navigation"] = bool(d.get("local_navigation"))
            row["duplicate_of"] = d.get("duplicate_of")
            row["lessons"] = links.get(key, [])
            rows[key] = row
        return rows

    @router.get("/coverage", include_in_schema=False)
    def coverage_page():
        return FileResponse(ROOT / "coverage.html")

    @router.get("/reading-tools.js", include_in_schema=False)
    def tools_script():
        return FileResponse(ROOT / "reading-tools.js", media_type="text/javascript")

    @router.get("/coverage.js", include_in_schema=False)
    def coverage_script():
        return FileResponse(ROOT / "coverage.js", media_type="text/javascript")

    @router.get("/api/coverage")
    def coverage():
        with database() as db:
            state = {
                row["doc_id"]: dict(row)
                for row in db.execute("SELECT * FROM reference_reading")
            }
        return {
            "documents": list(index().values()),
            "chinese_sources": load_json(CN / "provenance.json")["sources"],
            "state": state,
            "lesson_count": len(catalog()[1]),
        }

    @router.get("/api/reading/{key}")
    def bookmark(key: str):
        if key not in index():
            raise HTTPException(404, "找不到这份资料")
        with database() as db:
            row = db.execute(
                "SELECT * FROM reference_reading WHERE doc_id=?", (key,)
            ).fetchone()
        return {"document": index()[key], "bookmark": dict(row) if row else None}

    @router.put("/api/reading/{key}")
    def save(key: str, body: Bookmark):
        if key not in index():
            raise HTTPException(404, "找不到这份资料")
        if body.section > len(index()[key]["headings"]):
            raise HTTPException(422, "本页找不到该标题")
        with database() as db:
            db.execute(
                """INSERT INTO reference_reading (doc_id,section,complete) VALUES(?,?,?)
                ON CONFLICT(doc_id) DO UPDATE SET section=excluded.section,
                complete=excluded.complete, updated_at=CURRENT_TIMESTAMP""",
                (key, body.section, body.complete),
            )
        return {"saved": True}

    return router
