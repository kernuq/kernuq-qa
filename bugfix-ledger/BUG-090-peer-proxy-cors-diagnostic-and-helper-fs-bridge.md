# BUG-090　纯浏览器模式下借用浏览器跨域裸露 502 Failed to fetch 且 browser_computer_use fs_* 未直通 kernuq-helper

- **发现阶段**: DGX Spark B 电脑控制与浏览器借用实测 · `BORROW-08`
- **所属模块**: `internal/transport/peer_workbench.go`、`internal/transport/assets/peer_proxy_diagnostic.html`、`apps/console-prototype/src/lib/krbpClient.ts`、`internal/drivers/builtin/computer_use_tools.go`、`internal/i18n/catalogs/{en,zh-CN}.json`
- **严重级别**: **Medium-High (P1)**
- **状态**: 已修复并经 DGX Spark B + `YYZZ01` 实机回归通过

## 1. 触发指令与原始异常现象

1. 在 `YYZZ01` 处于纯浏览器模式（未启动 `kernuq-helper.exe`）时，在控制台点击「借用 浏览器（Borrow Browser）」访问 `https://example.com`，内嵌 iframe 直接白底裸露一行 `502 [ERR_INTERNAL] Failed to fetch`，用户无法获知系浏览器同源 CORS 限制及如何解锁。
2. 启动 `kernuq-helper.exe` 后，Agent 调用 `browser_computer_use(action="fs_read", path=".env")` 时，工具仅走 `vfs://client/` 挂载别名解析并报错 `mount unavailable` / `invalid client mount alias`，未走已连接的 `kernuq-helper` 本机文件系统桥接。

## 2. 根因代码定位

1. `krbpClient.ts` 的 `peer.net.fetch` 在 `!helperConnected` 时直接调用浏览器 `window.fetch(targetUrl)`，跨域无 CORS 头时抛出 `TypeError: Failed to fetch`，而 `handlePeerBrowserProxy` 直接 `http.Error(w, fErr.Error(), 502)` 输出裸文本。
2. `computer_use_tools.go` 的 `execComputerUseFS` 仅实现了早期 `vfs://client/` 浏览器目录句柄路径，未在 `s.HelperConnected == true` 时将非 `vfs://client/` 路径转发至 `peer.fs.{list,read,write}`。

## 3. 修复方案

1. `krbpClient.ts` 捕获纯浏览器跨域 `fetch` 异常并返回结构化 `CORS_HELPER_REQUIRED` 提示；新增独立嵌入模板 `internal/transport/assets/peer_proxy_diagnostic.html` 与 `internal/i18n` 双语词条（`backend.peer.proxy_cors_*`），在 `/peer-proxy/` 失败时渲染暗色系诊断引导卡片提示启动 `kernuq-helper` 升级至 `helper_tcp`。
2. `execComputerUseFS` 在检测到会话已连接 `kernuq-helper` 且目标路径不属于浏览器 `vfs://client` 挂载别名时，自动通过 `peer.fs.{list,read,write}` 直通宿主机文件系统，完整继承 `kernuq-helper` 对 `.env` 与私钥文件的 `ERR_PERMISSION_DENIED` 安全拦截。

## 4. 复测回归证据

1. 纯浏览器 Gear-2 模式下，`Borrow Browser` 访问 `https://example.com` 清晰渲染暗色系 `Local Helper Required for Cross-Origin Peer Browsing` 引导卡片（[`step_128_shot_1_gear2_borrow_browser_diag.png`](../runs/spark-1223-borrow/screenshots/step_128_shot_1_gear2_borrow_browser_diag.png)）。
2. 启动 `kernuq-helper.exe` 升级至 Gear-3 后，`Borrow Browser` 与 `net_request` 访问 `https://example.com` 均免 CORS 200 直通渲染 `Example Domain`（[`step_191_shot_1_gear3_borrow_browser_ok.png`](../runs/spark-1223-borrow/screenshots/step_191_shot_1_gear3_borrow_browser_ok.png)）。
