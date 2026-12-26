# BUG-CODE-005: `kernuq code ... --json` 在后台 RPC 错误时输出中文纯文本而非 JSON，破坏脚本与 Agent 解析

- **严重程度 (Severity)**: `Medium`
- **所属模块 (Module)**: `kernuq code` CLI (`--json` 输出契约)
- **测试版本**: `kernuq 1.0.0-canary.20261226.44.g6271144 [canary] (KSP 1.0.0, linux/amd64, tier=std)`
- **发现时间**: 2026-12-26（UTC+8）

## 1. 问题概述
在调用 `kernuq code` 子命令并显式传入 `--json` 时，客户端本地参数校验失败会输出标准 JSON 错误对象（`{"error":{...}}`），但后台守护进程 RPC 返回的业务错误（如 `ERR_NOT_FOUND`、`ERR_INVALID_ARGUMENT`）却直接以纯文本 `error: ERR_...: ...` 打印，导致自动化脚本或 AI Agent 对 `--json` 输出执行 `JSON.parse` 时崩溃。

## 2. 复现步骤
分别执行以下两条均带 `--json` 的命令：
```bash
# 1. 客户端参数错误
kernuq code create-project --display-name "" --json

# 2. 守护进程 RPC 业务错误（不存在的项目 ID / 非法 egress-policy）
kernuq code get-project --project-id "nonexistent_id_check" --json
kernuq code update-project --project-id "$PROJECT_ID" --egress-policy "bogus_policy" --json
```

## 3. 预期结果
只要用户传入 `--json`，无论错误来自本地参数解析还是守护进程 RPC，均应统一输出结构化 JSON 错误对象（如 `{"error":{"code":"ERR_NOT_FOUND","message":"..."}}`）。

## 4. 实际结果
```text
# 客户端参数错误 -> JSON
{"error":{"code":"ERR_INVALID_ARGUMENT","message":"[ERR_INVALID_ARGUMENT] Invalid operation or arguments. See kernuq manual code."}}

# 守护进程 RPC 错误 -> 非 JSON 纯文本
error: ERR_NOT_FOUND: 当前空间内不存在所请求的代码项目或产物。
error: ERR_INVALID_ARGUMENT: 代码工作区请求格式或参数无效。
```

## 5. 修复建议
在 `kernuq code` CLI 统一错误处理路径：当 `--json` 为 `true` 时，所有 RPC 错误均序列化为 `{"error":{"code":...,"message":...}}` 输出，保持与客户端错误格式一致。
