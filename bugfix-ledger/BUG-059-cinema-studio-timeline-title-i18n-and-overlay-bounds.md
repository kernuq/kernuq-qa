# BUG-059 — 沉浸式影视工作台时间轴标题硬编码覆盖、图钉气泡越界与多视图浮层/横向溢出缺陷

- **发现阶段**: 2026-12-19 第一轮全链路浏览器黑盒测试（`#/studio` 沉浸式影视工作台 + 控制台宽表视图）
- **严重级别**: P2（影响影视工作台多版本剪辑命名保留、多语种合规及画布/3D 导演台视觉交互品质）
- **当前状态**: **已修复并通过第二、三轮浏览器黑盒回归验收**（提交 `e9ba920` 与 `fc228c1`）

## 1. 触发现象与根因定位

1. **时间轴修订保存覆盖既有中文标题并硬编码单语种文案（`internal/storage/cinema_studio.go:1105-1124`）**：保存已有时间轴修订且未传 `in.Title` 时，将原中文标题强制覆盖为硬编码英文 `"Episode Master Cut"`。
2. **空间画布右边缘图钉评论气泡越界（`CanvasOverlays.tsx` & `cinemaStudio.css`）**：`PinPopover` 未按容器/视口边界夹紧 `left` / `top`。
3. **版本播放器（`TakePlayer`）被右侧属性栏遮挡、3D 导演台时码 HUD 与安全框角标重叠（`SpatialCanvasView.tsx` / `TakePlayer.tsx` / `cinemaStudio.css`）**。
4. **控制台部分子导航与宽表格横向溢出（`#/ai-infra`、`#/capabilities`、`#/agents`）**。

## 2. 修复方案（Commits `e9ba920` & `fc228c1`）

1. `internal/storage/cinema_studio.go` & `internal/i18n/catalogs/{en,zh-CN}.json`：1:1 注册 `"backend.cinema.default_timeline_title"`（`"Episode Master Cut"` / `"分集主剪辑"`）；更新既有时间轴且未传 `in.Title` 时保留数据库原 `curTitle`（含 `TestCinemaTimelineSavePreservesExistingTitleAndLocalizesDefault` 单测），并在 `RotorCutNleView.tsx` 增加内联标题重命名入口。
2. `CanvasOverlays.tsx`：通过 `useLayoutEffect` + `ResizeObserver` 动态夹紧 `PinPopover` 坐标。
3. `SpatialCanvasView.tsx` & `cinemaStudio.css`：将 `TakePlayer` 挂载至 `.cs-canvas-shell` 顶层（`z-index: 30 > .cs-inspector 12`）；将 `.cs-safe-broadcast span` 移至右上/右下角避开左上 `.cs-vp-hud` 时码。
4. 控制台样式与 `Agents.tsx`：统一补齐 `min-width: 0`、`overflow-x: auto` 及 `.table-wrap` 包裹。

## 3. 回归测试通过证据

- **#1 时间轴重命名与修订保留（Round-3 Step 335–337，截图 `round3_rotorcut_title_preserved_r10_step_337.png`）**：内联重命名为 `雨夜祠堂第一集初剪` 保存（`r8 → r9`），随后分割 `03-02` 片段并再次点击「保存修订」（不触碰标题框），修订升至 `r10` 且标题完整保留为 **`雨夜祠堂第一集初剪`**。
- **#2 图钉边界夹紧（Round-2 Step 139–143，截图 `step_143.png`）**：画布右边缘（`x=985`）图钉气泡实测 `right=988 <= 1280, bottom=402.47 <= 800`，全部操作按钮完整可见。
- **#3a 版本播放器层级（Round-2 Step 135，截图 `step_135.png`）**：右侧 `.cs-inspector` 打开时，`.cs-take-dialog` 完整浮于其上方无遮挡。
- **#3b 3D 导演台 HUD 与安全框（Round-2 Step 162，截图 `step_162.png`）**：左上 `.cs-vp-hud`（`x=256..380.7`）与右上 `动作安全框`（`x=904..950.8`）零重叠（`xOverlap: false`）。
- **#4 横向溢出检查（Round-2 Step 16/20 & Round-3 Step 331，截图 `step_331.png`）**：`#/ai-infra`、`#/capabilities`、`#/agents` 文档根均为 `1280×800` 零溢出，`#/agents` `.table-wrap` 右边界 `1246 <= 1280` 且内部横向滚动顺畅。
