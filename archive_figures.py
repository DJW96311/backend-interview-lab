"""Cache figures already embedded in the pinned GitHub document views."""

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.client import HTTPException as HTTPTransportError
from pathlib import Path
from threading import Lock
from urllib.parse import unquote
from urllib.request import Request, urlopen

from reference_text import PARSER, source_text

ROOT = Path(__file__).resolve().parent / "references"
CAMO = re.compile(r"https://camo\.githubusercontent\.com/[\da-f]+/[\da-f]+")
lock = Lock()


def signature(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    if re.match(
        rb"\s*(?:<\?xml[^>]*\?>\s*)?(?:<!DOCTYPE\s+svg[^>]*>\s*)?<svg(?:\s|>)",
        data[:1024],
        re.IGNORECASE,
    ):
        return ".svg"
    return None


def fetch(url, limit):
    req = Request(
        url, headers={"User-Agent": "Mozilla/5.0 (local documentation archive)"}
    )
    with urlopen(req, timeout=12) as r:
        data = r.read(limit + 1)
        return data if len(data) <= limit else b""


def save_map(path, mapping):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)


def build():
    docs = json.loads((ROOT / "manifest.json").read_text(encoding="utf8"))["documents"]
    media = ROOT / "media"
    media.mkdir(exist_ok=True)
    mapping_path = ROOT / "figures.json"
    mapping = (
        json.loads(mapping_path.read_text(encoding="utf8"))
        if mapping_path.exists()
        else {}
    )
    mapping = {url: name for url, name in mapping.items() if (media / name).is_file()}
    requested = {}
    files = [
        (d["url"], ROOT / "content" / d["repo"].split("/")[0] / d["path"]) for d in docs
    ]
    versions = json.loads((ROOT / "course_versions.json").read_text(encoding="utf8"))
    files.extend((v["url"], ROOT / "course_versions" / v["file"]) for v in versions)
    for url, path in files:
        tokens = PARSER.parse(source_text(path)[1])
        urls = {
            unquote(n.attrGet("src"))
            for t in tokens
            for n in t.children or ()
            if n.type == "image"
            and (n.attrGet("src") or "").startswith(("https://", "http://"))
        }
        if urls:
            requested[url] = urls
    all_urls = set.union(*requested.values())
    todo = all_urls - set(mapping)

    def extract(item):
        url, urls = item
        if urls.isdisjoint(todo):
            return {}
        try:
            html = fetch(url, 11_000_000).decode()
        except (OSError, ValueError, HTTPTransportError):
            return {}
        found = {}
        for match in set(CAMO.findall(html)):
            try:
                original = unquote(bytes.fromhex(match.split("/")[-1]).decode())
            except (ValueError, UnicodeError):
                continue
            if original in todo:
                found[original] = match
        return found

    def one(item):
        original, url = item
        try:
            image = fetch(url, 12_000_000)
            ext = signature(image)
            if not ext:
                return
            name = hashlib.sha256(image).hexdigest() + ext
            (media / name).write_bytes(image)
            with lock:
                mapping[original] = name
        except (OSError, ValueError, HTTPTransportError):
            return

    queued = set()
    with (
        ThreadPoolExecutor(max_workers=10) as pages,
        ThreadPoolExecutor(max_workers=18) as images,
    ):
        pending = []
        for n, job in enumerate(
            as_completed([pages.submit(extract, x) for x in requested.items()]), 1
        ):
            for src, proxy in job.result().items():
                if src not in queued:
                    queued.add(src)
                    pending.append(images.submit(one, (src, proxy)))
            if n % 30 == 0:
                print(
                    "pages", n, "/", len(requested), "saved", len(mapping), flush=True
                )
        for i, job in enumerate(as_completed(pending), 1):
            job.result()
            if i % 120 == 0 or i == len(pending):
                with lock:
                    save_map(mapping_path, mapping)
                if i % 480 == 0:
                    print("media complete", i, "/", len(pending), flush=True)
    save_map(mapping_path, mapping)
    (ROOT / "figure_status.json").write_text(
        json.dumps(
            {
                "referenced": len(all_urls),
                "cached": len(all_urls & mapping.keys()),
                "unavailable": sorted(all_urls - mapping.keys()),
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf8",
    )
    print("Final", len(mapping), "of", len(all_urls), "external image URLs")


if __name__ == "__main__":
    build()
