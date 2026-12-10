# BUG-052: `list_members` 遗漏外部员工 `human_uri` 与 `email`、`ProcessMailboxReply` 未解析带显示名的 RFC 5322 `From:` 头，且 `stripQuotedEmailLines` 未剥离中文 QQ 邮箱引用分隔块

- **发现阶段 / 战役**：通讯通道基础设施实测（`comms_channel_formation_hitl_test.go` 与 `comms_email_channel_hitl_e2e.py` · `EM-03` / `EM-04` / `EM-05` 真实 QQ 邮箱外部员工回复解析）
- **严重级别**：**High**（导致：① Cortex 调用 `list_members` 无法看到外部联系席位的 `human_uri` 与邮箱地址；② 真实邮件客户端发出的 `From: "外部法务审核员-林律" <qa-alias@qq.example.com>` 带显示名信头在 `ProcessMailboxReply` 中报 `发件人邮箱不匹配`；③ QQ 邮箱回复自带的 `------------------ 原始邮件 ------------------`、`发件人:`、`在 ... 写道：` 引用原文未被剥离，污染 `choice`/`form_input` 解析并误触发预算变更二次确认）
- **涉及文件**：
  - `kernuq/internal/presence/dispatcher.go`
  - `kernuq/internal/transport/console_cortex_tools.go`
  - `kernuq/internal/transport/comms_channel_formation_hitl_test.go`

## 1. 现象复现

1. Cortex 创建外部员工后调用 `list_members` 核验时，返回条目仅含 `username`、`display_name`、`role_level`，缺失 `human_uri`、`email` 与 `account_kind`。
2. 外部员工使用真实邮件客户端回复 `[Kernuq #evt_xxx-NONCE]` 审核邮件时，`From` 头包含显示名（如 `"External Legal Auditor" <qa-alias@qq.example.com>`），`ProcessMailboxReply` 直接使用 `strings.EqualFold(mail.From, member.Email)` 对比完整字符串导致误拒（`ERR_PERMISSION_DENIED`）。
3. 回复正文下方附带中文 QQ 邮箱标准引用块 `------------------ 原始邮件 ------------------` 及原审批信中的预算数字说明，`stripQuotedEmailLines` 仅过滤 `>` 前缀与英文 `On ... wrote:`，导致原信文本混入回复正文。

## 2. 根因与修复方案

- **根因**：
  1. `console_cortex_tools.go` 中 `list_members` 投影字段过窄；
  2. `ProcessMailboxReply` 未通过 `net/mail.ParseAddress` 提取纯邮箱地址，且 `anchorRegex` 仅匹配大写十六进制随机数；
  3. `stripQuotedEmailLines` 缺少对中文主流邮箱客户端（QQ 邮箱、Foxmail、网易、移动端签名）引用分隔线的截断规则。
- **修复**：
  1. 在 `list_members` 返回结构中补齐 `human_uri`、`email`、`account_kind` 与 `unit_uri`；
  2. 在 `ProcessMailboxReply` 中通过 `extractCanonicalEmail`（基于 `net/mail.ParseAddress`）规范化提取 `From` 与成员邮箱，并放宽 `anchorRegex` 兼容大小写十六进制 HMAC Nonce；
  3. 升级 `stripQuotedEmailLines`：遇到 `--- 原始邮件 ---` / `--- Original Message ---`、`发件人:` + `主题:` 引用头、`在 ... 写道：` / `On ... wrote:` 及常见移动端签名分隔行时立即截断下方全部引用历史，确保 `approval`、`choice`、`form_input` 与条件变更检测 100% 只针对真实回复内容。
