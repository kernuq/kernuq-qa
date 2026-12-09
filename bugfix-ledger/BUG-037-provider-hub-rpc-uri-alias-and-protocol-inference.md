# BUG-037: `provider.hub.upsert` / `discover` / `models.set` JSON-RPC 缺少 `uri` 参数别名兼容与缺省协议推断导致自建聚合站报 `ERR_INVALID_ARGUMENT`

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-01` APIYI 聚合供给站接入）
- **严重级别**：**Medium**（外部 CLI / JSON-RPC / Agent 按 `provider.*` 惯例传 `uri` 或省略 `protocol` 时直接报参数错误）
- **涉及文件**：
  - `kernuq/internal/admin/console_workspace_hubs.go`

## 1. 现象复现

调用 `provider.hub.upsert` 传入 `{"uri": "provider://hub/apiyi-qa", "base_url": "https://api.apiyi.com/v1", "api_key": "[REDACTED]"}` 时，接口返回：

```json
{"code": -32000, "ksp_code": "ERR_INVALID_ARGUMENT", "message": "[ERR_INVALID_ARGUMENT] use a provider://hub/<slug> URI"}
```

## 2. 根因与修复方案

- **根因**：
  1. `deleteConsoleHub` 已支持 `hub_uri` 为空时回退读取 `uri` 字段，但同文件的 `saveConsoleHub`、`discoverConsoleHubModels` 与 `setConsoleHubModels` 仅解析 `hub_uri`，未兼容 `uri` 别名；
  2. 自定义聚合站未传 `preset_id` 且省略 `protocol` 时，`saveConsoleHub` 与 `discoverConsoleHubModels` 未根据 `base_url` 推断缺省协议（如标准 `/v1` OpenAI 兼容端点、`generativelanguage.googleapis.com` 原生 Gemini 端点或 `api.anthropic.com`），导致 `!isHubWireProtocol("")` 校验失败。
- **修复**：在 `saveConsoleHub`、`discoverConsoleHubModels` 与 `setConsoleHubModels` 中统一补齐 `uri` -> `hub_uri` 对称兼容，并新增 `inferDefaultHubProtocol(baseURL)` 在未显式传 `protocol` 时自动推断对应协议。
