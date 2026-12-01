"""Rebuild course navigation trees with the pinned Archify 3.3.0 distribution."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from app import catalog

SVG = "http://www.w3.org/2000/svg"
NS = {"s": SVG}
ET.register_namespace("", SVG)

# Each boundary is the last stable lesson ID of a contiguous syllabus section.
# Adding lessons is safe within a section. Moving a boundary needs author review.
SUBTOPICS = {
    "app-python": [("值与容器", "02"), ("函数与迭代", "06"), ("程序边界", "10")],
    "app-objects": [
        ("属性与继承", "03"),
        ("接口与组合", "05"),
        ("对象行为与寿命", "07"),
    ],
    "app-algorithms": [
        ("成本与线性结构", "03"),
        ("区间、栈与树", "06"),
        ("遍历与算法选择", "10"),
    ],
    "infra-os": [("进程与同步", "06"), ("虚拟内存", "09"), ("文件与 I/O", "14")],
    "infra-net": [("寻址与解析", "04"), ("传输与连接", "09"), ("安全与应用协议", "14")],
    "app-httpapi": [("资源与契约", "04"), ("身份与浏览器", "07"), ("更新与传输", "10")],
    "infra-sql": [
        ("模型与查询", "04"),
        ("执行与索引", "08"),
        ("事务与并发", "13"),
        ("复制与恢复", "16"),
    ],
    "infra-cache": [
        ("结构与内存", "04"),
        ("恢复与集群", "08"),
        ("热点与缓存", "11"),
        ("文档与搜索", "14"),
    ],
    "infra-mq": [("交付基础", "02"), ("中间件语义", "06"), ("重试与重放", "08")],
    "app-quality": [("测试设计", "03"), ("观测与容量", "05"), ("发布与协作", "09")],
    "infra-dist": [("一致性与协调", "05"), ("分片与写入", "09"), ("治理与容灾", "13")],
    "app-services": [("边界与通信", "04"), ("业务设计题", "08")],
    "app-agent": [("模型与检索", "04"), ("执行与上线", "08")],
}
DOMAIN_GROUPS = [
    ("程序基础", ["language", "runtime"]),
    ("请求与数据", ["web", "database", "delivery"]),
    ("运行与设计", ["reliability", "design"]),
]


def make_tree(key, title, nodes, direction):
    return {
        "schema_version": 1,
        "diagram_type": "tree",
        "meta": {
            "title": title,
            "output": key + ".html",
            "locale": "zh-CN",
            "quality_profile": "showcase",
            "feedback_links": False,
            "legend": {"mode": "hidden"},
        },
        "layout": {
            "direction": direction,
            "nodeW": 136,
            "nodeMaxW": 216,
            "gapX": 24,
            "gapY": 32,
        },
        "nodes": nodes,
    }


def diagrams():
    domains = json.loads((HERE / "domains.json").read_text(encoding="utf-8-sig"))
    modules = {m["id"]: m for m in catalog()[0]["modules"]}
    expected = [key for domain in domains for key in domain["modules"]]
    if set(expected) != set(modules) or len(set(expected)) != len(expected):
        raise ValueError("Domain membership must cover each module exactly once")
    by_id = {d["id"]: d for d in domains}
    if sorted(x for _, group in DOMAIN_GROUPS for x in group) != sorted(by_id):
        raise ValueError("Update the overview grouping to match domains.json")
    nodes = [{"id": "overview", "label": "后端实习知识地图"}]
    for n, (label, children) in enumerate(DOMAIN_GROUPS, 1):
        parent = f"group-{n}"
        nodes.append({"id": parent, "parent": "overview", "label": label})
        for key in children:
            domain = by_id[key]
            nodes.append(
                {
                    "id": key,
                    "parent": parent,
                    "label": domain["title"],
                    "sublabel": f"{len(domain['modules'])} 个模块",
                }
            )
    yield "overview", make_tree("overview", "后端实习知识地图", nodes, "down"), set(
        by_id
    )
    for d in domains:
        key = d["id"]
        nodes = [{"id": key, "label": d["title"]}]
        for mid in d["modules"]:
            m = modules[mid]
            nodes.append(
                {
                    "id": mid,
                    "label": m["title"],
                    "parent": key,
                    "sublabel": f"{len(m['lessons'])} 节课",
                }
            )
        yield key, make_tree(key, d["title"], nodes, "right"), set(d["modules"])
    for m in modules.values():
        key = m["id"]
        nodes = [{"id": key, "label": m["title"]}]
        groups = SUBTOPICS.get(key, [])
        lesson_ids = [l["id"] for l in m["lessons"]]
        pos = 0
        groups = [(label, key + "-" + end) for label, end in groups]
        for g, (label, end) in enumerate(groups or [(None, lesson_ids[-1])], 1):
            stop = lesson_ids.index(end) + 1
            if stop <= pos:
                raise ValueError(f"{key}: unordered syllabus range {end}")
            parent = key
            if label:
                parent = f"group-{g}"
                nodes.append({"id": parent, "label": label, "parent": key})
            for i in range(pos, stop):
                lesson = m["lessons"][i]
                nodes.append(
                    {"id": lesson["id"], "parent": parent, "label": lesson["title"]}
                )
            pos = stop
        if pos != len(lesson_ids):
            raise ValueError(f"{key}: subtopics omit new lessons")
        yield key, make_tree(
            key, m["title"], nodes, "down" if groups else "right"
        ), set(lesson_ids)


def svg_tag(name):
    return f"{{{SVG}}}{name}"


MAP_STYLE = """
.atlas-map {background:#f6f8fc}
.atlas-edge {fill:none;stroke:#879ab3;stroke-width:1.45;stroke-linejoin:round}
.atlas-map text {font-family:Inter,"Microsoft YaHei","PingFang SC",system-ui,sans-serif;fill:#1d2a44}
.atlas-box {fill:#fff;stroke:#a5b4ce;stroke-width:1.25;rx:6px}
.atlas-branch .atlas-box {fill:#e6f3f2;stroke:#81aeac}
.atlas-root .atlas-box {fill:#404fa9;stroke:#3647aa}
.atlas-root text {fill:#fff}
.atlas-map .atlas-detail {fill:#52647a}
.atlas-link {cursor:pointer}
.atlas-link:hover .atlas-box,.atlas-link:focus-visible .atlas-box {fill:#edf0ff;stroke:#414db0;stroke-width:3}
.atlas-link:focus-visible {outline:none}
.atlas-link:focus-visible text {text-decoration:underline}
""".strip()


def compact_map(raw, spec, links, gates):
    """Keep the official renderer's coordinates, edges, labels and notices."""
    original = ET.parse(raw).getroot()
    key = spec["nodes"][0]["id"]
    root = ET.Element(
        svg_tag("svg"),
        {
            "class": "atlas-map",
            "role": "group",
            "lang": "zh-CN",
            "aria-labelledby": f"{key}-title {key}-desc",
            "data-renderer": "Archify 3.3.0",
            "data-html-gates": " ".join(gates),
        },
    )
    ET.SubElement(root, svg_tag("title"), {"id": f"{key}-title"}).text = spec["meta"][
        "title"
    ]
    ET.SubElement(root, svg_tag("desc"), {"id": f"{key}-desc"}).text = (
        "连线表示所属分类。使用 Tab 选择节点，按回车打开。"
    )
    notices = original.find("s:metadata", NS)
    if notices is None or not notices.text:
        raise ValueError(f"{key}: official license notices missing")
    ET.SubElement(root, svg_tag("metadata")).text = (
        notices.text
        + "\nDerived SVG: course navigation, study palette, original tree geometry.\n"
    )
    ET.SubElement(root, svg_tag("style")).text = MAP_STYLE
    for path in original.findall("s:path[@data-edge-from]", NS):
        ET.SubElement(
            root,
            svg_tag("path"),
            {
                "class": "atlas-edge",
                "aria-hidden": "true",
                **{k: path.attrib[k] for k in ("d", "data-edge-from", "data-edge-to")},
            },
        )
    nodes = {n["id"]: n for n in spec["nodes"]}
    bounds = []
    for group in original.findall("s:g[@data-node-id]", NS):
        node_id = group.attrib["data-node-id"]
        node = nodes[node_id]
        rect = next(
            r for r in group.findall("s:rect", NS) if r.get("data-animate") == "node"
        )
        kind = next(
            c[5:]
            for c in rect.attrib["class"].split()
            if c in ("tree-root", "tree-branch", "tree-leaf")
        )
        attrs = {"class": f"atlas-{kind}", "data-node-id": node_id}
        if node_id in links:
            attrs.update(
                {
                    "class": "atlas-leaf atlas-link",
                    "href": f"/#concepts/{node_id}",
                    "target": "_top",
                    "tabindex": "0",
                    "data-atlas-id": node_id,
                    "aria-label": f"打开{node['label']}",
                }
            )
        item = ET.SubElement(root, svg_tag("a" if node_id in links else "g"), attrs)
        ET.SubElement(item, svg_tag("title")).text = node["label"]
        dimensions = {k: rect.attrib[k] for k in ("x", "y", "width", "height")}
        x, y, w, h = map(float, dimensions.values())
        bounds.append((x, y, x + w, y + h))
        if node_id in links and h < 44:
            ET.SubElement(
                item,
                svg_tag("rect"),
                {
                    **dimensions,
                    "y": f"{y-(44-h)/2:g}",
                    "height": "44",
                    "fill": "transparent",
                },
            )
        ET.SubElement(item, svg_tag("rect"), {"class": "atlas-box", **dimensions})
        for label in group.findall("s:text", NS):
            label_attrs = {
                k: label.attrib[k]
                for k in ("x", "font-size", "font-weight", "text-anchor")
                if k in label.attrib
            }
            if "tree-sublabel" in label.get("class", "").split():
                label_attrs["class"] = "atlas-detail"
            if label_attrs.get("font-weight") == "750":
                label_attrs["font-weight"] = "700"
            copy = ET.SubElement(item, svg_tag("text"), label_attrs)
            for span in label.findall("s:tspan", NS):
                ET.SubElement(
                    copy, svg_tag("tspan"), {k: span.attrib[k] for k in ("x", "y")}
                ).text = span.text
    left, top, right, bottom = (
        min(b[0] for b in bounds) - 12,
        min(b[1] for b in bounds) - 12,
        max(b[2] for b in bounds) + 12,
        max(b[3] for b in bounds) + 12,
    )
    root.set(
        "viewBox", " ".join(f"{v:g}" for v in (left, top, right - left, bottom - top))
    )
    root.set("width", f"{right-left:g}")
    root.set("height", f"{bottom-top:g}")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def validate_map(key, spec, links, svg):
    root = ET.fromstring(svg)
    expected_nodes = {n["id"]: n["label"] for n in spec["nodes"]}
    labels = {
        e.get("data-node-id"): e.findtext("s:title", namespaces=NS)
        for e in root.findall("*[@data-node-id]")
    }
    expected_text = {k: "".join(v.split()) for k, v in expected_nodes.items()}
    visible_text = {
        e.get("data-node-id"): "".join("".join(e.find("s:text", NS).itertext()).split())
        for e in root.findall("*[@data-node-id]")
    }
    edges = {
        (e.get("data-edge-from"), e.get("data-edge-to"))
        for e in root.findall("s:path", NS)
    }
    routes = {
        a.attrib["data-atlas-id"]: a.attrib["href"]
        for a in root.findall("s:a", NS)
        if a.get("target") == "_top" and a.get("tabindex") == "0"
    }
    if (
        labels != expected_nodes
        or visible_text != expected_text
        or edges != {(n["parent"], n["id"]) for n in spec["nodes"] if "parent" in n}
        or routes != {k: f"/#concepts/{k}" for k in links}
    ):
        raise ValueError(
            f"{key}: source, rendered labels, edges or learning routes disagree"
        )


def run_tool(arguments, env):
    proc = subprocess.run(
        arguments,
        check=False,
        capture_output=True,
        env=env,
        timeout=150,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode:
        raise RuntimeError(
            f"{arguments[1]} failed:\n{(proc.stdout + proc.stderr)[-5000:]}"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archify", type=Path, default=ROOT / "data/archify-v3.3.0/archify"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify published maps against the current curriculum",
    )
    parser.add_argument("--only", help="build or check one map by ID")
    args = parser.parse_args()
    package = args.archify.resolve()
    specs = list(diagrams())
    if args.only:
        specs = [entry for entry in specs if entry[0] == args.only]
        if not specs:
            parser.error("unknown map ID")
    for directory in ("sources", "maps"):
        (HERE / directory).mkdir(exist_ok=True)
    env = {**os.environ, "ARCHIFY_UPDATE_CHECK_DISABLED": "1"}
    if os.name == "nt":
        chrome = (
            Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "Google/Chrome/Application/chrome.exe"
        )
        if chrome.is_file():
            env.setdefault("ARCHIFY_CHROME", str(chrome))
    if not args.check:
        if not (package / "bin/archify.mjs").is_file() or not shutil.which("node"):
            parser.error(
                "Install the pinned Archify package and Node.js as described in atlas/README.md"
            )
        if (
            json.loads((package / "package.json").read_text(encoding="utf-8"))[
                "version"
            ]
            != "3.3.0"
        ):
            parser.error("Use Archify 3.3.0 to reproduce the published geometry")

    def process(entry):
        key, spec, links = entry
        source = HERE / "sources" / f"{key}.json"
        asset = HERE / "maps" / f"{key}.svg"
        if args.check:
            if json.loads(source.read_text(encoding="utf-8")) != spec:
                raise ValueError(f"{key}: source is stale")
            validate_map(key, spec, links, asset.read_bytes())
        else:
            with tempfile.TemporaryDirectory(prefix="archify-atlas-") as tmp:
                directory = Path(tmp)
                draft = directory / source.name
                html = directory / f"{key}.html"
                raw = directory / f"{key}-export.svg"
                draft.write_text(
                    json.dumps(spec, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                    newline="\n",
                )
                run_tool(
                    [
                        "node",
                        package / "bin/archify.mjs",
                        "finalize",
                        "tree",
                        draft,
                        html,
                        "--quality",
                        "showcase",
                        "--json",
                    ],
                    env,
                )
                receipt = json.loads(
                    (directory / f"{key}.finalize-summary.json").read_text(
                        encoding="utf-8"
                    )
                )
                gates = ["validate", "deliver", "check", "browser-check"]
                if any(receipt["gates"].get(gate) != "pass" for gate in gates):
                    raise ValueError(f"{key}: {receipt['gates']}")
                run_tool(
                    ["node", package / "bin/export-svg.mjs", html, raw, "light"], env
                )
                result = compact_map(raw, spec, links, gates)
                validate_map(key, spec, links, result)
                source.write_bytes(draft.read_bytes())
                asset.write_bytes(result)
        return key

    with ThreadPoolExecutor(max_workers=4) as pool:
        for key in pool.map(process, specs):
            print(key, flush=True)
    print(f"{len(specs)} maps verified.")


if __name__ == "__main__":
    main()
