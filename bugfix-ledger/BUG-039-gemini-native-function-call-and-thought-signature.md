# BUG-039: Google Gemini 原生适配器未透传 `functionCall` / `thoughtSignature` / `functionResponse` 结构化块而拼接文本工具摘要导致多步循环出现纯文本伪造调用幻觉

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-03` Google Gemini `gemini-3.5-flash-lite` 9 步故障修复与 `>32 KiB` VFS 溢出压缩）
- **严重级别**：**High**（长链路多步循环后期引发 Gemini 模型模仿 `[Invoked tools: ...]` 纯文本输出而非发出真实 `functionCall`，并污染用户可见回复正文）
- **涉及文件**：
  - `kernuq/internal/provider/gemini.go`
  - `kernuq/internal/provider/provider.go`
  - `kernuq/pkg/kcf/frame.go`
  - `kernuq/internal/loop/engine.go`
  - `kernuq/internal/transport/console_cortex.go`
  - `kernuq/internal/transport/console_cortex_subagent.go`

## 1. 现象复现

在 `LH-03` 使用真实 `gemini-3.5-flash-lite`（`gemini_generate_content` 原生协议）连续执行 9 步工具调用时，第 5 步后模型在文本流（`DeltaText`）头部输出了：

```text
[Invoked tools: todo_write(...); test_script({"code": "..."})]
```

将本应作为结构化 `functionCall` 发出的 `test_script` 直接以纯文本打印到了对话回复中。

## 2. 根因与修复方案

- **根因**：此前为规避 Gemini 3 系列对 `functionCall` 块强制要求 `thoughtSignature` 的限制，`GeminiProvider.GenerateStream` 将历史中的 `assistant(ToolCalls)` 与 `tool` 消息降级序列化为纯文本 `[Invoked tools: name(args)]` 与 `Tool result (name): ...`。经过 4~5 步累积后，上下文内重复出现的 `[Invoked tools: ...]` 形成强 Few-Shot 示范，诱导 Gemini 在后续步骤直接在普通 `text` 块中模仿输出该标记。
- **修复**：
  1. 在 `provider.ToolCallInvocation` 与 `kcf.ToolCallSpec` 中新增 `ThoughtSignature` 字段，从 Gemini `:streamGenerateContent` SSE 响应的 `part.thoughtSignature` 无损提取并在多步循环中全程携带；
  2. `GeminiProvider.GenerateStream` 对具备 `thoughtSignature` 的 Gemini 3+ 历史步骤（以及全部 Gemini 2.x 步骤）原生序列化标准 `{"functionCall": {...}, "thoughtSignature": "..."}` 与配对 `{"functionResponse": {"id": ..., "name": ..., "response": ...}}` 结构化 Part；仅在跨厂商故障切换回放且缺失签名的极端降级路径使用不含任何 JSON 标记的中性短句，彻底根除 Few-Shot 工具文本幻觉。
