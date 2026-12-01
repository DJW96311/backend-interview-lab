"""Convert archived Markdown and notebook text for a local, non-executing reader."""

import json
import re
from html import unescape
from pathlib import Path

from markdown_it import MarkdownIt

PARSER = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
IMAGE_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
ATTR = re.compile(r"\b(src|alt)\s*=\s*([\"'])(.*?)\2", re.IGNORECASE | re.DOTALL)


def source_text(path: Path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".ipynb":
        blocks = []
        for cell in json.loads(text).get("cells", []):
            body = "".join(cell.get("source", []))
            if cell.get("cell_type") == "code":
                blocks.append("\n```python\n" + body + "\n```\n")
            else:
                blocks.append(body)
        text = "\n\n".join(blocks)
    front = ""
    if text.startswith("---\n"):
        front, sep, body = text[4:].partition("\n---\n")
        if sep:
            text = body
        else:
            front = ""

    def image_markdown(match):
        attrs = {k.lower(): unescape(v) for k, _, v in ATTR.findall(match[0])}
        src = attrs.get("src", "").replace(">", "%3E")
        alt = attrs.get("alt", "原文配图").replace("]", "")
        return f"![{alt}](<{src}>)" if src else ""

    text = IMAGE_TAG.sub(image_markdown, text)
    return front, text


def heading_text(inline):
    if inline.children:
        return "".join(
            t.content
            for t in inline.children
            if t.type in {"text", "code_inline", "image"}
        )
    return inline.content


def inspect_source(path: Path):
    front, text = source_text(path)
    tokens = PARSER.parse(text)
    headings = [
        heading_text(tokens[i + 1])
        for i, t in enumerate(tokens)
        if t.type == "heading_open"
    ]
    match = re.search(r"^title:\s*(.+?)\s*$", front, re.MULTILINE)
    title = (
        match[1].strip("'\"")
        if match
        else next(
            (
                heading_text(tokens[i + 1])
                for i, t in enumerate(tokens)
                if t.type == "heading_open" and t.tag == "h1"
            ),
            "",
        )
    )
    return title or (headings[0] if headings else path.stem.replace("_", " ")), headings
