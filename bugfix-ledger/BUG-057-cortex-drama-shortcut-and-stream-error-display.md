# BUG-057 — 本地直连控制台 Cortex 自然语言短剧编排误拒 `no_approval` 且流式失败吞没错误详情

- **发现阶段**: 2026-12-19 第一轮全链路浏览器黑盒测试（DGX Spark A `http://127.0.0.1:21761/`）
- **严重级别**: P0（阻塞本地直连控制台自然语言短剧团队创建与剧集生产）
- **当前状态**: **已修复并通过双主节点浏览器黑盒回归验收**（提交 `e9ba920faf6570f2eafb94a04307067740065615`）

## 1. 触发指令与现象

1. 在 `Kernuq 对话`（Omnibar）通过本地回环直连控制台发送自然语言短剧编排请求：
   - `"为我搭建一个短剧创作团队，编排编剧、分镜生图、配音、视频生成和剪辑交付的业务流水线。"`
2. **原始异常**：
   - 对话流在 1 秒内结束，助手气泡内容为空，仅在输入框上方显示孤立的 `失败`（`knq-run-notice`），无可读错误原因；
   - 随后执行 `/new-team` 组建团队成功后，输入框上方仍残留上一轮 `agent_runs` 的 `失败` 提示条。

## 2. 根因代码定位

1. **后端本地直连控制台 `humanShortcut` 漏判（`internal/transport/console_shortcut.go:27-29`）**：
   - 本地同源回环直连控制台（`!OperatingMode`、`token == ""`、`directLocalConsole(r) == true`）经过 `withConsoleRequest(r, "cortex.interact")` 时同时注入了非空 `consoleSessionKey{}` 与 `localConsoleMethodKey{} = "cortex.interact"`。
   - `humanShortcut` 命中 `ctx.Value(consoleSessionKey{}) != nil` 分支后仅检查 `g.runDeviceRequest(ctx, c)` 而漏掉了 `localConsoleRunRequest(ctx, c, "cortex.interact")`，导致 `s.HumanShortcut = false`，进而在 `dispatchCortexDrama` 触发 `backend.run.no_approval` 拒绝。
2. **前端流式异常恢复覆盖错误正文（`apps/console-prototype/src/store/cortex.ts:253-260`）**：
   - `runsApi.recover(requestId)` 查到无 `reply_preview` 的终止 `failed` 运行记录后直接以空串覆盖消息文本并提前 `return`，吞没了 `/cortex/stream` 返回的错误消息。

## 3. 修复方案（Commit `e9ba920`）

1. `internal/transport/console_shortcut.go`：允许 `g.runDeviceRequest(ctx, c) || localConsoleRunRequest(ctx, c, "cortex.interact")`（保持 PAT、CLI 临时票据、非同源请求、隧道、`OperatingMode` 与 `runs.start` 机器队列严格为 `false`，并新增 `TestLocalConsoleDramaShortcutStream` 回归单测）。
2. `apps/console-prototype/src/store/cortex.ts` & `useCortexRuns.ts` / `RunCard.tsx`：当 `recovered` 为无 `reply_preview` 的失败运行时保留流式错误文本展示于助手气泡，并在后续新消息产生或无错误原因时消除孤立 `失败` 横幅（含 `cortex-history.test.mjs` 单测）。

## 4. 回归测试通过证据

1. **Spark A 浏览器黑盒回归（Round-2 Step 28–30 & Step 78–240，截图 `step_30.png`、`step_224.png`、`step_226.png`）**：
   - 自然语言输入 `"为我搭建一个短剧创作团队..."`，`113ms` 返回 `「原声短剧创作团队」已就绪`（6 个岗位角色齐全，零错误）。
   - 紧接输入自然语言剧集创作指令，成功触发全套 6 阶段本地多模态短剧流水线（`org://task/drama/54fb92c8-6086-44ee-8be3-5d90caa1573c`），完整产出 `EP01 · 不灭的灯焰 · 成片`（`1080×1920` 24fps H.264 + 48kHz AAC，`40.000s`，`37.23 MB`）并在浏览器内播放。
2. **Spark D 浏览器黑盒回归（Round-2 Step 267，截图 `step_267.png`）**：
   - 自然语言输入 `"为我搭建一个短剧创作团队，负责赛博朋克都市短剧的剧本、分镜、配音与视频制作。"`，`77ms` 返回 `Dialogue Drama Studio is ready`，零错误。
