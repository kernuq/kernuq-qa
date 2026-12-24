# DGX Spark B · 电脑控制与远程浏览器借用（Browser Borrow & Computer-Use）全链路测试用例集与验收记录

- **测试节点**: **DGX Spark B**（`aitopatom-88b2` · 内网 `192.168.10.26` · 公网受控入口 `https://142.111.143.115/c/*` · 控制台本地 SSH 回环隧道）
- **被借用受控电脑**: **`YYZZ01`**（Windows 11 `windows/amd64`，通过本机 `UU远程` 操控 Chrome 浏览器与 Windows PowerShell `kernuq-helper.exe`）
- **基线与修复分支**: 基线 `origin/dev-film` @ `6a0d1d2d` → 隔离工作树分支 `fix/borrow-computer-control-1224`（编译 Linux `arm64` 二进制 + 6 平台 `kernuq-helper` 仅热部署至 DGX Spark B）
- **智能供给源**: 基线本地 `qwen4-35b-a3b-ud-q4_k_xl` + 聚合多模态视觉模型 **`gpt-6.2-sol`**（`provider://llm/a6api/gpt-6.2-sol`）
- **归档批次**: [`runs/spark-1223-borrow/`](../../runs/spark-1223-borrow/report.md)（[`summary.json`](../../runs/spark-1223-borrow/summary.json) · [`report.html`](../../runs/spark-1223-borrow/report.html)）

---

## 测试用例矩阵与最终回归结论（`BORROW-01` ～ `BORROW-10` 全部 `PASS`）

| 用例 ID | 测试模块与能力点 | 操作表面 | 关联修复缺陷 | 最终结论 | 关键证据与截图 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `BORROW-01` | 借用租约签发、斜杠菜单排版与输入框清空 | 浏览器控制台（Cortex `/borrow`） | [`BUG-091`](../../bugfix-ledger/BUG-091-omnibar-borrow-composer-clear-and-pending-revoke.md) | **PASS** | `/power borrow` 单行不折行，`/borrow` 提交后输入框立即清空为 `""`，签发 443 公网可达 `cul_*` 卡片（`borrow-01-fixed-card-and-empty-composer.png`） |
| `BORROW-02` | 对端浏览器认领握手、Gear-2 状态识别与全屏推流 | `YYZZ01` Chrome `/c/{lease_id}` ⇄ Spark B 控制台 | [`BUG-089`](../../bugfix-ledger/BUG-089-peer-terminal-ws-cu-session-auth-and-wasm-shell-mode.md) | **PASS** | `YYZZ01` 认领 `cul_33df796bd31b608ae466` 并共享整个屏幕；未启 Helper 时卡片准确显示 `windows · WASM · browser_fetch`（`step_124_shot_1_gear2_card.png`） |
| `BORROW-03` | 自签名裸 IP HTTPS 下 `kernuq-helper.exe` 一键引导与 Gear-3 配对 | `YYZZ01` Chrome + Windows PowerShell (`127.0.0.1:17681`) | [`BUG-088`](../../bugfix-ledger/BUG-088-self-signed-ip-https-kernuq-helper-bootstrap.md) | **PASS** | 新版 `curl.exe -fsSLk` 命令在 `YYZZ01` PowerShell 5.1 一次性下载启动 `kernuq-helper.exe`，卡片自动跃迁为 `Native PTY · helper_tcp`（`borrow-03b-fixed-ps1-helper-connected.png`） |
| `BORROW-04` | 控制台「查看对端屏幕」1080p 实时远程桌面与按需发图 | 浏览器控制台 `PeerDesktopWindow` | [`BUG-086`](../../bugfix-ledger/BUG-086-krbp-screen-capture-full-jpeg-and-http1-stream.md) | **PASS** | 完整呈现 `1920×1080` `YYZZ01` 桌面（无局部裁剪黑屏、无 HTTP/1.1 6 连接死锁），`Send screenshot to Agent` 一键上传注入输入框（`step_211_shot_1_borrow06_peer_screen_notepad.png`） |
| `BORROW-05` | Console Cortex 调用 `browser_computer_use` 多模态视觉看屏 | 浏览器控制台 Cortex Agent (`gpt-6.2-sol`) | [`BUG-087`](../../bugfix-ledger/BUG-087-console-cortex-browser-computer-use-and-tool-vision-budget.md) | **PASS** | Cortex 调用 `browser_computer_use(action="screenshot")`（`38s`，无预算误耗尽），完整准确识别 `YYZZ01` 浏览器标签页、五张功能卡片及 Windows 11 任务栏（`borrow-05-fixed-cortex-vision-screenshot.png`） |
| `BORROW-06` | Agent 操控对端电脑鼠标与键盘跨应用交互（Windows 记事本） | 浏览器控制台 Cortex Agent ⇄ `YYZZ01` 桌面 | [`BUG-087`](../../bugfix-ledger/BUG-087-console-cortex-browser-computer-use-and-tool-vision-budget.md) | **PASS** | Agent 在 `YYZZ01` 拉起 `notepad.exe`、看屏定位、`left_click` 聚焦并通过 `clipboard_paste` 写入 `"Hello from DGX Spark B Kernuq Agent controlling YYZZ01!"` 后二次截屏复核（`borrow-06-yyzz01-host-notepad-proof.png`） |
| `BORROW-07` | 对端宿主机流式终端（`/terminal/ws` `PTY Live`）与 Agent `shell_exec` | 控制台「借用 Terminal」 & Cortex Agent | [`BUG-089`](../../bugfix-ledger/BUG-089-peer-terminal-ws-cu-session-auth-and-wasm-shell-mode.md) | **PASS** | 借用终端建立 `PTY Live` 原生交互连接（`PS C:\Users\payhon>`），实时返回 `hostname=yyzz01`、`whoami=yyzz01\payhon`（`step_182_shot_1_gear3_live_pty.png`） |
| `BORROW-08` | 对端文件系统读写、网络出口借用与 CORS / `.env` / SSRF 围栏 | Cortex Agent & 「借用 浏览器」 (`/peer-proxy/`) | [`BUG-090`](../../bugfix-ledger/BUG-090-peer-proxy-cors-diagnostic-and-helper-fs-bridge.md) | **PASS** | Gear-2 下跨域展示 `kernuq-helper` 引导卡片（`step_128_shot_1_gear2_borrow_browser_diag.png`）；Gear-3 下 `https://example.com` 免 CORS 200 直通（`step_191_shot_1_gear3_borrow_browser_ok.png`），`.env` 与 `127.0.0.1:17681` / 元数据地址受安全围栏保护 |
| `BORROW-09` | 注册持久化工作环境（`compute://browser-pc/*`）与 `@compute` 引用执行 | 控制台卡片保存 & `@compute` 选择器 | — | **PASS** | 点击 `+ Save to workspace environments` 注册 `compute://browser-pc/cu_3a9b858ebef72b47`，`@compute` 下拉可选并在 `YYZZ01` 完成文件写入与读回校验（`step_300` / `step_306`） |
| `BORROW-10` | 脊髓级急停断路（`EmergencyBrake`）与待连接/已连接一键撤销 | Cortex Agent & `PeerBorrowCard` `× Revoke` | [`BUG-091`](../../bugfix-ledger/BUG-091-omnibar-borrow-composer-clear-and-pending-revoke.md) | **PASS** | `emergency_stop` 触发后紧随的 `click(500,500)` 立即被 `[ERR_FAIL_CLOSED] EMERGENCY_STOP` 物理拦截（`step_308`）；`close_session` 与卡片 `× Revoke` 即时切换 `Revoked` 并切断会话（`borrow-10-fixed-ui-revoked-final.png`） |
