# BUG-043: `GenerateConsoleImage` 未剥离 `model` 参数中的 `provider://aigc/*` KSP URI，导致 `model="provider://aigc/auto/image-gen"` 原样透传至上游 HTTP API 报 `503`

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-02` 步 39 `generate_image` 调用）
- **严重级别**：**High**（大模型将 `provider://aigc/auto/image-gen` 或 `provider://aigc/<hub>/<model>` 误填入 `generate_image` 的 `model` 字段而非 `provider_uri` 字段时，内核将整串 `provider://...` URI 当作字面模型 ID 发往上游 `/v1/images/generations`，触发 `no available channels for model provider://aigc/auto/image-gen`）
- **涉及文件**：
  - `kernuq/internal/admin/console_workspace_hubs.go`

## 1. 现象复现

在 `LH-02` 中，模型调用：
```json
{
  "aspect_ratio": "16:9",
  "model": "provider://aigc/auto/image-gen",
  "prompt": "A deep-tone industrial emblem for Aurora FinOps Command Center..."
}
```
上游聚合网关返回 `HTTP 503 (no available channels for model provider://aigc/auto/image-gen)`。

## 2. 根因与修复方案

- **根因**：`GenerateConsoleImage` 仅对 `targetURI`（即 `provider_uri`）识别 `provider://aigc/auto/*` 与 `provider://aigc/<hub>/<model>`，而将 `req.Model`（即 `explicitModel`）不经 URI 解析直接覆盖到所有候选槽位的上游 `model` 字段。
- **修复**：在 `GenerateConsoleImage` 入口检测 `strings.HasPrefix(explicitModel, "provider://")`——若 `targetURI` 为空则自动将该 URI 提升为 `targetURI`；若为具体聚合模型 URI（`SplitHubModelURI`）则提取纯净下游 `model_id`，若为语义变速箱槽位（`provider://aigc/auto/*`）则清空 `explicitModel` 由槽位候选模型各自提供真实 `ModelID`。
