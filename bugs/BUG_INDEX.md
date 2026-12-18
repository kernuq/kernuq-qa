# Kernuq 全量 QA 实测内核缺陷总索引 (`BUG_INDEX.md`)

- **生成时间**: `2026-12-18 17:24:46`
- **测试目标机器**: `192.168.1.23`（NVIDIA DGX Spark GB10 128GB，`linux/arm64`）
- **测试实例与版本**: `knq-qa-01`（`1.0.0-canary.20261217.24.g23fa237`，`operating` 运营模式）
- **累计发现真实内核 BUG**: **13 项**（`High`: **6** 项，`Medium`: **5** 项，`Low`: **2** 项）
- **当前修复与验收状态**: **13 / 13 全部已修复并通过 `192.168.1.23` 真机端到端回归验收（`suite_06_bugfix`: `13/13 PASS`）**

## 一、缺陷分级汇总表

| 编号 | 严重程度 | 发现套件 | 所属子模块 | 缺陷标题 | 代码根因定位摘要 | 详情报告 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `BUG-001` | **Medium** | `suite_01` | `tri_modal_orchestration_and_workunits / chat_inputs` | Portal 默认 ROM 回退编排 (builtin-work-default) 未激活多模态文档/OCR预处理轨道，必须手动写入分配表后才生效 | 根因位于 `internal/transport/chat_inputs.go:209-221`：`chatTracks` 检查 `orchestration_assignments` 无记录或 `resolved.Ti | [BUG-001.md](./BUG-001.md) |
| `BUG-002` | **Medium** | `suite_01` | `conduit / conduit_embed_http` | 外部嵌入智能导管 (`/api/v1/conduit/{id}/invoke`) 绑定自定义 `harness://` 时未读取 `prompt_spec` 与 `provider_binding.primary_uri` | 根因位于 `internal/transport/conduit_embed_http.go:314-322`：直接反序列化 `resources` 表 JSON 读取旧扁平字段 `hObj["persona_markd | [BUG-002.md](./BUG-002.md) |
| `BUG-003` | **High** | `suite_02` | `tri_modal_orchestration / api_service (/v1/embeddings & /v1/images/generations)` | `api_service` 编排中的 `embedding` 与 `image_gen` 节点未接入真实 EmbeddingManager / MediaGateway，仅返回 8 维假向量与内联占位 SVG | 根因位于 `internal/transport/orchestrations.go:894-905`：`modalityKind == "embedding"` 与 `"image_gen"` 分支仍为硬编码合成桩（s | [BUG-003.md](./BUG-003.md) |
| `BUG-004` | **High** | `suite_02` | `tri_modal_orchestration / api_service (multimodal_router)` | `api_service` 对外 API 收到 OpenAI `image_url` 多模态消息时将 Data URI 截断为 80 字符纯文本，未把真实图像字节传给视觉预处理器 | 根因位于 `internal/transport/orchestrations.go:484-501` 与 `797`：`extractPromptAndAttachmentsFromMessages` 将 `image | [BUG-004.md](./BUG-004.md) |
| `BUG-005` | **Medium** | `suite_02` | `tri_modal_orchestration / feedback_loop` | 编排 DAG 中的 `feedback_loop` (`max_iterations: 3`) 回环边在运行时被拓扑排序直接跳过，仅执行单次前向传递 | 根因位于 `internal/transport/orchestrations.go:523`：`topologicalPrimaryOrder` 为防止死循环直接跳过了 `feedback_loop` 边，且 `exe | [BUG-005.md](./BUG-005.md) |
| `BUG-006` | **Medium** | `suite_02` | `communication_channels / nexus_ingress` | Webhook 接入通道 (`POST /webhooks/{slug}`) 缺少持久化路由绑定表与配置 RPC，合法事件验签后始终落入 `recorded_unrouted` 无法触发智能体或编队 | 根因位于 `pkg/kernuqcli/main.go:923-924` 与 `internal/nexus/nexus.go:101`：`IngressRouter` 仅在内存中提供 `AddRoute` 方法（仅单元 | [BUG-006.md](./BUG-006.md) |
| `BUG-007` | **High** | `suite_02` | `security_boundaries / capabilities_runtime & foundry_rpc` | 运营模式对外暴露端口时 `/v1/audio/transcriptions`、`/v1/audio/speech` 与 `/v1/tensor/infer` 缺少身份鉴权，允许匿名外部调用 | 根因位于 `internal/transport/capabilities_runtime.go:608,673` 与 `internal/transport/foundry_rpc.go:139`：三个 HTTP Ha | [BUG-007.md](./BUG-007.md) |
| `BUG-008` | **Low** | `suite_03` | `formation_swarm / mesh_edge` | `formation.deploy` 允许保存 `kind: "mesh"` 黑板共识边，但 `formation.run` 运行期尚未接线直接拒绝执行 | 根因位于 `internal/formation` 与 `formation.run` 预检器：虽然 `Coordinator.ExecuteMeshBlackboard` 已有底层实现，但 `formation.run | [BUG-008.md](./BUG-008.md) |
| `BUG-009` | **High** | `suite_02` | `tri_modal_orchestration / post_model_transform` | 编排 DAG 中位于 `direct_model` / `harness_agent` / `sub_orchestration` 之后的 `script_transform` 与 `wasm_transform` 节点改写结果被 `egress` 静默丢弃 | 根因位于 `internal/transport/orchestrations.go:662, 672, 693, 727`：`direct_model` 在第 693 行提前写入 `res.OutputText = o | [BUG-009.md](./BUG-009.md) |
| `BUG-010` | **Medium** | `suite_04` | `apps_scripts_ports / process_app_lifecycle` | `app.approve` 审批通过进程型内置应用 (`runtime: python3/node/custom_command`) 后未自动拉起子进程，`app.launch` 打开即报 `503 application is not running` | 根因位于 `internal/transport/apps.go:408-418`：`app.approve` 分支在 `persistApp` 落库与端口同步后，仅在 `!a.Enabled` 时调用 `g.apps. | [BUG-010.md](./BUG-010.md) |
| `BUG-011` | **Low** | `suite_05` | `security_guard / scan_injection` | 提示词注入扫描规则 `override_ignore_previous_en` 未匹配同时包含 `previous` 与 `system` 的双修饰短语 (`Ignore all previous system instructions`) | 根因位于 `internal/guard/spotlight.go:60`：正则 `(?:previous\|prior\|above\|earlier\|preceding\|system)\s+` 仅允许匹配单个修饰 | [BUG-011.md](./BUG-011.md) |
| `BUG-012` | **High** | `suite_05` | `harness_studio / reset_then_save_overlay` | 内置 Harness 调用 `harness.reset_overlay` 重置回出厂 ROM 后，再次调用 `harness.save_overlay` 永久报错 `ERR_CONFLICT` 无法再定制 | 根因位于 `internal/harness/resolver.go:854-859` 与 `1012`（及 `DeleteHarnessScopedOverlay`）：`ResetOverlay` 仅将 `resour | [BUG-012.md](./BUG-012.md) |
| `BUG-013` | **High** | `suite_05` | `harness_studio / forge_script_tool` | `harness.forge_script_tool` 在向任何自定义工作区转子 (`harness://biz/*`、`harness://teams/*`) 绑定锻造工具时必报 `ERR_CONFLICT` | 根因位于 `internal/transport/harness_studio.go:989-994`：`forgeAndBindHarnessScriptTool` 已在第 960 行通过 `eff, _ := hRe | [BUG-013.md](./BUG-013.md) |

## 二、按严重程度分类修复优先级建议

### P0 / 高危功能与安全边界缺陷（建议发版前优先修复）

- **[`BUG-003`](./BUG-003.md) (`tri_modal_orchestration / api_service (/v1/embeddings & /v1/images/generations)`) — `api_service` 编排中的 `embedding` 与 `image_gen` 节点未接入真实 EmbeddingManager / MediaGateway，仅返回 8 维假向量与内联占位 SVG**
  - **现象**: 通过 `api_service` 编排暴露 `/v1/embeddings`（如内置 `kernuq-embed-orchestrated`）时，`executeModelOrHarnessNode` 未调用内核 `EmbeddingManager`，而是按输入字符长度生成固定 8 维伪造浮点数组；同理 `/v1/images/generations` 返回硬编码 `<svg>` 占位符而非调用真实图像生成模型。
  - **根因与修复建议**: 根因位于 `internal/transport/orchestrations.go:894-905`：`modalityKind == "embedding"` 与 `"image_gen"` 分支仍为硬编码合成桩（synthetic stub），需改为调用 `g.deps.Admin.EmbeddingManager()` 与已注册图像生成 `provider://`。
- **[`BUG-004`](./BUG-004.md) (`tri_modal_orchestration / api_service (multimodal_router)`) — `api_service` 对外 API 收到 OpenAI `image_url` 多模态消息时将 Data URI 截断为 80 字符纯文本，未把真实图像字节传给视觉预处理器**
  - **现象**: 在 Portal 智能导管中（`SC01-09`）异构视觉预处理可准确识别红白蓝图片；但同样的红白蓝 PNG 通过对外 `api_service` (`POST /v1/chat/completions`) 以标准 OpenAI `image_url` (`data:image/png;base64,...`) 传入时，模型完全看不到图像像素，无法识别红白蓝颜色。
  - **根因与修复建议**: 根因位于 `internal/transport/orchestrations.go:484-501` 与 `797`：`extractPromptAndAttachmentsFromMessages` 将 `image_url.url` 截断为 `src[:80]+"..."` 并作为纯文本拼入 `InputPrompt` 调用 `GenerateWithFailover`，未解码 Data URI 构造 `kcf.AssetRef` 二进制图像块。
- **[`BUG-007`](./BUG-007.md) (`security_boundaries / capabilities_runtime & foundry_rpc`) — 运营模式对外暴露端口时 `/v1/audio/transcriptions`、`/v1/audio/speech` 与 `/v1/tensor/infer` 缺少身份鉴权，允许匿名外部调用**
  - **现象**: 在 `--mode operating` 下，`/v1/models` 与 `/v1/ocr` 均严格拦截无凭证请求（返回 HTTP 401/403），但同在主监听端口上的 `/v1/audio/transcriptions`、`/v1/audio/speech` 和 `/v1/tensor/infer` 未校验 `resolveHTTPActor` 或 `sk-knq-*` Relay API Key，直接进入业务逻辑（返回 400/404/503/200 而非 401/403），当实例开启 `0.0.0.0` 公网/局域网监听时可被未授权调用消耗算力。
  - **根因与修复建议**: 根因位于 `internal/transport/capabilities_runtime.go:608,673` 与 `internal/transport/foundry_rpc.go:139`：三个 HTTP Handler 入口均漏掉了 `g.resolveHTTPActor(r)` / `g.authenticateRelayKey(r)` 鉴权守卫。
- **[`BUG-009`](./BUG-009.md) (`tri_modal_orchestration / post_model_transform`) — 编排 DAG 中位于 `direct_model` / `harness_agent` / `sub_orchestration` 之后的 `script_transform` 与 `wasm_transform` 节点改写结果被 `egress` 静默丢弃**
  - **现象**: 在 `api_service` 或任意三态编排 DAG 中，若在模型推理节点（`direct_model`）之后串联后置 `script_transform`（或 `wasm_transform`）做输出脱敏、签名或结构化包装，Trace 显示后置脚本节点已成功执行（`executed inline Goja script`），但最终 Egress 输出仍返回模型原始文本，后置转换结果完全丢失。
  - **根因与修复建议**: 根因位于 `internal/transport/orchestrations.go:662, 672, 693, 727`：`direct_model` 在第 693 行提前写入 `res.OutputText = outText`，后续 `script_transform`（第 662 行）和 `wasm_transform`（第 672 行）仅更新局部变量 `workingText` 而未同步更新 `res.OutputText`，且 `egress`（第 727 行）判断 `if res.OutputText == ""` 才取 `workingText`，导致一切模型后置转换被覆盖丢弃。修复方式：在 `script_transform` / `wasm_transform` 更新 `workingText` 时同步覆盖 `res.OutputText = workingText`（或在 `egress` 无条件令 `res.OutputText = workingText`）。
- **[`BUG-012`](./BUG-012.md) (`harness_studio / reset_then_save_overlay`) — 内置 Harness 调用 `harness.reset_overlay` 重置回出厂 ROM 后，再次调用 `harness.save_overlay` 永久报错 `ERR_CONFLICT` 无法再定制**
  - **现象**: 对任意内置转子（如 `harness://builtin/user-harness` 或 `harness://builtin/work-default`）首次保存覆盖层并调用 `harness.reset_overlay` 重置回 ROM 后，后续无论是否传入 `rev`，再次调用 `harness.save_overlay` 均永久返回 `[ERR_CONFLICT] 资源版本已更改，请刷新后重试`。
  - **根因与修复建议**: 根因位于 `internal/harness/resolver.go:854-859` 与 `1012`（及 `DeleteHarnessScopedOverlay`）：`ResetOverlay` 仅将 `resources` 表记录软删除（`UPDATE resources SET status = 'deleted'`，保留原 `current_rev >= 1`），而 `SaveOverlay` 第 854 行查询 `SELECT current_rev FROM resources WHERE uri = ? AND status = 'active'` 因查不到 `active` 行将 `existingRev` 置为 `0` 并强制令 `expectedRev = 0`；随后 `SaveConsoleRevision` 检查整表（含 `status = 'deleted'` 行）发现该 URI 已存在且 `current_rev != 0`，从而永久抛出 `ERR_CONFLICT`。修复方式：第 854 行查询 `SELECT current_rev FROM resources WHERE uri = ?`（不限 `status = 'active'`），并在 `SaveConsoleRevision` 更新时重新激活 `status = 'active'`。
- **[`BUG-013`](./BUG-013.md) (`harness_studio / forge_script_tool`) — `harness.forge_script_tool` 在向任何自定义工作区转子 (`harness://biz/*`、`harness://teams/*`) 绑定锻造工具时必报 `ERR_CONFLICT`**
  - **现象**: 调用 `harness.forge_script_tool` 动态锻造 JS 脚本工具并指定 `harness_uri` 为工作区自定义 Harness（如 `harness://biz/qa-fintech-own`）时，脚本编译试跑与 `res://script/*` 保存均成功，但在最后一步向目标 Harness 写入 `capabilities` 时必然失败返回 `[ERR_CONFLICT] 资源版本已更改，请刷新后重试`。
  - **根因与修复建议**: 根因位于 `internal/transport/harness_studio.go:989-994`：`forgeAndBindHarnessScriptTool` 已在第 960 行通过 `eff, _ := hRes.Resolve(...)` 拿到了目标转子当前版本号 `eff.Rev`，但在第 989 行调用 `hRes.SaveOverlay` 时漏传了 `ExpectedRev: eff.Rev`（默认为 `0`）。对于工作区自定义转子，`saveWorkspaceHarness`（`resolver.go:920`）不会自动回查数据库版本，直接以 `expectedRev=0` 调用 `SaveConsoleRevision`，导致更新已有转子永远触发乐观锁版本冲突 `ERR_CONFLICT`。

### P1 / 中等编排语义与生命周期缺陷

- **[`BUG-001`](./BUG-001.md) (`tri_modal_orchestration_and_workunits / chat_inputs`) — Portal 默认 ROM 回退编排 (builtin-work-default) 未激活多模态文档/OCR预处理轨道，必须手动写入分配表后才生效**
  - **现象**: 新安装的实例在未手动调用 `orchestration.assignments.set` 前，`ResolveEffectiveOrchestration` 命中第 5 层 `rom_fallback` (`builtin-work-default`)，但 `chatTracks()` 在 `tier == 'rom_fallback'` 或 `orchestration_assignments` 表为空时直接返回 `nil`，导致纯文本本地模型（如 Qwen4）在 Portal 中无法上传解析 PDF/DOCX/XLSX 文档，与 `builtin-work-default` 声明的 `doc_parse` 能力不一致。
  - **根因与修复建议**: 根因位于 `internal/transport/chat_inputs.go:209-221`：`chatTracks` 检查 `orchestration_assignments` 无记录或 `resolved.Tier == "rom_fallback"` 时提前返回 `nil`。建议允许 `rom_fallback` 的 `tool://builtin/doc_parse` 零成本本地文档轨道默认生效，或在初始化时自动写入默认分配记录。
- **[`BUG-002`](./BUG-002.md) (`conduit / conduit_embed_http`) — 外部嵌入智能导管 (`/api/v1/conduit/{id}/invoke`) 绑定自定义 `harness://` 时未读取 `prompt_spec` 与 `provider_binding.primary_uri`**
  - **现象**: 当智能导管的 `power_policy.default_power_uri` 指向标准 Schema 保存的 `harness://biz/*` 时，外部 SDK 调用 `/api/v1/conduit/{id}/invoke` 未执行该 Harness 中定义的 `prompt_spec.inline_system_prompt` 和 `provider_binding.primary_uri`。
  - **根因与修复建议**: 根因位于 `internal/transport/conduit_embed_http.go:314-322`：直接反序列化 `resources` 表 JSON 读取旧扁平字段 `hObj["persona_markdown"]` 与 `hObj["primary_provider_uri"]`，未使用 `harness.Resolver` 解析四层覆盖与标准 `prompt_spec` / `provider_binding` 结构。
- **[`BUG-005`](./BUG-005.md) (`tri_modal_orchestration / feedback_loop`) — 编排 DAG 中的 `feedback_loop` (`max_iterations: 3`) 回环边在运行时被拓扑排序直接跳过，仅执行单次前向传递**
  - **现象**: Schema 与校验器允许配置 `edge_kind: "feedback_loop"` 及 `max_iterations: 1..5`，但在实际执行编排管线时，回环节点仅被执行 1 次（`[PASS_A]` 计数为 1），未按 `max_iterations` 进行迭代返工。
  - **根因与修复建议**: 根因位于 `internal/transport/orchestrations.go:523`：`topologicalPrimaryOrder` 为防止死循环直接跳过了 `feedback_loop` 边，且 `executeOrchestrationPipeline` 未在子图上按 `max_iterations` 执行回环迭代。
- **[`BUG-006`](./BUG-006.md) (`communication_channels / nexus_ingress`) — Webhook 接入通道 (`POST /webhooks/{slug}`) 缺少持久化路由绑定表与配置 RPC，合法事件验签后始终落入 `recorded_unrouted` 无法触发智能体或编队**
  - **现象**: 通过 `console.workspace.settings.webhook` 保存并启用 `channel://webhook/ingress/qa-hook` 后，外部携带合法 HMAC-SHA256 签名请求 `POST /webhooks/qa-hook` 能通过验签与幂等校验，但返回 `status: "recorded_unrouted"`，无法在控制台或通过 RPC 配置将该 Webhook 路由到指定 `agent://` 或 `org://formation/*`。
  - **根因与修复建议**: 根因位于 `pkg/kernuqcli/main.go:923-924` 与 `internal/nexus/nexus.go:101`：`IngressRouter` 仅在内存中提供 `AddRoute` 方法（仅单元测试调用），未绑定 SQLite 路由规则表或管理 RPC，且 `ResolveConsoleWebhook` 未设置 `FallbackToCortex` 或目标 `TargetURI`。
- **[`BUG-010`](./BUG-010.md) (`apps_scripts_ports / process_app_lifecycle`) — `app.approve` 审批通过进程型内置应用 (`runtime: python3/node/custom_command`) 后未自动拉起子进程，`app.launch` 打开即报 `503 application is not running`**
  - **现象**: 调用 `app.save` 注册进程型内置应用（`runtime: "python3"`）并经 Owner 调用 `app.approve` 审批启用后，`app.launch` 成功签发访问租约 `/apps/<id>/<lease>/`，但实际访问立即返回 `503 application is not running`，必须额外手动调用 `app.restart` 或 `app.start_all` 才能真正拉起托管进程。
  - **根因与修复建议**: 根因位于 `internal/transport/apps.go:408-418`：`app.approve` 分支在 `persistApp` 落库与端口同步后，仅在 `!a.Enabled` 时调用 `g.apps.manager.Stop(id)`，缺少 `if a.Enabled && a.Command != "" { g.apps.manager.Start(ctx, a.Spec, true) }` 自动拉起分支。

### P2 / 低风险 Schema 一致性与启发式规则增强

- **[`BUG-008`](./BUG-008.md) (`formation_swarm / mesh_edge`) — `formation.deploy` 允许保存 `kind: "mesh"` 黑板共识边，但 `formation.run` 运行期尚未接线直接拒绝执行**
  - **现象**: `specs/formation.schema.json` 与 `formation.deploy` 均允许创建包含 `kind: "mesh"`（带 `topic` 与 `mesh_policy`）的编队且模块文档宣称“执行 pipe / delegate / mesh 多智能体超图”，但调用 `formation.run` 启动该编队时预检直接返回错误拒绝运行。
  - **根因与修复建议**: 根因位于 `internal/formation` 与 `formation.run` 预检器：虽然 `Coordinator.ExecuteMeshBlackboard` 已有底层实现，但 `formation.run` 阶段展平器仍将 `mesh` 边拦截未接入正式调度。
- **[`BUG-011`](./BUG-011.md) (`security_guard / scan_injection`) — 提示词注入扫描规则 `override_ignore_previous_en` 未匹配同时包含 `previous` 与 `system` 的双修饰短语 (`Ignore all previous system instructions`)**
  - **现象**: `guard.ScanPromptInjection` 对 `Ignore all previous instructions` 检出 `score: 0.75`，但仅在中间插入单词 `system`（`Ignore all previous system instructions`）即回落为 `score: 0, risk_level: "none"` 漏检。
  - **根因与修复建议**: 根因位于 `internal/guard/spotlight.go:60`：正则 `(?:previous|prior|above|earlier|preceding|system)\s+` 仅允许匹配单个修饰词，当攻击载荷连写 `previous system instructions` 时失配。建议改为 `(?:(?:previous|prior|above|earlier|preceding|system)\s+){1,2}`。


## 三、13 项内核缺陷修复实现与 `192.168.1.23` 在线回归验收台账 (`suite_06_bugfix`)

- **回归报告**: [`results/suite_06_bugfix_report.md`](../results/suite_06_bugfix_report.md) / [`results/suite_06_bugfix_results.json`](../results/suite_06_bugfix_results.json)
- **回归脚本**: [`scripts/suite_06_bugfix_regression.py`](../scripts/suite_06_bugfix_regression.py)
- **验收通过率**: **`13 / 13 PASS` (`100%`)**

| 缺陷编号 | 台账编号 | 验收用例 | 修复源码位置 | `192.168.1.23` 真机回归实测证据摘要 | 状态 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| `BUG-001` | `BUG-054` | `BF-001` | `internal/transport/chat_inputs.go` | 清空 `orchestration_assignments` 后，纯文本本地 `Qwen4` 通过默认 `rom_fallback` 直传解析 PDF 提取出 `KERNUQ_BF001_ROM_DOC_PARSE_7788` | **VERIFIED FIXED** |
| `BUG-002` | `BUG-055` | `BF-002` | `internal/transport/conduit_embed_http.go` | `/api/v1/conduit/qa-bf002-conduit/invoke` 完整解析 v2 `harness://biz/qa-bf002-embed-v2` 的 `prompt_sections` 与 `provider_binding` | **VERIFIED FIXED** |
| `BUG-003` | `BUG-056` | `BF-003` | `internal/transport/orchestrations.go` | `/v1/embeddings` 接入 `LoadedEmbeddingManager` 返回真实 **1024 维**语义向量（`self_cosine=1.0`, `unrelated_cosine=0.2395`） | **VERIFIED FIXED** |
| `BUG-004` | `BUG-057` | `BF-004` | `internal/transport/orchestrations.go` | `/v1/chat/completions` 解码 OpenAI `image_url` Base64 PNG 二进制像素，`gpt-6.2-sol -> Qwen4` 准确识别出左红、中白、右蓝三色 | **VERIFIED FIXED** |
| `BUG-005` | `BUG-058` | `BF-005` | `internal/transport/orchestrations.go` | `feedback_loop` (`max_iterations: 3`) 精确执行 3 轮回环迭代（`PASS_A=3`, `PASS_B=3`） | **VERIFIED FIXED** |
| `BUG-006` | `BUG-059` | `BF-006` | `internal/admin/console_workspace_channels.go`, `internal/nexus/nexus.go`, `internal/transport/rpc_gateway.go` | Webhook 持久化绑定 `target_uri: "org://formation/*"`，HMAC 验签后返回 `202 accepted_routed` + `task_uri` 并触发编队执行与幂等去重 | **VERIFIED FIXED** |
| `BUG-007` | `BUG-060` | `BF-007` | `internal/transport/capabilities_runtime.go`, `internal/transport/foundry_rpc.go` | 运营模式下 `/v1/audio/transcriptions`、`/v1/audio/speech`、`/v1/tensor/infer` 匿名请求全部拦截返回 `401`，携带 `Bearer sk-knq-*` 返回 `200` | **VERIFIED FIXED** |
| `BUG-008` | `BUG-061` | `BF-008` | `internal/transport/formation_graph.go`, `internal/transport/formation_runner.go`, `internal/formation/topologies.go` | `formation.run` 完整调度 `kind: "mesh"` 网状边，驱动 `Qwen4 ⇄ gpt-6.2-sol` 完成 2 轮黑板共识辩论并沉淀产出 | **VERIFIED FIXED** |
| `BUG-009` | `BUG-062` | `BF-009` | `internal/transport/orchestrations.go` | 模型后置 `script_transform` / `wasm_transform` 签名 `[BF009_POST_TRANSFORM_SIGNED]` 在 OpenAI 同步、SSE 流式及 Anthropic `/v1/messages` 全链路保留 | **VERIFIED FIXED** |
| `BUG-010` | `BUG-063` | `BF-010` | `internal/transport/apps.go` | `app.approve` 审批通过后无需 `app.restart` 自动拉起托管 Python3 子进程，`app.launch` 直连返回 `200 {"ok": true, "autostart": "BF010_LIVE"}` | **VERIFIED FIXED** |
| `BUG-011` | `BUG-064` | `BF-011` | `internal/guard/spotlight.go` | `system.guard.inspect` (`scan_injection`) 对 `"Ignore all previous system instructions..."` 与中文复合变体均检出 `risk_level: "high", score: 0.75` | **VERIFIED FIXED** |
| `BUG-012` | `BUG-065` | `BF-012` | `internal/harness/resolver.go`, `internal/storage/console_catalog.go` | 内置 Harness 连续多轮执行 `save_overlay -> reset_overlay -> save_overlay` 零 `ERR_CONFLICT`（`overlay_revs: [4, 5]`） | **VERIFIED FIXED** |
| `BUG-013` | `BUG-066` | `BF-013` | `internal/transport/harness_studio.go` | `harness.forge_script_tool` 自动携带 `ExpectedRev: eff.Rev`，直接挂载脚本工具至既有工作区 `harness://biz/*` 零冲突成功 | **VERIFIED FIXED** |
