# BUG-049: Cortex `manage_channels` 缺少大模型常见邮件参数别名归一化、创始人未配置个人邮箱时 `test_email` 失败，且缺失直接发信与收件箱状态诊断动作

- **发现阶段 / 战役**：通讯通道基础设施实测（真实 Token Cortex `/cortex/stream` `deepseek-chat` 首次基线轨迹 `trc_1a25d7e69e1_32773a9dec91` 及 `EM-03` 回归）
- **严重级别**：**Critical**（在未修复前的基线轮次中，`deepseek-chat` 因向 `manage_channels(save_email)` 传入 `smtp_host`/`smtp_port`、`auth_code`/`password`、`ssl: true`、`imap_host`/`imap_port` 等自然字段，连续触发高额参数校验错误；且默认创始人账号未设个人邮箱时 `test_email` 直接报错）
- **涉及文件**：
  - `kernuq/internal/transport/console_cortex_channels_formations.go`
  - `kernuq/internal/transport/console_cortex_crud_tools.go`
  - `kernuq/internal/admin/console_workspace_channels.go`
  - `kernuq/internal/admin/console_workspace.go`
  - `kernuq/protocols/catalogs/cortex_tools.yaml`

## 1. 现象复现

在通过 Cortex 自然语言要求配置 QQ 邮箱（`smtp.qq.com:465` SSL + `imap.qq.com:993` SSL + 授权码）并发送测试邮件时，大模型按行业通用命名生成 `{"smtp_host":"smtp.qq.com","smtp_port":465,"auth_code":"...","imap_host":"imap.qq.com","imap_port":993,"ssl":true}`，被严格要求 `{"smtp":"host:port","smtp_tls_mode":"implicit","secret":"..."}` 的后端反复拒绝；随后调用 `test_email` 又因 `usr_founder` 默认 `email` 为空而报错失败。

## 2. 根因与修复方案

- **根因**：
  1. `manage_channels(save_email)` 直接透传原始 `spec` 给底层 `console.workspace.settings.email`，未对 LLM 高频字段做无损结构化映射；
  2. `testConsoleEmail` 仅读取当前登录成员的 `member.Email`，未支持显式传入 `to`/`recipient`，亦未回退至已配置的 SMTP 发件账户地址；
  3. `manage_channels` 缺少 `send_email`、`email_status`、`list_inbox` 与 `set_approval_mode` 闭环动作。
- **修复**：
  1. 实现 `normalizeCortexEmailChannelSpec` 无损归一化器：支持 `smtp_host`+`smtp_port` 自动拼装、`ssl`/`tls`/`starttls` 及端口（`465/993/995 -> implicit`，`587/143/110 -> starttls`）自动推断、`password`/`auth_code`/`authorization_code` 统一映射至 Vault `secret`、`imap_host`/`pop3_host` 自动组装 `inbound` 结构，并在 Cortex 层将 `<30s` 的轮询间隔安全钳制至 `30s`（同时保留底层管理 RPC 的 `[30, 3600]` 严格校验契约）；
  2. 增强 `settings.email_test` 支持可选 `to`/`recipient` 参数并在创始人未填个人邮箱时自动回退至工作区 SMTP `account` 自发自收验证；新增 `settings.email_send` 自定义 UTF-8 发信 RPC；
  3. 扩展 `manage_channels` 支持 `send_email`、`email_status`、`list_inbox`、`set_approval_mode`；在 `EM-03` 真 Token `deepseek-chat` 实测中实现 **0 工具报错**一次配置与发信成功。
