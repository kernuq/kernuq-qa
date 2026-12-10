# BUG-048: `mailbox.Monitor` 空闲轮询将 `mailbox_status` 累计收件计数清零、`IMAP <-> POP3` 切换按原始报文 SHA-256 哈希生成重复收件通知，且单邮箱/别名邮箱将自身外发的 KIEP 审批请求回显误判为 `rejected_reply`

- **发现阶段 / 战役**：通讯通道基础设施实测（`comms_email_channel_hitl_e2e.py` · `EM-01` / `EM-02` 真实腾讯 QQ 邮箱 `imap.qq.com:993` 与 `pop.qq.com:995` 闭环测试）
- **严重级别**：**High**（导致控制台收件箱轮询统计在下一次无新邮件轮询后瞬间归零；在 `IMAP 993` 与 `POP3 995` 之间切换协议后历史邮件被重复生成 `KindNotice` 通知卡片；同一邮箱或别名收发同一封 `[Kernuq #evt_xxx-NONCE]` 审批信时将自身发出的审批请求识别为非法回复并累加 `rejected`）
- **涉及文件**：
  - `kernuq/internal/mailbox/monitor.go`
  - `kernuq/internal/mailbox/monitor_test.go`

## 1. 现象复现

1. 在 `EM-01` 中通过 `console.workspace.settings.email_poll` 拉取新到达邮件后，`mailbox_status` 返回 `received=1, routed=1`；紧接着再次触发一次无新邮件的 `email_poll` 或后台定时轮询，`mailbox_status` 被覆盖回 `received=0, routed=0, rejected=0`。
2. 在 `EM-02` 中将同一 QQ 邮箱通道从 `imap.qq.com:993` 热切换为 `pop.qq.com:995` 后轮询，由于 IMAP 与 POP3 协议层返回的原始字节头部空白及传输头略有差异，原先基于 `sha256(channel_uri + "\x00" + msg.Raw)` 的确定性事件 ID 发生变化，导致同一封邮件在 `event.list_inbox` 中产生双份 `KindNotice` 卡片。
3. 当工作区发件邮箱（`qa-primary@qq.example.com`）向同一邮箱或其关联别名（`qa-alias@qq.example.com`）派发 `[Kernuq #evt_xxx-NONCE]` 审批邮件时，该外发请求自身落在 `INBOX` 中，被 `IsKernuqEmailReply` 命中并因正文无审批指令或发件人非外部受让人而被记入 `rejected_reply`。

## 2. 根因与修复方案

- **根因**：
  1. `Monitor.poll` 将单次增量计数直接 `DO UPDATE SET received = excluded.received` 覆盖写入 `mailbox_status`，而非按 `mailbox_id` 累加；
  2. `Monitor.receive` 生成通知 `event_id` 时仅对 `msg.Raw` 原始字节求摘要，未优先采用跨协议恒定的 RFC 5322 `Message-ID`；
  3. `Monitor.receive` 未识别 `interaction_events.outbound_msg_id` 与 `<reconfirm.evt_*@kernuq.local>` 自发 KIEP 审批原信。
- **修复**：
  1. 将 `mailbox_status` 改为同一 `mailbox_id` 下原子累加增量计数（切换不同 `mailbox_id` 时重置），并在 `poll` 返回前读取累计状态；
  2. 新增 `canonicalMailMessageID` 提取规范化 RFC 5322 `<message-id>`，优先以 `sha256(channel_uri + "\x00msgid\x00" + canonID)` 生成确定性 `event_id` 并同时兼容旧 `raw` 摘要查重，实现 `IMAP <-> POP3` 双向热切换零重复通知；
  3. 新增 `isSelfOutboundKIEPPrompt` 识别内核自身外发的 KIEP 审批请求与二次确认信，记录 `self_outbound` 收据并从外部收件计数中剔除，不污染 `rejected`；
  4. 将 `Monitor.poll` 的 `w.gate` 排队等待超时与实际网络传输超时（`90s`）解耦，并为 `POP3` 连续会话补充 `1.5s` RFC 1939 独占邮箱锁释放冷却间隔与瞬态重试，修复收件箱超过 50 封（跨批次拉取）时后台首轮拉取与手动 `PollNow` 紧邻连接触发 `pop.qq.com:995` 锁冲突/超时的问题；
  5. 新增 `TestMonitorCumulativeStatsCrossProtocolDedupAndSelfEchoSuppression` 竞态单测与 `EM-01`/`EM-02` 真实 QQ 邮箱双向切换回归验收通过。
