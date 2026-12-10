# BUG-050: 通用业务编队（`org://formation/*`）缺少含 `human_seat` 外部邮件审批节点的 `formation.run` 持久化执行与邮件唤醒续跑引擎，且大模型编队简写字段触发 Schema 拒绝与空 Gearbox 槽位报错

- **发现阶段 / 战役**：通讯通道基础设施实测（`comms_email_channel_hitl_e2e.py` · `EM-03` / `EM-04` / `EM-05` 外部员工邮箱审核业务流）
- **严重级别**：**Critical**（此前 Cortex `manage_formations` 仅能静态保存 `org://formation/*` JSON 拓扑，无法直接启动含 `human_seat` 外部邮箱审核节点的通用 DAG 业务流并在收到真实邮件回复及进程重启后自动唤醒下游阶段执行）
- **涉及文件**：
  - `kernuq/internal/transport/formation_runner.go`
  - `kernuq/internal/transport/console_cortex_channels_formations.go`
  - `kernuq/internal/transport/rpc_gateway.go`
  - `kernuq/internal/transport/console_authorization.go`
  - `kernuq/protocols/catalogs/cortex_tools.yaml`

## 1. 现象复现

1. 用户通过 Cortex 部署含外部员工邮箱审核节点（`human_seat`）的业务流程后，缺少 `formation.run` / `formation.run_status` 执行入口将该编队投入运行并派发真实 HITL 审批邮件。
2. 大模型在编写 `formation` JSON 时常在 `nodes[]` 顶层写 `title`、`email` / `assignee_uri`、`delivery_mode: "email"` 或省略 `harnesses` 与 `edges`，因 `specs/formation.schema.json` `additionalProperties: false` 直接校验失败。
3. 当工作区仅配置了独立智能源（如 `provider://llm/deepseek/*`）而未绑定 `provider://llm/auto/*` 语义变速箱槽位时，自动生成的阶段 Harness 默认引用 `flagship-reasoning` 会报 `no active model configured for semantic slot`。

## 2. 根因与修复方案

- **根因**：内核仅有固定演示切片 `formation.run_demo_slice` 与会话级临时编排器，缺少面向任意 `org://formation/*`（支持 `micro_agent`、`human_seat` `approval`/`choice`/`form_input`、`nested_formation`）的可恢复状态机执行器。
- **修复**：
  1. 新增 `internal/transport/formation_runner.go`：实现基于 `org_tasks` 持久化检查点的 `formation.run` 与 `formation.run_status` 引擎，遇到 `human_seat` 节点时自动经 `PresenceDispatcher.Dispatch` 向外部员工邮箱发送 `[Kernuq #evt_xxx-NONCE]` 审核邮件、挂起为 `awaiting_hitl` 并注册 `RegisterWakeupForPending` 回调；外部员工邮件回复通过后自动推进下游阶段并产出 `AssetRecord`（`ast_*`），回复驳回则立即阻断下游并置为 `rejected`；支持守护进程重启后由 `recoverPendingFormationRuns` 自动恢复挂起监听；
  2. 实现 `normalizeCortexFormationDocWithStore`：无损将节点 `title` 迁入 `persona.display_name`、支持通过外部员工邮箱自动反查 `iam_users.human_uri` 填充 `human_seat_spec.assignee_uri`、自动补齐缺省阶段 Harness 与线性 `pipe` 边；
  3. 在 `resolveFormationStageProvider` 中增加工作区活跃 `provider://llm/*`、`lifeline` 与 `local-rotor` 兜底解析链。
