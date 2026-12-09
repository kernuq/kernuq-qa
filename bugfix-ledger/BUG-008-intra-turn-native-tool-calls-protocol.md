# BUG-008：【核心链路】单轮多步工具循环未序列化原生 `tool_calls` 且注入 `[Tool calls: ...]` 诱发第 3 步纯文本伪造

- **发现阶段**：Phase 1 · 战役 1（`C1-05`、`C1-08a`、`C1-11`、`C1-12b` 四步以上连续工具链）
- **严重级别**：Critical（多步 Agentic Loop 核心执行引擎）
- **状态**：已修复并新增单元测试与端到端回归验证

## 1. 触发场景与报错现象

在单轮需要连续执行 3~4 步依赖工具调用的场景中（例如：`save v1 -> save v2 -> revisions -> rollback`，或 `save_unit -> save_member -> save_member(contact) -> upgrade_seat`）：
- 模型在第 1 步、第 2 步正常触发原生 `tool_calls`；
- **一到第 3 步，模型突然停止发出结构化 `tool_calls`，转而在纯文本正文中直接打印 `[Tool calls: manage_harnesses({"action":"rollback",...})]` 并提前结束回合！**

## 2. 根因代码定位

双重叠加缺陷（`internal/transport/console_cortex.go` + `internal/provider/provider.go`）：
1. `console_cortex.go` 在每步工具执行前向 `HistoryWindow` 追加 `assistant` 消息时，调用了 `formatCortexAssistantToolTurn`，人为在 `assistant.content` 末尾拼接了纯文本字符串 `"[Tool calls: <name>(<json>)]"`，且 `kcf.MessageTurn` 未保存结构化 `ToolCalls`；
2. `OpenAICompatibleProvider.GenerateStream`（及 `AnthropicMessagesProvider`、`CustomScriptProvider`）在序列化 `HistoryWindow` 时，未向 OpenAI `/chat/completions` 发送 `assistant.tool_calls` 数组，且将 `Role: "tool"` 降级成了 `{"role": "user", "content": "Tool result ..."}`；
3. 当进入第 3 步时，模型在 `messages` 历史里看到前两轮 `assistant` 都是“没有原生 `tool_calls`，只在纯文本里写 `[Tool calls: ...]` 就收到了工具结果”，触发强烈的 2-Shot 上下文模仿效应（In-Context Mimicry），直接以纯文本输出第 3、4 步工具调用！

## 3. 修复方案

1. `pkg/kcf/frame.go`：在 `kcf.MessageTurn` 新增结构化 `ToolCalls []ToolCallSpec` 字段（JSON/CBOR 双编码兼容）；
2. `internal/transport/console_cortex.go`：彻底移除 `formatCortexAssistantToolTurn` 文本拼接，改为记录脱敏后的结构化 `ToolCalls` 与真实自然语言 `stepText`；
3. `internal/provider/provider.go` & `custom_script.go` & `gemini.go`：
   - `OpenAICompatibleProvider` / `CustomScriptProvider` 原生输出 `{"role": "assistant", "content": ..., "tool_calls": [...]}` 与配对的 `{"role": "tool", "tool_call_id": ..., "content": ...}`（若因上下文预算裁剪产生孤立 `tool` 消息则安全回退为 `user` 消息，避免上游 `HTTP 400`）；
   - `AnthropicMessagesProvider` 原生输出 `tool_use` 与合并 `tool_result` 内容块；
   - 新增 `TestOpenAICompatibleNativeToolCallsAndOrphanFallback` 回归单测。
