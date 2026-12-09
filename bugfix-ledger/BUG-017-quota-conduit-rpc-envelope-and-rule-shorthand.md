# BUG-017：`quota.save` 与 `conduit.save` RPC 未解包领域嵌套信封及五元组限流规则简写

- **发现阶段**：Phase 2 · 战役 4（`C4-02-conduit-quota-circuit-breaker`）
- **严重级别**：Medium（配额与智能导管 RPC 接口对称性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

`quota.save` 与 `conduit.save` 仅识别 `params["spec"]` 嵌套对象，当外部客户端或 Agent 传入对称的 `params["quota"]` / `params["conduit"]` 信封时未能解包 `title` 与 `rules`，报错 `[ERR_INVALID_ARGUMENT] 请填写配额策略名称`；同时对自然简写规则（`max_requests`、`max_tokens`、`window_sec`）缺少五元组缺省字段补齐。

## 2. 修复方案

1. 在 `internal/transport/quota_engine.go` 与 `internal/transport/conduits.go` 中兼容解包 `params["quota"]` 与 `params["conduit"]`；
2. 新增 `normalizeQuotaSpecShorthand`，将简写限流规则无损映射为符合 `specs/quota-policy.schema.json` 的标准五元组（`metric`、`partition_by: "visitor_or_actor"`、`window`、`limit`、`on_exceed: {"action": "reject"}`）。
