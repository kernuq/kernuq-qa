# BUG-CODE-004: 应用候选补丁写回时在用户 Git 仓库内生成未忽略的 `.kernuq-local/` 目录，污染 `git status`

- **严重程度 (Severity)**: `Medium`
- **所属模块 (Module)**: Kernuq Code 本地补丁写回与备份恢复 (WAL Preimage)
- **测试版本**: `kernuq 1.0.0-canary.20261226.44.g6271144 [canary] (KSP 1.0.0, linux/amd64, tier=std)`
- **发现时间**: 2026-12-26（UTC+8）

## 1. 问题概述
在 Kernuq Code 中对已绑定的 Git 仓库执行 Change 任务并点击 **Apply selected changes** 确认写回后，系统将原文件预映像（preimage）与 `wal.json` 写入目标 Git 仓库根目录下的 `.kernuq-local/recovery/<permit-id>/`，但未将 `.kernuq-local/` 写入 `.git/info/exclude`，也未存放在 `~/.kernuq/data/` 下。这会导致用户的 `git status` 出现未跟踪目录 `?? .kernuq-local/`，一旦用户执行 `git add .` 就会误将内部恢复文件提交到代码仓库。

## 2. 复现步骤
1. 初始化一个干净的本地 Git 仓库并在 Kernuq Code 中绑定（勾选 `Allow proposed changes`）。
2. 使用 `Change` 模式生成一个修改文件的候选补丁。
3. 点击 **View changes** → **Apply selected changes** → 在 Permit 确认弹窗中再次点击 **Apply selected changes**。
4. 在目标 Git 仓库中执行 `git status -s` 与查看 `.git/info/exclude`。

## 3. 预期结果
补丁写回的备份与 WAL 恢复数据不应污染用户 Git 仓库的工作树状态（建议默认存放在 `~/.kernuq/data/code-recovery/...`，或在必须存放于项目目录时自动向 `.git/info/exclude` 追加 `.kernuq-local/`）。

## 4. 实际结果
```text
$ git status -s
 M src/calc.js
 M test/calc.test.js
?? .kernuq-local/

$ find .kernuq-local -maxdepth 4
.kernuq-local
.kernuq-local/recovery
.kernuq-local/recovery/cperm_f180abe6-1c2d-4ad0-a71f-08bad4055416
.kernuq-local/recovery/cperm_f180abe6-1c2d-4ad0-a71f-08bad4055416/preimage
.kernuq-local/recovery/cperm_f180abe6-1c2d-4ad0-a71f-08bad4055416/wal.json
```
且 `.git/info/exclude` 中未添加任何忽略规则。

## 5. 修复建议
将写回前的 preimage 备份与 `wal.json` 迁移至 Kernuq 自身的数据目录（如 `~/.kernuq/data/code-recovery/<project-id>/<permit-id>/`），或至少在 Git 仓库写入 `.kernuq-local/` 时幂等追加到 `.git/info/exclude`。
