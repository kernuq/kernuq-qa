# BUG-044: 自定义 `ui://biz/*` 视图模仿内置 ROM 使用 `root.widget="RotorScreen"` 时前端渲染空白，且 `evolve_sdui_view` 更新无 `title` 的内置桌面 ROM 报 Schema 校验失败

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-02` & `LH-06` Playwright 双壳层快照审计）
- **严重级别**：**High**（Cortex 参考 `get_sdui_view("ui://builtin/dashboard")` 的 `"rom_root_widget": "RotorScreen"` 创建自定义业务大屏 `ui://biz/*` 后，Classic 与 WebOS 双壳层均渲染为纯黑空白区；同时演化 `ui://builtin/webos` 因 ROM 原文不含 `title` 触发 `missing property 'title'`）
- **涉及文件**：
  - `kernuq/apps/console-prototype/src/live/SduiRenderer.tsx`
  - `kernuq/internal/transport/sdui_widgets.go`
  - `kernuq/internal/transport/console_cortex_tools.go`

## 1. 现象复现

1. `LH-06` Playwright 截图 `02-evolved-aurora-finops-sdui.png` 与 `04-webos-desktop-shell-parity.png` 显示导航面包屑已切至 `ui://biz/aurora_finops`，但主画布为空白；检查轨迹可见模型参考 `ui://builtin/dashboard` 将 `root.widget` 设为 `"RotorScreen"` 并在 `children` 中放置了 `StatCard`、`DataTable` 与 `CustomWidgetMount`。
2. 模型读取 `get_sdui_view("ui://builtin/webos")` 后追加 `DesktopApp` 快捷入口调用 `evolve_sdui_view`，因 ROM 视图无顶层 `title` 字段被 `sdui.schema.json` 拒绝。

## 2. 根因与修复方案

- **根因**：
  1. `SduiRenderer.tsx` 中 `case 'RotorScreen':` 仅查找内置 `screens[String(node.props?.component)]`，未命中内置组件名时直接返回 `null`，丢弃了自定义视图下的全部 `node.children`；
  2. `evolveSDUIView` 未在 `doc["title"]` 缺省时从顶层 `args["title"]` 或 URI 路径基名回填默认标题。
- **修复**：
  1. 在 `SduiRenderer.tsx` 的 `RotorScreen` 分支中，当 `node.props?.component` 未绑定内置 ROM 屏幕时，平滑回退至 `<SduiPageWidget node={node} renderNode={renderNode} />` 完整渲染其标题与全部子组件树；
  2. 在 `console_cortex_tools.go` 与 `sdui_widgets.go` 中支持合入顶层 `uri` / `title` 并在缺省时按 URI 路径自动补齐合法 `title`。
