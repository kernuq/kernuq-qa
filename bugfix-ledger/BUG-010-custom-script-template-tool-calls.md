# BUG-010：官方 Goja 自定义供给源脚本模板 `provider-custom-adapter.js` 丢失 `tool_calls` 与 `tool_call_id` 致上游 `HTTP 422`

- **发现阶段**：Phase 1 · Preflight 动力矩阵（`engine-custom-script`）
- **严重级别**：High（`custom_script` 流式供给源多步工具调用兼容性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与报错现象

在升级 `CustomScriptProvider` 支持结构化 `tool_calls` + `role: "tool"` 后，通过 `install_adapter_script` 安装的内置模板 `protocols/scripts/provider-custom-adapter.js` 在执行 `kernel_status` 后的第 2 步收到上游 `HTTP 422 Unprocessable Entity`。

## 2. 根因代码定位

`protocols/scripts/provider-custom-adapter.js`（`build_request` 分支第 51–53 行）：
- 原代码仅复制 `{ role: history[i].role || "user", content: history[i].content }`，丢弃了 `assistant` 消息上的 `tool_calls` 数组以及 `tool` 消息上的 `tool_call_id` 字段，导致发往 OpenAI 兼容端点的 `role: "tool"` 消息缺少必填的 `tool_call_id`。

## 3. 修复方案

更新 `protocols/scripts/provider-custom-adapter.js`（保持 100% 英文声明规范），在 `build_request` 遍历 `input.messages` 时完整透传非空 `tool_calls` 数组与 `tool_call_id` 字段。
