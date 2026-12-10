# Kernuq 通讯通道基础设施、QQ 邮箱（SMTP/IMAP/POP3）与邮件 HITL 全链路实测报告

- **最新全绿运行批次**：[`runs/20261210-110211-comms-email-channel-hitl`](./runs/20261210-110211-comms-email-channel-hitl/)（可视化报告：[report.html](./runs/20261210-110211-comms-email-channel-hitl/report.html) · 机器汇总：[summary.json](./runs/20261210-110211-comms-email-channel-hitl/summary.json) · 脱敏轨迹：[comms-email-live-traces.jsonl](./runs/20261210-110211-comms-email-channel-hitl/traces/comms-email-live-traces.jsonl)）
- **可复跑自动化套件**：[`suites/comms_email_channel_hitl_e2e.py`](./suites/comms_email_channel_hitl_e2e.py)
- **测试隔离方式**：每次运行动态分配空闲随机环回端口（本次主进程 `127.0.0.1:63486` -> 重启恢复进程 `127.0.0.1:64677`）及独立临时 `--db` / `--data-dir` / `KERNUQ_RUN_DIR`，与宿主机正在运行的其他 `kernuq` 实例 100% 物理隔离、零端口与状态冲突。
- **智能源与邮箱端点（凭据由 `.env.local` 内存加载，落盘 100% 脱敏）**：
  - **Cortex / 编队智能源**：`provider://llm/deepseek/qa-comms-chat`（`openai_compatible` · `deepseek-chat`，Root Trace `trc_1a25de96797_0e937ddb39e0`，`189,249` Input Tokens / `3,267` Output Tokens）
  - **主邮箱账号**：`qa-primary@qq.example.com`
  - **同箱别名 / 外部员工与客户收发邮箱**：`qa-alias@qq.example.com`
  - **全覆盖协议矩阵**：`smtp.qq.com:465`（Implicit SSL）、`smtp.qq.com:587`（STARTTLS）、`imap.qq.com:993`（Implicit SSL）、`pop.qq.com:995`（Implicit SSL）

---

## 1. 七大端到端实测场景验收结果（7 / 7 PASS · 100% 全绿）

| 场景 ID | 测试场景与覆盖链路 | 实测关键证据与指标 | 耗时 | 结论 |
| :--- | :--- | :--- | :---: | :---: |
| **`EM-01`** | **基础收发闭环（SMTP 465 SSL + SMTP 587 STARTTLS + IMAP 993 SSL + 主箱/别名互发）** | 1) CLI `kernuq channel configure-email` + `test-email` + `send-email` 完成 `qa-primary@qq.example.com -> qa-primary@qq.example.com` 自发自收（QQ IMAP `uid=84`）；<br>2) 热切换至 `smtp.qq.com:587`（`starttls`）完成 `qa-primary@qq.example.com -> qa-alias@qq.example.com` 投递（QQ IMAP `uid=85`）；<br>3) 外部别名 `qa-alias@qq.example.com -> qa-primary@qq.example.com` 来信经 `email_poll` 路由为收件箱通知 `evt_7d97055915ae4157db8c1d4c0208b3ea`；<br>4) 连续空闲 `email_poll` 后 `mailbox_status` 累计统计保持 `received=86, routed=65` 不归零。 | `132.5s` | **PASS** |
| **`EM-02`** | **POP3 995 SSL 收件轮询与 `IMAP <-> POP3` 双向热切换零重复通知** | 1) 热切换收件协议至 `pop.qq.com:995`（`implicit` SSL，跨 >80 封邮件多批次拉取无锁冲突），成功拉取新来信生成 `evt_b00a9bb48aec826c36cc9da48631f7ee`；<br>2) 校验 `EM-01` 历史邮件通知数保持 `1`（零重复）；<br>3) 再切回 `imap.qq.com:993` 轮询，`EM-02` 邮件通知数保持 `1`（RFC 5322 `Message-ID` 跨协议幂等去重生效）。 | `42.9s` | **PASS** |
| **`EM-03`** | **真 Token Cortex（`deepseek-chat`）单轮全自动配邮 + 外部员工 + 虚拟工位 + 业务编队 HITL 启动 + SQLite 零泄密审计** | 1) `/cortex/stream` 单轮 **11 次工具调用、0 次失败**（对比修复前基线 114 次调用 / 55 次报错）；<br>2) 创建外部员工联系席位 `human://group_hq/ext_auditor_lin`（`外部法务审核员-林律`，邮箱 `qa-alias@qq.example.com`）及专属虚拟工位 `wks_25423d049de6`（`sandbox.exec` 实测通过）；<br>3) 部署并启动三阶段业务流 `org://formation/vendor-msa-email-audit`（`frun_dd54b6bb4a10`），自动挂起于 `awaiting_hitl` 并向 `qa-alias@qq.example.com` 真实送达 `[Kernuq #evt_01a25dea30967b37-E9C562C088F3]` 审核邮件（QQ IMAP `uid=89`）；<br>4) 全表扫描 `cortex_turn_traces`、`cortex_trace_spans`、`kernel_mutation_logs`、`console_channel_settings` **零明文授权码/API Key 残留**。 | `59.1s` | **PASS** |
| **`EM-04`** | **外部员工真实邮件回复 HITL 闭环（防伪拦截 + 预算变更二次确认 + 进程重启恢复 + 同意续跑 + 驳回阻断）** | 1) **防伪门禁**：伪造篡改 HMAC Nonce 回复邮件被准确拦截（`rejected` 计数递增，任务保持 `awaiting_hitl`）；<br>2) **两步条件变更门禁**：`qa-alias@qq.example.com` 回复附带 QQ 邮箱 `--- 原始邮件 ---` 引用块的 `"同意，但年度预算上限调整为 50000 元"` -> 状态跃迁至 `AWAITING_RECONFIRM` 并真实发出二次确认邮件（QQ IMAP `uid=92`）；<br>3) **灾备重启恢复**：终止守护进程并在同一 DB 重启新实例后，外部员工真实回复 `"CONFIRM"` -> `email_poll` 自动唤醒阶段 3（`compliance_archiver`）完成归档纪要并产出正式资产 `ast_frun_dd54b6bb4a10`（状态 `completed`）；<br>4) **邮件驳回阻断**：第二笔运行 `frun_899c6ba114c4` 收到外部员工 `"驳回：缺少跨境传输端到端加密与密钥托管附录"` 真实邮件后立即置为 `rejected`，下游阶段零误触发。 | `290.8s` | **PASS** |
| **`EM-05`** | **扩展邮件交互形态（`KindChoice` 单选 + `KindFormInput` 结构化表单）与 MCP 多角色权限守卫** | 1) 通过 `kernuq mcp-serve --profile operator` 部署双门禁编队 `org://formation/ext-choice-and-form-gates` 并启动 `frun_8f6afff40060`；<br>2) 外部员工对 `evt_01a25deebf9b775a`（`choice`）邮件回复 `"2"`（附中文引用块）自动推进至第二道表单门禁 `evt_01a25df00a187ab2`（`form_input`），再通过邮件回复 `"review_note: Filing-2026-...-OK"` 自动解析字段并流转至 `completed`；<br>3) 验证 MCP `observer` 角色允许读取 `kernuq_channel(email_status)`、严格拒绝 `send_email`，`operator` 角色调用 `send_email` 真实送达 QQ IMAP `uid=100`。 | `213.3s` | **PASS** |
| **`EM-06`** | **Customer 360 CRM 双向客户邮件归因与 RFC 8058 一键退订闭环** | 1) 调用 `customers.mail.send` 向客户 `human://operating_users/cust_qq_464290a2` 发送服务邮件，在 QQ IMAP 实测验明 RFC 8058 `List-Unsubscribe` 与 `List-Unsubscribe-Post: List-Unsubscribe=One-Click` 头；<br>2) 客户以 `In-Reply-To` 真实回信后，`email_poll` 将回信精准归因至 `customers.mail.list`（`direction="inbound"`），且**未泄露污染**工作区负责人通用 `KindNotice` 收件箱；<br>3) 向信头签名退订链接发起 `POST List-Unsubscribe=One-Click` 返回 `HTTP 200`，`customers.get_360` 确认 `email_opt_out=true`。 | `80.5s` | **PASS** |
| **`EM-07`** | **Headless Playwright 双壳层（Classic + WebOS）视觉快照与飞行记录仪审计** | 采集通道设置、组织外部联系席位、外部员工 WASM-Linux 虚拟工位、业务编队运行归档及 WebOS 桌面 5 张高分屏快照，前端 `page_errors == 0`。 | `11.1s` | **PASS** |

---

## 2. 边测边修闭环台账索引（`BUG-048` ~ `BUG-053`）

本次实测发现并彻底修复了 6 项真实内核缺陷，均已沉淀竞态单元测试与 E2E 回归断言：

1. **[BUG-048](./bugfix-ledger/BUG-048-mailbox-cumulative-stats-cross-protocol-msgid-dedup-and-self-echo.md)**：`mailbox.Monitor` 空闲轮询覆盖清零 `mailbox_status` 累计计数、`IMAP <-> POP3` 切换重复生成通知、单/别名邮箱自发 KIEP 原信回显误判及 >50 封跨批次 POP3 锁冷却与超时共享修复。
2. **[BUG-049](./bugfix-ledger/BUG-049-cortex-email-channel-normalization-test-fallback-and-send-actions.md)**：Cortex `manage_channels` 邮件参数别名无损归一化、`test_email` 发件账号兜底及 `send_email` / `email_status` / `list_inbox` 扩展。
3. **[BUG-050](./bugfix-ledger/BUG-050-durable-formation-runner-human-seat-email-hitl-and-schema-normalization.md)**：通用可恢复 `formation.run` / `formation.run_status` 编队执行器（支持 `human_seat` 外部邮件 HITL 挂起、邮件唤醒续跑与进程重启恢复）及大模型编队简写归一化。
4. **[BUG-051](./bugfix-ledger/BUG-051-hitl-gate-tools-loop-engine-and-delivery-policy-email-dispatch.md)**：L3 任务 HITL 工具、`LoopEngine` `RequireHITL` 与显式单事件 `email_always` 投递策略全路径接入 `PresenceDispatcher`。
5. **[BUG-052](./bugfix-ledger/BUG-052-rfc5322-sender-parsing-qqmail-chinese-quote-stripping-and-member-email-projection.md)**：`list_members` 外部席位邮箱投影、RFC 5322 带显示名 `From:` 地址规范化提取与 QQ 邮箱中文引用块剥离。
6. **[BUG-053](./bugfix-ledger/BUG-053-cortex-auth-code-redaction-and-channel-formation-four-surface-symmetry.md)**：Cortex 飞行记录仪中文「授权码 / 密码」及 `auth_code`/`imap_password` 预脱敏与 CLI / MCP / Builtin / Introspection 四面对称补齐。

---

## 3. 一键复跑命令

```bash
# 确保 kernuq-qa/.env.local 已配置 QQ_MAIL_AUTH_CODE 与 DEEPSEEK_API_KEY
/Users/payhon/.venv/3.12/bin/python kernuq-qa/suites/comms_email_channel_hitl_e2e.py

# 执行零密钥泄露扫描门禁
node kernuq-qa/scripts/verify-qa-redaction.mjs
```
