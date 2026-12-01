"""Offline, searchable reading room for the curriculum's pinned repositories."""

import json
import math
import posixpath
import re
from collections import Counter
from functools import lru_cache
from html import escape
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urlsplit

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from markdown_it import MarkdownIt

from archive_references import PICTURES
from reference_text import source_text

router = APIRouter()
ROOT = Path(__file__).resolve().parent / "references"
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"


@lru_cache
def catalog():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf8"))
    by_id = {row["id"]: row for row in manifest["documents"]}
    by_path = {(row["repo"], row["path"]): row for row in by_id.values()}
    return manifest, by_id, by_path


def location(d):
    return ROOT / "content" / d["repo"].split("/")[0] / d["path"]


@lru_cache(maxsize=2)
def loaded_figures(stamp):
    if not stamp:
        return {}
    return json.loads((ROOT / "figures.json").read_text(encoding="utf8"))


def media_map():
    path = ROOT / "figures.json"
    return loaded_figures(path.stat().st_mtime_ns if path.exists() else 0)


@lru_cache(maxsize=600)
def body(doc_id):
    return source_text(location(catalog()[1][doc_id]))[1]


@lru_cache(maxsize=600)
def searchable(doc_id):
    return body(doc_id).casefold()


def slug(text):
    return re.sub(r"[^\w\- ]", "", text.casefold()).replace(" ", "-")


@lru_cache(maxsize=600)
def anchors(doc_id):
    counts = Counter()
    result = {}
    for i, title in enumerate(catalog()[1][doc_id]["headings"], 1):
        base = slug(title)
        key = base if not counts[base] else f"{base}-{counts[base]}"
        counts[base] += 1
        result[key] = f"s{i}"
    return result


def doc_url(d, fragment=""):
    suffix = anchors(d["id"]).get(unquote(fragment).lower(), unquote(fragment))
    return "/library/doc/" + d["id"] + ("#" + quote(suffix) if suffix else "")


def mapped_target(d, raw, image=False):
    raw = raw.strip()
    try:
        u = urlsplit(raw)
    except ValueError:
        return None
    if u.scheme and u.scheme not in {"http", "https"}:
        return None
    absolute = bool(u.netloc)
    original_repo = d["repo"]
    repo = original_repo
    path = unquote(u.path)
    docs_site = u.hostname in {"javaguide.cn", "www.javaguide.cn"}
    if absolute and image:
        asset = media_map().get(unquote(raw))
        if asset and (ROOT / "media" / asset).is_file():
            return "/library/media/" + asset
    if absolute:
        if docs_site:
            repo = "Snailclimb/JavaGuide"
            path = "docs/" + path.lstrip("/")
        elif u.hostname == "github.com":
            match = re.match(r"^/([^/]+/[^/]+)/(?:blob|tree|raw)/[^/]+/(.+)", path)
            if not match:
                return raw if not image else None
            repo, path = match.groups()
        elif u.hostname == "raw.githubusercontent.com":
            match = re.match(r"^/([^/]+/[^/]+)/[^/]+/(.+)", path)
            if not match:
                return raw if not image else None
            repo, path = match.groups()
        else:
            return raw if not image else None
    elif not path:
        return doc_url(d, u.fragment) if not image else None
    elif not path.startswith("/"):
        path = posixpath.join(posixpath.dirname(d["path"]), path)
    else:
        path = path.lstrip("/")
    path = posixpath.normpath(path)
    if path.startswith(("../", "/")) or "\\" in path:
        return None
    _, _, by_path = catalog()
    candidates = [path]
    if not absolute:
        candidates += ["docs/" + path]
        if original_repo == "Snailclimb/JavaGuide":
            candidates += ["docs/.vuepress/public/" + path]
    for p in list(candidates):
        if p.endswith(".html"):
            candidates.append(p[:-5] + ".md")
        candidates.extend((p.rstrip("/") + "/README.md", p + ".md"))
    for p in candidates:
        dest = by_path.get((repo, p))
        if dest and not image:
            return doc_url(dest, u.fragment)
        if image and Path(p).suffix.lower() in PICTURES:
            source_name = repo.split("/")[0]
            if (ROOT / "content" / source_name / p).is_file():
                return f"/library/asset/{quote(source_name)}/{quote(p)}"
    if image:
        return None
    if absolute:
        return raw
    return (
        "https://github.com/"
        + repo
        + "/blob/"
        + d["url"].split("/blob/")[1].split("/")[0]
        + "/"
        + quote(path)
        + ("#" + quote(u.fragment) if u.fragment else "")
    )


def render_document(d, text=None):
    md = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    tokens = md.parse(body(d["id"]) if text is None else text)
    count = 0
    for token in tokens:
        if token.type == "heading_open":
            count += 1
            token.attrSet("id", f"s{count}")
        for child in token.children or ():
            if child.type == "link_open":
                href = mapped_target(d, child.attrGet("href") or "")
                child.attrSet("href", href or "#")
                if href and href.startswith(("https://", "http://")):
                    child.attrSet("rel", "noopener noreferrer")
            if child.type == "image":
                raw = child.attrGet("src") or ""
                local = mapped_target(d, raw, image=True)
                if local:
                    child.attrSet("src", local)
                    child.attrSet("loading", "lazy")
                else:
                    label = escape(child.content or "原文配图")
                    href = (
                        raw
                        if raw.startswith(("http://", "https://"))
                        else mapped_target(d, raw)
                    )
                    child.type = "html_inline"
                    child.content = (
                        f'<a class="outside" href="{escape(href, quote=True)}" rel="noopener noreferrer">{label}（外部配图）</a>'
                        if href
                        else label
                    )
    return md.renderer.render(tokens, md.options, {})


CSS = """
:root{font:16px/1.75 "Microsoft YaHei UI",system-ui,sans-serif;color:#21392e;background:#f5f7f2}*{box-sizing:border-box}body{margin:0}header{background:#1e3e32;color:white}header>div,main{max-width:1140px;margin:auto;padding:20px clamp(16px,4vw,46px)}header>div{display:flex;gap:24px;align-items:center;flex-wrap:wrap}header strong{font-size:19px;margin-right:auto}a{color:#326943;text-underline-offset:3px;overflow-wrap:anywhere}header a{color:#e4f0dd;text-decoration:none}h1,h2,h3{line-height:1.4;overflow-wrap:anywhere}h1{font-size:clamp(26px,4vw,40px);margin:20px 0 8px}p{overflow-wrap:anywhere}.meta,small{color:#516355}form,.card,.toc,article{background:white;border:1px solid #d6dfd4;border-radius:13px;padding:20px;margin:16px 0}form{display:flex;align-items:end;gap:12px;flex-wrap:wrap}label{display:grid;font-size:14px;gap:4px;flex:1 1 120px}input,select,button{font:inherit;min-width:0;width:100%;border:1px solid #a8bba9;border-radius:6px;padding:8px;background:#fff}button{width:auto;cursor:pointer;background:#284c37;color:white;border-color:#284c37}.rows{list-style:none;padding:0}.rows li{padding:14px 0;border-top:1px solid #d8e0d7}.rows a{font-size:18px;font-weight:650}.rows small{display:block}.rows p{margin:4px 0}.pager{display:flex;gap:20px;align-items:center;flex-wrap:wrap}article{font-size:16px;line-height:1.9;overflow-wrap:anywhere;padding:clamp(18px,4vw,40px)}article img{max-width:100%;height:auto;display:block}article pre{background:#f0f4ec;padding:14px;border-radius:8px;max-width:100%;overflow:auto}article code{font-family:Consolas,monospace}article blockquote{border-left:3px solid #7b9c74;margin:12px 0;padding-left:14px;color:#435b48}article table{display:block;overflow:auto;border-collapse:collapse}td,th{border:1px solid #ccd8c9;padding:6px 12px}th{background:#e8efdf}.toc summary{cursor:pointer;font-weight:650}.toc ul{max-height:280px;overflow:auto}.outside{font-size:14px}.eyebrow{font-size:13px;color:#627363}.crumb{margin-top:12px}label,details,main,article,.card{min-width:0}.rows li,.meta,.crumb{overflow-wrap:anywhere}select{max-width:100%}@media(max-width:600px){form{display:grid;grid-template-columns:minmax(0,1fr)}form>button{justify-self:start}header>div{gap:7px 14px}.rows small{word-break:break-word}article pre code{white-space:pre-wrap;overflow-wrap:anywhere}article table{max-width:100%}}details{overflow-wrap:anywhere}mark{background:#daecc5}
"""


def page(title, body_html, script=False):
    scripts = '<script defer src="/reading-tools.js"></script>' if script else ""
    return HTMLResponse(
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
        + escape(title)
        + " · 栈间</title><style>"
        + CSS
        + "</style>"
        + scripts
        + '</head><body><header><div><strong>栈间 · 本地资料库</strong><a href="/">学习台</a><a href="/coverage">覆盖与阅读进度</a><a href="/library">资料检索</a></div></header><main>'
        + body_html
        + "</main></body></html>",
        headers={"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff"},
    )


def select(name, label, values, selected):
    options = '<option value="">全部</option>' + "".join(
        f'<option value="{escape(v, quote=True)}"'
        + (" selected" if v == selected else "")
        + ">"
        + escape(v)
        + "</option>"
        for v in sorted(values)
    )
    return f'<label>{label}<select name="{name}">{options}</select></label>'


@router.get("/library", include_in_schema=False)
def library(
    q: str = Query("", max_length=160),
    repo: str = "",
    category: str = "",
    p: int = Query(1, ge=1),
):
    store, docs, _ = catalog()
    terms = q.casefold().split()
    hits = []
    for d in docs.values():
        if (repo and repo != d["repo"]) or (category and category != d["category"]):
            continue
        label = (d["title"] + " " + d["path"] + " " + d["category"]).casefold()
        if terms and not all(w in label or w in searchable(d["id"]) for w in terms):
            continue
        hits.append((sum(w in label for w in terms), d))
    hits.sort(key=lambda pair: (-pair[0], pair[1]["repo"], pair[1]["path"]))
    limit = 32
    pages = max(1, math.ceil(len(hits) / limit))
    p = min(p, pages)
    listing = []
    for _, d in hits[(p - 1) * limit : p * limit]:
        snippet = ""
        if terms:
            content = body(d["id"])
            pos = searchable(d["id"]).find(terms[0])
            if pos >= 0:
                start = max(0, pos - 30)
                snippet = (
                    "<p>"
                    + escape(" ".join(content[start : start + 130].split()))
                    + "</p>"
                )
        listing.append(
            '<li><a href="'
            + doc_url(d)
            + '">'
            + escape(d["title"])
            + "</a><small>"
            + escape(d["category"] + " · " + d["repo"] + " / " + d["path"])
            + "</small>"
            + snippet
            + "</li>"
        )
    prev_next = "".join(
        f'<a href="/library?{escape(urlencode({"q": q, "repo": repo, "category": category, "p": i}))}">{label}</a>'
        for i, label in ((p - 1, "← 上一页"), (p + 1, "下一页 →"))
        if 1 <= i <= pages
    )
    form = (
        '<form action="/library"><label>在标题、路径和正文中搜索<input type="search" name="q" maxlength="160" value="'
        + escape(q, quote=True)
        + '" placeholder="例如 MVCC、epoll、decorator"></label>'
        + select("repo", "仓库", [r["repo"] for r in store["repos"]], repo)
        + select("category", "主题", {d["category"] for d in docs.values()}, category)
        + "<button>查询</button></form>"
    )
    repos = "".join(
        "<li>"
        + escape(r["repo"] + " · 仓库提交 " + r["date"] + " · " + r["sha"][:12])
        + "</li>"
        for r in store["repos"]
    )
    return page(
        "资料检索",
        f"<h1>资料检索</h1><p>已归档 {len(docs)} 份 Markdown 与 Notebook 教材，可按仓库、主题或关键词阅读。仓库快照日期与单篇修改日期请见覆盖页。</p>"
        + form
        + '<details class="toc"><summary>来源版本</summary><ul>'
        + repos
        + '</ul></details><section class="card"><p class="meta">'
        + f'找到 {len(hits)} 篇 · 第 {p} / {pages} 页</p><ul class="rows">'
        + "".join(listing)
        + '</ul><nav class="pager">'
        + prev_next
        + "</nav></section>",
    )


@router.get("/library/doc/{doc_id}", include_in_schema=False)
def document(doc_id: str):
    d = catalog()[1].get(doc_id)
    if not d:
        raise HTTPException(404, "找不到资料")
    toc = "".join(
        f'<li><a href="#s{i}">{escape(title)}</a></li>'
        for i, title in enumerate(d["headings"], 1)
    )
    message = (
        "防御性主题整理"
        if d["adapted"]
        else (
            "Notebook 阅读版，展示文字与代码单元"
            if d["path"].endswith(".ipynb")
            else "Markdown 原文"
        )
    )
    return page(
        d["title"],
        '<p class="crumb"><a href="/library">← 返回资料索引</a></p><h1>'
        + escape(d["title"])
        + '</h1><p class="meta">'
        + escape(message + " · " + d["repo"] + " / " + d["path"])
        + ' · <a href="'
        + escape(d["url"])
        + '">GitHub 固定版本</a> · <a href="/library/text/'
        + d["id"]
        + '">本地文件全文</a></p>'
        + (
            '<details class="toc"><summary>本文目录（'
            + str(len(d["headings"]))
            + "）</summary><ul>"
            + toc
            + "</ul></details>"
            if toc
            else ""
        )
        + '<div id="reading-controls"></div><article>'
        + render_document(d)
        + "</article>",
        True,
    )


@router.get("/library/asset/{owner}/{file_path:path}", include_in_schema=False)
def asset(owner: str, file_path: str):
    owners = {r["repo"].split("/")[0] for r in catalog()[0]["repos"]}
    base = (ROOT / "content" / owner).resolve()
    p = (base / file_path).resolve()
    if (
        owner not in owners
        or not p.is_relative_to(base)
        or p.suffix.lower() not in PICTURES
        or not p.is_file()
    ):
        raise HTTPException(404)
    return FileResponse(
        p,
        headers={
            "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/library/media/{name}", include_in_schema=False)
def figure(name: str):
    if (
        not re.fullmatch(r"[a-f0-9]{64}\.(?:png|jpg|gif|webp|svg)", name)
        or not (ROOT / "media" / name).is_file()
    ):
        raise HTTPException(404)
    return FileResponse(
        ROOT / "media" / name,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'",
        },
    )


@lru_cache
def course_versions():
    return {
        row["id"]: row
        for row in json.loads(
            (ROOT / "course_versions.json").read_text(encoding="utf8")
        )
    }


@router.get("/library/source/{source_id}", include_in_schema=False)
def course_source(source_id: str):
    version = course_versions().get(source_id)
    if not version:
        raise HTTPException(404, "没有对应的课程引用版本")
    doc = catalog()[1][version["doc_id"]]
    original = {**doc, "url": version["url"], "headings": version["headings"]}
    text = source_text(ROOT / "course_versions" / version["file"])[1]
    toc = "".join(
        f'<li><a href="#s{i}">{escape(h)}</a></li>'
        for i, h in enumerate(version["headings"], 1)
    )
    return page(
        version["title"],
        '<p class="crumb"><a href="/library">← 返回资料检索</a></p><h1>'
        + escape(version["title"])
        + '</h1><p class="meta">课程引用版本 · 文件提交日期 '
        + escape(version["date"])
        + " · "
        + escape(version["repo"] + " / " + version["path"])
        + '</p><p><a href="'
        + doc_url(doc)
        + '">同一文件的资料库快照</a>　<a href="'
        + escape(version["url"])
        + '">GitHub 固定版本</a></p><details class="toc"><summary>本版本目录</summary><ul>'
        + toc
        + "</ul></details><article>"
        + render_document(original, text)
        + "</article>",
    )


@router.get("/library/text/{doc_id}", include_in_schema=False)
def plain_document(doc_id: str):
    d = catalog()[1].get(doc_id)
    if not d:
        raise HTTPException(404)
    return FileResponse(
        location(d),
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )
