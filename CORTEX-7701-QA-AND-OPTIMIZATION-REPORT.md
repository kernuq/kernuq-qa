# Kernuq `7701` 实例聚合智能源测试取证、根因剖析与全链路优化报告

- **报告归档批次**：[`runs/20261208-145500-cortex-7701-stability-and-aigc`](./runs/20261208-145500-cortex-7701-stability-and-aigc/)（可视化战报：[report.html](./runs/20261208-145500-cortex-7701-stability-and-aigc/report.html) · 结构化指标：[summary.json](./runs/20261208-145500-cortex-7701-stability-and-aigc/summary.json)）
- **关联缺陷台账**：[`BUG-031`](./bugfix-ledger/BUG-031-kcf-fitcontext-atomic-tool-pairing-and-null-content.md) · [`BUG-032`](./bugfix-ledger/BUG-032-provider-unified-4layer-get-and-compact-hub-projection.md) · [`BUG-033`](./bugfix-ledger/BUG-033-same-origin-hub-vault-inheritance-and-modality-probe.md) · [`BUG-034`](./bugfix-ledger/BUG-034-cortex-step-ceiling-midturn-failover-and-spin-guard.md) · [`BUG-035`](./bugfix-ledger/BUG-035-end-to-end-aigc-image-pipeline-seedream-2k-and-inline-card.md)
- **开源主仓工程决策记录**：`../kernuq/.agents/notes/implemented/bug-fix/2026-12-08-cortex-multistep-tool-stability-and-aigc-image-pipeline.md`

---

## 一、 执行摘要（Executive Summary）

针对本机 `127.0.0.1:7701` 运行实例在接入聚合智能供给站（`provider://hub/custom-gateway-apiyi`，单站聚合 252 个模型）后通过 Cortex 对话实测暴露的三类核心痛点——**① 工具调用报错率高**、**② 多步任务提前终止无法持续到底**、**③ 无法调用已配置的生图模型出图并回传展示**——我们对 `7701` 实例的只读数据库快照（5 轮对话轨迹、67 个飞行记录仪 Span、26 项动态资源与会话事件）及运行日志进行了逐字节取证还原，定位出 **5 类深层架构与协议耦合缺陷（`BUG-031` ~ `BUG-035`）**，并在不触碰运行中 `7701` 现场的前提下完成了内核、声明式目录/提示词与前端 Rotor 组件的系统性重构。

在独立隔离沙箱实例（`127.0.0.1:17701`）加载同一聚合源配置进行真机端到端重放验证后：

| 核心维度 | `7701` 优化前实测基线 | 优化后 `17701` 真机回放结果 |
| :--- | :--- | :--- |
| **工具调用报错率** | Turn 3 报错率 **50.0%**（2/4），Turn 4 报错率 **28.6%**（4/14），Turn 5 连续 2 次 `ERR_NOT_FOUND` | **0.0%**（`LIVE-01` ~ `LIVE-04` 全部工具调用零报错通过） |
| **单次聚合站目录载荷** | `list` / `hub_list` / `save` 返回 **217.0 ~ 217.6 KiB**，`hub_discover` 返回 **156.1 KiB**（全部触发 24 KiB 硬截断） | 压缩至 **0.7 ~ 4.3 KiB**（体积下降 **> 97.9%**，支持 `query` 与 `modality` 精准过滤） |
| **多步长链路稳定性** | Turn 4 在第 **10 步**触发硬上限截断；Turn 5（`claude-sonnet-5-5`）在第 **6 步**报 `HTTP 400` 整轮崩溃（`seq=0`） | 步数上限提升至 **24 步** + 单步跨 LLM 自动故障切换 + 原子上下文配对裁剪；`claude-sonnet-5-5` 5 工具多步串联 **100% 一次闭环** |
| **AIGC 生图与前端回传** | Cortex 无原生生图工具；MicroAgent 绑定 `provider://aigc/*` 误调 `/chat/completions` 报 `HTTP 400`；Seedream 默认 `1024x1024` 低于像素下限报 `HTTP 400`；前端无内联预览卡 | **3 条生图路径全通**：① Cortex `generate_image` 直出 2K 自画像（`6.14 MB` PNG）；② `claude-sonnet-5-5` 多步生图（`5.87 MB` PNG）；③ `L0_ONESHOT` MicroAgent `spawn_and_run` 生图（`5.22 MB` PNG），全部自动落盘 VFS/Assets 并渲染 Rotor 内联视觉预览卡 |

---

## 二、 `7701` 实例五轮对话轨迹逐轮取证还原

通过对 `7701` 数据库 `cortex_turn_traces`、`cortex_trace_spans`、`console_conversations` 与 `session_events` 的交叉审计，五轮真实测试的完整故障链如下：

1. **Turn 1（`trc_1a25430578c_18a36bcefe04` · `chat-latest`）**：用户输入 *“你好，请介绍一下你自己”*。Cortex 从系统提示词中的智能变速箱简报（`FormatCortexSupplyBrief`）读到已绑定 `Image Gen -> doubao-seedream-5-5-261028` 与 `Image Edit -> flux-kontext-max`，因此在自我介绍中主动声明已具备图像生成与图像编辑能力。
2. **Turn 2（`trc_1a254318df5_8be92c253bba` · `chat-latest`）**：用户输入 *“用你的图片生成能力为自己画一张自画像”*。Cortex 调用 `kernel_introspect(section="apis")` 后发现 `cortexTools` 中**没有任何图片/AIGC 生成工具**（此前系统提示词广播的能力与 Cortex 实际挂载工具集不对称），仅执行 1 次工具调用便提前放弃，仅输出文字构想。
3. **Turn 3（`trc_1a254328643_e5da8030c2ab` · `chat-latest` · 4 次工具调用 / 2 次失败 = 50% 报错率）**：用户提示 *“你可以临时创建一个 MicroAgent，然后使用图片生成模型来生成，生成后返回结果给我”*：
   - Step 1：`manage_llm_providers(action="get", uri="provider://aigc/auto/image-gen")` → **`[ERR_NOT_FOUND]`**（`getConsoleProvider` 仅查独立与已启用认知 LLM）；
   - Step 2：`manage_llm_providers(action="probe", uri="provider://aigc/custom-gateway-apiyi/doubao-seedream-5-5-261028")` → 返回 `{"latency_ms": 434}` **假阳性通过**（仅请求了 `GET /v1/models`）；
   - Step 3：创建 `harness://temporary/kernuq-portrait`（`L0_ONESHOT`，主模型绑定 `provider://aigc/custom-gateway-apiyi/doubao-seedream-5-5-261028`）；
   - Step 4：`manage_agents_and_sessions(action="spawn_and_run")` → **`ERROR: provider provider://aigc/custom-gateway-apiyi/doubao-seedream-5-5-261028 HTTP 400`**（`VendorHubRuntime.ResolveModelProvider` 将图片模型当成聊天模型发往 `/v1/chat/completions`，且上游错误详情被丢弃、`session_events` 未记 `llm_error`，Cortex 未切换后备生图模型即提前终止）。
4. **Turn 4（`trc_1a254334713_951257d37187` · `chat-latest` · 10 步 / 14 次工具调用 / 4 次失败 / 累计消耗 `196,940` 输入 Token）**：用户要求 *“你排查一下 400 的问题原因，自己写脚本修复”*：
   - Cortex 连续 3 次对 `provider://aigc/...`、`provider://llm/...`、`provider://hub/...` 调用 `get`，全部命中 **`[ERR_NOT_FOUND]`**；
   - 转而调用 `hub_list` 与 `save`，每次返回 **`217,040 ~ 217,576 B`** 被硬截断在 `24 KiB`；
   - Cortex 编写并通过沙箱自测了 `res://script/seedream-image-adapter`（直连 `/images/generations` 且使用 `"size": "2K"`），随后保存 `provider://llm/custom/seedream-image-adapter`（`protocol="custom_script"`）。但因 `saveConsoleProvider` 未支持同组织同源聚合站 Vault 凭据盲继承，新供给源 `vault_uri = NULL`（`has_key: false`），第 9 步 `probe` 报 `[ERR_INTERNAL]`；
   - 紧接着在第 **10 步**撞上 `const maxCortexToolSteps = 10` 硬天花板，第 11 步工具被清空强制收尾，任务半途终止。
5. **Turn 5（`trc_1a25434978a_872f2ae5bdc7` · 切换至 `claude-sonnet-5-5` · 状态 `failed`，`seq=0`）**：用户要求 *“你搞定整个图片生产链路，然后自己画像，我只要结果”*：
   - 前 5 步中，`list`（217 KB）、`hub_list`（217 KB）与 `hub_discover`（156 KB）三段 `24 KiB` 截断 JSON 在 `FitContext` 计算预算时经二次转义膨胀至 `~99 KiB`，超出未命中 `claude-*-4` 规则而回退 `131,072` 默认窗口的剩余预算（`~93 KiB`）；
   - **进入 LLM Step #6 时直接崩溃：`provider provider://llm/custom-gateway-apiyi/claude-sonnet-5-5 HTTP 400`**，且无跨模型故障切换，整轮对话未落盘直接报错退出。

---

## 三、 五大核心根因与工程改进方案

### 1. KCF 上下文原子配对裁剪与跨网关工具调用协议加固（[`BUG-031`](./bugfix-ledger/BUG-031-kcf-fitcontext-atomic-tool-pairing-and-null-content.md)）
- **源码根因**：
  1. `console_cortex.go` 在 Step 1 产生工具调用后将 `initialPrompt` 移入 `HistoryWindow[0]` 并置空 `InputPrompt`。旧版 `FitContext`（`internal/provider/context_budget.go`）在历史超预算时从切片头部按单条 `MessageTurn` 逐一丢弃，既**驱逐了本轮 `role: "user"` 根指令**，又从 `assistant(tool_calls)` 与 `tool` 之间劈开，导致 `messages` 首条非系统消息变为 `role: "assistant"`，违反 Anthropic `/v1/messages`（及 APIYI 的 OpenAI-to-Claude 协议转换层）的刚性序列不变量；
  2. Turn 5 Step 5 是该轮首个 `stepText == ""` 的工具调用步，旧版 `OpenAICompatibleProvider` 输出 `"content": ""` 而非 `null`，转换层生成空文本块触发 Anthropic `text content blocks must be non-empty` 的 `HTTP 400`；
  3. 流式 `toolAccum` 仅按 `0..len-1` 顺序读取，部分聚合网关返回 1 基 `index: 1` 时会丢弃工具调用；4xx/5xx 响应体被整段静默丢弃。
- **落地改进**：
  - 重构 `FitContext`：将 `assistant(ToolCalls)` 与紧随其后的全部 `tool` 结果封装为原子 `historyTurnGroup`；当 `InputPrompt == ""` 时强制钉住本轮根 `user` 锚点绝不驱逐，仅原子淘汰较早中间工具步（若最新单步自身超出剩余预算，则自动按比例压缩该步 `tool.Content` 并附截断提示），且保证多轮历史绝不以孤立 `assistant` 消息开头；
  - `OpenAICompatibleProvider` 在 `assistant` 含 `ToolCalls` 且正文为空时统一输出 `"content": null`；流式 `toolAccum` 改为按实际键排序遍历；新增 `SanitizeUpstreamErrorDetail` 在严格抹除密钥、`Bearer/Token/Key` 及 `sk-/AIza-/or-v1-` 令牌前缀后提取单行上游错误原因；
  - `catalogs/llm_capabilities.yaml` 新增 `claude-opus-5`、`claude-sonnet-5`、`claude-haiku-5`、`claude-5` 规则（`200,000` 上下文窗口、视觉与推理能力）。

### 2. 四层统一供给源检索与 `< 8 KiB` 高信噪比目录投影（[`BUG-032`](./bugfix-ledger/BUG-032-provider-unified-4layer-get-and-compact-hub-projection.md)）
- **源码根因**：`getConsoleProvider` 仅扫描 `list.Providers`（已启用的认知 LLM）；且 `manage_llm_providers` 直接把包含 252 个模型完整 `Capabilities` 结构的 UI 原始对象倾泻进大模型上下文。
- **落地改进**：
  - `getConsoleProvider` 支持**四层统一寻址**：① 独立供给源、② 语义变速箱槽位（`provider://*/auto/*`，附主模型详情）、③ 聚合供给站（`provider://hub/*`）、④ 任意模态（`llm` / `aigc` / `world` / `embedding`，含未启用状态及跨 authority 误写自动纠偏）的具体聚合模型 URI；
  - `compactCortexProviderOutput` 在不影响前端 Settings JSON-RPC 契约的前提下，将 Cortex 工具侧 `list`、`hub_list`（含数组与信封双形态）、`hub_discover`、`save`、`hub_save` 压缩至 **< 4.5 KiB**，并支持 `query` 与 `modality` 精准过滤。

### 3. 同组织同源（`scheme://host`）Vault 凭据盲继承与模态感知 `probe`（[`BUG-033`](./bugfix-ledger/BUG-033-same-origin-hub-vault-inheritance-and-modality-probe.md)）
- **源码根因**：Cortex 自写 `custom_script` 协议适配器保存新供给源时无法获取 Vault 明文密钥；且 `probeConsoleProvider` 忽略 `prompt` 参数一律只调 `/v1/models`。
- **落地改进**：
  - 在 `saveConsoleProvider` 权威事务内新增严格受限的**同组织同源盲继承**：仅当调用方具备供给源管理权限、`api_key == ""` 且新供给源 `base_url` 与同 `owner_unit_uri` 下已启用聚合站拥有**完全一致的 `scheme://host`** 时，由 Ring 0 在事务内盲读聚合站密钥并为该供给源独立密封专属 `vault://console/provider/*` 信封（全程零明文出境，跨域绝不继承以阻断提示词注入窃密）；
  - `probeConsoleProvider` 支持模态感知真探针：传入 `prompt` 时对 `provider://aigc/*` 执行真实生图探针，对认知/`custom_script` 供给源执行有界推理探针，失败时附带脱敏上游诊断摘要。

### 4. 多步执行续航（`24` 步）、单步跨 LLM 无感容错与自旋打断（[`BUG-034`](./bugfix-ledger/BUG-034-cortex-step-ceiling-midturn-failover-and-spin-guard.md)）
- **落地改进**：
  - 将 `maxCortexToolSteps` 从 `10` 提升至 **`24`**（第 25 步保留 `tools = nil` 安全归纳）；
  - 新增 `ResolveConsoleFallbackProviders`：当 Cortex 循环中某一步在吐出可见正文/工具调用前遭遇上游非取消类 HTTP 错误时，自动记录 `llm_step (failed)` 追踪 Span 并按智能变速箱后备链（`coding` → `balanced-workhorse` → `flagship-reasoning`）无感切换至健康模型继续完成当前轮次；
  - `loopSpin` 触发时向工具结果注入 `[KERNEL_LOOP_GUARD]` 纠偏指令，并在 `prompts/system/cortex.console.prompt.md` 明确规定优先直调 `generate_image` 与单轮闭环到底的执行准则。

### 5. 端到端 AIGC 图片合成网关、多候选切换与前端 Rotor 内联预览卡（[`BUG-035`](./bugfix-ledger/BUG-035-end-to-end-aigc-image-pipeline-seedream-2k-and-inline-card.md)）
- **落地改进**：
  - **模态精准分类（`hub_router.go`）**：将 `MAI-Image-*`、`*-image`、`*-image-*`、`qwen-image*`、`grok-image*`、`cogview*`、`kolors*` 等全部归入 `image` / `image_edit` 模态，彻底杜绝图像生成模型混入 `fast-router` / `balanced-workhorse` 认知文本档位；
  - **多协议自适应生图网关（`aigc_gateway.go`）**：`MediaGateway.GenerateOrEditImage` 对火山 `seedream` 系列按画幅自动采用 `2048x2048` / `1440x2560`（竖版） / `2560x1440`（横版） / `1728x2304`（3:4）（遇 400/422 自动回退 `"2K"` 与极简载荷）；对 `gemini-*-image*` / `gpt-4o-image*` 原生支持 `/chat/completions` 多模态图片块与 `data:image/*;base64,...` / Markdown 签名链接提取；
  - **智能变速箱多模型自动故障切换（`GenerateConsoleImage`）**：按 `provider://aigc/auto/image-gen`（或 `image-edit`）主模型 → 后备链 → 同站启用图片模型顺序自动切换，单通道故障不再阻断出图；
  - **Cortex `generate_image` 与 MicroAgent 对称闭环**：新增常驻 `tool://cortex/generate_image` 与 MicroAgent / 员工门户 `tool://builtin/media_generate_image`，并为 `VendorHubRuntime.ResolveModelProvider` 注入 `aigcImageModelProvider`（配合 `loop.Engine` `TurnOutcome.Artifacts` 与 `llm_error` 事件落盘）；图片通过魔数校验后落盘 `vfs://local/generated/YYYYMMDD/...`、写入 `assets` 表，并经 `cortexTurnArtifactSink` 写入 `cortex_chat_files`；`serveChatArtifact` 升级为 `authorizeCortexActor` 兼容分级管理员；
  - **前端 Rotor 内联视觉预览卡（`chatPresentation.tsx` / `chatMarkdown.tsx`）**：`ArtifactMetaCard` 对图片产物直接通过带鉴权头的 `<CatalogMedia kind="image" />` 内联渲染高清预览卡片（支持点击放大弹窗与一键下载，严格遵循 Rotor Design System `--ink-*` / `--fg-*` / `--accent` / `tabular-nums` 令牌，兼容 Classic 与 WebOS 双壳层及明暗双主题）；`ChatMarkdown` 同步放行同源 `/vfs/raw`、`/chat/artifacts/` 与 `vfs://` 图片渲染并继续拦截外部第三方信标链接。

---

## 四、 验证结果与操作建议

1. **自动化门禁与竞态单测（100% 通过）**：
   - `verify-agent-note-tree` / `verify-agent-note-format` / `verify-archived-agent-notes`：**82 篇 Agent Notes 全部校验通过**；
   - `verify-oss-boundary.mjs` & `verify-bilingual-docs.mjs`：**0 违规**；
   - `apps/console-prototype`：`i18n:check`（**0 硬编码文案**）、`npm test`（**50 pass / 0 fail**）、`npm run build` + `pack-console-dist.mjs`（已重打包更新 `web/console_bundle.bin`）；
   - Go `-race` 竞态测试套件：`internal/provider`、`internal/catalogs`、`internal/prompts`、`internal/protocols`、`internal/i18n`、`internal/loop`、`internal/admin`、`internal/drivers/builtin`、`internal/mcpserver`、`internal/transport`、`pkg/kernuqcli` **共 11 个核心包全部 PASS**。
2. **本机 `7701` 实例平滑升级提示**：
   - 为严格保护正在运行的现场，本次诊断与回归全程未覆盖 `/tmp/kernuq-preview/build.76TUht/kernuq`（`7701` 实例当前仍保持 `HTTP 200` 原状运行），所有真机回归均在隔离沙箱 `127.0.0.1:17701` 完成并已清理临时进程。
   - 如需将修复后的版本应用至 `7701` 预览环境，只需在 `kernuq` 主仓重新编译二进制替换重启，并在控制台「模型供给站」点击一次 **「同步远程模型」**（或调用 `manage_llm_providers(action="hub_set_models", hub_uri="provider://hub/custom-gateway-apiyi", sync_remote=true)`）刷新既有数据库中的模型模态标签即可。
   - 另在 `7701` 启动日志中观察到一条非阻断配置提示：`formation "org://formation/ancient-mystery-drama" human_seat "producer_final_review" references undeclared member "human://branch_sh/seat_producer_lin"`，系 `/tmp/kernuq-preview/build.76TUht/kernuq.yaml` 自定义裁剪成员列表时保留了示例编队所致（主仓 `specs/kernuq.example.yaml` 本身声明完整无缺失）。
