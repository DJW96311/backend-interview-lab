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


def render_document(d, text=None, figure_counts=None, outline=None):
    md = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    tokens = md.parse(body(d["id"]) if text is None else text)
    count = 0
    for i, token in enumerate(tokens):
        if token.type == "table_open":
            token.attrSet("tabindex", "0")
        if token.type == "heading_open":
            count += 1
            token.attrSet("id", f"s{count}")
            title = heading_text(tokens[i + 1])
            if outline is not None:
                outline.append((int(token.tag[1]), count, title))
            if i == 0 and token.tag == "h1" and title == d["title"]:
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
                    (
                        escape(part, quote=False)
                        if i % 2 == 0
                        else ("<br>" if part.lower().startswith("<br") else "")
                    )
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


def chapter_map(outline):
    if not outline:
        return '<p class="toc empty-map">这篇原文没有分节标题。<a href="#original-text">直接读正文 ↓</a></p>'
    roots = []
    parents = [(0, roots)]
    for level, number, title in outline:
        while parents[-1][0] >= level:
            parents.pop()
        children = []
        parents[-1][1].append((number, title or f"第 {number} 节", children))
        parents.append((level, children))

    def branches(nodes, open_single=False):
        rows = []
        for number, title, children in nodes:
            label = escape(title)
            url = f"#s{number}"
            if children:
                opened = " open" if open_single and len(nodes) == 1 else ""
                row = (
                    f"<details{opened}><summary>{label} <small>（{len(children)} 个子节）</small></summary>"
                    f'<a href="{url}" aria-label="阅读本节 · {escape(title, quote=True)}">阅读本节 ↓</a>'
                    + branches(children)
                    + "</details>"
                )
            else:
                row = f'<a href="{url}">{label}</a>'
            rows.append("<li>" + row + "</li>")
        return "<ul>" + "".join(rows) + "</ul>"

    return (
        f'<details class="toc chapter-map" open><summary>章节结构图 · {len(outline)} 个标题</summary>'
        '<nav class="chapter-tree" aria-label="原文章节">'
        + branches(roots, open_single=True)
        + "</nav></details>"
    )


CSS = """
.library-paper header strong { margin-inline-end: auto; }
.library-paper header a[aria-current] { background: var(--panel); padding-inline: 12px; border-inline-start: 3px solid var(--ink); }
.library-paper main { padding-block: 40px 88px; overflow-wrap: anywhere; }
.library-paper main > :is(h1,.meta,p) { max-width: 76ch; }
.library-paper main > h1 { margin: 0 0 12px; }
.library-paper .crumb,.library-paper .meta,.library-paper small,.reading-note { color: var(--muted); font-size: 13px; line-height: 1.5; }
.library-paper .crumb { margin: 0 0 12px; }
.library-paper .meta,.library-paper .rows small { font-family: var(--mono); font-variant-numeric: tabular-nums; }
.library-paper .crumb a,.library-paper .meta a,.library-paper .pager a,.library-paper .related-links a,.library-paper .toc a { display: inline-flex; align-items: center; min-height: 44px; }
.library-paper form { display: grid; align-items: end; grid-template-columns: repeat(3,minmax(0,1fr)) auto; gap: 12px 16px; padding: 20px; border: 1px solid var(--line); margin-block: 24px 16px; }
.library-paper label { display: grid; min-width: 0; gap: 4px; font-size: 13px; font-weight: 600; }
.library-paper form label:first-child { grid-column: 1/-1; }
.library-paper :is(input,select) { min-width: 0; max-width: 100%; width: 100%; }
.library-paper form button,.library-paper .floating-bookmark { color: var(--paper); background: var(--ink); border-color: var(--ink); }
.library-paper form button:enabled:hover,.library-paper .floating-bookmark:enabled:hover { color: var(--ink); background: var(--panel); }
.library-paper .toc { margin: 12px 0; border-block: 1px solid var(--line); }
.library-paper summary { min-height: 44px; padding-block: 10px; }
.library-paper .chapter-tree { max-block-size: 20rem; overflow-y: auto; margin-block: 0 12px; padding: 4px 8px 4px 2px; }
.chapter-tree ul { list-style: none; margin: 0; padding-inline-start: 12px; }
.chapter-tree li { position: relative; border-inline-start: 1px solid var(--line); padding-inline-start: clamp(10px,2vw,20px); }
.chapter-tree li::before { content: ""; position: absolute; top: 22px; inset-inline-start: 0; width: 8px; border-top: 1px solid var(--line); }
.chapter-tree li:last-child { border-color: transparent; }
.chapter-tree li:last-child::before { top: 0; height: 23px; border: 0; border-inline-start: 1px solid var(--line); border-bottom: 1px solid var(--line); inset-inline-start: -1px; }
.chapter-tree summary { font-weight: 600; }
.chapter-tree a { scroll-margin-block: 8px; }
.chapter-tree a[aria-current] { font-weight: 700; text-decoration-thickness: 3px; }
.library-paper .empty-map { color: var(--muted); }
.library-paper .reading-card { max-width: 55rem; margin-block: 20px; padding: 20px; border: 1px solid var(--line); }
.library-paper .card,.library-paper article { margin-top: var(--section-gap); }
.library-paper .rows { list-style: none; padding: 0; margin: 8px 0; }
.library-paper .rows li { padding: 12px 0; border-top: 1px solid var(--line); }
.library-paper .rows a { display: inline-block; min-height: 44px; padding-block: 8px; font: 500 20px/1.35 var(--font-ui); text-decoration: none; }
.library-paper .rows a:hover { text-decoration: underline; }
.library-paper .rows small { display: block; margin-block: 4px; }
.library-paper .rows p { margin-block: 8px 0; }
.library-paper .pager,.reading-buttons,.related-links { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; }
.library-paper .pager { margin-top: 20px; }
.library-paper article { width: min(100%,46rem); min-width: 0; font: 400 16px/1.55 var(--font-ui); }
.library-paper article :is(h1,h2,h3,h4) { margin: 32px 0 12px; scroll-margin-top: 16px; }
.library-paper article .repeated-title { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); margin: 0; }
.library-paper article img { max-width: 100%; height: auto; display: block; margin-block: 20px; }
.library-paper article pre { white-space: pre; overflow: auto; padding: 16px; background: var(--panel); border-inline-start: 2px solid var(--ink); }
.library-paper article code { font: 400 14px/1.45 var(--mono); }
.library-paper article blockquote { margin: 20px 0; padding-inline-start: 16px; border-inline-start: 3px solid var(--ink); color: var(--muted); font: 400 16px/1.55 var(--font-ui); }
.library-paper article blockquote p { margin: 0; }
.library-paper article table { display: block; width: max-content; max-width: 100%; overflow-x: auto; border-collapse: collapse; font-size: 14px; font-variant-numeric: tabular-nums; }
.library-paper article :is(th,td) { padding: 8px 12px; border: 1px solid var(--line); text-align: start; }
.library-paper article th { background: var(--panel); }
.library-paper hr { border: 0; border-top: 1px solid var(--line); margin: 24px 0; }
.library-paper .outside { font-size: 14px; }
.reading-buttons { margin-block: 12px; align-items: end; }
.reading-buttons label { flex: 1 1 192px; }
.reading-card p { margin-block: 8px; }
.reading-card .explanation:not(:empty) { border-inline-start: 2px solid var(--ink); padding: 8px 12px; margin-block: 16px; }
.reading-card .explanation :is(h3,p) { margin: 4px 0 12px; }
.reading-card .explanation small { display: block; margin-bottom: 12px; }
.library-paper .floating-bookmark { position: fixed; right: var(--gutter); bottom: max(12px,env(safe-area-inset-bottom)); z-index: 2; }
@media(max-width: 720px) {
  .library-paper main { padding-block-start: 24px; }
  .library-paper header strong { flex-basis: 100%; }
  .library-paper form { grid-template-columns: repeat(2,minmax(0,1fr)); }
}
@media(max-width: 480px) {
  .library-paper form { grid-template-columns: minmax(0,1fr); padding: 16px; }
  .library-paper .reading-card { padding: 16px; }
  .reading-buttons label { flex-basis: 100%; }
}
"""


def page(title, body_html, script=False, *, at_index=False):
    scripts = '<script defer src="/reading-tools.js"></script>' if script else ""
    search_link = (
        '<a href="/library" aria-current="page">当前 · 资料检索</a>'
        if at_index
        else '<a href="/library">资料检索</a>'
    )
    return HTMLResponse(
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f5f3ea"><title>'
        + escape(title)
        + ' · 栈间</title><link rel="stylesheet" href="/paper.css"><style>'
        + CSS
        + "</style>"
        + scripts
        + '</head><body class="library-paper"><header class="paper-top"><nav class="paper-column paper-nav" aria-label="学习导航"><strong>栈间 / 本地资料库</strong><a href="/">学习台</a><a href="/coverage">原文通读</a>'
        + search_link
        + '</nav></header><main class="paper-column">'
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
        + "</ul>"
        + ("" if hits else "<p>没有匹配的原文。可以更换关键词或调整筛选条件。</p>")
        + '<nav class="pager" aria-label="检索结果翻页">'
        + prev_next
        + "</nav></section>",
        at_index=True,
    )


@router.get("/library/doc/{doc_id}", include_in_schema=False)
def document(doc_id: str):
    d = catalog()[1].get(doc_id)
    if not d:
        raise HTTPException(404, "找不到资料")
    message = "Markdown 原文"
    if d["adapted"]:
        message = "防御性主题整理"
    elif d.get("local_navigation"):
        message = "本地章节导航"
    elif d["path"].endswith(".ipynb"):
        message = "Notebook 阅读版，展示文字与代码单元"
    figures = {}
    outline = []
    article = render_document(d, figure_counts=figures, outline=outline)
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
        + chapter_map(outline)
        + '<div id="reading-controls"></div><article id="original-text">'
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
    outline = []
    article = render_document(original, text, outline=outline)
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
        + '">GitHub 固定版本</a></p>'
        + chapter_map(outline)
        + '<article id="original-text">'
        + article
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
