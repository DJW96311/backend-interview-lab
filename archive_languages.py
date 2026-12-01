"""Identify the main prose language of archived study documents, excluding code."""

import json
import re
from collections import Counter

from reference_catalog import REFERENCES, combined_manifest, doc_location
from reference_text import PARSER, source_text


def prose(path):
    if path.suffix.lower() not in {".md", ".markdown", ".mdx", ".ipynb", ".rst"}:
        return path.read_text(encoding="utf-8-sig")
    _, raw = source_text(path)
    # Generated reading links belong to the local interface, not the source author.
    raw = raw.partition("<!-- backend-studio-navigation -->")[0]
    if re.fullmatch(r"---\n(?:[\w-]+:[^\n]*\n)+---\s*", raw):
        return ""  # Hugo front matter can end at EOF with no prose or final newline.
    return "\n".join(
        child.content
        for t in PARSER.parse(raw)
        if t.type == "inline"
        for child in t.children or []
        if child.type == "text"
    )


def classify(text):
    text = re.sub(r"https?://\S+|<[^>]+>", " ", text)
    han = len(re.findall(r"[\u3400-\u9fff]", text))
    kana = len(re.findall(r"[\u3040-\u30ff]", text))
    if kana >= 12 and kana * 4 > han:
        return "ja"
    english = len(
        re.findall(
            r"\b(?:the|a|an|of|to|in|is|are|you|for|that|with|on|it|and|this|your|or|be|as|can|we)\b",
            text,
            re.IGNORECASE,
        )
    )
    # Compare Han characters and English function words; technical API names count toward neither.
    if han >= 10 and han >= 4 * english:
        return "zh"
    if english >= 3 and 2 * english >= han:
        return "en"
    return "mixed"


def build():
    labels = {}
    counts = {}
    for doc in combined_manifest()["documents"]:
        result = classify(prose(doc_location(doc)))
        labels[doc["id"]] = result
        counts.setdefault(doc["repo"], Counter())[result] += 1
    path = REFERENCES / "languages.json"
    path.write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")
    for repo, count in counts.items():
        print(repo, dict(count))
    return labels


if __name__ == "__main__":
    build()
