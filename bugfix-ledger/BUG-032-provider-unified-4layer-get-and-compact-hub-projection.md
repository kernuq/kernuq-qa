# BUG-032: `manage_llm_providers(action="get")` 仅检索独立认知 LLM 致 AIGC/聚合站/变速箱槽位 URI 频报 `ERR_NOT_FOUND`，且 `list`/`hub_list`/`hub_discover` 倾泻 217 KiB 目录撑爆上下文窗口

- **发现阶段 / 战役**：本机 `7701` 实例聚合智能源实测 · Turn 3 / Turn 4 / Turn 5（`trc_1a254328643_e5da8030c2ab`、`trc_1a254334713_951257d37187`、`trc_1a25434978a_872f2ae5bdc7`）
- **严重级别**：**High**（直接导致 Turn 3~5 工具调用报错率达 28.6%~50%，且单轮消耗近 20 万输入 Token）
- **涉及文件**：
  - `kernuq/internal/admin/console_workspace_provider.go`
  - `kernuq/internal/transport/console_cortex_crud_tools.go`
  - `kernuq/protocols/catalogs/cortex_tools.yaml`
  - `kernuq/internal/transport/cortex_stability_aigc_test.go`

## 1. 现象复现

在 `7701` 实例的 3 轮排障对话中，Cortex 连续 6 次调用 `manage_llm_providers(action="get")` 查询 `provider://aigc/auto/image-gen`、`provider://aigc/custom-gateway-apiyi/doubao-seedream-5-5-261028`、`provider://llm/custom-gateway-apiyi/doubao-seedream-5-5-261028` 与 `provider://hub/custom-gateway-apiyi`，全部返回 `[ERR_NOT_FOUND]`；转而调用 `list`、`hub_list`、`hub_discover` 时，每次均返回 `156,089` ~ `217,576` 字节的全量模型 JSON，在 `24 KiB` 处被腰斩截断，模型无法读到排在后半段的生图模型配置。

## 2. 根因与修复方案

- **根因**：
  1. `getConsoleProvider` 仅遍历 `consoleProviderList.Providers`（仅含独立供给源与已启用且 `ModalityKind == "llm"` 的聚合模型），对语义变速箱槽位（`provider://*/auto/*`）、聚合供给站（`provider://hub/*`）以及所有 AIGC/World/Embedding 模型一律未覆盖；
  2. `runCortexCRUDTool` 直接把面向前端 Settings 界面的原始 `ConsoleHubSummary`（内嵌全部 252 个发现模型的完整 `Capabilities` 结构）原样序列化返回给大模型工具观察流。
- **修复**：
  1. 升级 `getConsoleProvider` 实现四层统一解析：同时覆盖独立供给源、语义变速箱槽位（附带主模型解析详情）、聚合供给站摘要以及任意模态（`llm` / `aigc` / `world` / `embedding`，含未启用状态及跨 authority 误写自动纠偏）的具体聚合模型 URI；
  2. 在 `console_cortex_crud_tools.go` 新增 `compactCortexProviderOutput`（支持 `query` 与 `modality` 过滤参数）：在不改动前端 JSON-RPC 返回契约的前提下，将 Cortex 工具侧 `list`、`hub_list`、`hub_discover`、`save`、`hub_save` 投影为 `< 8 KiB` 的高信噪比结构（输出已启用模型、各模态统计计数与过滤命中列表）。
