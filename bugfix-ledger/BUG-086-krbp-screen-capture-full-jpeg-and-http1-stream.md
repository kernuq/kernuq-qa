# BUG-086　受控端看屏发送局部裁剪 WebP 补丁致远程桌面黑屏、坐标失真与 HTTP/1.1 连接池饥饿

- **发现阶段**: DGX Spark B 电脑控制与浏览器借用实测 · `BORROW-04`
- **所属模块**: `apps/console-prototype/src/lib/krbpClient.ts`、`apps/console-prototype/src/components/PeerWorkspaceHost.tsx`、`internal/transport/peer_workbench.go`、`internal/krbp/desktop_driver.go`
- **严重级别**: **Critical (P0)**
- **状态**: 已修复并经 DGX Spark B + `YYZZ01` 实机回归通过

## 1. 触发指令与原始异常现象

在 DGX Spark B 控制台签发 `/borrow` 租约并由远程 Windows 11 主机 `YYZZ01` 开启全屏共享后，在控制台点击借用卡片上的「查看对方屏幕（View Peer Screen）」：
1. `PeerDesktopWindow` 悬浮远程桌面视口呈现**纯黑画面**，顶栏「发截图给 Agent（Send screenshot to Agent）」按钮处于禁用态；
2. 随后点击「借用 Terminal」与提交新对话指令时，同源 `http://127.0.0.1:<port>` 上的 `/rpc` 与 `/terminal/ws` 请求卡在 `pending`（浏览器同源 HTTP/1.1 6 连接池耗尽）。

## 2. 根因代码定位

1. **局部脏矩形裁剪与 `image/webp` MJPEG 不兼容**：`krbpClient.ts` 的 `captureVisualFrameNow` 在常规帧差采样（`forceFull == false`）时，将 Canvas 裁剪为仅包含变化区域 `diff.roi`（如 64×64 任务栏时钟块）并编码为 `image/webp` 覆盖 `KRBPHub.LatestVisual`（`guest_portal.html` 静止高清帧同样切换为 `image/webp`）。Chromium 的 `multipart/x-mixed-replace` MJPEG `<img>` 流不支持 `image/webp` 子帧，直接导致黑屏，同时局部碎片破坏了 Agent 截屏所需的 `[0..1000]` 全屏归一化坐标基准。
2. **HTTP/1.1 长流挤占与键名失配**：`PeerWorkspaceHost.tsx` 在 `http:`（HTTP/1.1）源下同时长持 `/peer-desktop-stream/{lease}` 与 `/peer-webrtc-signal/{lease}`（18s 超时），叠加控制台常驻的 `/events/sse` 与 `/locales/events` 后迅速耗尽 Chromium 同源 6 连接上限；此外 `peer_workbench.go` 传入的 `force_recapture` 与 `desktop_driver.go` 检查的 `force_refresh` 键名不一致，且 `canSendScreenshot` 仅依赖 `Boolean(frame?.data_base64)`。

## 3. 修复方案

1. `krbpClient.ts` 与 `guest_portal.html` 中，网格灰度帧差 `diff.dirtyRatio` 仅用于跳过静止空闲帧（保留首帧与 4 秒保活帧），发帧时始终绘制 `[0, 0, 1, 1]` 完整视口并统一编码为 `image/jpeg`。
2. `PeerWorkspaceHost.tsx` 在 `http:` 源下自动停用常驻 MJPEG 长流，改为单飞 `fetchPeerDesktopFrame` 轮询（后台 `capture: false` 读缓存帧，人工键鼠操作后 `capture: true` 抓新帧），WebRTC 信令 SSE 超时收敛至 `5s`，并支持 `sendScreenshotToAgent` 按需抓帧上传。
3. `handlePeerDesktopStream` 在无缓存首帧时异步触发 `screen.capture_once`；`DesktopDriver.Actuate` 同时兼容 `force_refresh` 与 `force_recapture`。

## 4. 复测回归证据

重编译部署至 DGX Spark B 后，在控制台打开 `View Peer Screen`，实时渲染出 `YYZZ01` 完整的 `1920×1080` Windows 11 桌面（后来在 P2P 连通后无缝升级为 60fps 画面），点击 `Send screenshot to Agent` 成功上传并注入 `@[peer-screen-*.jpg](vfs://chat-upload/...)`，页面 `/rpc` 全程零阻塞。详见 [`step_211_shot_1_borrow06_peer_screen_notepad.png`](../runs/spark-1223-borrow/screenshots/step_211_shot_1_borrow06_peer_screen_notepad.png)。
