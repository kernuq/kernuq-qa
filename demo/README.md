# Kernuq 核心能力引用演示门户（`kernuq-qa/demo`）

本目录提供一套**零构建打包依赖（原生 ES Module + Rotor `tokens.css` 设计令牌）**、直接对接**真实运行中 `kernuq` 实例**的能力引用演示 Web 门户，既可作为产品与极客能力的在线交互体验场，也可作为外部第三方 Web 页面嵌入与调用 `kernuq` JSON-RPC / WebSocket 接口的标准参考代码库。

---

## 1. 三种接入运行方式

### 方式 A：一键启动独立演示网关（自动连接已运行的 `kernuq`，若未运行则自动编译拉起隔离实例）

```bash
# 自动探测本机运行中的 kernuq（如 127.0.0.1:7680），无运行实例时自动拉起临时实例，并在 http://127.0.0.1:8788 打开演示页
./demo/start-demo.sh

# 或显式指定已有运行中的 kernuq 实例地址
./demo/start-demo.sh --kernuq http://127.0.0.1:7680 --port 8788
```

`demo/serve.py` 基于纯 Python 标准库 `asyncio` 实现静态托管与透明 HTTP + 二进制 WebSocket（`/rpc`、`/_knq_wasm/*`、`/rpc/ws/vnc/<ticket>`）反向代理，不会覆盖已有 `kernuq` 实例的内置控制台路由。

### 方式 B：直接由 `kernuq` 单文件二进制原生托管（零 Python 进程）

```bash
# 直接将本目录挂载为 kernuq 的主 Web UI（同时内置控制台自动挂载于 /_kernuq/console/）
./demo/start-demo.sh --native-ui --bind 127.0.0.1:7680
# 或对运行中守护进程零重启热切换：
kernuq ui set /Users/payhon/project/kernuq-qa/demo
```

### 方式 C：跨域直连（CORS 参考集成模式）

当 `kernuq` 启动时配置了 `--cors-origin http://127.0.0.1:8788`，可在演示页顶部连接栏直接填入目标 `http://127.0.0.1:7680`（及可选 Bearer Token）跨域调用。

---

## 2. 第一批已上线实时交互演示模块（支持 `?demo=<id>` 深链直达）

### 2.1 `?demo=wasm_linux` — WASM-Linux 五模沙盒全景与双模 L3 VNC 虚拟工位

| 模式卡片 | 对应内核 `preferred_mode` / 架构层 | 实时演示与交互能力 |
| :--- | :--- | :--- |
| **Mode 1 · 纯 WASM-POSIX Linux 沙盒** | `wasm_linux_only` · Tier 1 `wazero` + `posixbox`（支持 `-tags embed_linux_core` 1.5MB OFOC 单文件熔铸） | 实时交互式 POSIX Web 终端（`sandbox.exec`）、4 组一键极客剧本（`grep \| jq \| awk` 管道、内置纯 Go `gitkern` 仓库闭环、`diff -u` / `patch` / `tar` 打包、`.env` 自动脱敏 + `.key` 私钥拦截 + `169.254.169.254` SSRF 护盾红线测试）、合成 Linux FHS 目录浏览与在线编辑器 |
| **Mode 3B · 外骨骼隔离 Chrome + RFB VNC** | `exoskeleton_headless`（桌面端默认优先，`0 MB` 增量下载） | 真实唤醒 `--headless=new` 隔离 Chrome Profile，建立 **RFC 6143 RFB (`003.008`)** 二进制 WebSocket 画面流；支持双向键鼠/剪贴板、3 秒人类礼让锁、`0 MB` 冷休眠、`@e1..@eN` 语义 AXTree 点击、CSV 下载直通 Linux `awk` 分析及 QR/2FA HITL 合规接管 |
| **Mode 3A · Alpine TigerVNC Xvnc 微桌面** | `alpine_xvnc`（无本地浏览器的 Linux 容器/服务端，`~168 MB` OCI 镜像） | 实时切换 `alpine_xvnc` 并探测 `sandbox.wake`：挂载 `vnc.sock` 时直连 X11 `JWM` 桌面，未挂载时验证 **Ring-0 `Fail-Closed`** 物理屏幕保护门禁 |
| **Mode 2 · 浏览器同源 `unkernel` Linux VM** | `wasm_linux_vm` · Tier 2 `compute://browser` | 实时探测 `GET /_knq_wasm/manifest.json`、验证 `/_knq_wasm/vm_host.html` 局部 `COOP/COEP` 与 HTTP `206` Range 分块能力 |
| **Auto · 智能路由矩阵与 Web 接入指南** | `auto_exoskeleton_first` + 多租户三级 RBAC | 实时拉取 `sandbox.runtimes` 目录、一键开通并切换独立员工席位（`demo_wasm_actor`）实测多租户隔离 |

### 2.2 `?demo=browser_linux` — 基于浏览器端的 WASM32 + OPFS Linux 运行环境

- **100% 浏览器 V8 本地执行**：内置状态化浏览器 POSIX Shell（`BrowserLinuxKernel`），通过 `WebAssembly.instantiate` 原生加载执行 83 字节真实 `/bin/fib.wasm` 二进制模块，并支持数据零上传的本地 CSV Tabular SQL（`GROUP BY` 聚合）与 WebCrypto `sha256sum`。
- **OPFS 持久化与 `knq_undo_ring` 时光回滚**：对接浏览器 `navigator.storage.getDirectory()` 持久化存储，任何文件覆写自动压入快照环，支持一键无损回滚；支持 `window.showDirectoryPicker()` 挂载本机目录并执行 `classifyBrowserEntry`（放行 `.git`、过滤 `.crswap`、脱敏 `.env`）。
- **局部同源隔离舱与受控 Git 门禁**：内嵌运行中实例的 `/_knq_wasm/vm_host.html` 算力舱并调用 `krbp.git.approve_push` 签发受保护分支 `refs/heads/main` 推送审批回执。

### 2.3 `?demo=browser_relay` — 借道浏览器（KRBP 反向桥）：屏幕共享 · 远程操控 · 远程终端 · 文件管理

- **零公网 IP 闭环接入**：一键执行 `peer.lease.create` → `POST /c/{lease_id}/claim` → `/krbp/ws`（16 字节 `KRBP` 二进制流帧 + JSON-RPC）→ `peer.lease.register_compute`（注册 `compute://browser-pc/<session_id>`），也可将生成的 `/c/{lease_id}` 链接在任意第二台设备浏览器中打开接入。
- **实时屏幕共享**：支持真实 W3C `getDisplayMedia` 或实时交互画布编码为 16 字节 `KRBP` 二进制 PNG 帧流，主控端通过 `peer.desktop.frame` 实时拉取。
- **远程键鼠操控**：主控端点击画面任意位置自动换算 `[0..1000] × [0..1000]` 归一化坐标调用 `peer.desktop.actuate`，在远程画面实时呈现铜色点击回波准星与状态变更；支持 `view_only` / `confirm_key_steps` / `full_auto` 三档授权及 `Esc × 2`（`< 450ms`）脊髓急停制动（`krbp.computer.emergency_stop`）。
- **远程流式终端**：连接 `ws://.../terminal/ws?lease_id=<lease_id>` 实现双向实时流式 PTY，同时提供 `peer.shell.exec` 无状态命令验证。
- **远程文件管理**：通过 `krbp.vfs.stat` / `krbp.vfs.read` / `krbp.vfs.write` / `krbp.vfs.remove` 与 `krbp.undo` 对远程挂载的 `vfs://client/<session>/edge_workspace` 进行二进制流式读写、删除与一键 OPFS 快照回滚。

### 2.4 `?demo=internal_cockpit` — 实例内部全景驾驶舱：WASM-Linux 运行终端 · 运行桌面 · 混合本地浏览器

- **实例内部 WASM-Linux 实时流式终端**：通过 `ws://.../terminal/ws?compute_uri=compute://builtin/wasm-linux` 直连 `kernuq` 实例内部 `wasmlinux.Substrate`，支持跨命令状态化 `cd`/`export`、`Tab` 补全、`Ctrl+C`，以及**浏览器 ↔ 实例内部 `/home/agent/Uploads` & `/home/agent/Downloads` 文件双向互传**。
- **实例内部实时运行桌面**：直连 `/rpc/ws/vnc/<ticket>` 实时查看并键鼠操控实例内部虚拟桌面（含铜色幽灵光标与剪贴板同步）。
- **混合本地浏览器双引擎工作台**：同屏联动 **Engine A（实例内部隔离 Headless Chrome + `@e1..@eN` AXTree 语义操控）** 与 **Engine B（借道本地浏览器 `peer.net.fetch` + `/peer-proxy/{lease_id}` 内网穿透代理）**，支持通过本地浏览器网络栈访问实例无法直连的内网地址（如 `http://intranet.corp.local/erp-metrics`），并**一键将本地浏览器抓取的内网页面投射进实例内部隔离桌面与 AXTree 语义引擎**。

---

## 3. 目录结构与后续批次扩展约定

- `index.html` / `js/app.js`：可扩展多批次演示外壳（支持 `?demo=<id>` 深链切换、实例地址动态连接与顶部实时 JSON-RPC 抓包抽屉）
- `js/kernuq-sdk.js`：零依赖 `KernuqRpcClient`（JSON-RPC 2.0）与 `KernuqRfbVncClient`（RFB `003.008` 二进制帧解码与键鼠编码）参考 SDK
- `js/kernuq-edge-runtime.js`：浏览器本地 `BrowserLinuxKernel`（WASM + OPFS + Tabular SQL）、`KernuqTerminalWsClient`（`/terminal/ws` 流式终端）与 `KernuqKrbpEdgeAgent`（KRBP 16B 二进制帧反向桥客户端）
- `js/demos/wasm-linux-showcase.js`：模块 1 — WASM-Linux 五模沙盒全景
- `js/demos/browser-linux-showcase.js`：模块 2 — 浏览器端 WASM32 + OPFS Linux 运行环境
- `js/demos/browser-relay-showcase.js`：模块 3 — 借道浏览器屏幕共享、远程操控、远程终端与文件管理
- `js/demos/internal-cockpit-showcase.js`：模块 4 — 实例内部 WASM-Linux 终端、运行桌面与混合本地浏览器驾驶舱
- `labs/target-app.html`：供隔离浏览器加载的跨边界实验靶场（表单语义交互、CSV 导出至共享 Downloads、QR/2FA 人机接管）
- `styles/tokens.css` & `styles/demo.css`：官方 Rotor 转子设计系统令牌（支持 `Dark` 玄墨 / `Light` 宣纸双主题与 `中文` / `EN` 双语实时切换）
