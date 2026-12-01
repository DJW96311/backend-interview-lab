"""Course taxonomy, authored teaching links and local assets for the knowledge map."""

import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from reference_catalog import combined_manifest

ROOT = Path(__file__).resolve().parent


def atlas_router(catalog, tutorials, glossary):
    router = APIRouter()

    @lru_cache(maxsize=1)
    def model():
        domains = json.loads(
            (ROOT / "atlas" / "domains.json").read_text(encoding="utf-8-sig")
        )
        _, lessons = catalog()
        definitions = glossary()
        words = {
            name: (
                re.compile(
                    r"(?<![a-z0-9_])" + re.escape(name) + r"(?![a-z0-9_])",
                    re.IGNORECASE,
                )
                if name.isascii() and name.isalnum()
                else re.compile(re.escape(name), re.IGNORECASE)
            )
            for name in definitions
        }
        # Both layouts use the intermediate headings of the actual Archify trees.
        groups = {}
        for source in (ROOT / "atlas" / "sources").glob("*.json"):
            nodes = json.loads(source.read_text(encoding="utf-8"))["nodes"]
            children = {}
            for node in nodes:
                children.setdefault(node.get("parent"), []).append(node["id"])
            branches = [
                {"title": node["label"], "children": children[node["id"]]}
                for node in nodes
                if node.get("parent") == source.stem and node["id"] in children
            ]
            if branches:
                groups[source.stem] = branches

        topics = {}
        for key, t in tutorials().items():
            local_terms = dict(t.get("terms", []))
            passage = "\n".join(
                [
                    lessons[key]["title"],
                    t.get("concept", ""),
                    t.get("strategy", ""),
                    t.get("handling", ""),
                    t["pedagogy"]["scene"],
                ]
            )
            terms = [
                *local_terms,
                *(
                    name
                    for name, pattern in words.items()
                    if name not in local_terms and pattern.search(passage)
                ),
            ]
            topics[key] = {
                "terms": terms,
                "definitions": local_terms,
                "related": [
                    [r, "相关知识"] if isinstance(r, str) else r for r in t["related"]
                ],
                "extensions": t.get("extensions", []),
            }
        documents = combined_manifest()["documents"]
        repos = Counter(d["repo"] for d in documents)
        return {
            "domains": domains,
            "groups": groups,
            "topics": topics,
            "glossary": definitions,
            "archives": dict(repos.most_common()),
            "categories": len({d["category"] for d in documents}),
        }

    @router.get("/api/atlas")
    def get_atlas():
        return model()

    @router.get("/atlas/maps/{name}.svg", include_in_schema=False)
    def native_map(name: str):
        if not re.fullmatch(r"[a-z0-9-]{1,48}", name):
            raise HTTPException(404)
        path = ROOT / "atlas" / "maps" / (name + ".svg")
        if not path.is_file():
            raise HTTPException(404, "找不到这张课程图")
        return FileResponse(
            path,
            media_type="image/svg+xml",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @router.get("/atlas.js", include_in_schema=False)
    def atlas_script():
        return FileResponse(ROOT / "atlas.js", media_type="text/javascript")

    @router.get("/atlas.css", include_in_schema=False)
    def atlas_style():
        return FileResponse(ROOT / "atlas.css", media_type="text/css")

    @router.get("/lesson-labs-extra.js", include_in_schema=False)
    def lab_script():
        return FileResponse(ROOT / "lesson-labs-extra.js", media_type="text/javascript")

    @router.get("/lesson-visuals.js", include_in_schema=False)
    def visual_script():
        return FileResponse(ROOT / "lesson-visuals.js", media_type="text/javascript")

    @router.get("/lesson-visuals.css", include_in_schema=False)
    def visual_style():
        return FileResponse(ROOT / "lesson-visuals.css", media_type="text/css")

    return router
