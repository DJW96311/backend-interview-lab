"""Verify archived paths against their Git blobs at the start of the study window."""

import hashlib
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.client import IncompleteRead
from pathlib import Path
from time import sleep
from urllib.parse import quote
from urllib.request import Request, urlopen

from reference_catalog import CN, load_json

CUTOFF = "2025-12-01T15:59:59Z"
CACHE = Path(tempfile.gettempdir()) / "backend-study-cn-git-evidence"
CACHE.mkdir(exist_ok=True)
SOURCES = {
    "itwanger/toBeBetterJavaer": "52c4119a1460276ce94ed19e79c8e68170f34222",
    "jackfrued/Python-100-Days": "44b2575bf42a02d0a38d9dada3f60335c95c5ec2",
    "CyC2018/CS-Notes": "fee5d2f7394c75bd5fb61b110c05a12a1b64c30c",
    "huihut/interview": "7a7166804a0ffc8f156e906bf4c1a94bb9f6a94b",
    "golang-design/Go-Questions": "741cb94826279e6879338565f09b3e71650278f6",
}


def fetch(url, accept="*/*"):
    for attempt in range(3):
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": accept})
            with urlopen(req, timeout=25) as response:
                return response.read()
        except (OSError, IncompleteRead):
            if attempt == 2:
                raise
            sleep(attempt + 0.5)


def baseline(item):
    repo, snapshot = item
    cached = CACHE / (snapshot + "-baseline.json")
    if cached.is_file():
        return repo, load_json(cached)
    url = f"https://github.com/{repo}/commits/{snapshot}/?until={quote(CUTOFF)}"
    html = fetch(url).decode("utf-8")
    m = re.search(
        r'<script[^>]+data-target="react-app.embeddedData"[^>]*>(.*?)</script>',
        html,
        re.DOTALL,
    )
    groups = json.loads(m[1])["payload"]["commitsRefRoute"]["commitGroups"]
    commit = groups[0]["commits"][0]
    if datetime.fromisoformat(commit["committedDate"]) > datetime.fromisoformat(CUTOFF):
        raise ValueError(f"Unverified cutoff for {repo}")
    sha = commit["oid"]
    paths = json.loads(
        fetch(f"https://github.com/{repo}/tree-list/{sha}", "application/json")
    )["paths"]
    if not paths:
        raise ValueError(f"Empty baseline tree: {repo}")
    data = {
        "baseline": sha,
        "baseline_date": commit["committedDate"],
        "snapshot": snapshot,
        "paths": paths,
    }
    cached.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(repo, sha, len(paths), flush=True)
    return repo, data


def previous_blob(repo, sha, path):
    key = hashlib.sha256((repo + sha + path).encode()).hexdigest()
    cached = CACHE / (key + ".oid")
    if cached.exists():
        return cached.read_text(encoding="ascii")
    raw = fetch(f"https://raw.githubusercontent.com/{repo}/{sha}/{quote(path)}")
    value = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    cached.write_text(value, encoding="ascii")
    return value


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=5) as pool:
        before = dict(pool.map(baseline, SOURCES.items()))
    if "--prepare" in sys.argv:
        sys.exit(0)
    manifest = load_json(CN / "manifest.json")
    paths = {repo: set(d["paths"]) for repo, d in before.items()}

    def compare(doc):
        repo, path = doc["repo"], doc["path"]
        if path not in paths[repo]:
            return repo, path, "added"
        try:
            old = previous_blob(repo, before[repo]["baseline"], path)
        except (OSError, IncompleteRead) as error:
            print("Unable to verify", repo, path, str(error), flush=True)
            return repo, path, "unknown"
        return repo, path, "same" if doc["upstream_blob"] == old else "changed"

    output = {repo: {**d, "paths": {}} for repo, d in before.items()}
    with ThreadPoolExecutor(max_workers=10) as pool:
        for repo, path, status in pool.map(compare, manifest["documents"]):
            output[repo]["paths"][path] = status
    (CN / "window.json").write_text(
        json.dumps(
            {
                "start": "2025-12-02",
                "end": "2026-12-01",
                "cutoff_utc": CUTOFF,
                "repos": output,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
