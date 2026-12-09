# BUG-027: 对话交付卡片点击预览（`ArtifactInlineViewer`）缺少 OOXML 四件套原生内联解析，回退为“此格式可下载查看”

- **发现阶段 / 战役**：Phase 3 · `V07-portal-live-artifact-inline-dialog`（Playwright 截图巡检发现）
- **严重级别**：High（核心交付物用户体验缺口）
- **涉及文件**：
  - `kernuq/internal/transport/chat_artifacts.go`
  - `kernuq/apps/console-prototype/src/live/chatPresentation.tsx`

## 1. 现象复现

Playwright 在 `V07` 实测点击员工工作台对话流中的 `.docx` `ArtifactMetaCard` 打开右侧 `WorkbenchDock` 预览标签页时，截图 `07-portal-live-artifact-dialog.png` 显示预览区仅提示“此格式可下载查看。”。尽管管理控制台资源抽屉已具备零外部依赖的 `OfficeDocumentViewer`（支持 `.docx` / `.xlsx` / `.pptx` 结构化渲染），但对话内联预览组件 `ArtifactInlineViewer` 仅处理了纯文本、CSV、PDF 与音视频流，未接入 OOXML 解析通道。

## 2. 根因与修复方案

1. **后端受控预览端点**：在 `serveChatArtifact` / `serveChatFile`（`internal/transport/chat_artifacts.go`）完整复用既有租户与会话归属严格 `404` 鉴权链的前提下，新增 `?preview=office` 查询分支，调用 `internal/office.Inspect` 返回结构化 OOXML JSON。
2. **前端双端内联挂载**：在 `ArtifactInlineViewer`（`chatPresentation.tsx`）中识别 `.docx` / `.xlsx` / `.pptx` 及 `officedocument` MIME，自动拉取 `?preview=office` 并渲染 `<OfficeDocumentViewer />`，使员工工作台 `WorkbenchDock` 与控制台 `ChatDialog` 均支持一键原生预览 Word、Excel、PPT 交付物。
