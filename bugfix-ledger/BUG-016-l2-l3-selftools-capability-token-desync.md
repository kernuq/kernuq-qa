# BUG-016：`LoopEngine` 自动挂载的 L2/L3 内核自省工具（`persona_switch` / `context_compact`）与 `CapabilityToken` 脱节导致执行期 `ERR_PERMISSION_DENIED`

- **发现阶段**：Phase 2 · 战役 2 & 战役 5（`C2-02`、`C5-01`）
- **严重级别**：**Critical**（全量 `L2_STEERED` / `L3_LIFECYCLE` MicroAgent 动态人格切换与显式上下文压缩）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

在流水线试车（`cortex.trace.testbench`）运行 `L2_STEERED` 节点 `harness://biz/qa-relay-scout` 时，真实 DeepSeek 模型主动调用内核注入的 `persona_switch` 工具以切换“市场成本调研员”视角，随即被 Ring-0 权限检查拦截：
`[ERR_PERMISSION_DENIED] holder agent://inst/... lacks capability for tool tool://builtin/persona_switch`。

根因：`internal/loop/engine.go` 在构造完闭包 `runTools`（按值捕获了旧 `spec.Capability`）之后，才调用 `buildL2L3KernelSelfTools` 将 `tool://builtin/persona_switch` 与 `tool://builtin/context_compact` 追加进局部变量 `turnCap.AllowedTools`。导致 `resolveStepTools` 向大模型公开了这两个工具，但大模型一旦真正调用，`executeToolBatch` 校验旧 `spec.Capability.CanAccessURI` 即判定无权访问。

## 2. 修复方案

将 `L2_STEERED` / `L3_LIFECYCLE` 自省工具挂载提前至 `runTools` 闭包与检查点恢复（`checkpoint.Pending`）之前，并同步写回 `spec.Tools = turnTools` 与 `spec.Capability = turnCap`，保证工具声明集、断点恢复集与执行期 `CapabilityToken` 100% 一致。
