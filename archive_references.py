"""Rebuild the private local reading archive from fixed public GitHub snapshots."""

import hashlib
import json
import shutil
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from urllib.request import Request, urlopen

from reference_text import inspect_source

ROOT = Path(__file__).resolve().parent / "references"
SNAPSHOTS = [
    ("Snailclimb/JavaGuide", "a67570a0ae7ec262a942c01bb9238f4cf3999b24", "2026-11-27"),
    (
        "pkdubey/python-backend-interview-prep",
        "c28e6a5e15f8770a66320aedb0540811dae071e7",
        "2026-11-13",
    ),
    (
        "RuipuCui/python-interview-preparation",
        "94924892a289510e2e2b383431d73da99a8ca494",
        "2026-05-06",
    ),
    (
        "ErdemOzgen/Python-developer-roadmap",
        "d8fccae7e3ce8819f53ba22d91a8375efa3d2850",
        "2026-07-02",
    ),
]
PICTURES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico"}
ADAPTED = "docs/cs-basics/network/network-attack-means.md"
AUTH_DOC = "docs/system-design/security/basis-of-authority-certification.md"
JWT_DOC = "docs/system-design/security/advantages-and-disadvantages-of-jwt.md"
CSRF_NOTE = "浏览器会在符合域和 SameSite 等条件时自动携带 Cookie。服务端应对状态修改使用适当的 HTTP 方法和独立 CSRF 令牌，并验证来源；重要操作可以再次验证身份。设置 SameSite、Secure、HttpOnly 等属性，分别限制跨站携带、明文传输及脚本访问。授权仍应在服务端逐项检查。"
DEFENSIVE_NOTE = """# 网络异常与服务防护（防御性整理）

## 先定位异常在哪一层

连接数突然增多时，先把链路分成入口带宽、连接建立和应用处理三个层次，分别看吞吐、等待队列和错误率。把新数据与同一时段的正常基线比较，再按来源和路由聚合。单一 IP 或某个峰值不能单独确定原因。

## 处理与恢复

容量紧张时可以保护关键流量，对非必要请求限流、设置队列上限，并请网络提供方协助处理入口压力。连接中断时检查基础设施事件、超时和证书配置，验证通信对端身份。调整后持续观察合法请求的成功率、延迟和误拒情况。这是由原主题整理的防御性教学页。
"""


def bucket(repo, path):
    if repo.startswith("ErdemOzgen/"):
        return "Python 工程路线"
    if repo.startswith("RuipuCui/"):
        return "FastAPI 与 Python 基础"
    if repo.startswith("pkdubey/"):
        return "Python 训练营" if "corporate-training/" in path else "Python 后端与面试"
    groups = [
        ("cs-basics/network", "网络"),
        ("cs-basics/operating-system", "操作系统"),
        ("cs-basics/algorithms", "算法"),
        ("cs-basics/data-structure", "数据结构"),
        ("database/mysql", "MySQL"),
        ("database/redis", "Redis"),
        ("database/", "数据库与 SQL"),
        ("high-performance/message-queue", "消息队列"),
        ("high-performance/", "高性能"),
        ("high-availability/", "高可用"),
        ("distributed-system/", "分布式"),
        ("system-design/security", "安全与权限"),
        ("system-design/", "系统设计与框架"),
        ("java/concurrent", "Java 并发"),
        ("java/jvm", "JVM"),
        ("java/", "Java 基础与语言"),
        ("tools/", "开发工具"),
        ("ai-coding/", "AI 工程实践"),
        ("ai/", "AI 与 Agent"),
    ]
    return next((label for token, label in groups if token in path), "面试经验与其他")


def archive_course_versions():
    course = json.loads(
        (ROOT.parent / "curriculum.json").read_text(encoding="utf-8-sig")
    )
    dest = ROOT / "course_versions"
    dest.mkdir(parents=True, exist_ok=True)

    def save(src):
        repo = src["repo"]
        sha, path = src["url"].split("/blob/")[1].split("/", 1)
        if len(sha) != 40 or not all(c in "0123456789abcdef" for c in sha):
            raise ValueError(src["url"])
        raw = f"https://raw.githubusercontent.com/{repo}/{sha}/{quote(path)}"
        filename = src["id"] + "-" + sha + ".md"
        target = dest / filename
        if not target.is_file():
            with urlopen(
                Request(raw, headers={"User-Agent": "BackendStudio/1"}), timeout=35
            ) as r:
                target.write_bytes(r.read())
        _, headings = inspect_source(target)
        doc_id = hashlib.sha256((repo + "/" + path).encode()).hexdigest()[:16]
        return {
            **src,
            "file": filename,
            "doc_id": doc_id,
            "headings": headings,
            "path": path,
        }

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(save, course["sources"]))
    (ROOT / "course_versions.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf8"
    )


def build():
    manifests, documents = [], []
    cache = Path(tempfile.gettempdir()) / "studio-library-snapshots"
    cache.mkdir(exist_ok=True)
    for repo, sha, date in SNAPSHOTS:
        owner = repo.split("/")[0]
        target = ROOT / "content" / owner
        archive = cache / (owner + ".zip")
        with_download = True
        if zipfile.is_zipfile(archive):
            with zipfile.ZipFile(archive) as z:
                with_download = not any(
                    n.split("/")[0].endswith(sha) for n in z.namelist()
                )
        if with_download:
            temp_archive = archive.with_suffix(".part")
            with (
                urlopen(
                    Request(
                        f"https://codeload.github.com/{repo}/zip/{sha}",
                        headers={"User-Agent": "BackendStudio/1"},
                    ),
                    timeout=120,
                ) as r,
                temp_archive.open("wb") as f,
            ):
                shutil.copyfileobj(r, f)
            if not zipfile.is_zipfile(temp_archive):
                raise ValueError(f"下载的仓库归档无效：{repo}")
            temp_archive.replace(archive)
        images, licenses, skipped = 0, [], []
        with zipfile.ZipFile(archive) as z:
            for node in z.infolist():
                if node.is_dir():
                    continue
                prefix, _, path = node.filename.partition("/")
                parts = PurePosixPath(path)
                if (
                    not prefix.endswith(sha)
                    or parts.is_absolute()
                    or (not parts.parts)
                    or ".." in parts.parts
                    or "\\" in path
                ):
                    raise ValueError(path)
                dest = target.joinpath(*parts.parts)
                is_doc = parts.suffix.lower() in {".md", ".ipynb"}
                is_picture = parts.suffix.lower() in PICTURES
                is_license = parts.name.upper().startswith(
                    ("LICENSE", "COPYING", "NOTICE")
                )
                if not (is_doc or is_picture or is_license):
                    skipped.append(path)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                if path == ADAPTED:
                    dest.write_text(DEFENSIVE_NOTE, encoding="utf8")
                elif path == JWT_DOC:
                    original = z.read(node).decode("utf-8-sig")
                    heading = "### 使用 Authorization Header 可降低传统 CSRF 风险"
                    start = original.index(heading)
                    end = original.index("### 适合移动端应用", start)
                    note = "显式放入 Authorization 请求头的访问令牌通常不会被浏览器自动附在跨站请求上。若把 JWT 放进 Cookie，仍需按 Cookie 会话的方式做 CSRF 防护。令牌可被脚本读取时，还应评估页面脚本注入和令牌泄露风险。"
                    dest.write_text(
                        original[:start]
                        + heading
                        + "\n\n"
                        + note
                        + "\n\n"
                        + original[end:],
                        encoding="utf8",
                    )
                elif path == AUTH_DOC:
                    original = z.read(node).decode("utf-8-sig")
                    start = original.index(
                        "## 为什么基于 Cookie 的认证更需要关注 CSRF？"
                    )
                    end = original.index("## 什么是 JWT?", start)
                    dest.write_text(
                        original[:start]
                        + "## 为什么基于 Cookie 的认证更需要关注 CSRF？\n\n"
                        + CSRF_NOTE
                        + "\n\n"
                        + original[end:],
                        encoding="utf8",
                    )
                else:
                    dest.write_bytes(z.read(node))
                if is_picture:
                    images += 1
                if is_license:
                    licenses.append(path)
                if not is_doc:
                    continue
                title, headings = inspect_source(dest)
                documents.append(
                    {
                        "id": hashlib.sha256((repo + "/" + path).encode()).hexdigest()[
                            :16
                        ],
                        "repo": repo,
                        "path": path,
                        "title": title,
                        "category": bucket(repo, path),
                        "url": f"https://github.com/{repo}/blob/{sha}/{quote(path)}",
                        "headings": headings,
                        "adapted": path in {ADAPTED, AUTH_DOC, JWT_DOC},
                    }
                )
        manifests.append(
            {
                "repo": repo,
                "sha": sha,
                "date": date,
                "assets": images,
                "licenses": licenses,
                "excluded_non_documents": skipped,
            }
        )
    documents.sort(key=lambda x: (x["repo"], x["path"]))
    out = ROOT / "manifest.json"
    out.write_text(
        json.dumps(
            {"repos": manifests, "documents": documents}, ensure_ascii=False, indent=1
        ),
        encoding="utf8",
    )
    print(
        f"Indexed {len(documents)} documents; {sum(len(d['headings']) for d in documents)} headings; {sum(s['assets'] for s in manifests)} images."
    )


if __name__ == "__main__":
    build()
    archive_course_versions()
