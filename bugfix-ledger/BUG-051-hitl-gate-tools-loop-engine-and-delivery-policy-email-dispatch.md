# BUG-051: L3 任务 HITL 工具（`request_user_approval`/`choice`/`form`）与 `LoopEngine` `RequireHITL` 暂停门禁绕过 `PresenceDispatcher` 邮件派发，且全局 `approvalMode` 覆盖了单事件显式 `email_always` 投递策略

- **发现阶段 / 战役**：通讯通道基础设施代码走查与 `EM-03` / `EM-05` HITL 邮件投递全路径联调
- **严重级别**：**High**（导致 `formation/hitl_fork.go` 与 `loop/engine.go` 触发的 HITL 事件仅写入数据库与 UI SSE，未调用 `PresenceDispatcher` 发送外发审批邮件；同时当工作区默认 `approvalMode="auto"` 且管理员在线打开控制台时，显式声明 `DeliveryPolicy.Mode="email_always"` 的外部邮件审核事件被错误压制为 `ui_only`）
- **涉及文件**：
  - `kernuq/internal/presence/dispatcher.go`
  - `kernuq/internal/formation/hitl_fork.go`
  - `kernuq/internal/transport/employee_task_orchestrator.go`
  - `kernuq/internal/loop/engine.go`
  - `kernuq/pkg/kernuqcli/main.go`

## 1. 现象复现

1. 当控制台浏览器保持打开（SSE 在线）时，派发显式指定 `DeliveryPolicy.Mode = "email_always"` 或 `"ui_and_email"` 的审批事件，若收件人为 `active_account` 且工作区 `approvalMode` 为默认的 `"auto"`，`PresenceDispatcher` 因先判断全局 `approvalMode` 而跳过了 SMTP 发信。
2. `formation.BuildHITLGateTools` 与 `loop.Engine` 内置 `RequireHITL` 工具拦截器直接调用 `hub.Publish` 而不经过 `PresenceDispatcher`，导致离线负责人或联系席位收不到审批邮件。

## 2. 根因与修复方案

- **根因**：
  1. `PresenceDispatcher` 投递策略优先级顺序颠倒：全局默认 `approvalMode` 覆盖了事件级显式 `evt.DeliveryPolicy.Mode`；
  2. `LoopEngine`（因避免包循环依赖只持有 `*events.Hub`）缺少事件发布后的外发通知回调钩子，`BuildHITLGateTools` 也未优先调用 `dispatcher.Dispatch`。
- **修复**：
  1. 在 `PresenceDispatcher` 中确立单事件显式 `DeliveryPolicy.Mode`（`email_always`、`ui_and_email`、`ui_only`）优先于工作区默认 `approvalMode`，并新增 `DeliverPublished(ctx, evt)` 供已落库事件补发邮件与写回 `channel_deliveries`；
  2. 在 `formation.BuildHITLGateTools` 中当 `disp != nil` 时直接走 `disp.Dispatch`（并从 `employee_task_orchestrator.go` 传入 `g.deps.Presence`）；
  3. 在 `loop.Engine` 新增 `SetHITLEventNotifier` 并在 `pkg/kernuqcli/main.go` 启动期注入 `disp.DeliverPublished`，打通全内核所有 HITL 暂停点的邮件投递闭环。
