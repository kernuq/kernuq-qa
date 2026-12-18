# 套件 02：通过编排实现对外 API 服务与全入口 HTTP 网关验证 (`suite_02`)

- **开始时间**: `2026-12-18T16:21:53.695227`
- **结束时间**: `2026-12-18T16:23:00.406060`
- **总用例数**: `11` | **统计**: `{"PASS": 11}` | **发现 BUG 数**: `6`

| 用例 ID | 模块 | 模型 | 状态 | 耗时(ms) | 用例标题 | 关键结果摘要 |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| `SC02-01` | `operating/relay` | `Kernel` | **PASS** | 42.8 | 外部商业客户注册、授信与 sk-knq-* 对外 API Key 鉴权校验 | {"customer_uri": "human://operating_users/usr_api_cust_82113_4c1c58", "api_key_prefix": "sk-knq-ea9790b...", "models_count": 14} |
| `SC02-02` | `tri_modal_orchestration` | `Qwen4 (Local)` | **PASS** | 8969.2 | 通过编排暴露 OpenAI 兼容对外 API 服务 (本地 Qwen4 + 前后置脚本脱敏签名 + SSE + 语料落库) | {"orchestration_header": "", "sync_reply_excerpt": "我看到的标记是 [REDACTED_PHONE]，并按要求附上 [PRE_SCRIPT_INJECTED_OK]。", "post_script_preserved": fal |
| `SC02-03` | `tri_modal_orchestration` | `gpt-6.2-sol` | **PASS** | 5098.8 | 通过父子嵌套编排暴露 Anthropic /v1/messages 同步与 SSE API 服务 (gpt-6.2-sol) | {"anthropic_type": "message", "reply_excerpt": "API 编排网关是统一接收客户端请求、协调多个后端 API 并整合结果后返回的中间层。[SUB_ORCH_GPT62_OK]", "anthropic_sse_events_ok":  |
| `SC02-04` | `tri_modal_orchestration` | `Qwen4 + gpt-6.2-sol` | **PASS** | 16351.8 | Qwen4 + WASM + gpt-6.2-sol 异构串联对外 API、dry_run 仿真与双模型一句话生成 API DAG | {"dry_run_ok": true, "fusion_reply_excerpt": "边云协同兼顾隐私、长上下文与多模态能力。[STAGE1_QWEN4] [STAGE3_GPT62]", "ai_assist_qwen4_nodes": 6, "ai_assist_gpt |
| `SC02-05` | `tri_modal_orchestration` | `Dual` | **PASS** | 33526.7 | api_service 深度边界审计 (/v1/embeddings、多模态 image_url 直传、feedback_loop 回环) | {"embedding_dim": 8, "api_service_multimodal_colors_recognized": false, "feedback_loop_pass_count": 1} |
| `SC02-06` | `apps_scripts_ports` | `Kernel` | **PASS** | 11.1 | Goja 常驻 HTTP 微服务脚本 (/x/qa-order-api) Token 鉴权与 KV 状态持久化 | {"unauth_blocked": 401, "call1_hits": 5, "call2_hits": 6, "echo": "Qwen4-1M-Pack"} |
| `SC02-07` | `containers_ops_gateway` | `Kernel` | **PASS** | 0.3 | 纯 Go wazero WASM/WASI 容器直接暴露对外 HTTP 微服务 (/wasm/:id) | {"http_status": 200, "wasm_header": "res://wasm/qa-orch-wasm", "body_excerpt": "{\"kind\":\"http_request\",\"method\":\"POST\",\"path\":\"/v |
| `SC02-08` | `domain` | `Kernel` | **PASS** | 9.6 | L7 虚拟主机域名绑定对外暴露 API 服务与 Ring-0 /healthz 防锁死绕过 | {"vhost_routed": {"vhost": "api-qa.kernuq.test", "path": "/v2/ping"}, "custom_header": null, "ring0_healthz_bypass_ok": true} |
| `SC02-09` | `operating/oauth2` | `gpt-6.2-sol` | **PASS** | 2694.1 | 内置 OAuth 2.0 授权服务器签发 M2M 令牌调用编排对外 API 服务 | {"client_id": "knq_cid_bd69ff62758b369d08bd3bd3", "token_prefix": "knq_oat_50d5e3...", "api_http_status": 200} |
| `SC02-10` | `communication_channels` | `Kernel` | **PASS** | 5.2 | Webhook 接入网关 (/webhooks/:slug) HMAC 验签、幂等去重与路由投递核验 | {"bad_sig_status": 401, "delivery_status": "recorded_unrouted", "idempotency_dedup": "duplicate_ignored"} |
| `SC02-11` | `security_boundaries` | `Kernel` | **PASS** | 1.1 | 无头能力接口 (/v1/ocr、/v1/audio/*、/v1/tensor/infer) 匿名访问安全边界审计 | {"ocr_protected_status": 401, "unprotected_count": 3, "details": [{"endpoint": "/v1/audio/transcriptions", "http_status": 400, "body": "empt |

## 本套件发现的 BUG 列表

- **[`BUG-009`](../bugs/BUG-009.md)** (`High`, `tri_modal_orchestration / post_model_transform`): 编排 DAG 中位于 `direct_model` / `harness_agent` / `sub_orchestration` 之后的 `script_transform` 与 `wasm_transform` 节点改写结果被 `egress` 静默丢弃
- **[`BUG-003`](../bugs/BUG-003.md)** (`High`, `tri_modal_orchestration / api_service (/v1/embeddings & /v1/images/generations)`): `api_service` 编排中的 `embedding` 与 `image_gen` 节点未接入真实 EmbeddingManager / MediaGateway，仅返回 8 维假向量与内联占位 SVG
- **[`BUG-004`](../bugs/BUG-004.md)** (`High`, `tri_modal_orchestration / api_service (multimodal_router)`): `api_service` 对外 API 收到 OpenAI `image_url` 多模态消息时将 Data URI 截断为 80 字符纯文本，未把真实图像字节传给视觉预处理器
- **[`BUG-005`](../bugs/BUG-005.md)** (`Medium`, `tri_modal_orchestration / feedback_loop`): 编排 DAG 中的 `feedback_loop` (`max_iterations: 3`) 回环边在运行时被拓扑排序直接跳过，仅执行单次前向传递
- **[`BUG-006`](../bugs/BUG-006.md)** (`Medium`, `communication_channels / nexus_ingress`): Webhook 接入通道 (`POST /webhooks/{slug}`) 缺少持久化路由绑定表与配置 RPC，合法事件验签后始终落入 `recorded_unrouted` 无法触发智能体或编队
- **[`BUG-007`](../bugs/BUG-007.md)** (`High`, `security_boundaries / capabilities_runtime & foundry_rpc`): 运营模式对外暴露端口时 `/v1/audio/transcriptions`、`/v1/audio/speech` 与 `/v1/tensor/infer` 缺少身份鉴权，允许匿名外部调用
