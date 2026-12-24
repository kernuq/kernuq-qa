# DGX Spark B · 电脑控制与浏览器借用（Computer Control via Browser Borrow）端到端实测与边测边修报告

- **运行批次**: `spark-1223-borrow`
- **被测集群实例**: **DGX Spark B**（`aitopatom-88b2`，内网 `192.168.10.26`，`linux/arm64`，NVIDIA GB10 128GB UMA；全程严格隔离部署，未触碰或重启 Spark A / C / D 节点）
- **被借用远程电脑**: **`YYZZ01`**（Windows 11 `windows/amd64`，通过 macOS `UU远程` 操控其 Chrome 浏览器与 Windows PowerShell 5.1）
- **代码分支**: 基于最新 `origin/dev-film` (`6a0d1d2d`) 创建独立工作树 `.claude/worktrees/borrow-computer-control-fix/kernuq`（分支 `fix/borrow-computer-control-1224`）
- **测试总览**: **10 / 10 用例全部通过（100% PASS）**；实测发现并闭环修复 **6 项源码级缺陷**（`BUG-086` ～ `BUG-091`）与 **1 项跳板机网关路由配置问题**。

---

## 一、环境连通性与网关前置打通

1. **公网 `443` 端口免控制台登录透传受控路由**：跳板机 `142.111.143.115` 云防火墙仅对公网开放 `443` 端口（未开放 `20262`）。已在跳板机 HAProxy `:443` 增加 `sparkb_borrow` 规则，将 `/guest.html`、`/c/*`、`/helper/*`、`/_knq_wasm/*`、`/krbp/ws?lease_id=*` 与 `/_pwa/manifest.webmanifest?surface=guest*` 直通转发至 Spark B，并在 Spark B `kernuq-film.service` 配置 `KERNUQ_PUBLIC_URL=https://142.111.143.115` 与全套 6 平台 `CGO_ENABLED=0` `kernuq-helper` 预编译客户端。
2. **`YYZZ01` 网络复位**：关闭 `YYZZ01` 上无节点的系统代理后，`YYZZ01` Chrome 可直接经公网 `https://142.111.143.115/c/cul_*` 毫秒级建立 E2EE KRBP 隧道。

---

## 二、边测边修闭环台账（6 项源码缺陷）

| 缺陷编号 | 严重级别 | 根因定位与修复摘要 | 专档记录 |
| :--- | :---: | :--- | :--- |
| **`BUG-086`** | **P0** | `krbpClient.ts` 帧差采样将画面裁剪为局部脏矩形并编码 `image/webp` 导致 MJPEG 看屏纯黑且破坏 `[0..1000]` 归一化坐标，同时 `PeerWorkspaceHost.tsx` 在 `http:` 下长持双流耗尽 Chromium 6 连接上限。改为全帧 `image/jpeg`、`http:` 单飞轻量轮询、5s WebRTC 信令收敛与按需抓帧发图。 | [BUG-086](../../bugfix-ledger/BUG-086-krbp-screen-capture-full-jpeg-and-http1-stream.md) |
| **`BUG-087`** | **P0** | Console Cortex 缺失 `browser_computer_use` 对称挂载与 `ExtractAndSanitizeToolAssets` 视觉提取；且 `internal/provider` 的 `requestCost` / `FitContext` 将 ~300KB 内联截图 `InlineBase64` 误计为 30 万文本 Token 击穿轮次预算。补齐 Cortex 工具对称挂载、内联二进制多模态 Token 定额扣减（`2048`）及 `gpt-6` 视觉模态规则。 | [BUG-087](../../bugfix-ledger/BUG-087-console-cortex-browser-computer-use-and-tool-vision-budget.md) |
| **`BUG-088`** | **P0** | 裸 IP 自签名 HTTPS（`https://142.111.143.115`）下 Windows PowerShell 5.1 因无公共 CA 证书链报 SSL/TLS 信任失败中断。识别裸 IP / `localhost` / `.local` HTTPS 源，Windows 统一改用内置 `curl.exe -fsSLk` 直连下载启动 `kernuq-helper.exe` 并透传完整权限参数。 | [BUG-088](../../bugfix-ledger/BUG-088-self-signed-ip-https-kernuq-helper-bootstrap.md) |
| **`BUG-089`** | **P1** | `PeerBorrowCard` 仅判断 `'wasm'` 致纯浏览器 `'wasm_shell'` 误显 `Native PTY`；且 `/terminal/ws` 先将 `session=cu_*` 当作 `employee_sessions` 校验返回 403 致已连接 `kernuq-helper` 的终端也被迫降级。修复状态枚举匹配与 `/terminal/ws` 租约优先鉴权。 | [BUG-089](../../bugfix-ledger/BUG-089-peer-terminal-ws-cu-session-auth-and-wasm-shell-mode.md) |
| **`BUG-090`** | **P1** | 纯浏览器模式下「借用浏览器」访问跨域站点裸露 `502 Failed to fetch`，且 `browser_computer_use` `fs_*` 未直通已连接的 `kernuq-helper`。新增独立嵌入 HTML 双语 CORS 引导页与 `execComputerUseFS` 的 `peer.fs.*` 直通（保留 `.env` 拦截）。 | [BUG-090](../../bugfix-ledger/BUG-090-peer-proxy-cors-diagnostic-and-helper-fs-bridge.md) |
| **`BUG-091`** | **P2** | Omnibar 提交 `/borrow` 漏调 `replaceComposer('')` 致残留输入文本、`/power borrow` 徽标折行，且待连接卡片缺少 `× Revoke` 按钮。已全部修复并验证通过。 | [BUG-091](../../bugfix-ledger/BUG-091-omnibar-borrow-composer-clear-and-pending-revoke.md) |

---

## 三、端到端实测过程与关键验证结果（`BORROW-01` ～ `BORROW-10`）

1. **斜杠指令与租约签发（`BORROW-01`）**：在 Spark B 控制台输入 `/power` 验证 `/power borrow` 单行不换行；提交 `/borrow` 后输入框立即清空，生成 `https://142.111.143.115/c/cul_33df796bd31b608ae466#k=...&p=898466`。
2. **纯浏览器 Gear-2 模式校验（`BORROW-02`、`BORROW-05`、`BORROW-08`）**：
   - `YYZZ01` Chrome 打开链接开启全屏共享与自动操控（暂不启动 `kernuq-helper.exe`），控制台卡片准确显示 `Connected · windows · WASM · browser_fetch`；
   - 点击 `Borrow Browser` 访问 `https://example.com`，清晰展示暗色系 `Local Helper Required for Cross-Origin Peer Browsing` 引导卡片；
   - 在控制台向 **`gpt-6.2-sol`** 发送截屏观察指令，Console Cortex 调用 `browser_computer_use(action="screenshot")`（`38s`，零预算异常），完整读出 `YYZZ01` 的 `1920×1080` Chrome 标签页、五张功能卡片及底部 Windows 11 任务栏图标与系统时间。
3. **`kernuq-helper.exe` 一键配对与 Gear-3 满血接管（`BORROW-03`、`BORROW-04`、`BORROW-06`、`BORROW-07`、`BORROW-08`）**：
   - 在 `YYZZ01` Chrome 点击「复制启动命令」并粘贴至 Windows PowerShell 5.1，`curl.exe -fsSLk` 自动下载 `windows-amd64.exe` 并启动监听 `127.0.0.1:17681`，Chrome 显示「桌面助手已就绪」，控制台卡片自动升级为 `windows · Native PTY · helper_tcp`；
   - **原生流式终端（`Borrow Terminal`）**：建立 `PTY Live` 会话（`PS C:\Users\payhon>`），实时执行 `hostname` -> `yyzz01`、`whoami` -> `yyzz01\payhon`；
   - **免 CORS 借用浏览器（`Borrow Browser`）**：通过 `helper_tcp` 成功 `200 OK` 渲染 `https://example.com`；
   - **Agent 实机跨软件键鼠操控（`BORROW-06`）**：向 Console Cortex 下达复合操控指令，Agent 自动调用 `shell_exec` 在 `YYZZ01` 启动 `notepad.exe`，调用 `screenshot` 视觉定位记事本窗口，调用 `left_click` 聚焦编辑区并通过 `clipboard_paste` 写入 `"Hello from DGX Spark B Kernuq Agent controlling YYZZ01!"`，随后二次截屏与 `View Peer Screen`（1080p P2P 60fps）及 `YYZZ01` 宿主机物理截屏三重确认文字真实写入记事本窗口！
4. **环境持久化、脊髓级急停熔断与一键撤销（`BORROW-09`、`BORROW-10`）**：
   - 点击 `+ Save to workspace environments` 将 `compute://browser-pc/cu_3a9b858ebef72b47` 注册入库，在输入框输入 `@compute` 可直接检索引用，并在 `YYZZ01` 完成 `$HOME\.kernuq\spark_b_verify.txt` 落盘与读回确认；
   - 调用 `browser_computer_use(action="emergency_stop")` 触发急停后，紧随其后的 `click(500, 500)` 被 `[ERR_FAIL_CLOSED] EMERGENCY_STOP: session "cu_3a9b858ebef72b47" halted` 物理拦截；
   - 调用 `close_session` 终止会话，并在新签发卡片上点击 `× Revoke` 验证卡片即时切换为 `Revoked` 终态。
