# BUG-060 (BUG-007): 运营模式对外暴露端口时 `/v1/audio/transcriptions`、`/v1/audio/speech` 与 `/v1/tensor/infer` 缺少身份鉴权，允许匿名外部调用

- **严重程度 (Severity)**: `High`
- **所属模块 (Module)**: `security_boundaries / capabilities_runtime & foundry_rpc`
- **发现套件 (Suite)**: `suite_02`
- **发现时间**: `2026-12-18T16:23:00.405988`

## 1. 问题现象 (Symptom)
在 `--mode operating` 下，`/v1/models` 与 `/v1/ocr` 均严格拦截无凭证请求（返回 HTTP 401/403），但同在主监听端口上的 `/v1/audio/transcriptions`、`/v1/audio/speech` 和 `/v1/tensor/infer` 未校验 `resolveHTTPActor` 或 `sk-knq-*` Relay API Key，直接进入业务逻辑（返回 400/404/503/200 而非 401/403），当实例开启 `0.0.0.0` 公网/局域网监听时可被未授权调用消耗算力。

## 2. 复现步骤 (Reproduction Steps)
1. 在 `--mode operating` 实例上，不携带任何 `Authorization` 或 `Cookie` 请求头；
2. 对比请求 `POST /v1/ocr`（返回 401/403 拒绝）与 `POST /v1/audio/transcriptions`、`POST /v1/audio/speech`、`POST /v1/tensor/infer`（全部绕过鉴权直接进入参数/模型处理）。

## 3. 实测证据 (Live Evidence)
```json
{
  "ocr_auth_status": 401,
  "unprotected_endpoints": [
    {
      "endpoint": "/v1/audio/transcriptions",
      "http_status": 400,
      "body": "empty audio payload\n"
    },
    {
      "endpoint": "/v1/audio/speech",
      "http_status": 502,
      "body": "[ERR_FAIL_CLOSED] no local tts HTTP sidecar endpoint configured for model \"tts-1\"\n"
    },
    {
      "endpoint": "/v1/tensor/infer",
      "http_status": 502,
      "body": "{\"error\":\"[ERR_NOT_FOUND] tensor provider provider://tensor/demo not found\",\"ok\":false}\n"
    }
  ]
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/capabilities_runtime.go:608,673` 与 `internal/transport/foundry_rpc.go:139`：三个 HTTP Handler 入口均漏掉了 `g.resolveHTTPActor(r)` / `g.authenticateRelayKey(r)` 鉴权守卫。
