# BUG-063 (BUG-010): `app.approve` 审批通过进程型内置应用 (`runtime: python3/node/custom_command`) 后未自动拉起子进程，`app.launch` 打开即报 `503 application is not running`

- **严重程度 (Severity)**: `Medium`
- **所属模块 (Module)**: `apps_scripts_ports / process_app_lifecycle`
- **发现套件 (Suite)**: `suite_04`
- **发现时间**: `2026-12-18T17:02:36.490319`

## 1. 问题现象 (Symptom)
调用 `app.save` 注册进程型内置应用（`runtime: "python3"`）并经 Owner 调用 `app.approve` 审批启用后，`app.launch` 成功签发访问租约 `/apps/<id>/<lease>/`，但实际访问立即返回 `503 application is not running`，必须额外手动调用 `app.restart` 或 `app.start_all` 才能真正拉起托管进程。

## 2. 复现步骤 (Reproduction Steps)
1. `app.save` 保存 `runtime: "python3"` 进程型应用；
2. `app.approve` 审批通过；
3. `app.launch` 获取租约 URL 并请求 `GET /apps/<id>/<lease>/api/ping`，返回 `503 application is not running`；
4. 手动调用 `app.restart` 后再次请求即恢复 `200 OK`。

## 3. 实测证据 (Live Evidence)
```json
{
  "post_approve_http_status": 503,
  "post_approve_body": "application is not running",
  "app_id": "qa-pyapp-84555"
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/apps.go:408-418`：`app.approve` 分支在 `persistApp` 落库与端口同步后，仅在 `!a.Enabled` 时调用 `g.apps.manager.Stop(id)`，缺少 `if a.Enabled && a.Command != "" { g.apps.manager.Start(ctx, a.Spec, true) }` 自动拉起分支。
