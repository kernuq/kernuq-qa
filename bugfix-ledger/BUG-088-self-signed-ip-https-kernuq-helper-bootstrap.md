# BUG-088　裸 IP 与局域网自签名 HTTPS 部署下 kernuq-helper 一键启动命令因 SSL/TLS 证书校验失败中断

- **发现阶段**: DGX Spark B 电脑控制与浏览器借用实测 · `BORROW-03`
- **所属模块**: `internal/transport/client_host.go`、`apps/console-prototype/src/guest/GuestAssistApp.tsx`、`internal/computeruse/assets/guest_portal.html`、`protocols/scripts/install_kernuq_helper.sh`、`protocols/scripts/install_kernuq_helper.ps1`
- **严重级别**: **High (P0)**
- **状态**: 已修复并经 `YYZZ01` Windows 11 PowerShell 5.1 实机回归通过

## 1. 触发指令与原始异常现象

在 `YYZZ01`（Windows 11）打开 `https://142.111.143.115/c/cul_*` 访客授权页，复制页面展示的「本机桌面助手 (`127.0.0.1:17681`)」启动命令并在 Windows PowerShell 5.1 执行时，立即报错中断：
`基础连接已经关闭: 未能为 SSL/TLS 安全通道建立信任关系`（见 [`borrow-03a-ps1-tls-bug-and-screen-roi.png`](../runs/spark-1223-borrow/screenshots/borrow-03a-ps1-tls-bug-and-screen-roi.png)）；同时旧版 Windows 命令未透传 `--port` 与已勾选的 `--allow-shell` / `--allow-net` / `--allow-fs` 权限标志。

## 2. 根因代码定位

当 `kernuq` 实例通过公网裸 IP（如 `https://142.111.143.115`）、局域网 IP、`localhost` 或 `.local` 自签名 HTTPS 暴露受控入口时，证书不具备公共根 CA 信任链。旧版 `GuestAssistApp.tsx`、`client_host.go` 与 `install_kernuq_helper.{sh,ps1}` 无条件使用严格 CA 校验请求安装脚本，在自签名裸 IP HTTPS 场景下必然握手失败。

## 3. 修复方案

1. 在 `client_host.go`、`GuestAssistApp.tsx` 与 `guest_portal.html` 新增 `originNeedsInsecureTLS` 判定：仅当 HTTPS 源的主机名为裸 IPv4/IPv6、`localhost` 或 `.local`/`.lan`/`.internal` 本地尾缀时启用 `-k` / `--insecure`，常规公网域名保持严格 CA 证书校验。
2. Windows 一键命令改为使用系统内置 `curl.exe -fsSL`（裸 IP/本地自签 HTTPS 自动带 `-fsSLk`）直连下载 `/helper/bin/windows-$a.exe` 至 `$HOME\.kernuq\bin\kernuq-helper.exe`，并显式传入 `--origin`、`--port`、`--token` 及 `--allow-shell` / `--allow-net` / `--allow-fs` 启动二进制。
3. `protocols/scripts/install_kernuq_helper.sh` 与 `install_kernuq_helper.ps1` 同步支持 `--insecure` / `-Insecure` 及裸 IP 自签 HTTPS 自动识别（保持纯 7-bit ASCII LF 编码通过脚本门禁）。

## 4. 复测回归证据

在 `YYZZ01` Chrome 复制新版启动命令并在同一 Windows PowerShell 5.1 窗口直接粘贴回车，一次性下载 `windows-amd64.exe` 并成功启动 `Kernuq Helper (windows/amd64) listening on http://127.0.0.1:17681`，Chrome 页面即时切换为绿标「桌面助手已就绪」。同一终端窗口前后对比证据见 [`borrow-03b-fixed-ps1-helper-connected.png`](../runs/spark-1223-borrow/screenshots/borrow-03b-fixed-ps1-helper-connected.png)。
