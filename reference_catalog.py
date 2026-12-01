"""Read the original archive and its incremental Chinese collection."""

import json
from functools import lru_cache
from pathlib import Path

REFERENCES = Path(__file__).resolve().parent / "references"
CN = REFERENCES / "chinese"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


@lru_cache(maxsize=1)
def combined_manifest():
    original = load_json(REFERENCES / "manifest.json")
    combined = {
        "repos": list(original["repos"]),
        "documents": list(original["documents"]),
    }
    addition = CN / "manifest.json"
    if addition.is_file():
        chinese = load_json(addition)
        combined["repos"].extend(chinese["repos"])
        combined["documents"].extend(chinese["documents"])
    for rows, key in ((combined["repos"], "repo"), (combined["documents"], "id")):
        if len({row[key] for row in rows}) != len(rows):
            raise ValueError(f"Duplicate archive identifier: {key}")
    return combined


@lru_cache(maxsize=1)
def repo_info():
    return {r["repo"]: r for r in combined_manifest()["repos"]}


def doc_root(repo: str) -> Path:
    return (
        REFERENCES
        / "content"
        / repo_info()[repo].get("storage_key", repo.split("/")[0])
    )


def doc_location(doc: dict) -> Path:
    return doc_root(doc["repo"]) / doc.get("local_path", doc["path"])
