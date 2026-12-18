# BUG-059 (BUG-006): Webhook 接入通道 (`POST /webhooks/{slug}`) 缺少持久化路由绑定表与配置 RPC，合法事件验签后始终落入 `recorded_unrouted` 无法触发智能体或编队

- **严重程度 (Severity)**: `Medium`
- **所属模块 (Module)**: `communication_channels / nexus_ingress`
- **发现套件 (Suite)**: `suite_02`
- **发现时间**: `2026-12-18T16:23:00.404838`

## 1. 问题现象 (Symptom)
通过 `console.workspace.settings.webhook` 保存并启用 `channel://webhook/ingress/qa-hook` 后，外部携带合法 HMAC-SHA256 签名请求 `POST /webhooks/qa-hook` 能通过验签与幂等校验，但返回 `status: "recorded_unrouted"`，无法在控制台或通过 RPC 配置将该 Webhook 路由到指定 `agent://` 或 `org://formation/*`。

## 2. 复现步骤 (Reproduction Steps)
1. 调用 `console.workspace.settings.webhook` 创建 `channel://webhook/ingress/qa-hook` (`hmac_sha256`)；
2. 计算 `X-Hub-Signature-256` 调用 `POST /webhooks/qa-hook`；
3. 返回 HTTP 202 `{"status":"recorded_unrouted", ...}`，且遍查 RPC 命名空间无 `IngressRouter.AddRoute` 对应的持久化配置接口。

## 3. 实测证据 (Live Evidence)
```json
{
  "first_delivery": {
    "http_status": 202,
    "status": "recorded_unrouted",
    "event_id": "inb_1797582180404_11"
  },
  "duplicate_delivery": {
    "http_status": 202,
    "status": "duplicate_ignored",
    "event_id": "inb_1797582180404_11"
  }
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `pkg/kernuqcli/main.go:923-924` 与 `internal/nexus/nexus.go:101`：`IngressRouter` 仅在内存中提供 `AddRoute` 方法（仅单元测试调用），未绑定 SQLite 路由规则表或管理 RPC，且 `ResolveConsoleWebhook` 未设置 `FallbackToCortex` 或目标 `TargetURI`。
