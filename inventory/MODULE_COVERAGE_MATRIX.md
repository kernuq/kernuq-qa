# Kernuq 42 内核子功能模块 × 全量 QA 测试覆盖矩阵

目标测试机器：`192.168.1.23`（NVIDIA DGX Spark GB10 128GB）
隔离测试实例：`knq-qa-01`（`http://127.0.0.1:20261`，版本 `1.0.0-canary.20261217.24.g23fa237`，模式 `operating`）
交替运行双模型：
1. **本地 AI**：`provider://llm/local/qwen4-35b-a3b`（`Qwen4-35B-A3B-UD-Q4_K_XL`，1M 上下文，`127.0.0.1:11434`）
2. **云端 LLM API**：`provider://llm/custom-gateway/gpt-6.2-sol`（`gpt-6.2-sol`，多模态 API）

| 序号 | 内核模块 ID (`kernuq inspect`) | 模块职责摘要 | 归属测试套件 | 核心覆盖用例范围 |
| :--- | :--- | :--- | :--- | :--- |
| 01 | `network_listener` | 绑定策略选择与运行时零停机热重绑 | `suite_05` | `system.network.status` / `listen status` / 回环与公网策略探测 |
| 02 | `ui_surface` | 无头/内置控制台/SPA托管/救援控制台解耦 | `suite_05` | `system.ui.status` / `configure` CORS / `/_kernuq/console/` 救援入口 |
| 03 | `sdui_engine` | 四层级联 SDUI 2.0 节点、草稿、补丁与回滚 | `suite_04` | `sdui.*` 视图读取、节点检查、模板保存、草稿与补丁、回滚与重置 ROM、Stagecraft |
| 04 | `scheduler_loop` | L0–L3 MicroAgent 循环调度与休眠唤醒 | `suite_03`, `suite_05` | `agent.spawn_and_run` / `control` (HIBERNATE/WAKE/RESTART) / `steer` |
| 05 | `formation_swarm` | `pipe`/`delegate`/`mesh` 超图、HITL 审批与打回 | `suite_03` | 串行/并发/条件分支/Fan-out-Fan-in/嵌套编队/多人审批/打回重做/跨重启恢复 |
| 06 | `communication_channels` | Vault 密封的邮件通道与 Webhook 接入 | `suite_02`, `suite_05` | `console.workspace.settings.email` / `webhook` / HMAC 验签与投递审计 |
| 07 | `storage_sqlite_vec` | SQLite WAL + `sqlite-vec` + 存储热切与备份 | `suite_05` | `console.infra.status` / `doctor` / 对象存储备份创建、列表与恢复校验 |
| 08 | `locales` | 多语言包生成、进度与修订发布 | `suite_05` | `GET /locales` / `/locales/zh-CN` / `locale.preference` / `locale.limits.get` |
| 09 | `cortex_flight_recorder` | 轨迹录制、断点拦截、载荷注入与时间旅行重放 | `suite_05` | `cortex.trace.list` / `get_tree` / `testbench` / `fork_replay` / `diff` / `promote_patch` |
| 10 | `apps_scripts_ports` | 受监护 Web 应用、Goja HTTP 脚本与端口管理 | `suite_02`, `suite_04` | `app.*` 全生命周期、`/x/:mount` 脚本 API、`res://port/*` 专属端口监听 |
| 11 | `payment_gateways_and_ledger` | 五种支付驱动与复式记账账本 | `suite_05` | `payment.channels.*` (HMAC Checkout) / `ledger.deposit` / `ledger.summary` 零和校验 |
| 12 | `conversational_commerce_and_offers` | 实物/虚拟商品、联盟推广、小游戏与付费数字内容 | `suite_01`, `suite_05` | `offer.save` / `publish` / 导管带货挂载 / `/vfs/entitled/*` 402 权益门禁 |
| 13 | `operating_cluster_tls` | 运营模式、内部 TLS、集群节点与双协议 AI 网关 | `suite_02`, `suite_05` | `operating.*` 站点/路由/OAuth2/套餐/兑换码/定价、`/v1/chat/completions` & `/v1/messages` |
| 14 | `mcp_acp_krbp` | HTTP + Stdio 分级 MCP Server、ACP 与 KRBP | `suite_05` | `POST /mcp/v1` + `kernuq mcp-serve` 四级 Profile 权限边界、`krbp.sessions` |
| 15 | `protocol_templates` | KCF/KIEP 协议模板、Cortex 工具目录与 39 本手册 | `suite_05` | `kernuq manual`、`protocol` 覆盖校验、`console.catalog.debug_prompt` |
| 16 | `shell` | 受控工作区隔离 Shell 与构建任务 | `suite_05` | `console.shell.inspect` / `create` / `run` / `build` / `host_grants` |
| 17 | `terminal` | 本机与 SSH WebSocket 交互式 PTY 终端 + AI 建议 | `suite_05` | `console.terminal.prepare` / `resize` / WebSocket PTY 读写 / `suggest` / `close` |
| 18 | `personal_memory` | 绑定个人身份的私密与项目记忆 | `suite_05` | `personal_memory.configure` / `save` (personal & project) / `list` / `delete` |
| 19 | `whiteboard` | 白板画布、多媒体卡片与经智能导管的 AI 生成 | `suite_04` | `whiteboard.save` / `agent` / `/whiteboard/media` 上传读取 / `whiteboard.ai.submit` 双模型 |
| 20 | `insights` | 个人建议卡片与免打扰控制 | `suite_05` | `insights.list` / `insights.control` / `portal.insights.*` |
| 21 | `runs` | 脱离浏览器的后台持久任务、转向与工具审批 | `suite_03`, `suite_05` | `runs.start` / `events` / `control` (steer/pause/resume/cancel) / `delivery` |
| 22 | `downloads` | 后台 HTTP(S) 文件传输、校验与转存资产 | `suite_05` | `console.downloads.probe` / `start` / `get` / `read` / `save_asset` |
| 23 | `usage_analytics` | 推理用量归因、异常检测、自定义价格与预算告警 | `suite_05` | `console.analytics.overview` / `breakdown` / `price.save` / `budget.save` / `export` |
| 24 | `lifeline_grid` | 零配置生命线故障切换、本地隐私锁与对等算力 | `suite_05` | `provider.supply_matrix` / 生命线策略与对等算力状态核验 |
| 25 | `resource_catalogs` | 资源目录、大模型能力矩阵、Embedding 与本地专精模型 | `suite_01`, `suite_05` | `provider.*` / `console.workspace.embedding.*` / `console.catalog.inventory` |
| 26 | `sql_physical_schemas` | 17 个不可变物理 DDL 模块与自省校验 | `suite_05` | `system.introspect(section="sql")` / 编译期不可变防篡改校验 |
| 27 | `containers_ops_gateway` | 纯 Go wazero WASM 容器、Docker 与网络代理网关 | `suite_02`, `suite_05` | `wasm.save` (`abi_v2_http_echo`) / `invoke` / `GET /wasm/:id` / `/net/proxy.pac` |
| 28 | `wasm_linux_and_l3_vnc_workstations` | 沙箱工作站生命周期、命令执行与 VNC 票据 | `suite_05` | `sandbox.runtimes` / `list` / `save` / `wake` / `exec` / `freeze` |
| 29 | `local_ai_and_binary_parsers` | Office/PDF/CAD/PCB/PSD 二进制解析与本地 AI 调度 | `suite_01`, `suite_04` | `system.parsers.inspect` / `POST /v1/ocr` / `doc_parse` 预处理轨道 |
| 30 | `realtime_avatar_world_and_sip` | 实时数字人 WebRTC 信令、VAD 打断与 SIP 语音入口 | `suite_05` | `/avatar/barge-in` / `/avatar/webrtc/offer` / `/webhooks/voice/sip` 协议校验 |
| 31 | `skill_internalizer` | 外部 `SKILL.md` 安全扫描与内化编译 | `suite_05` | 正常 `SKILL.md` 内化为 `tool://skill/*` + 恶意投毒 `SKILL.md` 拦截验证 |
| 32 | `hypersearch_and_readability` | 联邦元搜索（SearXNG/Tavily 兼容）与网页正文提取 | `suite_05` | `system.search.engines` / `query` / `/search` / `/v1/search` / `/v1/reader` |
| 33 | `security_guard_tabular_olap_and_semcache` | 提示词注入防护、PII 双向脱敏、OLAP SQL 与语义缓存 | `suite_04`, `suite_05` | `system.guard.inspect` (注入扫描 + 身份证/手机号脱敏与还原) / `system.tabular.analyze` |
| 34 | `diarization_visual_pdf_and_ecosystem_life` | 视觉渲染、签章 PDF、日历/天气/汇率等内置生活工具 | `suite_04`, `suite_05` | `office_generate` / `visual_render` / `system.tools.search` 生态工具验证 |
| 35 | `browser_computer_use` | 跨设备桌面借用租约与多作用域 PWA 手机交接 | `suite_05` | `peer.lease.create/list/revoke` / `pwa.status` / `pwa.mobile_handoff` / `/_pwa/*` |
| 36 | `customers` | 双平面隔离客户 360 档案、动态分面、分群与邮件营销 | `suite_05` | 外部客户注册 -> `customers.get_360` -> 赠金/设套餐/打标签 -> 分群 -> 营销 Dry-Run |
| 37 | `commercial_plans_and_relay` | 商业套餐、多上游直通池、版本化定价引擎与额度锁 | `suite_02`, `suite_05` | 套餐创建 -> 兑换码 -> 客户 API Key -> `/v1/chat/completions` & `/v1/messages` 计费扣减 |
| 38 | `lifecycle_updates_and_telemetry` | Slot A/B 签名自升级检查、透明遥测与脱敏诊断包 | `suite_05` | `system.update.status/check` / `system.telemetry.inspect` / `diagnostic_bundle` |
| 39 | `builtin_gitkern` | 零外部依赖纯 Go Git 引擎与 VFS COW 工作树 | `suite_05` | `init` -> `add/commit/branch/merge/log/diff` -> `worktree_add (vfs_cow_overlay)` |
| 40 | `tri_modal_orchestration_and_workunits` | 三模态 11 节点自由 DAG 编排、5 层分配级联与协程监控 | `suite_01`, `suite_02` | `work_conversation` + `resident_assistant` + `api_service` 全节点类型 + `workunits.*` |
| 41 | `autonomous_ai_foundry_and_tensor_mesh` | 主动学习标注（含蜜罐）、防污染数据集、训练评测与 Tensor | `suite_04` | 标注活动 -> 员工认领提交 -> 数据集物化 -> 训练任务 -> Benchmark 评测 -> `/v1/feedback` |
| 42 | `compute_environments` | 五类计算基座探测、信任主机与个人工作空间策略 | `suite_05` | `compute.list` / `providers` / `probe` / `compute.policy.get` |
