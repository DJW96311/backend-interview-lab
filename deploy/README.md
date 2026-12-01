# 本机 RAGFlow 知识库

部署命令在项目根目录运行。RAGFlow 使用 v1.0.0 官方 CPU 镜像，中文向量模型使用 BAAI/bge-small-zh-v1.5。教学资料和个人学习切片各有一个私有数据集。模型在本地运行，权重约 96 MB。[RAGFlow 发布版](https://github.com/infiniflow/ragflow/releases/tag/v1.0.0) · [中文模型](https://huggingface.co/BAAI/bge-small-zh-v1.5/tree/7999e1d3359715c523056ef9478215996d62a620)

## 准备 Windows 主机

1. 在任务管理器的「性能 → CPU」确认「虚拟化」已启用。AMD 机器在 UEFI 里通常叫 SVM Mode。
2. 管理员 PowerShell 运行 `wsl --install --no-distribution`，按照 Windows 提示完成重启，再运行 `wsl --update`。安装 Docker Desktop（`winget install -e --id Docker.DockerDesktop`），启动它并选择 WSL 2 和 Linux containers。[微软 WSL 安装说明](https://learn.microsoft.com/zh-cn/windows/wsl/install) · [Docker 的 Windows 安装说明](https://docs.docker.com/desktop/setup/install/windows-install/)
3. 为 Docker 的 Linux 环境准备至少 4 核、16 GB 内存和 50 GB 可用磁盘。本机 D 盘有足够空间，可在 Docker Desktop 的 Resources → Advanced 中将磁盘映像放到 D 盘。运行 `docker info --format '{{.OSType}}'` 应显示 `linux`。[上游主机要求](https://github.com/infiniflow/ragflow/tree/v1.0.0#prerequisites)

## 启动与核验

```powershell
cd D:\dev\projects\backend-interview-lab
uv run --python 3.12 deploy/ragflow.py start
```

首次启动会拉取镜像，生成本机服务密码，然后检查数据库、对象存储、队列、检索服务和真实的 512 维向量输出。随后脚本创建学习专用账户，申请 API 令牌并逐个读回两个数据集。末尾出现「两个数据集均已通过本机令牌读取核验」才会写入 `data/ragflow-local.json`。重跑会复用既有账户、令牌、数据集和 Docker 卷。Web 页面位于 [本机 RAGFlow](http://127.0.0.1:18843)，API 使用 `http://127.0.0.1:19380`。其他服务只在项目的 Docker 网络内通信。

| 用途 | 命令 |
| --- | --- |
| 下载固定版本的上游配置和模型、生成专属 Compose | `uv run --python 3.12 deploy/ragflow.py prepare` |
| 渲染并核验服务和回环端口 | `uv run --python 3.12 deploy/ragflow.py validate` |
| 停止本项目服务并保留卷 | `uv run --python 3.12 deploy/ragflow.py stop` |
| 查看 Elasticsearch 的启动日志 | `docker compose -p backend-studio-ragflow --env-file data/ragflow-runtime/.env -f data/ragflow-runtime/compose.local.json logs --tail 40 es01` |

如果 Elasticsearch 日志提示 `vm.max_map_count` 太低，请按 Docker Desktop 使用的 WSL 版本设置 Linux 内核参数，然后重跑启动命令。[Elasticsearch 在 WSL 2 下的设置](https://www.elastic.co/docs/deploy-manage/deploy/self-managed/install-elasticsearch-docker-prod)

服务秘密、学习专用账户和模型位于 Git 忽略的 `data/ragflow-runtime/`。部署工具只操作 `backend-studio-ragflow` 项目。备份数据需要同时保留该目录、`data/ragflow-local.json` 和 Docker 的项目数据卷。
