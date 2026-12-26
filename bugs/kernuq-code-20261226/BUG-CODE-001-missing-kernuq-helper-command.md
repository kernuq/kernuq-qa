# BUG-CODE-001: 官方安装脚本未安装 `kernuq-helper`，但 Kernuq Code「Connect this computer」引导执行 `kernuq-helper code` 导致报 `command not found`

- **严重程度 (Severity)**: `High`
- **所属模块 (Module)**: 安装器 (`canary.kernuq.com/install.sh`) / Kernuq Code Web UI 首次配对引导
- **测试版本**: `kernuq 1.0.0-canary.20261226.44.g6271144 [canary] (KSP 1.0.0, linux/amd64, tier=std)`
- **发现时间**: 2026-12-26（UTC+8）

## 1. 问题概述
从 0 执行官方一键脚本安装最新版 Kernuq 并打开内置应用 **Kernuq Code** 后，点击页面主按钮 **「Connect this computer」**，弹窗展示的复制命令为 `kernuq-helper code --origin http://127.0.0.1:20260`。但官方安装脚本仅在 `~/.kernuq/bin/` 下安装了 `kernuq` 与 `kernuq-canary`，并未安装或软链接 `kernuq-helper`，导致新用户按指引复制执行必然报错 `command not found`，直接阻塞首次连接本机流程。

## 2. 复现步骤
1. 在干净环境中执行官方安装脚本：
   ```bash
   curl -fsSL https://canary.kernuq.com/install.sh | sh
   ```
2. 启动服务并打开控制台：
   ```bash
   kernuq serve -d --ui
   ```
3. 浏览器打开 `http://127.0.0.1:20260/` → 进入 **Kernuq Code** → 点击 **Connect this computer**。
4. 复制弹窗中展示的命令并在终端执行：
   ```bash
   kernuq-helper code --origin http://127.0.0.1:20260
   ```

## 3. 预期结果
用户直接复制并执行 UI 引导的命令即可启动本地 Code Helper 并完成配对（或者安装脚本同步创建 `kernuq-helper -> kernuq` 软链接，或者 UI 展示实际可用的 `kernuq helper code --origin http://127.0.0.1:20260`）。

## 4. 实际结果
终端执行 `which kernuq-helper` 与弹窗命令均失败，`~/.kernuq/bin/` 目录中不存在 `kernuq-helper`：
```text
$ which kernuq-helper
NOT FOUND IN PATH

$ ls -la ~/.kernuq/bin/
-rwxr-xr-x 1 box box 86979280 Dec 26 17:13 kernuq
lrwxrwxrwx 1 box box       28 Dec 26 17:13 kernuq-canary -> /home/box/.kernuq/bin/kernuq
```
将命令手动改为 `kernuq helper code --origin http://127.0.0.1:20260` 后，服务才正常监听 `http://127.0.0.1:17682`。

## 5. 修复建议
1. 将 Web UI「Connect a device → This computer」弹窗中的命令统一改为 `kernuq helper code --origin <origin>`；
2. 同时可在官方 `install.sh` 中补充创建 `kernuq-helper -> kernuq` 软链接，确保历史文档与外部教程中的 `kernuq-helper` 命令同样可用。
