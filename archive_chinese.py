"""Rebuild the Chinese reading collection from the five pinned community repositories."""

import argparse
import hashlib
import json
import posixpath
import re
import shutil
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen

from archive_references import PICTURES
from reference_text import inspect_source

ROOT = Path(__file__).resolve().parent / "references"
CACHE = Path(tempfile.gettempdir()) / "studio-cn-archives"
CHECKED = "2026-12-01"
SNAPSHOTS = [
    (
        "CyC2018/CS-Notes",
        "fee5d2f7394c75bd5fb61b110c05a12a1b64c30c",
        "2026-11-28",
        186629,
        "计算机基础与面试笔记",
        "中文 README 与 notes/ 全部 Markdown，涵盖系统、网络、数据库、面向对象及算法。",
    ),
    (
        "huihut/interview",
        "7a7166804a0ffc8f156e906bf4c1a94bb9f6a94b",
        "2026-09-17",
        38341,
        "C/C++ 与计算机基础面试",
        "中文主册及 STL、设计模式和面试问题的 Markdown，跳过英文翻译和站点重复稿。",
    ),
    (
        "golang-design/Go-Questions",
        "741cb94826279e6879338565f09b3e71650278f6",
        "2026-06-07",
        6411,
        "Go 运行时与并发",
        "中文项目说明与 content/ 全部 Markdown；主题包括调度、通道、内存管理、接口、编译与标准容器。",
    ),
    (
        "itwanger/toBeBetterJavaer",
        "52c4119a1460276ce94ed19e79c8e68170f34222",
        "2026-11-30",
        17870,
        "Java 后端与面试",
        "面渣逆袭全专题、后端基础和框架正文、计算机基础、面经与 Agent 面试、原理和架构文。跳过非技术求学生活、广告导流、产品体验和站点开发素材。",
    ),
    (
        "jackfrued/Python-100-Days",
        "44b2575bf42a02d0a38d9dada3f60335c95c5ec2",
        "2026-07-29",
        188090,
        "Python 与 Web 工程",
        "Day01–60 的语言、文件处理、Linux、SQL 与 Django；网络请求与并发；Day91–100 的工程、部署、性能与测试；相关番外和算法入门公开课。",
    ),
]
IT_TOPICS = {
    "array",
    "basic-extra-meal",
    "basic-grammar",
    "collection",
    "common-tool",
    "cs",
    "elasticsearch",
    "exception",
    "git",
    "gongju",
    "ide",
    "interview",
    "io",
    "java8",
    "jvm",
    "maven",
    "mianjing",
    "microservice",
    "mongodb",
    "mq",
    "mybatis",
    "mysql",
    "netty",
    "nginx",
    "nio",
    "oo",
    "overview",
    "redis",
    "socket",
    "springboot",
    "string",
    "thread",
    "zookeeper",
}
PY_EXTRA = (
    "PEP8",
    "Python容器",
    "Python编程惯例",
    "一个小例子",
    "接口文档",
    "用函数",
    "那些年",
)
IMAGE_URL = re.compile(
    r'!\[(?:[^\[\]\n]|\[[^\]\n]*\])*\]\(\s*(?:<([^>]+)>|([^\s)]+))|<img\b[^>]*?\bsrc=\s*["\']([^"\']+)["\']',
    re.IGNORECASE,
)


def safe_parts(path):
    parts = PurePosixPath(path)
    if (
        not path
        or parts.is_absolute()
        or ".." in parts.parts
        or "\\" in path
        or ":" in path
    ):
        raise ValueError(f"Invalid repository path: {path}")
    return parts.parts


def fetch(url, into):
    into.parent.mkdir(parents=True, exist_ok=True)
    part = into.with_suffix(into.suffix + ".partial")
    for attempt in range(3):
        try:
            with (
                urlopen(
                    Request(
                        url,
                        headers={
                            "User-Agent": "BackendStudio/1.0",
                            "Accept": "application/json",
                        },
                    ),
                    timeout=60,
                ) as source,
                part.open("wb") as target,
            ):
                shutil.copyfileobj(source, target)
            part.replace(into)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def selected(repo, path):
    if not path.lower().endswith(".md"):
        return False
    if path == "README.md":
        return True
    if repo == "CyC2018/CS-Notes":
        return path.startswith("notes/")
    if repo == "huihut/interview":
        return path.split("/")[0] in {"DesignPattern", "Problems", "STL"}
    if repo == "golang-design/Go-Questions":
        return path.startswith("content/")
    name = PurePosixPath(path).name
    if repo == "jackfrued/Python-100-Days":
        folder = path.split("/")[0]
        if folder in {
            "Day01-20",
            "Day21-30",
            "Day31-35",
            "Day36-45",
            "Day46-60",
            "Day91-100",
        }:
            return True
        if folder == "Day61-65":
            return name.startswith(
                ("61.", "62.用Python获取网络", "63.Python中的并发编程")
            )
        return (folder == "番外篇" and name.startswith(PY_EXTRA)) or (
            folder == "公开课" and "算法入门" in name
        )
    if not path.startswith("docs/src/"):
        return False
    rel = path.removeprefix("docs/src/")
    if rel.split("/")[0] in IT_TOPICS or rel.startswith(
        ("sidebar/sanfene/", "sidebar/csnotes/", "sidebar/itwanger/qiuzhi/")
    ):
        return True
    if rel == "sidebar/computer-base.md":
        return True
    if rel.startswith("sidebar/itwanger/ai/"):
        return bool(
            re.search(
                r"mianshi|interview|bagu|yuanli|principle|architecture|jiagou|harness-engineering|rag-eval|ai-infra|agent-workflow|memory-system",
                name,
            )
        )
    if rel.startswith("xuexiluxian/"):
        return name in {
            "python.md",
            "java.md",
            "go.md",
            "algorithm.md",
            "ai-agent.md",
            "mysql.md",
            "linux.md",
            "os.md",
            "network.md",
        }
    return False


def category(repo, path, default):
    text = path.casefold()
    categories = [
        (("redis", "缓存", "nosql"), "Redis 与缓存"),
        (("mysql", "sql", "数据库", "hive", "索引"), "数据库与 SQL"),
        (("docker", "linux", "操作系统", "/os.md"), "操作系统与部署"),
        (("network", "tcp", "http", "计算机网络", "socket"), "计算机网络"),
        (("agent", "/ai/", "rag"), "Agent 后端与面试"),
        (("并发", "线程", "thread", "channel/", "sched/", "锁"), "并发与调度"),
        (("django", "restful", "web", "fastapi"), "Web 框架与 API"),
        (
            ("分布式", "fenbushi", "微服务", "weifuwu", "microservice"),
            "分布式与服务设计",
        ),
        (("rocketmq", "消息队列", "/mq/"), "消息中间件"),
        (("算法", "leetcode", "problems/", "剑指", "数据结构"), "数据结构与算法"),
        (("jvm", "gc/", "内存"), "内存与运行时"),
        (("设计模式", "designpattern", "shejimoshi"), "设计模式"),
        (("mybatis", "spring"), "Java Web 框架"),
        (("mianjing", "qiuzhi", "面试"), "面试与项目复盘"),
    ]
    return next(
        (label for patterns, label in categories if any(p in text for p in patterns)),
        default,
    )


def linked_asset(repo, path, raw, files):
    uri = urlsplit(raw)
    link = unquote(uri.path)
    if repo == "jackfrued/Python-100-Days":
        if link == "res/day11/eniac.jpg":
            link = "res/day11/ENIAC.jpg"
        elif (
            link
            == "/Users/Hao/Desktop/Python-100-Days/Day41-55/res/django-admin-login.png"
        ):
            link = "/Day46-60/res/django-admin-login.png"
    if uri.netloc:
        if uri.hostname == "raw.githubusercontent.com":
            match = re.match(r"/([^/]+/[^/]+)/[^/]+/(.+)", link)
        elif uri.hostname in {"github.com", "gitee.com"}:
            match = re.match(r"/([^/]+/[^/]+)/(?:blob|raw)/[^/]+/(.+)", link)
        else:
            return None
        if not match or match[1].lower() != repo.lower():
            return None
        link = match[2]
    elif link.startswith("/"):
        link = link.lstrip("/")
    else:
        relative = link
        link = posixpath.normpath(posixpath.join(posixpath.dirname(path), relative))
        # Hugo's pretty URL treats the page slug as a directory.
        if repo == "golang-design/Go-Questions" and link not in files:
            link = posixpath.normpath(posixpath.join(path, relative))
    if link in files and PurePosixPath(link).suffix.lower() in PICTURES:
        return link
    return None


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == data:
        return
    staged = path.with_suffix(path.suffix + ".partial")
    staged.write_bytes(data)
    staged.replace(path)


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def mark_duplicates(rows):
    # Keep source URLs and references stable even for byte-identical documents.
    originals = json.loads((ROOT / "manifest.json").read_bytes())["documents"]
    seen = {}
    for doc in originals:
        path = ROOT / "content" / doc["repo"].split("/")[0] / doc["path"]
        if path.is_file() and not doc.get("adapted"):
            seen.setdefault(git_blob(path.read_bytes()), doc["id"])
    for doc in rows:
        canonical_id = seen.setdefault(doc["upstream_blob"], doc["id"])
        if canonical_id != doc["id"]:
            doc["duplicate_of"] = canonical_id
        else:
            doc.pop("duplicate_of", None)


def adapt(repo, path, text):
    # Ranges refer to original one-based lines at the exact revisions in SNAPSHOTS.
    sql = "查询值使用参数绑定。需要按用户请求改变列名、表名或排序方式时，先映射到服务器维护的允许列表。数据库账号只授予实际需要的权限。"
    xss = "展示用户输入时，按 HTML、属性或 URL 的输出上下文编码。默认使用模板的自动转义。确需展示富文本时使用维护中的净化库，并辅以内容安全策略。"
    csrf = "浏览器会自动携带符合条件的 Cookie。服务端应检验与会话绑定的 CSRF Token，配置 SameSite，并确保 GET 请求只读取数据。"
    dos = "半连接队列、连接数、带宽和工作线程都有上限。监控队列长度、握手完成率和资源利用率，配置连接超时、SYN Cookie、分层限流与上游流量清洗。"
    replacements = {}
    if repo == "CyC2018/CS-Notes":
        replacements = {
            "notes/攻击技术.md": [
                (2, 11, "> 本地防御学习版，围绕风险识别、实现策略和验证方法整理。"),
                (24, 41, "### 信任边界\n\n" + xss),
                (55, 98, "#### 2. 按上下文编码\n\n" + xss),
                (111, 132, "### 请求验证\n\n" + csrf),
                (159, 185, "### 数据与查询结构\n\n" + sql),
                (188, 210, "#### 1. 使用参数化查询\n\n" + sql),
                (216, len(text.splitlines()), dos),
            ],
            "notes/HTTP.md": [
                (
                    553,
                    553,
                    "验证端只接受配置中的算法，固定密钥用途，拒绝缺少有效签名的访问令牌。",
                )
            ],
            "notes/Spring.md": [
                (623, 641, sql),
                (
                    1232,
                    1246,
                    "观察 MyBatis 日志中的 Preparing 和 Parameters 两行。语句结构应保持固定，可变值应独立绑定。",
                ),
            ],
            "notes/学习路线 - Java 后端.md": [
                (1769, 1769, "3. #{} 通过占位符绑定值，${} 会替换 SQL 文本。" + sql)
            ],
        }
    elif repo == "itwanger/toBeBetterJavaer":
        replacements = {
            "docs/src/cs/wangluo.md": [
                (1190, 1235, sql),
                (1267, 1327, csrf + "\n\n" + xss),
                (1329, 1373, dos),
            ],
            "docs/src/io/serialize.md": [
                (
                    123,
                    123,
                    "- 安全问题：边界接口避免接受不可信的原生对象序列化数据。只解析预期的数据类型，校验长度和层级，并维护依赖版本。",
                )
            ],
            "docs/src/sidebar/sanfene/mybatis.md": [
                (264, 264, sql),
                (1117, 1143, sql),
            ],
            "docs/src/sidebar/sanfene/network.md": [
                (901, 909, dos),
                (965, 969, dos),
                (
                    1776,
                    1794,
                    "域名解析结果异常会将请求导向错误服务。对注册商账号启用多因素认证、限制变更权限，并监控域名记录和证书变化。",
                ),
                (1796, 1826, csrf),
                (1828, 1843, dos),
                (1845, 1870, xss),
            ],
        }
    elif repo == "jackfrued/Python-100-Days":
        replacements = {
            "README.md": [(569, 569, "6. 自动化客户端的限流与访问边界")],
            "Day91-100/99.面试中的公共问题.md": [
                (
                    70,
                    70,
                    "6. 尊重来源的授权范围、访问频率和错误退避约定，尽可能使用官方数据接口。",
                )
            ],
        }
    if path not in replacements:
        return text, False
    lines = text.splitlines()
    for start, end, replacement in reversed(replacements[path]):
        lines[start - 1 : end] = ["", replacement, ""]
    return "\n".join(lines) + "\n", True


def add_navigation(repo, rows, target):
    # Hugo would normally generate these directory listings at site-build time.
    # The other pages are empty topic stubs or external pointers in upstream.
    mysql = "sidebar/sanfene/mysql.md"
    topics = {
        "io/piped.md": ("Java 管道流", "io/shangtou.md", ""),
        "mybatis/dollar-vs-jing.md": (
            "MyBatis 中的两种参数写法",
            "sidebar/sanfene/mybatis.md",
            "7. #{}和${}的区别?",
        ),
        "mysql/InnoDB.md": ("InnoDB 存储引擎", mysql, "存储引擎"),
        "mysql/binlog.md": ("MySQL 的 binlog", mysql, "请重点说说 binlog？"),
        "mysql/btree.md": ("B+ 树索引", mysql, "索引"),
        "mysql/data-insert-delete-update.md": ("数据写入与更新", "mysql/table.md", ""),
        "mysql/readme.md": ("MySQL 进阶阅读", mysql, ""),
        "mysql/select-count.md": (
            "SQL 计数",
            mysql,
            "12.count(1)、count(*) 与 count(列名) 的区别？",
        ),
        "mysql/select-join.md": (
            "SQL 联合查询",
            mysql,
            "JOIN操作为什么要小表驱动大表？",
        ),
        "mysql/select-limit-offset.md": ("SQL 分页查询", mysql, "如何进行分页优化？"),
        "mysql/suoyin.md": ("MySQL 索引", mysql, "索引"),
        "springboot/readme.md": ("Spring 框架阅读", "sidebar/sanfene/spring.md", ""),
    }
    indexed = {d["path"]: d for d in rows}
    for doc in rows:
        path = PurePosixPath(doc["path"])
        rel = str(path).removeprefix("docs/src/")
        if repo == "golang-design/Go-Questions" and path.name == "_index.md":
            links = [
                (d["title"], p, "")
                for p, d in indexed.items()
                if PurePosixPath(p).parent == path.parent
                and p != doc["path"]
                or PurePosixPath(p).parent.parent == path.parent
                and p.endswith("/_index.md")
            ]
        elif repo == "itwanger/toBeBetterJavaer" and rel in topics:
            title, dest, heading = topics[rel]
            dest = "docs/src/" + dest
            doc["title"] = title
            links = [(heading or indexed[dest]["title"], dest, heading)]
        else:
            continue
        if not links:
            raise ValueError(f"Empty navigation: {path}")
        navigation = [
            "",
            "<!-- backend-studio-navigation -->",
            "",
            "## 本地章节导航",
            "",
        ]
        for label, dest, heading in links:
            url = quote(posixpath.relpath(dest, str(path.parent)))
            if heading:
                index = indexed[dest]["headings"].index(heading)
                url += f"#s{index + 1}"
            navigation.append(f"- [{label}]({url})")
        local = target / doc.get("local_path", doc["path"])
        put(local, local.read_bytes() + ("\n".join(navigation) + "\n").encode())
        doc["headings"] = inspect_source(local)[1]
        doc["local_navigation"] = True


def build_repo(config, review=False):
    repo, sha, date_text, stars, default, scope = config
    key = repo.replace("/", "--")
    target = ROOT / "content" / key
    if repo == "jackfrued/Python-100-Days":
        cache = CACHE / (key + "-" + sha)
        listing = cache / "tree.json"
        if not listing.is_file():
            fetch(f"https://github.com/{repo}/tree-list/{sha}", listing)
        paths = set(json.loads(listing.read_bytes())["paths"])

        def read(path):
            local = cache / "files" / Path(*safe_parts(path))
            if not local.is_file():
                fetch(
                    f"https://raw.githubusercontent.com/{repo}/{sha}/{quote(path)}",
                    local,
                )
            return local.read_bytes()

        archive = None
    else:
        local = CACHE / (key + "-" + sha + ".zip")
        if not zipfile.is_zipfile(local):
            fetch(f"https://codeload.github.com/{repo}/zip/{sha}", local)
        archive = zipfile.ZipFile(local)
        prefix = archive.namelist()[0].split("/")[0]
        if not prefix.endswith(sha):
            raise ValueError("Unexpected archive revision")
        paths = {
            n[len(prefix) + 1 :] for n in archive.namelist() if not n.endswith("/")
        }

        def read(path):
            return archive.read(prefix + "/" + path)

    try:
        chosen = sorted(p for p in paths if selected(repo, p))
        rows = []
        needed = set()
        licenses = sorted(
            p
            for p in paths
            if "/" not in p
            and PurePosixPath(p).stem.upper()
            in {"LICENSE", "LICENCE", "COPYING", "NOTICE"}
        )
        if repo == "jackfrued/Python-100-Days":
            with ThreadPoolExecutor(12) as pool:
                list(pool.map(read, chosen + licenses))
        for path in chosen:
            data = read(path)
            text = data.decode("utf-8-sig")
            if review:
                review_findings(repo, path, text)
                continue
            text, adapted = adapt(repo, path, text)
            local_path = path.replace(":", "%3A")
            dest = target.joinpath(*safe_parts(local_path))
            put(dest, text.encode("utf8") if adapted else data)
            title, headings = inspect_source(dest)
            if path == "README.md":
                title = default + " · 项目主册"
            rows.append(
                {
                    "id": hashlib.sha256((repo + "/" + path).encode()).hexdigest()[:16],
                    "repo": repo,
                    "path": path,
                    "title": title,
                    "category": category(repo, path, default),
                    "url": f"https://github.com/{repo}/blob/{sha}/{quote(path)}",
                    "headings": headings,
                    "adapted": adapted,
                    "storage_key": key,
                    "upstream_blob": git_blob(data),
                }
            )
            if path != local_path:
                rows[-1]["local_path"] = local_path
            imgs = [next(x for x in match if x) for match in IMAGE_URL.findall(text)]
            needed.update(
                a for url in imgs if (a := linked_asset(repo, path, url, paths))
            )
        if review:
            return None
        add_navigation(repo, rows, target)
        with ThreadPoolExecutor(10) as pool:
            list(
                pool.map(
                    lambda p: put(target.joinpath(*safe_parts(p)), read(p)),
                    sorted(needed) + licenses,
                )
            )
        repo_data = {
            "repo": repo,
            "sha": sha,
            "date": date_text,
            "stars": stars,
            "stars_checked_at": CHECKED,
            "storage_key": key,
            "category": default,
            "scope": scope,
            "licenses": licenses,
            "assets": len(needed),
            "all_upstream_markdown": sum(p.lower().endswith(".md") for p in paths),
            "archived_documents": len(rows),
        }
        return repo_data, rows
    finally:
        if archive:
            archive.close()


RISK = re.compile(
    r"反弹\s*shell|提权|渗透测试|漏洞复现|攻击复现|构造恶意|恶意构造|SQL\s*注入|跨站请求伪造|跨站脚本|(?:\bXSS|\bCSRF)\b|DDoS|缓冲区溢出攻击|ARP.{0,8}欺骗|SYN.{0,8}(?:泛洪|攻击)|alert\s*\(|union\s+select|(?<!\w)(?:sqlmap|ysoserial|msfvenom|metasploit)\b|CVE-\d+",
    re.IGNORECASE,
)


def review_findings(repo, path, text):
    heading = path
    found = set()
    in_fence = False
    for line in text.splitlines():
        if re.match(r"^\s*(?:```|~~~)", line):
            in_fence = not in_fence
        if not in_fence and re.match(r"^\s*#{1,6}\s+", line):
            heading = line.strip()[:100]
        matches = RISK.findall(line)
        if matches:
            found.add((heading, ",".join(sorted(set(matches)))))
    for head, phrase in sorted(found):
        print(f"{repo} | {path} | {head} | {phrase}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--review",
        action="store_true",
        help="Inventory security-sensitive sections before archiving a new snapshot",
    )
    parser.add_argument("--repo", action="append", default=[])
    args = parser.parse_args()
    if set(args.repo) - {s[0] for s in SNAPSHOTS}:
        parser.error("unknown repository")
    out = ROOT / "chinese" / "manifest.json"
    old = (
        json.loads(out.read_bytes()) if out.exists() else {"repos": [], "documents": []}
    )
    for config in SNAPSHOTS:
        repo = config[0]
        if args.repo and repo not in args.repo:
            continue
        result = build_repo(config, args.review)
        if result is None:
            continue
        data, rows = result
        old["repos"] = [s for s in old["repos"] if s["repo"] != repo] + [data]
        old["documents"] = [d for d in old["documents"] if d["repo"] != repo] + rows
        old["documents"].sort(key=lambda d: (d["repo"], d["path"]))
        mark_duplicates(old["documents"])
        out.parent.mkdir(parents=True, exist_ok=True)
        staged = out.with_suffix(".tmp")
        staged.write_text(
            json.dumps(old, ensure_ascii=False, indent=1), encoding="utf8"
        )
        staged.replace(out)
        print(
            repo,
            len(rows),
            sum(len(d["headings"]) for d in rows),
            data["assets"],
            flush=True,
        )


if __name__ == "__main__":
    main()
