# BUG-005：本地 Owner 默认固定 `batch_local_owner` 导致单轮 `audit.rollback_batch` 失效

- **发现阶段**：Phase 1 · 战役 1（`C1-13-audit-batch-rollback`）
- **严重级别**：High（事务变更审计与一键回滚安全性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与报错现象

在 `C1-13` 中创建临时转子后调用 `audit.rollback_batch` 按当轮批次号逆向回滚，回滚条数为 `0` 或误把整个生命周期混入同一静态批次。

## 2. 根因代码定位

- `iam.RootOwnerContext()` 预设了静态占位值 `BatchSessionID: "batch_local_owner"`；
- `internal/transport/console_cortex.go` 仅在 `c.BatchSessionID == ""` 时才生成每轮独立的 `"batch_" + rootTraceID`，导致本地超级管理员的所有 Cortex 回合共享同一个写死的 `"batch_local_owner"`，且 `CortexTurnTraceSummary` 未向外暴露当轮 `batch_session_id`。

## 3. 修复方案

1. 在 `consoleTurn` 中当 `c.BatchSessionID == "" || c.BatchSessionID == "batch_local_owner"` 时统一签发每轮唯一批次号 `"batch_" + rootTraceID`；
2. 在 `CortexTurnTraceSummary` 与 `/cortex/stream` 完成帧中透出 `batch_session_id`，使前端与自动化审计客户端可精确回滚任意单轮变更。

## 4. 回归验证

- `C1-13-audit-batch-rollback` 验证创建 `harness://biz/qa-rollback-temp` 后按 `rec.BatchSessionID` 调用 `audit.rollback_batch`，目标资源精确回滚且不影响前序 12 组已提交资源。
