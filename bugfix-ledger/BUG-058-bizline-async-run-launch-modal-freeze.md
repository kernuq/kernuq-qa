# BUG-058 — 业务线（`formation.run`）同步阻塞执行导致「新建任务」弹窗假死与刷新中断

- **发现阶段**: 2026-12-19 第一轮全链路浏览器黑盒测试（`#/sessions` -> `新建任务`）
- **严重级别**: P1（阻塞多阶段短剧业务线在浏览器控制台中的非阻塞派单与长耗时本地推理跟进）
- **当前状态**: **已修复并通过双主节点浏览器黑盒回归验收**（提交 `e9ba920faf6570f2eafb94a04307067740065615`）

## 1. 触发指令与现象

1. 打开 `#/sessions` 业务线页面，点击「新建任务」预检通过后点击「立即启动任务」。
2. **原始异常**：模态框在本地 35B 大脑多阶段串行推理期间全程锁死在 `disabled` 转圈状态（数分钟无法关闭），刷新页面会中止 HTTP 请求并取消正在运行的业务线任务。

## 2. 根因代码定位

- `internal/transport/formation_runner.go:350-354`：`startFormationRunRPC` 在当前 HTTP 请求协程与 `r.Context()` 内同步调用 `g.advanceFormationRun` 跑完所有阶段才返回。
- `apps/console-prototype/src/views/bizline/LineRuns.tsx:35-48`：`RunDialog` 等待同步完成后才关闭模态框。

## 3. 修复方案（Commit `e9ba920`）

1. `internal/transport/formation_runner.go`：支持 `async: true` 参数——同步完成图展开、版本/预算/Provider 校验及初始 `active` 任务落盘后，深拷贝 `formationRunMeta` 并在挂载于 `g.deps.Lifetime` 的独立后台上下文中异步推进 `advanceFormationRun`，立即返回初始 `active` 的 `LineRun` 快照（新增 `TestFormationRunAsyncDetachesFromRequestContext` `-race` 单测）。
2. `apps/console-prototype/src/views/bizline/LineRuns.tsx`：Live 模式下启动业务线任务传入 `async: true`，拿到初始运行快照后立即关闭弹窗，并以 `2.5s` 间隔轮询 `formation.run_status` 实时展示各阶段进展。

## 4. 回归测试通过证据

1. **Spark A 浏览器黑盒回归（Round-2 Step 234–238，截图 `step_238.png`）**：
   - 在「古风悬疑短剧人机协同摄制组」输入目标 `"为《雨夜祠堂》设计第一集三幕悬疑冲突与镜头调度表。"`，点击「立即启动任务」后弹窗在 **`2.75s`** 内自动关闭，立即选中 `org://task/formation/frun_344325bbf223`（`1 · Short-Drama Chief Director 执行中`）并实时轮询进度。
2. **Spark D 浏览器黑盒回归（Round-2 Step 280–288，截图 `step_288.png`）**：
   - 在 Spark D 独立启动业务线任务 `"策划赛博霓虹夜市侦探短剧第一集分镜脚本。"`，弹窗立即关闭并跳转 `org://task/formation/frun_5cdaa994c5c8`，实时观测到 Stage 1 `Short-Drama Chief Director` 从 `Running` 流转至 `Completed`、Stage 2 `script_writer` 自动接棒 `Running`（`9.5k tok/min`）。
