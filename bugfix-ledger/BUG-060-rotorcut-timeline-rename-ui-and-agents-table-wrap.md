# BUG-060 — RotorCut 剪辑时间轴缺少标题重命名入口、`#/agents` 内部表格缺少滚动容器及冷启动历史裸 `失败` 提示

- **发现阶段**: 2026-12-19 第二轮双主节点全链路浏览器黑盒回归测试
- **严重级别**: P2（影响 RotorCut 时间轴标题自定义修改、任务管理器窄窗口表格滚动及冷启动对话框整洁度）
- **当前状态**: **已修复并通过第三轮浏览器黑盒回归验收**（提交 `fc228c1968d4d4700ad4ad386654477bcc380a62`）

## 1. 触发现象与根因定位

1. **RotorCut 剪辑时间轴（`RotorCutNleView.tsx:615`）缺少标题重命名入口**：`.cs-subbar-start` 仅将 `timeline.title` 渲染为静态 `<strong>`，且 `CinemaStudioWorkspace.tsx:990` 的 `saveTimeline` 未接收并透传可选 `title` 字段。
2. **`#/agents` 任务管理器内部表格横向超出对话框容器（`Agents.tsx:444`）**：`<table className="tm">` 未包裹 `<div className="table-wrap">`，在 `1280px` 窗口内实测宽 `1559.58px`。
3. **冷启动加载历史无原因失败运行时的裸 `失败` 横幅（`useCortexRuns.ts` / `RunCard.tsx`）**：页面刷新冷加载（`messages.length === 0`）时，若 `runs.list` 返回早期会话遗留的无 `stop_reason` 失败记录，输入框上方会显示无解释文本的黄色 `失败` 横幅。

## 2. 修复方案（Commit `fc228c1`）

1. `RotorCutNleView.tsx` & `CinemaStudioWorkspace.tsx`：在 `.cs-subbar-start` 增加符合 Rotor Design System 的内联标题编辑按钮（`aria-label="编辑"`）与双击编辑输入框，支持 `Enter` 保存、`Escape` 取消及随「保存修订」一并提交 `title`（仅改片段时不传 `title` 以继续由后端保留原名）。
2. `Agents.tsx` & `app.css`：为 `<table className="tm">` 包裹 `<div className="table-wrap">`。
3. `useCortexRuns.ts` & `RunCard.tsx`：过滤无 `download_ids` 且 `runReason(run)` 为空的历史裸 `failed` 提示条（保留含具体 `stop_reason`、`canceled`、`reconcile_required` 或下载后续错误的通知）。

## 3. 回归测试通过证据（Round-3 Spark A `fc228c1`）

1. **冷启动 `Kernuq 对话` 检查（Step 322，截图 `step_322.png`）**：硬刷新页面后打开 `Kernuq 对话`，`.knq-run-notice` 数量为 **`0`**，无任何残留裸 `失败` 提示条。
2. **`#/agents` 表格容器边界检查（Step 331，截图 `step_331.png`）**：最大化窗口（`w=1280`）内 `.table-wrap` 右边界为 **`1246 <= 1280`**（`wrapWithinDialog: true`），横向滚动至最右侧「干预操作」列平滑落在容器内部（`1245.08 <= 1246`）。
3. **RotorCut 内联标题重命名与修订保留（Step 335–337，截图 `step_335.png`、`round3_rotorcut_title_preserved_r10_step_337.png`）**：点击编辑按钮重命名为 `雨夜祠堂第一集初剪` 保存后升至 `r9`；继续在 `00:04:05:12` 分割 `03-02` 片段并点击「保存修订」，版本升至 `r10`、`有未保存的修改` 清零，标题稳定保持 **`雨夜祠堂第一集初剪`**。
