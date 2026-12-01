"""Join authored lessons to immutable local reference documents by repository path."""

import json
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

from reference_catalog import combined_manifest

ROOT = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


@lru_cache(maxsize=1)
def documents():
    return {
        doc["id"]: doc
        for doc in combined_manifest()["documents"]
    }


@lru_cache(maxsize=1)
def chapters():
    return [
        chapter
        for path in sorted((ROOT / "breadth").glob("*.json"))
        for chapter in read_json(path)
    ]


def add_lessons(course):
    by_path = {(d["repo"], d["path"]): d for d in documents().values()}
    sources = course["sources"]
    by_doc = {}
    for s in sources:
        path = unquote(s["url"].split("/blob/", 1)[1].split("/", 1)[1])
        d = by_path.get((s["repo"], path))
        if d:
            s["doc_id"] = d["id"]
            by_doc[d["id"]] = s["id"]

    groups = {}
    for chapter in chapters():
        module = {k: chapter[k] for k in ("id", "title", "summary")}
        module["lessons"] = []
        for item in chapter["lessons"]:
            refs = []
            for ref in item["refs"]:
                doc = by_path[(ref["repo"], ref["path"])]
                doc_id = doc["id"]
                if doc_id not in by_doc:
                    by_doc[doc_id] = "local-" + doc_id
                    sources.append(
                        {
                            "id": by_doc[doc_id],
                            "doc_id": doc_id,
                            "repo": doc["repo"],
                            "url": doc["url"],
                            "title": doc["title"],
                            "date": "",
                            "archived": True,
                        }
                    )
                refs.append(by_doc[doc_id])
            module["lessons"].append(
                {
                    "id": item["id"],
                    "title": item["title"],
                    "question": item["check"],
                    "teach": item["concept"],
                    "points": [item["answer"]],
                    "followup": f"关于「{item['title']}」，讲清一种实现策略、它的适用条件和代价。",
                    "followup_points": [item["strategy"]],
                    "transfer": f"围绕「{item['title']}」设计一个异常场景，说明观察什么、如何处理、怎样验证结果。",
                    "transfer_points": [item["handling"]],
                    "sources": list(dict.fromkeys(refs)),
                }
            )
        groups.setdefault(chapter["after"], []).append(module)
    existing = course["modules"]
    if set(groups) - {m["id"] for m in existing}:
        raise ValueError("Unknown prerequisite module")
    course["modules"] = [
        module for base in existing for module in [base, *groups.get(base["id"], [])]
    ]


def readings():
    return {
        item["id"]: {**item, "format": "concept"}
        for chapter in chapters()
        for item in chapter["lessons"]
    }
