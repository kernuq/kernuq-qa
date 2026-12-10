# BUG-053: Cortex 飞行记录仪对中文提示词中的邮箱「授权码 / 密码」及 `auth_code` 参数脱敏覆盖不全，且通讯通道与编队运行缺失 CLI / MCP / 内置工具 / 自省手册四面对称接入

- **发现阶段 / 战役**：通讯通道基础设施安全审计与四面对称合规检查（`AGENTS.md` §6–§8 及 `EM-01` / `EM-03` / `EM-05`）
- **严重级别**：**High**（当用户在中文自然语言指令中直接提供第三方邮箱「授权码：xxxx」或工具参数使用 `auth_code` / `inbound_password` / `smtp_password` 时，若不在进入飞行记录仪 WAL 前脱敏，明文凭据会落入 `cortex_turn_traces` / `cortex_trace_spans`；同时外部 CLI/MCP Agent 与内部 MicroAgent 缺少对称操作工作区邮件通道与运行编队的标准原语）
- **涉及文件**：
  - `kernuq/internal/transport/console_cortex.go`
  - `kernuq/internal/drivers/builtin/email_tools.go`
  - `kernuq/internal/mcpserver/server.go`
  - `kernuq/internal/mailbox/monitor.go`
  - `kernuq/internal/transport/kernel_introspect.go`
  - `kernuq/internal/transport/kernel_introspect_tools.go`
  - `kernuq/internal/transport/employee_universal_tools.go`
  - `kernuq/pkg/kernuqcli/channel_cli.go`
  - `kernuq/pkg/kernuqcli/help.go`
  - `kernuq/pkg/kernuqcli/main.go`
  - `kernuq/protocols/manual/channels.md`
  - `kernuq/protocols/catalogs/{builtin_tools,mcp_tools}.yaml`

## 1. 现象复现

1. 用户在中文对话中输入 `账号: xxx@qq.com 授权码：xxxx` 时，原有英文正则 `secretValueInPromptPattern` 未覆盖中文关键词 `授权码`、`邮箱密码`、`密码` 与 `auth_code`，`scrubCortexArgsMap` 亦未将 `auth_code`、`inbound_password`、`smtp_password` 列入敏感键集合。
2. 命令行缺少 `kernuq channel` 与 `kernuq formation`，MCP 缺少 `kernuq_channel` 与 `kernuq_formation`（且 `mailbox.Monitor` 原 `selectSource` 拒绝了 `ProfileOperator` / `ProfileObserver`），内部 MicroAgent 缺少 `tool://builtin/email_send`，渐进式手册缺少 `kernuq manual channels`。

## 2. 根因与修复方案

- **根因**：飞行记录仪早期脱敏规则仅针对 `sk-*` / `AIza*` API Key 编写，未覆盖第三方 SMTP/IMAP 客户端授权码语义；通讯通道最初仅作为控制台 UI 设置页接口实现，未按四面对称契约补齐其余三面。
- **修复**：
  1. 在 `console_cortex.go` 扩展 `secretValueInPromptPattern` 匹配 `授权码`、`密码`、`auth_code`、`app_password`、`smtp_password`、`inbound_password` 等键值模式，并在 `scrubCortexArgsMap` 中对所有邮箱口令参数统一替换为 `[REDACTED_VAULT_SECRET]`（经 `EM-03` SQLite 全表扫描确认零明文残留）；
  2. 完整落地四面对称能力：新增 CLI `kernuq channel` 与 `kernuq formation`（含 100% 英文默认 `--help` 与 `en`/`zh-CN` 双语目录）、MCP `kernuq_channel` 与 `kernuq_formation`（支持 `observer` 只读与 `operator` 写保护）、内部工具 `tool://builtin/email_send`（支持 RBAC 授权与 HITL 门禁）、自省模块 `communication_channels` 及英文手册 `protocols/manual/channels.md`。
