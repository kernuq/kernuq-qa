# BUG-066 (BUG-013): `harness.forge_script_tool` 在向任何自定义工作区转子 (`harness://biz/*`、`harness://teams/*`) 绑定锻造工具时必报 `ERR_CONFLICT`

- **严重程度 (Severity)**: `High`
- **所属模块 (Module)**: `harness_studio / forge_script_tool`
- **发现套件 (Suite)**: `suite_05`
- **发现时间**: `2026-12-18T17:19:25.930780`

## 1. 问题现象 (Symptom)
调用 `harness.forge_script_tool` 动态锻造 JS 脚本工具并指定 `harness_uri` 为工作区自定义 Harness（如 `harness://biz/qa-fintech-own`）时，脚本编译试跑与 `res://script/*` 保存均成功，但在最后一步向目标 Harness 写入 `capabilities` 时必然失败返回 `[ERR_CONFLICT] 资源版本已更改，请刷新后重试`。

## 2. 复现步骤 (Reproduction Steps)
调用 `harness.forge_script_tool` 并传入已存在的工作区转子 `harness_uri: "harness://biz/qa-fintech-own"`。

## 3. 实测证据 (Live Evidence)
```json
{
  "forge_with_workspace_harness_error": {
    "code": -32000,
    "ksp_code": "ERR_CONFLICT",
    "message": "[ERR_CONFLICT] 资源版本已更改，请刷新后重试"
  }
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/harness_studio.go:989-994`：`forgeAndBindHarnessScriptTool` 已在第 960 行通过 `eff, _ := hRes.Resolve(...)` 拿到了目标转子当前版本号 `eff.Rev`，但在第 989 行调用 `hRes.SaveOverlay` 时漏传了 `ExpectedRev: eff.Rev`（默认为 `0`）。对于工作区自定义转子，`saveWorkspaceHarness`（`resolver.go:920`）不会自动回查数据库版本，直接以 `expectedRev=0` 调用 `SaveConsoleRevision`，导致更新已有转子永远触发乐观锁版本冲突 `ERR_CONFLICT`。
