# BUG-028: 多步工具循环（`step >= 2`）序列化 KCF 帧时将 `InputPrompt` 追加在 `tool` 结果之后而非当前轮首个 `assistant(tool_calls)` 之前

- **发现阶段 / 战役**：Phase 4 · 全仓 `go test -race` 回归校验（与 `BUG-015` 联动暴露）
- **严重级别**：**Critical**（多步协议时序失真与重复调用诱因）
- **涉及文件**：
  - `kernuq/internal/provider/provider.go`
  - `kernuq/internal/provider/custom_script.go`
  - `kernuq/internal/provider/gemini.go`

## 1. 现象复现

在 `LoopEngine.ExecuteTurn` 执行第 2 步及以上（或从 HITL 挂起检查点恢复）时，KCF 帧约定 `Block3Delta.InputPrompt` 始终携带本轮原始用户目标，而 `Block3Delta.HistoryWindow` 保存历史轮次及本轮已执行的 `assistant(tool_calls)` + `tool(tool_call_id)` 序列。原 HTTP 供给源适配器直接遍历完 `HistoryWindow` 后再在末尾追加 `user(InputPrompt)`，导致线上请求消息顺序变为：
`[...历史, assistant(tool_calls), tool(result), user(InputPrompt)]`
这不仅违背 OpenAI / Anthropic / Gemini 标准时序（且在 Anthropic `/v1/messages` 中造成 `user(tool_result)` 与 `user(InputPrompt)` 连续两条 `user` 角色碰撞），还会诱使模型误以为用户在看到工具结果后又重复下达了一次相同指令。

## 2. 根因与修复方案

在 `internal/provider/provider.go` 中引入统一的 `orderedHistoryWithInputPrompt(frame)` 编排函数，并在 `OpenAICompatibleProvider`、`AnthropicMessagesProvider`、`CustomScriptProvider` 与 `GeminiProvider` 四大适配器中同步启用：当检测到 `HistoryWindow` 尾部存在本轮 `assistant(tool_calls)` / `tool` 链且尚未前置当前 `InputPrompt` 时，自动将 `user(InputPrompt)` 精确插回本轮首个 `assistant(tool_calls)` 之前，同时保持 `LoopEngine` 的 KCF 持久化检查点结构 100% 不变。
