# BUG-031: KCF `FitContext` 逐条前向切片驱逐本轮根用户指令并切断 `assistant(tool_calls)` / `tool` 配对，叠加空文本 `tool_calls` 序列化 `""` 与 1 基索引丢包，致聚合源多步工具循环在第 6 步报 `HTTP 400`

- **发现阶段 / 战役**：本机 `7701` 实例聚合智能源实测 · Turn 5（`trc_1a25434978a_872f2ae5bdc7`，`claude-sonnet-5-5` 第 6 步崩溃）
- **严重级别**：**Critical**（多步工具执行中途触发上游网关 `HTTP 400`，整轮对话无落盘中断）
- **涉及文件**：
  - `kernuq/internal/provider/context_budget.go`
  - `kernuq/internal/provider/provider.go`
  - `kernuq/catalogs/llm_capabilities.yaml`
  - `kernuq/internal/provider/context_budget_test.go`
  - `kernuq/internal/provider/provider_http_test.go`

## 1. 现象复现

在 `7701` 实例配置聚合智能源（`provider://hub/custom-gateway-apiyi`）并切换至 `claude-sonnet-5-5` 执行“搞定整个图片生产链路，然后自己画像”时，前 5 步依次调用了 `manage_llm_providers` 的 `list`、`hub_list`、`get`、`get`、`hub_discover`，进入第 6 步推理时直接报错 `provider provider://llm/custom-gateway-apiyi/claude-sonnet-5-5 HTTP 400`，整轮对话状态置为 `failed`（`seq=0`）。

## 2. 根因与修复方案

- **根因**：
  1. **上下文预算逐条切片破坏结构**：`console_cortex.go` 在第 1 步工具调用后将 `initialPrompt` 移入 `HistoryWindow[0]` 并置空 `InputPrompt`；而 `claude-sonnet-5-5` 未命中旧版 `llm_capabilities.yaml`（仅覆盖 `claude-*-4`），回退到 `131,072` 默认窗口。3 次 `24 KiB` 的 JSON 工具返回经二次 JSON 转义膨胀至约 `99 KiB`，超出剩余预算 `~93 KiB`；旧版 `FitContext` 从头部逐条丢弃 `MessageTurn`，把 `HistoryWindow[0]`（本轮 `role: "user"` 根指令）和第 1 步驱逐，使 `messages` 首条非系统消息变为 `role: "assistant"`（或留下孤立 `tool` 块），被 OpenAI-to-Anthropic 转换网关直接以 `HTTP 400` 拒绝；
  2. **空正文 `tool_calls` 序列化 `""`**：第 5 步是该轮首次 `stepText == ""` 的工具调用步，旧版 `OpenAICompatibleProvider` 输出 `"content": ""` 而非 `null`，被下游 Anthropic 转换层映射为空文本块（`text content blocks must be non-empty`）触发 `HTTP 400`；
  3. **1 基流式索引与盲错误体**：流式 `toolAccum` 按 `0..len-1` 遍历，遇到部分聚合网关返回 1 基 `index: 1` 时静默丢失工具调用；且 4xx/5xx 响应体被完全丢弃。
- **修复**：
  1. 重构 `FitContext`：将 `assistant(ToolCalls)` 与紧随其后的 `tool` 结果封装为不可拆分的原子 `historyTurnGroup`；当 `InputPrompt == ""` 时强制钉住本轮 `user` 指令锚点（绝不驱逐），超预算时仅原子淘汰较早中间工具步（若最新单步自身超预算则自动按比例压缩该步 `tool.Content`），并清理任何孤立开头的旧轮次 `assistant` 消息；
  2. `OpenAICompatibleProvider` 在 `assistant` 含 `ToolCalls` 且正文为空时统一序列化 `"content": null`，流式 `toolAccum` 按实际键排序收集，新增 `SanitizeUpstreamErrorDetail` 在严格抹除密钥与令牌前缀后提取单行上游错误原因；
  3. `catalogs/llm_capabilities.yaml` 补齐 `claude-opus-5` / `claude-sonnet-5` / `claude-haiku-5` / `claude-5`（`200,000` 上下文窗口、视觉与推理支持）。
