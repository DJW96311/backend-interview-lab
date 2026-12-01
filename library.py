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
        if (
            token.type == "inline"
            and tokens[i - 1].type == "paragraph_open"
            and d["repo"] == "Snailclimb/JavaGuide"
            and re.fullmatch(r"<!--\s*@include: @[\w-]+\.snippet\.md\s*-->", token.content)
        ):
            # The upstream publisher expands these placeholders outside the article.
            tokens[i - 1].hidden = tokens[i + 1].hidden = True
            token.children = []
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
        f'<details class="toc chapter-map"><summary>章节目录 · {len(outline)} 个标题</summary>'
        '<nav class="chapter-tree" aria-label="原文章节">'
        + branches(roots, open_single=True)
        + "</nav></details>"
    )


CSS = """
.library-paper nav.paper-nav > a:first-child { margin-inline-end: auto; }
.library-paper main { padding-block: 36px 88px; overflow-wrap: anywhere; }
.library-paper h1,.library-paper h2,.library-paper h3 { margin: 0 0 8px; }
.library-paper main > h1 { max-width: 46rem; }
.library-paper .meta,.library-paper small,.reading-note { color: var(--muted); font-size: 14px; line-height: 1.6; }
.library-paper .meta { margin: 0; }
.library-paper .meta a,.library-paper .pager a,.library-paper .related-links a,.library-paper .toc a { display: inline-flex; align-items: center; min-height: 44px; }
.library-paper form,.library-paper .results,.library-paper .topic-list,.library-paper .reader-rail > details,.library-paper .reading-page { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; }
.library-paper form { margin: 18px 0; padding: 20px; }
.library-paper .search-row { display: flex; align-items: stretch; gap: 8px; }
.library-paper .search-row input { flex: 1; }
.library-paper label { display: grid; min-width: 0; gap: 4px; font-size: 14px; font-weight: 600; }
.library-paper :is(input,select) { min-width: 0; max-width: 100%; width: 100%; }
.library-paper form button,.library-paper .floating-bookmark { color: white; background: var(--accent); border-color: var(--accent); }
.library-paper form button:hover,.library-paper .floating-bookmark:hover { text-decoration: underline; }
.library-paper form details { margin-top: 4px; }
.library-paper .filters { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 12px; padding: 4px 0; }
.library-paper summary { min-height: 44px; padding-block: 10px; }
.library-paper .topic-list,.library-paper .results,.library-paper .reading-page { padding: 20px 24px; }
.library-paper .topics { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 8px 18px; }
.library-paper .topics a { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 44px; text-decoration: none; padding: 4px 0; border-bottom: 1px solid var(--line); }
.library-paper .topics a:hover span { text-decoration: underline; }
.library-paper .topics small { color: var(--teal); font-variant-numeric: tabular-nums; }
.library-paper .results { margin-top: 16px; }
.library-paper .results > summary { padding: 4px 0; align-content: center; font-size: 20px; font-weight: 600; }
.library-paper .rows { list-style: none; padding: 0; margin: 8px 0; }
.library-paper .rows li { padding: 8px 0 12px; border-top: 1px solid var(--line); }
.library-paper .rows a { display: inline-flex; align-items: center; min-height: 44px; font-size: 19px; font-weight: 600; text-decoration: none; }
.library-paper .rows a:hover { text-decoration: underline; }
.library-paper .rows small { display: block; }
.library-paper .rows p { margin: 6px 0 0; max-width: 78ch; }
.library-paper .pager,.reading-buttons,.related-links { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.library-paper .versions { padding-block: 8px; }
.library-paper .reader-layout { display: grid; grid-template-columns: minmax(0,2.45fr) minmax(16rem,1fr); gap: 20px; align-items: start; }
.library-paper .reading-page { grid-area: 1/1; padding: clamp(20px,2.5vw,36px); }
.library-paper .reader-rail { grid-area: 1/2; min-width: 0; }
.library-paper .reader-rail > details { margin: 0 0 10px; padding: 3px 14px; }
.library-paper .reader-rail > details > summary { font-weight: 600; }
.library-paper .reader-rail .meta a { display: inline; }
.library-paper .reader-rail .meta { margin: 4px 0 12px; }
.library-paper .chapter-tree { max-block-size: 58vh; overflow-y: auto; margin-block: 0 10px; padding-inline-end: 4px; }
.chapter-tree ul { list-style: none; margin: 0; padding-inline-start: 8px; }
.chapter-tree li { border-inline-start: 1px solid var(--line); padding-inline-start: 10px; }
.chapter-tree a[aria-current] { color: var(--accent); font-weight: 700; }
.library-paper .reading-card { min-width: 0; }
.library-paper .reading-card > strong { display: none; }
.reading-buttons { margin-block: 8px; }
.reading-buttons label { flex: 1 1 100%; }
.reading-card p { margin: 8px 0; }
.reading-card .explanation:not(:empty) { border-inline-start: 2px solid var(--teal); padding: 8px 12px; }
.reading-card .explanation small { display: block; }
.library-paper article { min-width: 0; font: 400 17px/1.82 var(--font-ui); }
.library-paper article :is(p,blockquote) { max-width: none; }
.library-paper article :is(h1,h2,h3,h4) { margin: 28px 0 10px; scroll-margin-top: 16px; line-height: 1.4; }
.library-paper article .repeated-title { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); margin: 0; }
.library-paper article img { max-width: 100%; height: auto; display: block; margin-block: 16px; }
.library-paper article pre { white-space: pre; overflow: auto; padding: 14px 18px; background: var(--panel); border-radius: 8px; }
.library-paper article code { font: 400 15px/1.55 var(--mono); }
.library-paper article blockquote { margin: 16px 0; padding-inline-start: 16px; border-inline-start: 3px solid var(--teal); color: var(--muted); }
.library-paper article blockquote p { margin: 0; }
.library-paper article table { display: block; width: max-content; max-width: 100%; overflow-x: auto; border-collapse: collapse; font-size: 15px; font-variant-numeric: tabular-nums; }
.library-paper article :is(th,td) { padding: 8px 12px; border: 1px solid var(--line); text-align: start; }
.library-paper article th { background: var(--panel); }
.library-paper hr { border: 0; border-top: 1px solid var(--line); margin: 20px 0; }
.library-paper .floating-bookmark { position: fixed; right: var(--gutter); bottom: max(12px,env(safe-area-inset-bottom)); z-index: 2; }
@media(max-width: 800px) {
  .library-paper main { padding-block-start: 20px; }
  .library-paper .reader-layout { display: flex; flex-direction: column; gap: 8px; }
  .library-paper .reader-rail,.library-paper .reading-page { width: 100%; }
  .library-paper .topics { grid-template-columns: repeat(2,minmax(0,1fr)); }
}
@media(max-width: 520px) {
  .library-paper .filters,.library-paper .topics { grid-template-columns: minmax(0,1fr); }
  .library-paper form,.library-paper .results,.library-paper .topic-list,.library-paper .reading-page { padding: 16px; }
}
"""


def page(title, body_html, script=False, *, at_index=False):
    scripts = '<script defer src="/reading-tools.js?v=studio2"></script>' if script else ""
    search_link = (
        '<a href="/library" aria-current="page">全文检索</a>'
        if at_index
        else '<a href="/library">全文检索</a>'
    )
    return HTMLResponse(
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f4f6fb"><title>'
        + escape(title)
        + ' · 栈间</title><link rel="stylesheet" href="/paper.css?v=studio2"><style>'
        + CSS
        + "</style>"
        + scripts
        + '</head><body class="library-paper"><header class="paper-top"><nav class="paper-column paper-nav" aria-label="学习导航"><a href="/"><strong>栈间</strong> / 学习台</a><a href="/coverage">原文通读</a>'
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
    p: int | None = Query(None, ge=1),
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
    browsing = bool(q or repo or category or collection or p)
    p = min(p or 1, pages)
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
    active_filters = " / ".join(escape(v) for v in (repo, collection, category) if v)
    form = (
        '<form action="/library"><div class="search-row"><input type="search" name="q" maxlength="160" aria-label="搜索标题、路径和正文" value="'
        + escape(q, quote=True)
        + '" placeholder="搜索标题、路径和正文，例如 MVCC"><button name="p" value="1">检索</button></div>'
        + "<details><summary>筛选条件"
        + (" · " + active_filters if active_filters else "")
        + '</summary><div class="filters">'
        + select("repo", "仓库", [r["repo"] for r in store["repos"]], repo)
        + select("collection", "归档批次", {"中文社区增补", "原始归档"}, collection)
        + select("category", "主题", {d["category"] for d in docs.values()}, category)
        + "</div></details></form>"
    )
    topics = ""
    if not browsing:
        counts = Counter(d["category"] for d in docs.values())
        links = "".join(
            f'<a href="/library?{urlencode({"category": title})}"><span>{escape(title)}</span><small>{count} 篇</small></a>'
            for title, count in counts.most_common(9)
        )
        topics = '<section class="topic-list"><h2>按主题浏览</h2><div class="topics">' + links + "</div></section>"
    repos = "".join(
        "<li>"
        + escape(r["repo"] + " · 仓库提交 " + r["date"] + " · " + r["sha"][:12])
        + "</li>"
        for r in store["repos"]
    )
    return page(
        "全文检索",
        '<h1>全文检索</h1>'
        + form
        + topics
        + ('<details class="results" open>' if browsing else '<details class="results">')
        + f'<summary>{"检索结果" if browsing else "浏览全部原文"} · {len(hits):,} 篇</summary>'
        + f'<p class="meta">第 {p} / {pages} 页</p><ul class="rows">'
        + "".join(listing)
        + "</ul>"
        + ("" if hits else "<p>没有匹配的原文。可以更换关键词或调整筛选条件。</p>")
        + '<nav class="pager" aria-label="检索结果翻页">'
        + prev_next
        + '</nav></details><details class="versions"><summary>归档来源与版本</summary><ul>'
        + repos
        + "</ul></details>",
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
        '<div class="reader-layout"><aside class="reader-rail" aria-label="原文工具">'
        + chapter_map(outline)
        + '<details><summary>书签与小节讲解</summary><div id="reading-controls"></div></details>'
        + '<details><summary>来源与版本</summary><p class="meta">'
        + escape(message + " · " + d["repo"] + " / " + d["path"])
        + '</p><p><a href="'
        + escape(d["url"])
        + '">GitHub 固定版本</a> · <a href="/library/text/'
        + d["id"]
        + '">本地文件全文</a></p>'
        + image_note
        + '</details></aside><div class="reading-page"><h1>'
        + escape(d["title"])
        + '</h1><article id="original-text">'
        + article
        + "</article></div></div>",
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
        '<div class="reader-layout"><aside class="reader-rail" aria-label="原文工具">'
        + chapter_map(outline)
        + '<details><summary>课程引用版本</summary><p class="meta">文件提交日期 '
        + escape(version["date"])
        + " · "
        + escape(version["repo"] + " / " + version["path"])
        + '</p><p><a href="'
        + doc_url(doc)
        + '">资料库快照</a> · <a href="'
        + escape(version["url"])
        + '">GitHub 固定版本</a></p></details></aside><div class="reading-page"><h1>'
        + escape(version["title"])
        + '</h1><article id="original-text">'
        + article
        + "</article></div></div>",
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
