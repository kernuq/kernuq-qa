# BUG-CODE-003: `kernuq manual code` 官方手册 CLI Quickstart 中 4/6 条示例命令无效，直接报 `ERR_INVALID_ARGUMENT`

- **严重程度 (Severity)**: `Medium`
- **所属模块 (Module)**: 内置手册文档 (`kernuq manual code`) / `kernuq code` CLI
- **测试版本**: `kernuq 1.0.0-canary.20261226.44.g6271144 [canary] (KSP 1.0.0, linux/amd64, tier=std)`
- **发现时间**: 2026-12-26（UTC+8）

## 1. 问题概述
执行 `kernuq manual code` 查看官方快速上手文档时，其 **CLI Quickstart** 章节给出的 6 条命令中有 4 条在当前版本根本不存在或参数名已变更，照抄执行全部返回 `ERR_INVALID_ARGUMENT`，并且报错信息还反过来提示用户 `See kernuq manual code.`，形成误导闭环。

## 2. 复现步骤
1. 查看手册：
   ```bash
   kernuq manual code | head -n 20
   ```
   手册给出的 CLI Quickstart 为：
   ```bash
   kernuq code capabilities --json
   kernuq code projects --json
   kernuq code create-project --name "DocAgent" --pinned true --json
   kernuq code inspect-local --path "./DocAgent" --json
   kernuq code candidates --project "$PROJECT_ID" --json
   kernuq helper code --check --json
   ```
2. 逐条执行上述命令。

## 3. 预期结果
官方内置手册 `kernuq manual code` 中的 CLI Quickstart 示例应与当前二进制实际子命令和参数完全一致，能够直接执行通过。

## 4. 实际结果
仅第 1 条与第 6 条成功，中间 4 条全部报错：
```text
$ kernuq code projects --json
{"error":{"code":"ERR_INVALID_ARGUMENT","message":"[ERR_INVALID_ARGUMENT] Invalid operation or arguments. See kernuq manual code."}}

$ kernuq code create-project --name TestDoc --pinned true --json
{"error":{"code":"ERR_INVALID_ARGUMENT","message":"[ERR_INVALID_ARGUMENT] Invalid operation or arguments. See kernuq manual code."}}

$ kernuq code inspect-local --path ~/qa-demo-calc --json
{"error":{"code":"ERR_INVALID_ARGUMENT","message":"[ERR_INVALID_ARGUMENT] Invalid operation or arguments. See kernuq manual code."}}

$ kernuq code candidates --project "$PROJECT_ID" --json
{"error":{"code":"ERR_INVALID_ARGUMENT","message":"[ERR_INVALID_ARGUMENT] Invalid operation or arguments. See kernuq manual code."}}
```
对照 `kernuq code --help`，当前实际命令/参数为：
- `list-projects`（而非 `projects`）
- `create-project --display-name ...`（而非 `--name`）
- `list-candidates --project-id ...`（而非 `candidates --project`）
- 无 `inspect-local` 子命令

## 5. 修复建议
同步更新 `kernuq manual code` 中的 CLI Quickstart 与相关命令示例，或为旧命令名/参数提供兼容别名，并在 CI 中增加手册示例命令校验。
