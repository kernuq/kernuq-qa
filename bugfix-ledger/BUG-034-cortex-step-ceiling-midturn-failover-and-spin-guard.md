# BUG-034: Cortex 工具循环 10 步硬上限致长链路自愈任务中途截断，且单步上游瞬时 `HTTP 400/5xx` 缺少智能变速箱跨 LLM 自动故障切换与连续重复调用自旋打断

- **发现阶段 / 战役**：本机 `7701` 实例聚合智能源实测 · Turn 4（第 10 步被硬截断）与 Turn 5（单步上游 `HTTP 400` 致整轮崩溃）
- **严重级别**：**High**（直接对应用户反馈“不能持续完成任务，会提前终止”）
- **涉及文件**：
  - `kernuq/internal/transport/console_cortex.go`
  - `kernuq/internal/admin/console_workspace_hubs.go`
  - `kernuq/prompts/system/cortex.console.prompt.md`
  - `kernuq/internal/transport/cortex_stability_aigc_test.go`

## 1. 现象复现

1. Turn 4（`trc_1a254334713_951257d37187`）中 Cortex 正在排查 400 根因并编写修复脚本，执行完第 10 个工具步后触发 `maxCortexToolSteps = 10` 硬上限，第 11 步被强制置 `stepTools = nil`，只能输出“卡在最后一步验证上”的半成品汇报；
2. Turn 5（`trc_1a25434978a_872f2ae5bdc7`）中尽管智能变速箱已配置 `gpt-5.3-codex`、`gemini-3.1-pro-preview` 等多路健康后备模型，主选模型 `claude-sonnet-5-5` 在第 6 步遇到上游 `HTTP 400` 时未触发任何跨模型切换，直接终止整轮对话。

## 2. 根因与修复方案

- **根因**：
  1. `console_cortex.go` 硬编码 `const maxCortexToolSteps = 10`，对包含探查、编码、测试、修正、交付的复合任务步数预算不足；
  2. `consoleTurn` 仅在轮次入口解析一次单点 `adapter`，循环内单步 `GenerateBounded` 报错（尚未向前端吐出该步正文或工具调用前）缺少基于智能变速箱（`coding` / `balanced-workhorse` / `flagship-reasoning`）的无缝故障切换；
  3. `loopSpin` 连续相同调用检测仅写入追踪指标，未在工具观察文本中向模型注入纠偏打断信号。
- **修复**：
  1. 将 `maxCortexToolSteps` 提升至 `24`（第 25 步保留 `tools = nil` 安全归纳兜底）；
  2. 在 `admin.Service` 新增 `ResolveConsoleFallbackProviders`，当 Cortex 循环某一步在未产出可见正文/工具调用前遭遇上游非取消类错误时，自动记录 `llm_step (failed)` 故障切换追踪 Span 并透明切换至下一顺位健康 Gearbox LLM 继续完成剩余步骤；
  3. 触发 `loopSpin` 时向工具输出追加 `[KERNEL_LOOP_GUARD]` 提示词打断无效重复重试，并在 `prompts/system/cortex.console.prompt.md` 强化端到端闭环完成纪律。
