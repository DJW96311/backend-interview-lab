# 课程地图的重建与校验

地图从教师系统的课程目录读取模块、课时标题与稳定 ID。[领域划分](domains.json)控制总览到模块的归属，较长模块的页内分组保存在 [build.py](build.py)。树的连线表示“属于”，课时沿用课程中的排列顺序。教学前序、复习关联和动态进度由网页加载。

`sources/` 保存 Archify 原生 tree JSON。`maps/` 保存用于本机网站的 SVG。两者按同一 ID 命名，总览为 `overview`。学员在网页上打开地图无需 Archify、Node 或外网。图中可点击节点使用 `/#concepts/{id}`，独立预览时应从学习系统的服务地址打开，才能跳回相应页面。

## 校验当前地图

在项目根目录执行以下命令。它逐项比对当前课程目录、目录分组、SVG 内可见文本、连接关系和跳转地址。

```powershell
uv run --offline python atlas/build.py --check
```

## 准备构建工具

工具链为项目 Python 环境、Node.js 24 和本机 Chrome 或 Chromium。首次准备从 Archify [v3.3.0 固定标签的发布包](https://raw.githubusercontent.com/tt-a1i/archify/v3.3.0/archify.zip) 获取文件。此项目使用的完整包 SHA-256 为 `00e4ff53267aee7dabf22ed333360cd3e380db20271a50264ae146ee25cf2538`。可在项目根目录运行以下 PowerShell 命令，或者复用已校验的本地包。

```powershell
New-Item -ItemType Directory -Force data/archify-v3.3.0 | Out-Null
$archive = "data/archify-v3.3.0/archify.zip"
curl.exe --fail --location --output $archive https://raw.githubusercontent.com/tt-a1i/archify/v3.3.0/archify.zip
if ($LASTEXITCODE -ne 0) { throw "Archify 下载失败" }
$expected = "00e4ff53267aee7dabf22ed333360cd3e380db20271a50264ae146ee25cf2538"
if ((Get-FileHash $archive -Algorithm SHA256).Hash -ne $expected) { throw "Archify 文件校验失败" }
Expand-Archive -LiteralPath $archive -DestinationPath data/archify-v3.3.0 -Force
```

## 离线重建

```powershell
uv run --offline python atlas/build.py
uv run --offline python atlas/build.py --check
```

工具放在其他目录时可追加 `--archify <解包后含有 SKILL.md 的目录>`。只更新一张图可追加 `--only infra-sql`。Chrome 位于非标准路径时设置环境变量 `ARCHIFY_CHROME` 指向可执行文件。

生成器先运行官方 `finalize tree <源文件> <输出.html> --quality showcase --json`。只有 validate、deliver、check、browser-check 四道门禁都通过后，才调用 `bin/export-svg.mjs` 导出浅色 SVG。HTML、验收回执和原始导出保存在构建临时目录。发布 SVG 保留官方节点位置、文字换行、边线路径以及完整软件许可通知，添加课程地址、键盘焦点和与课程地图一致的配色。每张 SVG 的 `data-html-gates` 记录已通过的原始 HTML 门禁。

Archify 的版权和许可见 [上游许可证](https://github.com/tt-a1i/archify/blob/v3.3.0/LICENSE)。每张图的 `metadata` 含有上游软件、历史 MIT 和第三方许可通知。
