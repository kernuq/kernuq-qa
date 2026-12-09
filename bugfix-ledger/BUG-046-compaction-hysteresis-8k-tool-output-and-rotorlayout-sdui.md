# BUG-046: 上下文高水位压缩缺少低水位迟滞冷却致窄窗口切换后连续多步重复压缩，4096 输出上限截断大体积 SDUI 工具 JSON 参数为 `null`，且前端 `SduiRenderer` 遗漏 `RotorLayout` 分支

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-02` Gearbox 跨厂商切换至 128K `deepseek-chat` 后的飞行记录仪与双壳层截图复盘）
- **严重级别**：**High**（1. 切换至 128K 模型后 `basePromptBytes (49 KB) + afterBytes (26 KB)` 仍紧贴 `75%` 字节水位线，缺少迟滞冷却导致连续每步触发 `context_compaction` 破坏 KV-Cache；2. `defaultOutputLimit = 4096` 截断超长 `evolve_sdui_view` 参数致 `ARGS: null` 连续报错 4 次；3. `SduiRenderer.tsx` 未注册 `case 'RotorLayout':` 致模仿 `ui://builtin/dashboard` 构建的 `ui://biz/*` 大屏子布局未渲染）
- **涉及文件**：
  - `kernuq/internal/loop/context_window.go`
  - `kernuq/internal/transport/console_cortex.go`
  - `kernuq/internal/transport/console_cortex_tools.go`
  - `kernuq/internal/provider/context_budget.go`
  - `kernuq/internal/provider/provider.go`
  - `kernuq/protocols/envelopes/loop_runtime.yaml`
  - `kernuq/apps/console-prototype/src/live/SduiRenderer.tsx`

## 1. 现象复现

在 `20261208-181321-long-horizon-claude-grade` 批次中：
1. `summary.json` 飞行记录仪统计出现 `"context_compaction": 16`；
2. `evolve_sdui_view` 在生成多组件大屏 JSON 时连续 4 次出现 `ARGS: null` 并报 `view 必须是非空的 SDUI JSON 对象`；
3. 已成功提交的 `ui://biz/aurora_finops` 因子节点使用 `widget: "RotorLayout"` + `RotorPart(PageHeader)` 在 `SduiRenderer.tsx` 中命中默认 `null` 分支而显示为空白画布。

## 2. 根因与修复方案

- **根因**：
  1. `ShouldTriggerHighWaterCompaction` 仅要求 `len(groups) > 2`，未扣除压缩产出的 `[summary, ack, anchor]` 头部组及保留的 `keepRecent` 组，且 `recentByteCeiling` 未扣除 `BasePromptBytes`，导致压缩后总字节仍高于 `75%` 水位线而在后续每一步重复触发压缩；
  2. `prepareBounded` 将单步输出上限固定在 `4096` Tokens，且 `OpenAICompatibleProvider` 在流式工具参数 JSON 因 `max_tokens` 截断解码失败时静默置为空 `map[string]any{}`；
  3. `SduiRenderer.tsx` 声明了 `RotorLayout` 类型但 `renderNode` 的 `switch` 分支漏处理 `RotorLayout` 与自定义 `RotorPart(PageHeader)`。
- **修复**：
  1. 在 `ShouldTriggerHighWaterCompaction` 中要求至少累积 `max(4, keepRecent+3)` 个原子组，在 `CompactTurnHistory` 中按 `(FitByteBudget - BasePromptBytes) * 2 / 5` 计算压缩后近期组低水位上限，并在 `console_cortex.go` 施加至少 `5` 步自动压缩迟滞冷却窗口，锁死中间步骤 Prefix KV-Cache；
  2. 对窗口 `>= 64K` 且 `MaxOutputTokens >= 8192` 的模型自动放宽默认单步输出上限至 `8192` Tokens，并在工具参数 JSON 被截断时标记 `_truncated_tool_arguments` 返回明确的英文分片指引（`loop.truncated_tool_args_error`）；
  3. 在 `SduiRenderer.tsx` 补齐 `case 'RotorLayout':`（委托 `SduiGridWidget`）与 `RotorPart(PageHeader)` 标题/副标题回退渲染。
