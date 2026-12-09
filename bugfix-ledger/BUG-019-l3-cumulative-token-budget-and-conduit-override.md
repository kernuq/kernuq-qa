# BUG-019：员工端 UserAgent 与 L3 任务编排器缺省累计 `MaxTokensBudget` 过低（未扣除 KV-Cache 固定工具声明）且 L3 未透传导管限额覆盖

- **发现阶段**：Phase 2 · 战役 3（`C3-02-useragent-modes-sidesession-eval`）
- **严重级别**：High（真实大模型多步 L3 任务编排与智能导管配额一致性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

修复 `BUG-015` 启用完整多步原生 `tool_calls` 后，L3 Lead Orchestrator 在挂载约 30 个通用/只读/编排工具的真实生产环境中执行 6~8 步完整编排（规划 -> 多轮 L2 派工 -> 汇总合成），每步携带的系统提示词与工具 Schema 约 9,000~11,000 输入 Token（绝大部分命中上游 KV-Cache `cached_tokens`）。由于 `internal/loop/engine.go` 按每步未折算缓存的 `totalIn + totalOut` 累加校验预算，硬编码的 `MaxTokensBudget = 65536`（对话模式仅 `32768`）在第 7 步汇总前触发 `[ERR_BUDGET_EXHAUSTED] exceeded max_tokens_budget 65536` 中断。同时，`employee_task_orchestrator.go` 未透传智能导管五元组限额策略解析出的 `job.maxTokensOverride` 与 `job.maxStepsOverride`。

## 2. 修复方案

1. 将员工端默认多步单轮累计上限合理上调（对话模式 `32768 -> 196608`、L3 任务编排 `65536 -> 262144`），匹配挂载全套通用工具集的多步 KV-Cache 累计输入规模；
2. 在 `internal/transport/employee_task_orchestrator.go` 中接入 `job.maxStepsOverride` 与 `job.maxTokensOverride`，确保导管挂载的 `turn_steps` / `tokens_total` 单轮硬限额对 `chat` 与 `task` 双模态对称生效。
