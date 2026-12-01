"""Compare GitHub's default-branch snapshot with the tree before the study window."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent
CUTOFF = "2025-12-01T15:59:59Z"
SNAPSHOTS = {
    "Snailclimb/JavaGuide": "a67570a0ae7ec262a942c01bb9238f4cf3999b24",
    "pkdubey/python-backend-interview-prep": "c28e6a5e15f8770a66320aedb0540811dae071e7",
    "RuipuCui/python-interview-preparation": "94924892a289510e2e2b383431d73da99a8ca494",
    "ErdemOzgen/Python-developer-roadmap": "d8fccae7e3ce8819f53ba22d91a8375efa3d2850",
}


def request(repo, path):
    url = f"https://api.github.com/repos/{repo}/{path}"
    with urlopen(
        Request(url, headers={"User-Agent": "Backend-Study-Library"}), timeout=40
    ) as response:
        return json.load(response)


def files(repo, commit):
    result = request(repo, f"git/trees/{commit}?recursive=1")
    if result.get("truncated"):
        raise ValueError(f"Incomplete tree for {repo}")
    return {row["path"]: row["sha"] for row in result["tree"] if row["type"] == "blob"}


def compare(repo):
    commit = SNAPSHOTS[repo]
    history = request(repo, f"commits?sha={commit}&until={CUTOFF}&per_page=1")
    baseline = history[0]["sha"] if history else None
    before = files(repo, baseline) if baseline else {}
    after = files(repo, commit)
    status = {}
    for path, blob in after.items():
        if not path.lower().endswith((".md", ".markdown", ".ipynb", ".rst", ".mdx")):
            continue
        status[path] = (
            "added"
            if path not in before
            else "same"
            if before[path] == blob
            else "changed"
        )
    return repo, {"baseline": baseline, "snapshot": commit, "paths": status}


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        comparisons = dict(pool.map(compare, SNAPSHOTS))
    data = {
        "start": "2025-12-02",
        "end": "2026-12-01",
        "cutoff_utc": CUTOFF,
        "repos": comparisons,
    }
    (ROOT / "window.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for repo, evidence in comparisons.items():
        print(repo, evidence["baseline"], len(evidence["paths"]))
