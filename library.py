"""Offline, searchable reading room for the curriculum's pinned repositories."""

import json
import math
import posixpath
import re
from collections import Counter
from functools import cache, lru_cache
from html import escape
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urlsplit

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from markdown_it import MarkdownIt

from archive_references import PICTURES
from reference_catalog import combined_manifest, doc_location, doc_root
from reference_text import heading_text, source_text

router = APIRouter()
ROOT = Path(__file__).resolve().parent / "references"
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
LAYOUT_MARKUP = re.compile(
    r'(<br\s*/?>|<div\s+(?:align="center"|style="text-align: center; margin: 20px 0;")\s*>|'
    r"</div>|<!--\s*GFM-TOC\s*-->)",
    re.IGNORECASE,
)


@lru_cache
def catalog():
    manifest = combined_manifest()
    by_id = {row["id"]: row for row in manifest["documents"]}
    by_path = {(row["repo"], row["path"]): row for row in by_id.values()}
    return manifest, by_id, by_path


def location(d):
    return doc_location(d)


@lru_cache(maxsize=4)
def loaded_figures(path, stamp):
    if not stamp:
        return {}
    return json.loads(path.read_text(encoding="utf8"))


def media_map(base=ROOT):
    path = base / "figures.json"
    return loaded_figures(path, path.stat().st_mtime_ns if path.exists() else 0)


@lru_cache(maxsize=128)
def body(doc_id):
    doc = catalog()[1][doc_id]
    text = source_text(location(doc))[1]
    if doc.get("local_navigation"):
        text = text.replace("<!-- backend-studio-navigation -->", "")
    return text


@cache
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


@lru_cache
def repo_names():
    return {r["repo"].casefold(): r["repo"] for r in catalog()[0]["repos"]}


def local_picture(repo, path):
    if repo not in repo_names().values() or Path(path).suffix.lower() not in PICTURES:
        return None
    base = doc_root(repo).resolve()
    candidate = (base / path).resolve()
    if not candidate.is_relative_to(base) or not candidate.is_file():
        return None
    return candidate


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
    if absolute and image:
        for directory in (ROOT, ROOT / "chinese"):
            asset = media_map(directory).get(unquote(raw))
            if asset and any(
                (base / "media" / asset).is_file() for base in (directory, ROOT)
            ):
                return "/library/media/" + asset
    if absolute:
        if u.hostname in {"javaguide.cn", "www.javaguide.cn"}:
            repo = "Snailclimb/JavaGuide"
            path = "docs/" + path.lstrip("/")
        elif u.hostname in {
            "javabetter.cn",
            "www.javabetter.cn",
            "tobebetterjavaer.com",
        }:
            repo = "itwanger/toBeBetterJavaer"
            path = "docs/src/" + path.lstrip("/") if path.strip("/") else "README.md"
        elif u.hostname == "interview.huihut.com" and not path.strip("/"):
            repo, path = "huihut/interview", "README.md"
        elif u.hostname in {"github.com", "gitee.com"}:
            match = re.match(
                r"^/([^/]+/[^/]+)/(?:blob|tree|raw)/(?:refs/heads/)?[^/]+/(.+)", path
            )
            if not match:
                return raw if not image else None
            repo, path = match.groups()
        elif u.hostname == "raw.githubusercontent.com":
            match = re.match(r"^/([^/]+/[^/]+)/(?:refs/heads/)?[^/]+/(.+)", path)
            if not match:
                return raw if not image else None
            repo, path = match.groups()
        elif u.hostname in {
            "cdn.jsdelivr.net",
            "fastly.jsdelivr.net",
            "testingcf.jsdelivr.net",
        }:
            match = re.match(r"^/gh/([^/]+/[^/@]+)(?:@[^/]+)?/(.+)", path)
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
    repo = repo_names().get(repo.casefold(), repo)
    candidates = [path]
    if not absolute:
        candidates += ["docs/" + path]
        if original_repo == "Snailclimb/JavaGuide":
            candidates += ["docs/.vuepress/public/" + path]
        if original_repo == "itwanger/toBeBetterJavaer" and u.path.startswith("/"):
            candidates.append("docs/src/" + path)
        if (
            original_repo == "golang-design/Go-Questions"
            and image
            and u.path.startswith("../assets/")
        ):
            # Hugo resolves these against the generated article directory.
            candidates.append(
                posixpath.join(
                    posixpath.dirname(d["path"]), "assets", unquote(u.path[10:])
                )
            )
    for p in list(candidates):
        if p.endswith(".html"):
            candidates.append(p[:-5] + ".md")
        candidates.extend((p.rstrip("/") + "/README.md", p + ".md"))
    for p in candidates:
        dest = by_path.get((repo, p))
        if dest and not image:
            return doc_url(dest, u.fragment)
        if image and local_picture(repo, p):
            return f"/library/asset-repo/{quote(repo)}/{quote(p)}"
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


def render_document(d, text=None, figure_counts=None):
    md = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    tokens = md.parse(body(d["id"]) if text is None else text)
    count = 0
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            count += 1
            token.attrSet("id", f"s{count}")
            if (
                i == 0
                and token.tag == "h1"
                and heading_text(tokens[i + 1]) == d["title"]
            ):
                token.attrSet("class", "repeated-title")
                token.attrSet("aria-hidden", "true")
        for child in token.children or ():
            if (
                child.type == "text"
                and d.get("storage_key")
                and LAYOUT_MARKUP.search(child.content)
            ):
                # These printed books wrap figures in decorative HTML. Keep
                # arbitrary source text escaped and literal code tokens intact.
                parts = LAYOUT_MARKUP.split(child.content)
                child.type = "html_inline"
                child.content = "".join(
                    escape(part, quote=False)
                    if i % 2 == 0
                    else ("<br>" if part.lower().startswith("<br") else "")
                    for i, part in enumerate(parts)
                )
            if child.type == "link_open":
                href = mapped_target(d, child.attrGet("href") or "")
                child.attrSet("href", href or "#")
                if href and href.startswith(("https://", "http://")):
                    child.attrSet("rel", "noopener noreferrer")
            if child.type == "image":
                raw = child.attrGet("src") or ""
                local = mapped_target(d, raw, image=True)
                if figure_counts is not None:
                    figure_counts[raw] = bool(local)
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
.library-paper { margin:0; background:#f7f6f3; color:#37352f; font:14px/1.6 ui-sans-serif,system-ui,"Segoe UI","PingFang SC",sans-serif }
.library-paper * { box-sizing:border-box }
.library-paper header { border-bottom:1px solid #e9e7e4 }
.library-paper header>nav,.library-paper main { width:min(708px,calc(100% - 48px)); margin-inline:auto }
.library-paper header>nav,.library-paper .pager,.reading-buttons,.related-links { display:flex; flex-wrap:wrap; align-items:center; gap:8px }
.library-paper header>nav { min-height:56px; padding:8px 0 }
.library-paper header strong { margin-right:auto; font-weight:600 }
.library-paper main { padding:48px 0 96px; overflow-wrap:anywhere }
.library-paper a { color:#2eaadc; text-underline-offset:3px; overflow-wrap:anywhere }
.library-paper header a,.library-paper .pager a,.library-paper button { border:0; border-radius:4px; padding:4px 8px; background:transparent; color:inherit; font-weight:500; text-decoration:none; cursor:pointer }
.library-paper header a:hover,.library-paper .pager a:hover,.library-paper button:hover,.library-paper .rows li:hover,.library-paper summary:hover { background:#efedea }
.library-paper button:disabled { cursor:wait; opacity:.6 }
.library-paper :is(a,button,summary,select):focus-visible { outline:2px solid currentColor; outline-offset:2px }
.library-paper h1,.library-paper h2,.library-paper h3 { font-weight:600; line-height:1.3; scroll-margin-top:24px }
.library-paper h1 { margin:0 0 12px; font-size:32px; line-height:1.2; letter-spacing:-.01em }
.library-paper h2 { font-size:24px }
.library-paper h3 { font-size:20px }
.library-paper .crumb,.library-paper .meta,.library-paper small,.reading-note { color:#66635c; font-size:12px }
.library-paper .crumb { margin:0 0 24px }
.library-paper form { display:flex; flex-wrap:wrap; align-items:end; gap:12px; margin:24px 0 }
.library-paper label { display:grid; flex:1 1 130px; min-width:0; gap:4px; font-size:12px }
.library-paper label:first-child { flex-basis:100% }
.library-paper :is(input,select,button) { font-family:inherit; font-size:14px; line-height:1.6; color:inherit }
.library-paper :is(input,select) { min-width:0; max-width:100%; border:0; border-bottom:1px solid #e9e7e4; border-radius:0; padding:4px 8px; background:transparent }
.library-paper :is(input,select):focus-visible { outline:0; border-bottom-color:#37352f }
.library-paper .toc,.library-paper .reading-card { padding:12px 16px; background:#efedea; border-radius:4px; margin:16px 0 }
.library-paper details summary { cursor:pointer; font-weight:500; border-radius:4px }
.library-paper .toc ul { max-height:280px; overflow:auto; margin-bottom:0 }
.library-paper .card,.library-paper article { margin:48px 0 0 }
.library-paper .rows { padding:0; list-style:none }
.library-paper .rows li { padding:8px; border-top:1px solid #e9e7e4; border-radius:4px }
.library-paper .rows a { font-size:16px; font-weight:500 }
.library-paper .rows small { display:block }
.library-paper .rows p { margin:4px 0 }
.library-paper .pager { margin-top:24px }
.library-paper article { font-size:16px; line-height:1.6; min-width:0 }
.library-paper article :is(h1,h2,h3) { margin:32px 0 12px }
.library-paper article .repeated-title { width:1px; height:1px; overflow:hidden; clip-path:inset(50%); margin:0 }
.library-paper article img { max-width:100%; height:auto; display:block; margin:16px 0; border-radius:4px }
.library-paper article pre { overflow:auto; padding:12px 16px; background:#efedea; border-radius:4px; max-width:100% }
.library-paper article code { font-family:ui-monospace,Consolas,monospace; font-size:.9em }
.library-paper article blockquote { border-left:2px solid #e9e7e4; padding-left:16px; margin-inline:0 }
.library-paper article table { display:block; max-width:100%; overflow-x:auto; border-collapse:collapse }
.library-paper article :is(th,td) { padding:6px 12px; border:1px solid #e9e7e4; text-align:left }
.library-paper article th { background:#efedea }
.library-paper hr { border:0; border-top:1px solid #e9e7e4; margin:24px 0 }
.library-paper .outside { font-size:14px }
.reading-buttons { margin:8px 0 }
.reading-buttons select { flex:1 1 160px }
.reading-card summary,.reading-card p { margin:8px 0 }
.reading-card .explanation:not(:empty) { margin:12px 0; padding:12px 16px; background:#fff; border-radius:4px }
.reading-card .explanation :is(h3,p) { margin:4px 0 12px }
.reading-card .explanation small { display:block; margin-bottom:12px }
.library-paper .floating-bookmark { position:fixed; right:16px; bottom:12px; z-index:2; background:#f7f6f3; border:1px solid #e9e7e4; padding:6px 12px }
@media (max-width:600px) {
  .library-paper main { padding-top:32px }
  .library-paper header>nav { gap:4px }
  .library-paper header strong { flex-basis:100% }
  .library-paper header a { padding-inline:4px }
  .library-paper .reading-buttons select { flex-basis:100% }
  .library-paper .floating-bookmark { bottom:max(8px,env(safe-area-inset-bottom)); right:8px }
}
"""


def page(title, body_html, script=False):
    scripts = '<script defer src="/reading-tools.js"></script>' if script else ""
    return HTMLResponse(
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
        + escape(title)
        + " · 栈间</title><style>"
        + CSS
        + '</style><link rel="stylesheet" href="/paper.css">'
        + scripts
        + '</head><body class="library-paper"><header><nav aria-label="学习导航"><strong>栈间 · 本地资料库</strong><a href="/">学习台</a><a href="/coverage">覆盖与阅读进度</a><a href="/library">资料检索</a></nav></header><main>'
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
    collection: str = "",
    p: int = Query(1, ge=1),
):
    store, docs, _ = catalog()
    terms = q.casefold().split()
    hits = []
    for d in docs.values():
        if collection == "中文社区增补" and not d.get("storage_key"):
            continue
        if collection == "原始归档" and d.get("storage_key"):
            continue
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
        f'<a href="/library?{escape(urlencode({"q": q, "repo": repo, "category": category, "collection": collection, "p": i}))}">{label}</a>'
        for i, label in ((p - 1, "← 上一页"), (p + 1, "下一页 →"))
        if 1 <= i <= pages
    )
    form = (
        '<form action="/library"><label>在标题、路径和正文中搜索<input type="search" name="q" maxlength="160" value="'
        + escape(q, quote=True)
        + '" placeholder="例如 MVCC、epoll、decorator"></label>'
        + select("repo", "仓库", [r["repo"] for r in store["repos"]], repo)
        + select("collection", "归档批次", {"中文社区增补", "原始归档"}, collection)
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
    message = "Markdown 原文"
    if d["adapted"]:
        message = "防御性主题整理"
    elif d.get("local_navigation"):
        message = "本地章节导航"
    elif d["path"].endswith(".ipynb"):
        message = "Notebook 阅读版，展示文字与代码单元"
    figures = {}
    article = render_document(d, figure_counts=figures)
    image_note = ""
    if figures:
        local = sum(figures.values())
        external = len(figures) - local
        image_note = f'<p class="meta">配图 · {local} 张可离线查看'
        if external:
            image_note += f"，{external} 张提供原图链接"
        image_note += "。</p>"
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
        + image_note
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
        + article
        + "</article>",
        True,
    )


@router.get("/library/asset/{owner}/{file_path:path}", include_in_schema=False)
def asset(owner: str, file_path: str):
    for r in catalog()[0]["repos"]:
        if not r.get("storage_key") and r["repo"].split("/")[0] == owner:
            return repo_asset(*r["repo"].split("/"), file_path)
    raise HTTPException(404)


@router.get(
    "/library/asset-repo/{owner}/{repo}/{file_path:path}", include_in_schema=False
)
def repo_asset(owner: str, repo: str, file_path: str):
    p = local_picture(owner + "/" + repo, file_path)
    if p is None:
        raise HTTPException(404)
    return image_file(p)


@router.get("/library/media/{name}", include_in_schema=False)
def figure(name: str):
    if re.fullmatch(r"[a-f0-9]{64}\.(?:png|jpg|gif|webp|svg)", name):
        for base in (ROOT, ROOT / "chinese"):
            path = base / "media" / name
            if path.is_file():
                return image_file(path)
    raise HTTPException(404)


def image_file(path):
    return FileResponse(
        path,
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
    original = {
        **doc,
        "title": version["title"],
        "url": version["url"],
        "headings": version["headings"],
    }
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
