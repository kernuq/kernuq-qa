# BUG-035: Cortex 缺失原生 `generate_image` 工具、AIGC MicroAgent 误调文本 `/chat/completions`、Seedream 缺省 `1024x1024` 报 `HTTP 400`、图像模型污染 LLM 档位且前端图片产物未内联渲染预览卡

- **发现阶段 / 战役**：本机 `7701` 实例聚合智能源实测 · Turn 1 / Turn 2 / Turn 3 / Turn 5（`doubao-seedream-5-5-261028` 等图片生成链路全阻断）
- **严重级别**：**Critical**（直接对应用户反馈“不能调用已有的图片生成 LLM API 接口生成图片后返回”）
- **涉及文件**：
  - `kernuq/internal/provider/aigc_gateway.go`
  - `kernuq/internal/provider/hub_router.go`
  - `kernuq/internal/admin/console_workspace_hubs.go`
  - `kernuq/internal/transport/console_cortex_tools.go`
  - `kernuq/internal/transport/chat_artifacts.go`
  - `kernuq/internal/transport/rpc_gateway.go`
  - `kernuq/internal/loop/engine.go`
  - `kernuq/pkg/kernuqcli/main.go`
  - `kernuq/apps/console-prototype/src/live/chatPresentation.tsx`
  - `kernuq/apps/console-prototype/src/live/chatPresentation.css`
  - `kernuq/apps/console-prototype/src/live/chatMarkdown.tsx`

## 1. 现象复现

1. Turn 1 中 Cortex 读取变速箱简报声称已就绪绑定 `Image Gen -> doubao-seedream-5-5-261028`，但 Turn 2 用户要求“为自己画一张自画像”时，Cortex 查完 `kernel_introspect` 发现自身无任何生图工具，2 步即放弃；
2. Turn 3 用户提示创建临时 MicroAgent 生图，Cortex 新建 `L0_ONESHOT` Harness 绑定 `provider://aigc/custom-gateway-apiyi/doubao-seedream-5-5-261028` 并调用 `spawn_and_run`，直接报 `HTTP 400` 且未尝试变速箱后备模型 `flux-kontext-max` / `gemini-3-pro-image-preview`；
3. 同时 `MAI-Image-2.6-Flash`、`gemini-2.5-flash-image` 被误归类为 `"llm"` 混入 `fast-router` 认知文本槽位；`serveChatArtifact` 仅放行 `RoleGroupOwner`；前端对话气泡对图片产物仅渲染折叠文件按钮。

## 2. 根因与修复方案

- **根因**：
  1. `cortexTools` 未暴露一等生图工具；且 `VendorHubRuntime.ResolveModelProvider` 将 `provider://aigc/*` 图片模型一律包装为 `OpenAICompatibleProvider`（请求 `/v1/chat/completions` 而非 `/v1/images/generations`）；
  2. `MediaGateway.GenerateOrEditImage` 硬编码默认 `size: "1024x1024"`（`1,048,576` 像素），火山 `doubao-seedream-4.x/5.x` 强制要求像素 `>= 3,686,400`（如 `2048x2048` 或 `"2K"`），传 `1024x1024` 必报 `HTTP 400`；且对 `gemini-*-image*` / `gpt-4o-image*` 缺少 `/chat/completions` 多模态 `data:image/*;base64,...` 提取支持，对 Gearbox `FallbackURIs` 缺少自动故障切换；
  3. `hub_router.go` 未识别 `mai-image*`、`*-image`、`*-image-*` 等命名模式；`console_cortex.go` 仅收集 `ACPStdioProvider` 临时目录文件写入 `cortex_chat_files`，原生 HTTP 工具生成的二进制资产无法附着到对话轮次产物卡；前端 `ArtifactMetaCard` 未针对图片类型渲染内联 `<CatalogMedia kind="image" />` 视觉卡片。
- **修复**：
  1. **网关多协议自适应与多候选切换**：`MediaGateway.GenerateOrEditImage` 对 `seedream` 系列按画幅默认使用 `2048x2048` / `1440x2560` / `2560x1440`（遇 400/422 自动回退 `"2K"` 与极简参数），对 `gemini-*-image*` / `gpt-4o-image*` 支持 `/chat/completions` 多模态图片提取与 `/images/generations` 双向回退；新增 `GenerateConsoleImage` 按 `image-gen`/`image-edit` 槽位主备链及同站启用图片模型自动故障切换；修正 `inferModalityAndSlots` 彻底隔离图像模型与认知 LLM 槽位；
  2. **Cortex `generate_image` 与 MicroAgent 对称打通**：新增常驻 Cortex 工具 `generate_image` 与 MicroAgent / 员工门户 `tool://builtin/media_generate_image`，并为 `VendorHubRuntime.ResolveModelProvider` 注入 `aigcImageModelProvider`（配合 `TurnOutcome.Artifacts` 落盘回传与 `llm_error` 轨迹记录）；生成的图片经魔数校验后落盘 `vfs://local/generated/YYYYMMDD/...`、登记 `assets` 表并通过 `cortexTurnArtifactSink` 写入 `cortex_chat_files`；`serveChatArtifact` 改用 `authorizeCortexActor` 支持分级管理员预览；
  3. **Rotor 内联视觉预览卡**：升级 `chatPresentation.tsx` / `chatPresentation.css` 与 `chatMarkdown.tsx`，图片产物直接以带鉴权头的 `<CatalogMedia kind="image" />` 内联展示高清预览卡片（支持点击放大弹窗与一键下载），同时放行同源 `/vfs/raw`、`/chat/artifacts/` 与 `vfs://` Markdown 图片渲染。
