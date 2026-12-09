# BUG-042: `manage_vfs_and_assets(write_text)` 与 `console.catalog.upload` 未对 `uri` / `path` / `content` 简写参数及 JSON 对象载荷做无损归一化，导致写 VFS 清单时反复试错

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-02` 全栈子系统交付清单写入 `vfs://local/uploads/aurora_manifest.json` 步骤）
- **严重级别**：**Medium**（大模型传入 `uri: "vfs://local/uploads/aurora_manifest.json"` + `content: {...}` 或 `action: "write"` / `"upload"` 时连续报无效文件名或动作不支持，额外空耗 10~15 次工具调用）
- **涉及文件**：
  - `kernuq/internal/admin/console_catalog.go`
  - `kernuq/internal/transport/console_cortex_crud_tools.go`

## 1. 现象复现

在 `LH-02` 第 8 阶段中，Cortex 需要将新建资源的 URI 清单写入 `vfs://local/uploads/aurora_manifest.json`。模型按 KSP URI 直觉调用 `manage_vfs_and_assets` 传入 `uri: "vfs://local/uploads/aurora_manifest.json"` 与 `content`（字符串或结构化 JSON 对象），因底层 `catalogUpload` 仅读取 `filename`、`folder`（仅认 `"uploads"` 或 `dir_<uuid>`）与字符串 `content_text` 而连续失败重试。

## 2. 根因与修复方案

- **根因**：
  1. `catalogUpload` 仅提取严格字段名 `filename` 与字符串 `content_text`，未从 `uri` / `vfs_uri` / `path` / `name` 提取基名，未兼容 `content` / `text` / `body` / 结构化 JSON 对象，亦未将 `"vfs://local/uploads"` 或文件夹显示名解析为合法 `folder` ID；
  2. `manage_vfs_and_assets` 未支持常见动作同义词（`write`/`upload`/`save` -> `write_text`，`read`/`get` -> `read_text`，`list` -> `list_files`）。
- **修复**：
  1. 在 `internal/admin/console_catalog.go` 的 `catalogUpload` 中支持从 `name` / `uri` / `vfs_uri` / `path` 自动提取安全文件名，支持 `content` / `text` / `body` / `data`（含结构化 JSON 自动格式化序列化）回退至 `content_text`，并支持将 `"vfs://local/uploads*"` 与同组织文件夹名称无损解析为标准 `folder`；
  2. 在 `internal/transport/console_cortex_crud_tools.go` 的 RBAC 鉴权与执行分发中同步支持读写动作别名。
