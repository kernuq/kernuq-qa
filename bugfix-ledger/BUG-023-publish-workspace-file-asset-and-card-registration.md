# BUG-023：`tool://builtin/publish_workspace_file` 仅写入物理 VFS 文件而未同步登记 `assets` 与 `employee_chat_files`，导致控制台资产预览与工作台附件卡片不可见

- **发现阶段**：Phase 3 · 战役 7（`C7-01-seed-live-cards-and-office-4suite`）
- **严重级别**：**Critical**（员工工作区二进制/Office 四件套交付物闭环展示与权限受控预览）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

UserAgent 在 `coding` / `task` 模式调用 `office_generate` 生成 `.docx` / `.xlsx` / `.pptx` / `.pdf` 并通过 `publish_workspace_file` 发布至 `vfs://local/deliverables/<turn_id>/<name>` 后：
1. `console.catalog.preview`、`Assets.tsx` 与 `Files.tsx` 依赖 `OpenAuthorizedConsoleFile` 查询 `assets` 表校验 `storage_uri` 归属组织与读取权限；因 `publish_workspace_file` 未向 `assets` 表写入记录，所有预览请求均返回 `[ERR_NOT_FOUND] 文件不存在或无权访问`；
2. 员工端会话界面（`portal.session.get`）通过 `employee_chat_files` 渲染 `ArtifactMetaCard` 交付物卡片，未登记导致员工在聊天气泡下方看不到已发布的 Office 文件卡片。

## 2. 修复方案

增强 `internal/transport/employee_universal_tools.go` 中的 `publish_workspace_file`：在写入 `vfs://local/deliverables/...` 成功后，在同一权威事务中同步登记 `assets` 资产元数据（含标准 Office OpenXML / PDF MIME 与 SHA-256 指纹）及当前回合的 `employee_chat_files` 记录，打通工作台 `ArtifactMetaCard` 与控制台 `OfficeDocumentViewer` 双向原生预览。
