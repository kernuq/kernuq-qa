# BUG-015：`LoopEngine` 多步循环缺失原生 `assistant.tool_calls` 且 L3 交互门禁挂起后未零内存立即停机

- **发现阶段**：Phase 2 · 战役 5（`C5-02-hitl-kill-restart-and-double-entry-ledger`）
- **严重级别**：**Critical**（MicroAgent / L3 编排核心循环与零内存审批挂起）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

在真实大模型驱动 L3 任务发起 `request_user_choice` 门禁挂起时，任务报错 `[ERR_PERMISSION_DENIED] tool "tool://builtin/request_user_choice" not in step ResolvedToolSet`：
1. `internal/loop/engine.go` 在 `len(toolCalls) > 0` 时未将带 `ToolCalls` 的 `assistant` 消息写入 `history`，导致 `OpenAICompatibleProvider` 将前一步工具返回退化为普通 `user` 消息；大模型在第 2 步看到连续两条 `user` 消息而无 `assistant` 响应，误判自己尚未调用工具并再次请求 `request_user_choice`；
2. 此时 `hitlSuspended` 已置为 `true`，`canTriggerGate` 将 `request_user_choice` 从第 2 步 `ResolvedToolSet` 中移除，且 `orchestrator.go` 未在门禁挂起落库后立即退出推理循环，既浪费额外一次 LLM 调用，又触发越权工具报错。

## 2. 修复方案

1. 在 `internal/loop/engine.go` 中，对携带结构化 `CallID` 的工具调用写入完整 `kcf.MessageTurn{Role: "assistant", Content: text, ToolCalls: callSpecs}`，使 OpenAI / Anthropic / Gemini / CustomScript 四套适配器全部走原生工具协议；
2. 在 `loop.RunSpec` 新增 `StopAfterToolsFunc func() bool`，并在 `internal/formation/orchestrator.go` 绑定 `func() bool { return hitlSuspended.Load() }`，一旦交互门禁卡片发布并写入检查点，立即零内存停机进入 `awaiting_hitl`。
