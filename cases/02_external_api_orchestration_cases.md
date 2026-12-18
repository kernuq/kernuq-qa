# 测试套件 02：通过编排实现对外 API 服务与全入口 HTTP 网关验证 (`suite_02_external_api_orchestration`)

本套件专项验证 Kernuq **通过自由 DAG 编排与内核容器/脚本网关对外暴露标准 HTTP/REST/SSE/OpenAI/Anthropic API 服务**的全部机制，交替使用本地 `Qwen4-35B-A3B-UD-Q4_K_XL` 与云端 `gpt-6.2-sol`，同时对边界实现缺陷进行实机复现与取证。

| 用例编号 | 覆盖模块 | 运行模型 | 测试场景 | 预期结果与判定标准 |
| :--- | :--- | :--- | :--- | :--- |
| `SC02-01` | `operating` / `commercial_plans_and_relay` | Kernel | 外部客户自助注册、赠金授信、签发 `sk-knq-*` API Key 与 `/v1/models` 鉴权 | 无 Key 访问 `/v1/models` 返回 401；客户注册并签发 `sk-knq-*` 后可正常拉取模型列表 |
| `SC02-02` | `tri_modal_orchestration` (`api_service`) | `Qwen4` (Local) | 编排对外 OpenAI 兼容 API 服务（手机号脱敏前置脚本 + 本地 Qwen4 + 后置脚本签名 + 旁路监控 + SFT 数据集落盘） | `GET /v1/models` 暴露 `knq-api-qwen4-pro`；`POST /v1/chat/completions` 同步 JSON 与 `stream=true` SSE 流均返回 `X-Kernuq-Orchestration-URI`、11位手机号被前置脱敏、后置脚本注入签名，且 `orchestration.datasets.list` 查到异步采集样本 |
| `SC02-03` | `tri_modal_orchestration` (`api_service`) | `gpt-6.2-sol` (Cloud) | 编排对外 Anthropic Messages 兼容 API 服务（含 `intent_router` + `sub_orchestration` 子编排嵌套调用） | `POST /v1/messages` 使用 `x-api-key: sk-knq-*` 发起同步与 `stream=true` SSE 请求，经父编排跳转子编排由 `gpt-6.2-sol` 推理，返回标准 Anthropic `message` / `content_block_delta` 帧 |
| `SC02-04` | `tri_modal_orchestration` (`api_service`) | `Qwen4` + `gpt-6.2-sol` 异构串联 | 单条对外 API 串联双模型 + WASM 转换节点 + `dry_run` 仿真 + `ai_assist` 一句话自动生成 API DAG | 第一跳 `Qwen4` 提炼要点 -> `wasm_transform` 节点处理 -> 第二跳 `gpt-6.2-sol` 终审输出；同时验证 `orchestration.dry_run` 与双模型交替调用 `orchestration.ai_assist(mode="generate_dag")` |
| `SC02-05` | `tri_modal_orchestration` (`api_service`) | Dual | `api_service` 深度边界审计（`/v1/embeddings` 真实向量 vs 占位桩、`/v1/images/generations` 占位桩、`feedback_loop` 回环与多模态 URL 截断核验） | 实机调用编排暴露的 `/v1/embeddings`、`/v1/images/generations`、带 `feedback_loop` 边的 DAG 与带 Base64 图像的 `/v1/chat/completions`，逐项核验真实输出并对桩实现/截断问题记录 BUG |
| `SC02-06` | `apps_scripts_ports` | Kernel | Goja 常驻 HTTP 微服务脚本 (`/x/qa-order-api`)、Token 鉴权、内置 KV 状态持久化与 `res://port/*` 独立端口 API | `script.save(mode="daemon")` 挂载 `/x/qa-order-api`，无 Token 返回 401，带 `X-Kernuq-Script-Token` 连续请求证明 `kv.set/get` 持久化计数生效，且独立 TCP 端口亦可直接访问 |
| `SC02-07` | `containers_ops_gateway` (`wasm`) | Kernel | 纯 Go wazero WASM/WASI HTTP 微服务容器 (`/wasm/qa-wasm-api`) 对外暴露 REST 接口 | 使用内置 `abi_v2_http_echo` 模板启动容器，`POST /wasm/qa-wasm-api/v1/order?env=qa` 返回 200、`X-Kernuq-WASM-Container` 响应头及完整回显载荷 |
| `SC02-08` | `domain` (L7 Virtual Host) | `Qwen4` | L7 虚拟主机域名绑定对外暴露 API 服务 (`Host: api-qa.kernuq.test`) 与 Ring-0 救援路径防锁死验证 | 绑定自定义域名到脚本 API 服务后，携带 `Host: api-qa.kernuq.test` 请求自动路由至目标 API 且注入自定义响应头；同时验证同域名下 `/healthz` 与 `/_kernuq/console/` 永不被劫持锁死 |
| `SC02-09` | `operating_cluster_tls` (OAuth 2.0) | `gpt-6.2-sol` | 开启内置 OAuth 2.0 授权服务器签发 `relay:invoke` 访问令牌调用编排 API 服务 | 开启 `oauth_server_enabled=true`，验证 `/.well-known/oauth-authorization-server`，创建 `client_credentials` 客户端换取 `knq_oat_*` 令牌并成功调用 `knq-api-gpt62-router` |
| `SC02-10` | `communication_channels` (`webhooks`) | Kernel | Webhook 外部事件接入 (`/webhooks/qa-hook`) HMAC-SHA256 验签、幂等去重与路由投递审计 | 错误签名返回 401/403；正确 `X-Hub-Signature-256` 返回 202；相同 `Idempotency-Key` 返回 `duplicate_ignored`；实测核验 `accepted_routed` vs `recorded_unrouted` 路由状态 |
| `SC02-11` | `security_boundaries` (`/v1/*`) | Kernel | 无头能力 API (`/v1/ocr`、`/v1/audio/transcriptions`、`/v1/audio/speech`、`/v1/tensor/infer`) 未授权访问安全边界审计 | 不携带任何 Cookie/Bearer 从 HTTP 客户端访问上述四个 `/v1/*` 接口，检验是否严格拦截未授权调用（对缺失鉴权的接口记录安全 BUG） |
