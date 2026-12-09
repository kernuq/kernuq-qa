# BUG-007：Cortex 多领域 CRUD 适配器对 LLM 自然简写参数的 Schema 归一化缺口

- **发现阶段**：Phase 1 · 战役 1（`C1-04`、`C1-05`、`C1-06`、`C1-09`、`C1-11`、`C1-12b`）
- **严重级别**：Medium（Agent-Ergonomic 工具契约韧性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与报错现象

真实大模型在自然语言驱动下倾向于传递扁平化简写参数，触发底层严格 JSON Schema 报错：
- `manage_catalog_resources(internalize_skill)`：底座期望 `{"dir": ..., "save": true}`，适配器误传 `path`；`save` 新建目录资源时缺少缺省 `rev` 与 `identifier`；
- `manage_harnesses(save)`：模型常传 `primary_provider_uri`、`loop_level`、`system_prompt` 简写，而 `harness.schema.json` 要求嵌套 `model_slots`、`loop_spec`、`prompt_sections`；
- `manage_things`：`save_reflex_rule` / `actuate` 参数名在顶层与嵌套对象间不一致；
- `manage_conduits_and_quotas`：顶层 `id` / `uri` / `title` 未透传进内层 `conduit` / `quota` 对象；
- `evolve_sdui_view`：新建自定义视图的 `widgetNode` 偶发省略 `id` 或将 `custom_widget_uri` 放在 `props` 内。

## 2. 修复方案

在 `internal/transport/console_cortex_crud_tools.go`、`conduits.go`、`quota_engine.go`、`things_rpc.go` 建立无损参数归一化层（保留严格 Schema 校验不降级，仅将合法简写映射为规范结构）：
- `normalizeCortexHarnessDoc`、`normalizeSDUIWidgetNode`（含确定性节点 `id` 自动补齐与 `CustomWidgetMount` 属性提升）、技能目录 `dir + save:true` 映射、导管/配额顶层标识透传及 `channel://webhook/ingress/*` 前缀规范化。

## 4. 回归验证

- 全部对应资源单步通过 `specs/*.schema.json` 严格校验并落库成功。
