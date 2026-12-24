# BUG-089　纯浏览器受控节点误标 Native PTY 且 /terminal/ws 误将 cu_* 会话作员工会话校验返回 403

- **发现阶段**: DGX Spark B 电脑控制与浏览器借用实测 · `BORROW-02` / `BORROW-07`
- **所属模块**: `internal/transport/terminal_ws.go`、`apps/console-prototype/src/components/PeerBorrowCard.tsx`、`apps/console-prototype/src/components/InteractiveTerminal.tsx`
- **严重级别**: **High (P1)**
- **状态**: 已修复并经 DGX Spark B + `YYZZ01` 实机回归通过

## 1. 触发指令与原始异常现象

1. **纯浏览器档误标 `Native PTY`**：`YYZZ01` 仅打开网页未运行 `kernuq-helper.exe`（`helper_connected: false`）时，控制台 `PeerBorrowCard` 仍错误显示 `Native PTY` 徽标。
2. **启动 `kernuq-helper.exe` 后终端仍降级为行模式 `WASM Shell`**：`YYZZ01` 启动 `kernuq-helper.exe` 后，点击卡片上的「借用 Terminal」，终端顶栏未能进入 `PTY Live` 流式模式，而是降级到 `user@peer-cul_*` 行模式伪终端。

## 2. 根因代码定位

1. **枚举名不一致**：`krbpClient.ts` 在纯浏览器层上报 `shell_mode: "wasm_shell"`，而 `PeerBorrowCard.tsx` 与 `InteractiveTerminal.tsx` 仅判断 `=== 'wasm'`，落入 `else` 分支后全部显示为 `Native PTY`。
2. **`/terminal/ws` 前置鉴权顺序缺陷**：`PeerBorrowCard` 打开悬浮终端时同时传入 `lease_id=cul_*` 与 `session=cu_*`（KRBP 受控会话 ID）。`terminal_ws.go` 在检查 `lease_id` 之前，先执行了 `if sessionID != "" { employeeSession(..., sessionID) }`，将 `cu_*` 当作 `employee_sessions` 表主键查询并直接返回 `HTTP 403 session unauthorized`，导致 WebSocket 握手失败被迫回退。

## 3. 修复方案

1. `PeerBorrowCard.tsx` 与 `InteractiveTerminal.tsx` 同时识别 `'wasm'` 与 `'wasm_shell'`，并在 `terminal_ws.go` 将对端返回的 `wasm` / `wasm_shell` 透传为 `Mode: "wasm_shell"`、原生 `posix_pty` / `pipe_shell` 归一为 `Mode: "peer_pty"`。
2. `terminal_ws.go` 优先按 `lease_id`、`compute://client-host/*`、`compute://browser-pc/*` 及 `cu_*` KRBP 租约归属鉴权放行，仅在常规员工会话分支查询 `employee_sessions`。

## 4. 复测回归证据

1. 未启动 `kernuq-helper.exe` 时，`PeerBorrowCard` 准确展示 `windows · WASM · browser_fetch`（[`step_124_shot_1_gear2_card.png`](../runs/spark-1223-borrow/screenshots/step_124_shot_1_gear2_card.png)）。
2. 启动 `kernuq-helper.exe` 后，卡片自动升级为 `windows · Native PTY · helper_tcp`，点击 `Borrow Terminal` 直接建立 **`PTY Live`** 流式 PowerShell 会话（`PS C:\Users\payhon>`），执行 `hostname` 与 `whoami` 实时回显 `yyzz01` 与 `yyzz01\payhon`（[`step_182_shot_1_gear3_live_pty.png`](../runs/spark-1223-borrow/screenshots/step_182_shot_1_gear3_live_pty.png)）。
