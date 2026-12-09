# BUG-047: SDUI `DataTable` 对对象型列定义（`columns: [{key, label}]`）直接作为 React 子节点渲染抛异常触发 `<ViewBoundary>` 降级，且 `StatCard` / `CustomWidgetMount` 未兼容内联 `props` 字段

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-06` Playwright 双壳层 `ui://biz/aurora_finops` 视觉复盘）
- **严重级别**：**High**（大模型生成 SDUI `DataTable` 时普遍采用行业标准 `columns: [{"key": "unit", "label": "责任中心"}]` 结构，旧版 `StandardDataTable` 将 `columns` 强转为 `string[]` 直接渲染 `<th>{col}</th>`，导致 React 抛出 `Objects are not valid as a React child` 并被 `<ViewBoundary>` 捕获为“页面未能显示”）
- **涉及文件**：
  - `kernuq/apps/console-prototype/src/live/widgets/DataFormOrgWidgets.tsx`
  - `kernuq/apps/console-prototype/src/live/widgets/LayoutAndBasicWidgets.tsx`

## 1. 现象复现

在 `20261208-182652-long-horizon-claude-grade` 批次补齐 `RotorLayout` 后，`02-evolved-aurora-finops-sdui.png` 与 `04-webos-desktop-shell-parity.png` 触发 `<ViewBoundary>` 错误兜底卡片“页面未能显示”。检查 `ui://biz/aurora_finops` 载荷可见 `DataTable.props.columns` 为对象数组 `[{"key":"unit","label":"责任中心"}, ...]`，且 `StatCard` 通过 `props.label`/`props.value`/`props.foot` 传值、`CustomWidgetMount` 通过 `props.custom_widget_uri` 传 URI。

## 2. 根因与修复方案

- **根因**：
  1. `DataFormOrgWidgets.tsx` 中 `StandardDataTable` 假设 `node.props.columns` 只能是 `string[]`；
  2. `SduiCustomWidgetMountWidget` 仅读取顶层 `node.custom_widget_uri`，忽略了 `node.props.custom_widget_uri` / `node.props.widget_uri`；
  3. `SduiStatCardWidget` 仅从 `data_source` / `latestMetrics` 读取指标值，忽略了静态/计算后面板常用的 `props.value`、`props.label`、`props.foot`，且 `SduiGridWidget` 未识别 `className="grid cols-4"` 列数提示。
- **修复**：
  1. 在 `StandardDataTable` 中将 `columns` 统一归一化为 `Array<{key: string; label: string}>`，同时无损支持字符串数组与 `{key/field/dataIndex, label/title/header}` 对象数组；
  2. 在 `SduiCustomWidgetMountWidget` 中兼容 `node.props.custom_widget_uri` 与 `node.props.widget_uri`；
  3. 在 `SduiStatCardWidget` 与 `SduiGridWidget` 中完整支持内联 `props.value` / `label` / `foot` 与 `cols-N` 栅格列数推断。
