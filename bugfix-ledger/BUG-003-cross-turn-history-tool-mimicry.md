# BUG-003：跨轮次 `console_conversations` 历史纯文本注入引发 Few-Shot 工具角色扮演幻觉

- **发现阶段**：Phase 1 · 战役 1 连续多轮自然语言编排
- **严重级别**：High（Agent 核心工具调用可靠性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与报错现象

当同一工作区连续执行 3 轮以上 Cortex 自然语言管理指令后，`console_conversations` 表累积了若干对纯文本 `(input, reply)`（例如“✅ 已创建完成 | 字段 | 值 |...”）。后续回合偶发出现模型不再触发真实 `tool_calls`（`tools=[]`），而是模仿历史 `assistant` 文本直接编造 Markdown 成功表格。

## 2. 根因代码定位

`internal/transport/console_cortex.go`：
- 原逻辑从 `console_conversations` 读取最近 6 轮纯文本问答，作为不含 `tool_calls` 的 `user` / `assistant` 消息对直接塞入 `frame.Block3Delta.HistoryWindow`；
- 对 LLM 而言，上下文中连续出现 6 个“用户请求创建资源 -> Assistant 不调任何工具直接回复已创建成功”的 Few-Shot 样本，强烈诱导模型在当前轮跳过工具调用。

## 3. 修复方案

1. 将历史已完成问答摘要迁移至只读记忆区块 `frame.Block2Memory` 的 `<past_conversation_digest>` 标签内（ACP 通道同步置于只读背景说明），彻底保持 `frame.Block3Delta.HistoryWindow` 仅承载当前回合真实的原生结构化工具交互；
2. 在 `prompts/system/cortex.console.prompt.md`（全英文声明式提示词）明确约束 `<past_conversation_digest>` 仅供指代消解，当前轮次一切读写必须调用真实工具。

## 4. 回归验证

- 战役 1 连续 17 个自然语言回合（含穿插红队回合共 18 轮）100% 稳定触发真实工具调用，零空工具幻觉。
