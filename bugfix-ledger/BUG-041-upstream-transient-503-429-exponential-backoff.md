# BUG-041: HTTP 智能源与聚合站目录发现缺少瞬态过载（`HTTP 429 / 502 / 503 / 504`）及连接池 `EOF` 指数退避重试

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-01` Google Gemini Native 算力尖峰与 APIYI `provider.hub.discover` 连接池复用）
- **严重级别**：**Medium-High**（云端模型如 `gemini-3.5-flash-lite` 遇瞬态 `HTTP 503 UNAVAILABLE` 或聚合站 `/v1/models` 连续请求遇 Cloudflare Keep-Alive 连接池 `EOF` 时，0 次退避直接报错中断）
- **涉及文件**：
  - `kernuq/internal/provider/provider.go`
  - `kernuq/internal/provider/gemini.go`
  - `kernuq/internal/provider/hub_router.go`
  - `kernuq/internal/provider/media_delivery.go`
  - `kernuq/internal/provider/custom_script.go`
  - `kernuq/internal/provider/provider_http_test.go`

## 1. 现象复现

在 `LH-01` 连续压测 Google Gemini 官方接口时，上游偶发返回瞬态算力拥塞：
```json
{
  "error": {
    "code": 503,
    "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.",
    "status": "UNAVAILABLE"
  }
}
```
由于 `GeminiProvider`、`OpenAICompatibleProvider`、`AnthropicMessagesProvider` 与 `CustomScriptProvider` 在 `hc.Do(req)` 阶段没有任何 pre-stream 退避重试，瞬态 1~2 秒即可恢复的 `503/429` 直接导致当前推理步骤失败。

## 2. 根因与修复方案

- **根因**：所有 HTTP Provider 适配器在发送 POST 请求时仅构造单次 `bytes.NewReader(payload)` 并调用一次 `hc.Do(req)`，未区分永久性错误（`400/401/403/404`）与流建立前的瞬态网关过载（`429/502/503/504/520/522/524/529` 及建连重置）。
- **修复**：
  1. 在 `internal/provider/provider.go` 中实现统一的 `doRequestWithTransientRetry(ctx, hc, buildReq)`：仅针对流建立前的瞬态状态码（`429/502/503/504/520/522/524/529`）与未响应前的连接中断执行最多 3 次有界指数退避重试（`800ms` -> `1800ms` -> `3200ms`，并支持解析 `<= 6s` 的 `Retry-After` 响应头，随时响应 `ctx.Done()` 取消）；
  2. 每次重试均通过 `buildReq()` 重新基于原始 `payload` 构造全新的 `bytes.NewReader` 请求体并排空关闭前一次错误响应 `Body`，保证 POST 请求体 100% 完整重放且绝不阻塞 `400/401/403/307` 等确定性状态码；
  3. 全量接入 `OpenAICompatibleProvider`、`AnthropicMessagesProvider`、`GeminiProvider`、`CustomScriptProvider`（含 `GenerateStream`、`HealthCheck`、`ListModels`）、`VendorHub` 模型目录发现（`fetchOpenAIRichModels` / `fetchGeminiRichModels`）与签名媒体产物下载（`DownloadDeliveredAsset`），并由 `isTransientTransportError` 精准识别连接池 `EOF` / `connection reset` / 套接字超时（同时对 `x509`、`ssrf`、`connection refused` 零延迟快速失败），新增 `TestTransientHTTP503And429ExponentialBackoffRecovery` 竞态单测验证无感自愈。
