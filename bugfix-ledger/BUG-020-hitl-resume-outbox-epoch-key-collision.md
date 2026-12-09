# BUG-020：L3 任务在人工门禁挂起（`awaiting_hitl`）并跨进程重启恢复后，事务发件箱幂等键（`outbound_operations`）与挂起前步骤冲突报 `ERR_RECONCILE_REQUIRED`

- **发现阶段**：Phase 2 · 战役 5（`C5-02-hitl-kill-restart-and-double-entry-ledger`）
- **严重级别**：**Critical**（零内存人工审批挂起跨进程断电自愈与事务发件箱一致性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

在 `C5-02` 中：
1. 第一阶段（挂起前）：L3 Lead 在 `(session_uri, turn_no=1, step=1, call_idx=0)` 调用了 `IdempotencyMode="idempotent_key"` 的门禁工具 `request_user_choice`，`outbound_operations` 表写入主键 `op_XXXX -> tool://builtin/request_user_choice (SUCCEEDED)`，随后进程被强杀并冷重启；
2. 第二阶段（重启后提交 `portal.hitl.respond` 唤醒）：`ExecuteOrchestratedTask` 携带 `ResumeOrchestration` 从新纪元第 1 步恢复执行，真实大模型在 `(session_uri, turn_no=1, step=1, call_idx=0)` 调用了另一个非 `pure_read` 工具（如 `persona_switch`），`DeriveOperationID` 生成了完全相同的 `op_XXXX`；
3. `beginOutboxOperation` 检测到 `savedURI ("tool://builtin/request_user_choice") != toolURI`，立即触发防篡改保护报错 `[ERR_RECONCILE_REQUIRED] 已有工具操作必须先核对原请求或外部回执`。

## 2. 修复方案

在 `loop.RunSpec` 新增单调递增的门禁恢复纪元字段 `OutboxEpoch int`（缺省 `0` 与原哈希完全兼容；当 `OutboxEpoch > 0` 时纳入 `deriveEpochOperationID` 哈希因子 `|e=<epoch>`），并在 `internal/formation/orchestrator.go` 传入 `len(orchState.Meta.ResolvedGates)`。既保证同一纪元内崩溃重试的严格幂等性，又彻底消除跨人工门禁恢复纪元之间的事务发件箱主键碰撞。
