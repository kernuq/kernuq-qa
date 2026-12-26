# BUG-CODE-006: Diff 抽屉中的「Draft commit & PR」仅允许选择外部 CLI Agent，无法复用已配置的内置实例模型

- **严重程度 (Severity)**: `Low`
- **所属模块 (Module)**: Kernuq Code Web UI（Diff 抽屉 / `Draft commit & PR`）
- **测试版本**: `kernuq 1.0.0-canary.20261226.44.g6271144 [canary] (KSP 1.0.0, linux/amd64, tier=std)`
- **发现时间**: 2026-12-26（UTC+8）

## 1. 问题概述
在未安装外部编码 CLI（如 Claude Code / Codex CLI）、仅在 Kernuq 内配置了 OpenAI 兼容模型（`gpt-6.2-sol`）的环境中，Review 和 Change 模式都可以顺畅调用内置实例模型生成候选补丁；但当用户打开候选补丁 Diff 抽屉并点击 **「Draft commit & PR」** 时，弹窗中的 `Agent 1` 下拉框只允许选择外部 CLI Agent，提示 `Install a supported CLI on the instance host and sign in, then retry.`，且 **Start read-only draft** 按钮永久置灰，无法使用刚刚生成该补丁的内置实例模型来起草 Commit 信息与 PR 说明。

## 2. 复现步骤
1. 在未安装任何外部编码 CLI（`kernuq code adapter list` 无已安装项）的主机上，通过 `kernuq provider save` 配置可用模型（如 `gpt-6.2-sol`）。
2. 在 Kernuq Code 中打开本地 Git 仓库，使用 `Use active model · gpt-6.2-sol` 在 `Change` 模式下生成候选补丁。
3. 点击 **View changes** 打开 Diff 抽屉，再点击 **Draft commit & PR**。

## 3. 预期结果
既然内置实例模型（`Use active model · gpt-6.2-sol`）已具备读取补丁并生成变更的能力，`Draft commit & PR` 应支持直接选用当前内置实例模型起草只读的 Commit Message / PR 描述（或明确说明并允许回退至内置模型）。

## 4. 实际结果
弹窗中 `Agent 1` 下拉框显示 `Choose an agent` 且无可选内置模型，下方提示：
```text
Install a supported CLI on the instance host and sign in, then retry.
```
主操作按钮 `Start read-only draft` 处于禁用状态，纯 API 模型用户无法使用此功能。

## 5. 修复建议
在 `Draft commit & PR` 的执行器选择器中增加 `Use active model (<model-id>)` 选项，允许内置模型基于候选补丁与近期提交风格起草只读 Commit/PR 草案。
