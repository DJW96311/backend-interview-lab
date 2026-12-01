"""Cache figures already embedded in the pinned GitHub document views."""

import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.client import HTTPException as HTTPTransportError
from pathlib import Path
from threading import Lock
from urllib.parse import quote, unquote, urlsplit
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


def representative_urls(labels):
    """Spread offline diagrams across long interview collections."""
    promotion = re.compile(
        r"封面|星球|二维码|优惠|\.pdf|logo|badge|shield|avatar", re.IGNORECASE
    )
    urls = [src for src, label in labels.items() if not promotion.search(label + src)]
    urls = urls or list(labels)
    count = min(len(urls), min(12, max(2, round(len(urls) ** 0.5))))
    if len(urls) <= count:
        return urls
    return [urls[round(i * (len(urls) - 1) / (count - 1))] for i in range(count)]


def build(chinese=False, all_images=False):
    from reference_catalog import doc_location

    destination = ROOT / "chinese" if chinese else ROOT
    docs = json.loads((destination / "manifest.json").read_text(encoding="utf-8-sig"))[
        "documents"
    ]
    media = destination / "media"
    media.mkdir(exist_ok=True)
    mapping_path = destination / "figures.json"
    mapping = (
        json.loads(mapping_path.read_text(encoding="utf8"))
        if mapping_path.exists()
        else {}
    )
    shared_media = ROOT / "media"
    shared = {}
    if chinese and (ROOT / "figures.json").is_file():
        shared = json.loads((ROOT / "figures.json").read_text(encoding="utf8"))
    mapping = {
        url: name
        for url, name in mapping.items()
        if (media / name).is_file() or (shared_media / name).is_file()
    }
    requested = {}
    repo_images = set()
    all_urls = set()
    by_repository = {}
    files = [(d, doc_location(d)) for d in docs]
    if not chinese:
        versions = json.loads(
            (ROOT / "course_versions.json").read_text(encoding="utf8")
        )
        files.extend((v, ROOT / "course_versions" / v["file"]) for v in versions)
    for doc, path in files:
        tokens = PARSER.parse(source_text(path)[1])
        labels = {
            unquote(n.attrGet("src")): n.content
            for t in tokens
            for n in t.children or ()
            if n.type == "image"
            and (n.attrGet("src") or "").startswith(("https://", "http://"))
        }
        urls = set(labels)
        all_urls.update(urls)
        if chinese:
            from library import mapped_target

            by_repository.setdefault(doc["repo"], set()).update(urls)
            repo_images.update(
                src
                for src in urls
                if (mapped_target(doc, src, image=True) or "").startswith(
                    "/library/asset-repo/"
                )
            )
            for src in urls & shared.keys():
                if (shared_media / shared[src]).is_file():
                    mapping[src] = shared[src]
        if urls:
            if (
                chinese
                and doc["repo"] == "itwanger/toBeBetterJavaer"
                and not all_images
            ):
                requested[doc["url"]] = set(representative_urls(labels))
            else:
                requested[doc["url"]] = urls
    selected = set().union(*requested.values())
    todo = selected - set(mapping) - repo_images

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
            with lock:
                if not (shared_media / name).is_file() and not (media / name).is_file():
                    (media / name).write_bytes(image)
                mapping[original] = name
        except (OSError, ValueError, HTTPTransportError):
            return

    queued = set()
    if chinese:
        # These sources publish raster diagrams on their own educational CDNs.
        # Never request arbitrary URLs from Markdown or code examples.
        hosts = {
            "cdn.paicoding.com",
            "cdn.tobebetterjavaer.com",
            "files.mdnice.com",
            "upload-images.jianshu.io",
            "img-blog.csdnimg.cn",
            "imgconvert.csdnimg.cn",
            "upload.wikimedia.org",
            "user-images.githubusercontent.com",
            "raw.githubusercontent.com",
            "cs-notes-1256109796.cos.ap-guangzhou.myqcloud.com",
        }
        direct = [
            src
            for src in todo
            if urlsplit(src).hostname in hosts
            and Path(urlsplit(src).path).suffix.lower()
            in {".png", ".jpeg", ".jpg", ".webp", ".gif", ".svg"}
        ]
        with ThreadPoolExecutor(max_workers=12) as workers:
            for _ in workers.map(
                one,
                (
                    (
                        src,
                        quote(
                            urlsplit(src)._replace(scheme="https").geturl(),
                            safe=":/?&=%+#",
                        ),
                    )
                    for src in direct
                ),
            ):
                pass
        save_map(mapping_path, mapping)
        todo -= set(mapping)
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
    available = set(mapping) | repo_images
    (destination / "figure_status.json").write_text(
        json.dumps(
            {
                "referenced": len(all_urls),
                "cached": len(all_urls & available),
                "available_inside_repository": len(repo_images),
                "repositories": {
                    repo: {"referenced": len(urls), "cached": len(urls & available)}
                    for repo, urls in by_repository.items()
                },
                "attempted_unavailable": sorted(selected - available),
                "unavailable": sorted(all_urls - available),
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf8",
    )
    print("Final", len(mapping), "of", len(all_urls), "external image URLs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--chinese",
        action="store_true",
        help="cache figures for the incremental Chinese collection",
    )
    parser.add_argument(
        "--all-images",
        action="store_true",
        help="include every external figure in the Chinese archives",
    )
    args = parser.parse_args()
    build(args.chinese, args.all_images)
