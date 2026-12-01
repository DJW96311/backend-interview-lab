# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Prepare or start this project's single-user RAGFlow stack."""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parents[1] / "data"
RUN = DATA / "ragflow-runtime"
SRC = RUN / "upstream"
COMPOSE = RUN / "compose.local.json"
PROJECT = "backend-studio-ragflow"
API = "http://127.0.0.1:19380"
MODEL = "BAAI/bge-small-zh-v1.5"
WEIGHTS = RUN / "models" / MODEL
REV = "db1cd5929a7885a3074547791f5ecc4d2f891739"  # RAGFlow v1.0.0
MODEL_REV = "7999e1d3359715c523056ef9478215996d62a620"
MODEL_SHA = "354763b9b1357bc9c44f62c6be2276321081ed2567773608c0d0785b61d5a026"
SOURCES = (
    ".env",
    "docker-compose.yml",
    "docker-compose-base.yml",
    "init.sql",
    "entrypoint.sh",
    "kvrocks-entrypoint.sh",
    "service_conf.yaml.template",
)
MODEL_FILES = (
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
    "special_tokens_map.json",
    "1_Pooling/config.json",
    "modules.json",
    "sentence_bert_config.json",
    "config_sentence_transformers.json",
    "model.safetensors",
)
NAMES = {
    "knowledge_dataset_id": "backend-studio-knowledge",
    "memory_dataset_id": "backend-studio-learning",
}


def save_json(path, value):
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf-8"
    ) as dest:
        json.dump(value, dest, ensure_ascii=False, indent=2)
    os.replace(dest.name, path)


def download(item):
    url, target = item
    if target.is_file() and (
        target.name != "model.safetensors" or weight_hash(target) == MODEL_SHA
    ):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with (
        urllib.request.urlopen(url, timeout=120) as source,
        tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as dest,
    ):
        shutil.copyfileobj(source, dest)
    part = Path(dest.name)
    if target.name == "model.safetensors" and weight_hash(part) != MODEL_SHA:
        part.unlink()
        raise RuntimeError("模型权重 SHA-256 与上游记录不符。")
    os.replace(part, target)


def weight_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def prepare():
    docker_source = f"https://raw.githubusercontent.com/infiniflow/ragflow/{REV}/docker"
    model_source = f"https://huggingface.co/{MODEL}/resolve/{MODEL_REV}"
    jobs = [(f"{docker_source}/{name}", SRC / name) for name in SOURCES]
    jobs.extend((f"{model_source}/{name}", WEIGHTS / name) for name in MODEL_FILES)
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(download, jobs))
    env_file = RUN / ".env"
    settings = {
        "DOC_ENGINE": "elasticsearch",
        "DEVICE": "cpu",
        "DB_TYPE": "mysql",
        "METADATA_DB_PROFILE": "mysql",
        "TEI_HOST": "tei-cpu",
        "TEI_MODEL": MODEL,
        "TEI_BASE_URL": "http://tei-cpu:80",
        "COMPOSE_PROFILES": "elasticsearch,cpu,metadata-mysql,tei-cpu",
    }
    secret_file = RUN / "service-secrets.json"
    if not secret_file.exists():
        save_json(
            secret_file,
            {
                key: secrets.token_hex(24)
                for key in (
                    "MYSQL_PASSWORD",
                    "MINIO_PASSWORD",
                    "REDIS_PASSWORD",
                    "ELASTIC_PASSWORD",
                    "SECRET_KEY",
                )
            },
        )
    settings.update(json.loads(secret_file.read_text(encoding="utf-8")))
    template = (SRC / ".env").read_text(encoding="utf-8").splitlines()
    template = [line for line in template if line.partition("=")[0] not in settings]
    template.extend(f"{key}={value}" for key, value in settings.items())
    env_file.write_text("\n".join(template) + "\n", encoding="utf-8", newline="\n")
    original = yaml.safe_load((SRC / "docker-compose-base.yml").read_bytes())
    ragflow = yaml.safe_load((SRC / "docker-compose.yml").read_bytes())
    services = {
        name: original["services"][name]
        for name in ("mysql", "minio", "kvrocks", "nats", "es01", "tei-cpu")
    }
    services["ragflow-cpu"] = ragflow["services"]["ragflow-cpu"]
    volumes = {}
    for service in services.values():
        service.pop("profiles", None)
        service.pop("ports", None)
        service["env_file"] = ".env"
        for i, mount in enumerate(service.get("volumes", [])):
            source, _, destination = mount.partition(":")
            if source.startswith("./"):
                local = (
                    source if source == "./ragflow-logs" else "./upstream/" + source[2:]
                )
                service["volumes"][i] = f"{local}:{destination}"
            else:
                volumes[source] = original["volumes"][source]
    services["tei-cpu"]["volumes"] = ["./models:/data:ro"]
    services["ragflow-cpu"]["ports"] = ["127.0.0.1:19380:9380", "127.0.0.1:18843:80"]
    # The public UI and Go API run by default. No admin listener is required.
    services["ragflow-cpu"]["command"] = []
    (RUN / "ragflow-logs").mkdir(exist_ok=True)
    save_json(
        COMPOSE,
        {
            "name": PROJECT,
            "services": services,
            "networks": original["networks"],
            "volumes": volumes,
        },
    )
    print("官方 Compose、中文模型和项目专用配置已准备。")


def docker_command():
    docker = shutil.which("docker")
    if not docker:
        raise RuntimeError(
            "本机未找到 Docker。请按 deploy/README.md 启用虚拟化并启动 Linux 容器引擎。"
        )
    context = subprocess.check_output([docker, "context", "show"], text=True).strip()
    entry = json.loads(
        subprocess.check_output([docker, "context", "inspect", context])
    )[0]
    endpoint = os.environ.get("DOCKER_HOST") or entry["Endpoints"]["docker"]["Host"]
    if not endpoint.lower().startswith(("npipe:////./pipe/", "unix:///")):
        raise RuntimeError("所选 Docker 引擎不是本机命名管道或 Unix socket。")
    # Explicit host prevents ambient Docker environment from redirecting the deployment.
    return [docker, "--host", endpoint]


def compose_args():
    return [
        "--project-name",
        PROJECT,
        "--env-file",
        str(RUN / ".env"),
        "-f",
        str(COMPOSE),
    ]


def inspect_compose(executable):
    rendered = json.loads(
        subprocess.check_output(
            executable + compose_args() + ["config", "--format", "json"], cwd=RUN
        )
    )
    ports = [
        (s, str(p["published"]), p.get("host_ip"))
        for s, svc in rendered["services"].items()
        for p in svc.get("ports", [])
    ]
    if sorted(ports) != sorted(
        [("ragflow-cpu", port, "127.0.0.1") for port in ("18843", "19380")]
    ):
        raise RuntimeError("端口映射与本机专属配置不一致。")
    print(f"Compose 渲染通过，{len(rendered['services'])} 个服务，2 个回环端口。")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


LOCAL_HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def api(path, payload=None, authorization=None):
    headers = {"Content-Type": "application/json"}
    if authorization:
        headers["Authorization"] = authorization
    body = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(API + "/api/v1/" + path, data=body, headers=headers)
    with LOCAL_HTTP.open(req, timeout=15) as res:
        result = json.load(res)
        if result.get("code") != 0:
            raise RuntimeError(
                f"RAGFlow {path.partition('?')[0]} 返回代码 {result.get('code')}"
            )
        return result.get("data"), res.headers.get("Authorization")


def bootstrap():
    state_file = RUN / "owner.json"
    if not state_file.exists():
        save_json(
            state_file,
            {
                "email": f"studio-{secrets.token_hex(6)}@example.org",
                "password": "bs-" + secrets.token_urlsafe(28),
            },
        )
    state = json.loads(state_file.read_text(encoding="utf-8"))
    login = {k: state[k] for k in ("email", "password")}
    if "token" not in state:
        try:
            _, session = api("auth/login", login)
        except (urllib.error.HTTPError, RuntimeError):
            api("users", dict(login, nickname="后端学习室"))
            _, session = api("auth/login", login)
        if not session:
            raise RuntimeError("RAGFlow 登录成功但未返回 Authorization。")
        token, _ = api("system/tokens", {"name": PROJECT}, session)
        state["token"] = token["token"]
        save_json(state_file, state)
    auth = "Bearer " + state["token"]
    config = {"base_url": API, "api_key": state["token"]}
    for field, name in NAMES.items():
        rows, _ = api("datasets?name=" + name, authorization=auth)
        matches = [row for row in rows if row["name"] == name]
        if len(matches) > 1:
            raise RuntimeError(f"存在重名专用数据集：{name}")
        if matches:
            dataset = matches[0]
        else:
            dataset, _ = api(
                "datasets",
                {
                    "name": name,
                    "parser_id": "naive",
                    "parse_type": 1,
                    "language": "Chinese",
                    "permission": "me",
                    "embedding_model": MODEL + "@Builtin",
                },
                auth,
            )
        checked, _ = api("datasets/" + dataset["id"], authorization=auth)
        if checked["name"] != name or checked["id"] != dataset["id"]:
            raise RuntimeError("专属数据集身份核验失败。")
        if (
            checked["permission"] != "me"
            or checked["embedding_model"] != MODEL + "@Builtin"
        ):
            raise RuntimeError("现有专属数据集的可见性或向量模型不符。")
        config[field] = dataset["id"]
    save_json(DATA / "ragflow-local.json", config)
    print("两个数据集均已通过本机令牌读取核验，配置已写入 data/ragflow-local.json。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "validate", "start", "stop"))
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
        return
    if args.action == "validate":
        prepare()
        standalone = RUN / "tools" / "docker-compose.exe"
        inspect_compose(
            [str(standalone)] if standalone.exists() else docker_command() + ["compose"]
        )
        return
    docker = docker_command()
    if args.action == "stop":
        subprocess.run(
            docker + ["compose"] + compose_args() + ["stop"], check=True, cwd=RUN
        )
        return
    ostype = subprocess.check_output(
        docker + ["info", "-f", "{{.OSType}}"], text=True
    ).strip()
    if ostype != "linux":
        raise RuntimeError("当前引擎需要切换为 Linux containers。")
    prepare()
    cmd = docker + ["compose"]
    inspect_compose(cmd)
    subprocess.run(cmd + compose_args() + ["up", "-d"], cwd=RUN, check=True)
    ready = time.monotonic() + 600
    while time.monotonic() < ready:
        try:
            with LOCAL_HTTP.open(API + "/api/v1/system/healthz", timeout=8) as response:
                if json.load(response).get("status") != "ok":
                    raise RuntimeError("RAGFlow 服务仍在准备中。")
            # Verify TEI from RAGFlow's own network, using the bundled curl.
            vector = subprocess.run(
                cmd
                + compose_args()
                + [
                    "exec",
                    "-T",
                    "ragflow-cpu",
                    "curl",
                    "-fsS",
                    "--max-time",
                    "10",
                    "-H",
                    "Content-Type: application/json",
                    "-d",
                    '{"inputs":["backend interview"]}',
                    "http://tei-cpu:80/embed",
                ],
                cwd=RUN,
                capture_output=True,
                check=False,
            )
            if vector.returncode or len(json.loads(vector.stdout)[0]) != 512:
                raise RuntimeError("本机中文向量服务尚未就绪。")
            break
        except (OSError, ValueError, RuntimeError):
            time.sleep(3)
    else:
        raise RuntimeError(
            "本机 RAGFlow 在 10 分钟内未就绪。可检查服务日志后重新 start。"
        )
    bootstrap()


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"RAGFlow: {exc}")
