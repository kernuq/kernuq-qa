# BUG-026: `publish_workspace_file` 将展示标题直接拼入物理 VFS URI 导致空格/冒号路径不安全与预览定位偏离

- **发现阶段 / 战役**：Phase 3 · `C7-01-seed-live-cards-and-office-4suite`
- **严重级别**：High
- **涉及文件**：
  - `kernuq/internal/transport/employee_universal_tools.go`

## 1. 现象复现

在 `C7-01` 中，UserAgent 先调用 `office_generate` 生成工作区文件（如 `qa-launch-deck.pptx`），再调用 `publish_workspace_file(path="qa-launch-deck.pptx", name="新品发布路演 16:9.pptx")`。原实现直接把 `call.Args["name"]` 拼入物理存储路径 `vfs://local/deliverables/<turn>/<name>`：
1. 展示名称中的空格与冒号（`16:9`）既破坏跨平台文件系统兼容性（Windows NTFS 禁止 `:`），又导致 `vfs://` URI 与工作区原文件名脱节；
2. 若模型传入不含后缀的中文展示标题（如 `name="Q4 经营管理备忘录"`），还会丢失 `.docx` 扩展名导致 MIME 降级为普通二进制流。

## 2. 根因与修复方案

将**物理存储键**与**人类可读展示标题**解耦：
- 物理 VFS 路径固定由工作区文件基名经 `sanitizeDeliverableDiskName` 清洗生成（如 `vfs://local/deliverables/<turn>/qa-launch-deck.pptx`），确保 URI 确定性、URL 合规及全平台文件名安全；
- 展示名称 `displayName` 自动补全源文件后缀并净化冒号，写入 `assets.title` 与 `employee_chat_files.name`，兼顾 UI 友好展示与后端精确寻址。
