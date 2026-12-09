# BUG-024：`LoopEngine` 单轮 Token 预算未折算上游 KV-Cache 命中（`cached_tokens`）导致多工具编码/办公长步数循环误触发 `ERR_BUDGET_EXHAUSTED`

- **发现阶段**：Phase 3 · 战役 7（`C7-01-seed-live-cards-and-office-4suite`）
- **严重级别**：High（专业编码 Harness 与多步通用工具循环稳定性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

`employee_coding_harness.go` 声明 `employeeCodingMaxSteps = 48`、`employeeCodingBudget = 400_000`。但在挂载全套通用工具集（约 35,000+ Token 静态前缀）执行 9~11 步连续办公/代码工具调用时，每步上游返回的 `prompt_tokens` 均重复计入全部静态系统与工具 Schema 前缀（其中超过 90% 为 `cached_tokens` 命中）。`internal/loop/engine.go` 按未折算的 `totalIn + totalOut` 原值对比 `MaxTokensBudget`，在第 11 步即超过 `400,000` 报错 `[ERR_BUDGET_EXHAUSTED]`，使 `48` 步上限在真实生产环境中无法跑完超过 10 步的任务。

## 2. 修复方案

1. 在 `internal/loop/engine.go` 引入 `effectiveBudgetUsed(totalIn, totalOut, totalCached)`，按行业标准 KV-Cache 计费权重对命中的缓存前缀予以 80% 折算（无缓存时与原计算完全一致）；
2. 将 `employeeCodingBudget` 对齐 48 步专业编码工作负载上调至 `1_200_000`。
