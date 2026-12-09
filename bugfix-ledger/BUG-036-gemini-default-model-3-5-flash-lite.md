# BUG-036: Google Gemini 原生适配器与免费保命电目录默认模型仍指向已对新用户下线的 `gemini-2.5-flash` 触发上游 `HTTP 404`

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-01` Gemini Native 真实 API 验证）
- **严重级别**：**High**（新申请的 Google AI Studio API Key 在未显式指定模型 ID 时首次调用即报 `HTTP 404 NOT_FOUND`）
- **涉及文件**：
  - `kernuq/internal/admin/console_workspace_provider.go`
  - `kernuq/catalogs/lifeline_free_tiers.yaml`
  - `kernuq/catalogs/vendor_hubs.yaml`

## 1. 现象复现

在隔离沙箱实例中通过 `GEMINI_API_KEY` 注册 `protocol="gemini_generate_content"` 并执行多步工具调用时，Google 官方上游 `https://generativelanguage.googleapis.com/v1beta` 返回：

```json
{
  "error": {
    "code": 404,
    "message": "This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements.",
    "status": "NOT_FOUND"
  }
}
```

## 2. 根因与修复方案

- **根因**：虽然 `catalogs/llm_capabilities.yaml` 与 `catalogs/vendor_hubs.yaml` 已收录 `gemini-3.5-flash-lite`（1M 上下文窗口、原生工具与推理能力），但 `saveConsoleProvider`（空 `req.Model` 默认回退）、`listConsoleProviderModels`（模型枚举探针）以及 `catalogs/lifeline_free_tiers.yaml`（`google_ai_studio_free` 预设）仍硬编码旧版 `gemini-2.5-flash`。
- **修复**：将 `console_workspace_provider.go` 的 Gemini 缺省模型与枚举探针、`lifeline_free_tiers.yaml` 的 `google_ai_studio_free` 预设以及 `vendor_hubs.yaml` 的 `multimodal-vision` 预置槽位统一升级为 `gemini-3.5-flash-lite`。复测 `LH-01` 在真实 Google Gemini API 下以 `1906 ms` 零错误完成连续工具调用（`kernel_status` -> `runtime_profile`）。
