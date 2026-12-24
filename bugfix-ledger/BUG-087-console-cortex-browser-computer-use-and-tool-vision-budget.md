# BUG-087　Console Cortex 缺失 browser_computer_use 工具挂载且多模态内联截图 Base64 字节膨胀击穿轮次 Token 预算

- **发现阶段**: DGX Spark B 电脑控制与浏览器借用实测 · `BORROW-05` / `BORROW-06`
- **所属模块**: `internal/transport/console_cortex_tools.go`、`console_cortex_crud_tools.go`、`console_cortex.go`、`internal/provider/context_budget.go`、`internal/provider/token_budget.go`、`protocols/catalogs/cortex_tools.yaml`、`catalogs/llm_capabilities.yaml`、`catalogs/builtin_harnesses.yaml`
- **严重级别**: **Critical (P0)**
- **状态**: 已修复并经 DGX Spark B + `YYZZ01` 实机回归通过

## 1. 触发指令与原始异常现象

1. **基线拒答**：在 Spark B 控制台通过 `/borrow` 连接 `YYZZ01` 后，向 Console Cortex 下达截屏看桌面指令，主脑因工具集中完全不存在 `browser_computer_use` 而拒绝执行（见 [`borrow-01b-cortex-refusal-and-fresh-lease.png`](../runs/spark-1223-borrow/screenshots/borrow-01b-cortex-refusal-and-fresh-lease.png)）。
2. **首轮挂载后预算误耗尽**：补齐工具挂载与 `ExtractAndSanitizeToolAssets` 后（Trace `trc_1a2a4e0c065_50d03a5bacc7`），Cortex 成功调用 `browser_computer_use(action="screenshot")` 拿到 `1920×1080` `image/jpeg`（`223,098` 字节），但在紧接着的下一步推理前直接报错 `[ERR_BUDGET_EXHAUSTED] Turn token budget exhausted`（累计仅消耗 `34.7k` Token，远低于 `200,000` 预算上限）。

## 2. 根因代码定位

1. **三端对称缺口**：`BuildBrowserComputerUseTool` 此前仅挂载在员工工作台（`employee_universal_tools.go`），未注册至 `tool://cortex/browser_computer_use`，且 `console_cortex.go` 未对工具返回 Map 执行 `loop.ExtractAndSanitizeToolAssets` 与 `loop.EnforceToolImageSlidingWindow`。
2. **内联多模态 Base64 字节误算为文本 Token**：当工具产出的 `kcf.AssetRef` 携带 `InlineBase64`（223KB JPEG 约 `297,464` 字节 Base64）放入 `MessageTurn.AssetRefs` 时，`internal/provider` 的 `requestCost`、`measureTurnSliceCost` 与 `FitContext` 直接对整条 `MessageTurn` 执行 `json.Marshal` 取字节长度，将单张视觉截图（实际约 1200～1600 视觉 Token）误算为 **`~300,000` 文本 Token**，单步即击穿 `200,000` 轮次预算与 `131,072` 默认窗口。此外 `catalogs/llm_capabilities.yaml` 缺少 `gpt-6` 前缀多模态规则，`harness://builtin/cortex` 的 `200,000` 预算在无上游缓存回执的多步 GUI 循环中也偏紧。

## 3. 修复方案

1. 在 `protocols/catalogs/cortex_tools.yaml`（纯英文）、`console_cortex_tools.go`、`console_cortex_crud_tools.go` 与 `cortex_approval.go` 对称注册 `browser_computer_use`（阻断 `UntrustedIngress`，仅在 `executionOwner(actor)` 时传入宿主机 `rt.cuActuator`，且在存在活跃电脑借用会话时自动挂载工具）；在 `console_cortex.go` 接入 `loop.ExtractAndSanitizeToolAssets` 与 3 图滑动窗口。
2. 在 `internal/provider/context_budget.go` 与 `token_budget.go` 新增 `inlineMediaByteDiscount` / `frameInlineMediaByteDiscount`，对 `image/*`、`audio/*`、`video/*` 内联二进制 `InlineBase64` 按有界多模态定额（`2048` Token）扣减原始 Base64 字节膨胀。
3. 在 `catalogs/llm_capabilities.yaml` 补齐 `gpt-6` 原生视觉输入规则，并将 `harness://builtin/cortex` 的 `max_tokens_budget` 提升至 `800000`。

## 4. 复测回归证据

1. **`BORROW-05` 视觉识屏通过**：`gpt-6.2-sol` 调用 `browser_computer_use(action="screenshot")`（`38s`，`32.8k tok`，零预算报错），准确读出 `YYZZ01` 桌面上的 Chrome 标签页、五张功能卡片及底部 Windows 11 任务栏图标（[`borrow-05-fixed-cortex-vision-screenshot.png`](../runs/spark-1223-borrow/screenshots/borrow-05-fixed-cortex-vision-screenshot.png)）。
2. **`BORROW-06` 实机键鼠操控通过**：Agent 在 `YYZZ01` 启动 Windows 记事本、截屏定位、`left_click` 聚焦并通过 `clipboard_paste` 写入 `"Hello from DGX Spark B Kernuq Agent controlling YYZZ01!"` 后二次截屏确认（[`borrow-06-yyzz01-host-notepad-proof.png`](../runs/spark-1223-borrow/screenshots/borrow-06-yyzz01-host-notepad-proof.png)）。
