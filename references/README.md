# 本地 GitHub 资料库

[资料检索](http://127.0.0.1:8841/library)支持按标题、原始路径、主题和正文搜索。[覆盖与阅读记录](http://127.0.0.1:8841/coverage)可回到具体资料或跟进阅读情况。

- `content/仓库所有者/上游路径` 对应资料库采用的固定提交。归档仓库内的 Markdown 教材、Jupyter Notebook、配图与上游许可证。Notebook 阅读页展示原有文字和代码单元，原始文件全文另有入口。资产、源码脚手架、站点构建配置等其他文件的路径记录在 manifest 的 excluded_non_documents 中。
- `manifest.json` 记录输入仓库、提交、文档路径、固定 URL 和章节标题。日期是仓库提交的北京时间日期。每篇的年度变更证据见 `window.json`。
- `course_versions/` 和 `course_versions.json` 另存课程早期引用的 17 份具体提交版本。可以从课时资料点进当时引用的原文。
- `media/` 是 GitHub 固定文档页中外部配图的本地缓存，按文件内容散列去重；`figures.json` 将原图片 URL 映射到本地文件。`figure_status.json` 列出本次统计和未缓存的引用。缓存保存在本机，阅读页对缺失配图保留外部链接。备份时可连同整个目录复制。
- `adapted` 标识的网络异常、认证与 JWT 资料包含本地防御性教学整理。其余文档保存原文件字节。各仓库许可证与版权声明保存在对应目录；两个上游仓库的选定快照没有附带单独 LICENSE 文件。

项目根目录可运行 `uv run python archive_references.py` 重建四个已固定版本的文档和原课时版本。运行 `uv run python archive_figures.py` 可补取仍可访问的外部配图。两项重建均需网络，本机阅读使用已归档文件。
