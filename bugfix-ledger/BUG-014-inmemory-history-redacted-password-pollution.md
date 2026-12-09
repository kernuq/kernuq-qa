# BUG-014：内存态 `HistoryWindow` 过早脱敏导致连续多步创建员工账号时密码被污染为 `[REDACTED_VAULT_SECRET]`

- **发现阶段**：Phase 2 · 战役 3（`C3-01-portal-setup-and-git-session`）
- **严重级别**：High（多步敏感参数编排与账号凭据正确性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

在 `C3-01` 中，Cortex 在同一轮对话内依次创建 `qa_emp_alice` 与 `qa_emp_bob` 两个员工账号。由于 `internal/transport/console_cortex.go` 在构造内存态 `frame.Block3Delta.HistoryWindow` 时对 `stepToolCalls[i].Args` 调用了 `scrubCortexArgsMap`，大模型在第 3 步回看自己第 2 步的 `tool_calls` 参数时看到 `"password": "[REDACTED_VAULT_SECRET]"`，进而误以为这是密码占位格式，在创建第二个账号时原样传入了 `"[REDACTED_VAULT_SECRET]"`，导致 `iam.login` 密码校验失败。

## 2. 修复方案

1. **内存态与落盘态分层脱敏**（`internal/transport/console_cortex.go`）：单轮推理内存窗口保留真实调用参数以维持上下文一致性，而写入 SQLite（`cortex_turn_traces`、`cortex_trace_spans`、`console_conversations`）前仍强制执行 `scrubCortexArgsMap` + `scrubCortexPromptSecrets`，确保磁盘与 WAL 零明文残留；
2. **服务端防呆拦截**（`internal/admin/console_workspace_directory.go`）：`mutateConsoleDirectory` 新增密码脱敏占位符校验，拒绝包含 `[REDACTED` 的无效密码落库；
3. **编队简写兼容**（`internal/transport/console_cortex_crud_tools.go`）：新增 `normalizeCortexFormationDoc`，无损兼容节点级 `harness_uri` 简写与缺省 `node_kind` 推导。
