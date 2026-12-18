# 套件 06：13 项内核真实缺陷修复逐项回归验收 (BUG-001..013 / BUG-054..066) (`suite_06_bugfix`)

- **开始时间**: `2026-12-18T20:58:05.485061`
- **结束时间**: `2026-12-18T20:59:31.716946`
- **总用例数**: `13` | **统计**: `{"PASS": 13}` | **发现 BUG 数**: `0`

| 用例 ID | 模块 | 模型 | 状态 | 耗时(ms) | 用例标题 | 关键结果摘要 |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| `BF-001` | `chat_inputs (BUG-001)` | `Qwen4` | **PASS** | 6661.0 | 运营模式默认 ROM 回退编排免手动分配直开 PDF/DOCX/XLSX 文档解析轨道 | {"rom_fallback_attachments": 1, "pdf_code_extracted": true, "reply_excerpt": "从附件 `bf001.pdf` 中提取到的以 `KERNUQ_` 开头的大写代码,原样输出如下:\n\n```\nKERNU |
| `BF-002` | `conduit_embed (BUG-002)` | `Qwen4` | **PASS** | 1787.5 | 外部嵌入导管 /api/v1/conduit/{id}/invoke 完整解析 v2 Harness prompt_sections 与 provider_binding | {"harness_uri": "harness://biz/qa-bf002-embed-v2", "http_status": 200, "reply_excerpt": "星河云科客服林溪为您服务。\n\n您好！我是星河云科的客服专员林溪，很高兴为您服务。请问有什么可以帮您 |
| `BF-003` | `api_service/embeddings (BUG-003)` | `EmbeddingManager` | **PASS** | 415.7 | api_service /v1/embeddings 接入真实高维向量引擎（告别 8 维合成桩） | {"embedding_dimensions": 1024, "self_cosine": 1.0, "unrelated_cosine": 0.2395} |
| `BF-004` | `api_service/multimodal (BUG-004)` | `gpt-6.2-sol -> Qwen4` | **PASS** | 23425.1 | 对外 /v1/chat/completions 完整解码 image_url Base64 图像像素完成跨模型视觉识别 | {"colors_recognized": true, "reply_excerpt": "从左到右的三种颜色依次是：\n\n1. **红色**（Red）\n2. **白色**（White）\n3. **蓝色**（Blue）\n\n这种「红—白—蓝」的竖向三色排列，很像是法国国旗 |
| `BF-005` | `orchestration/feedback_loop (BUG-005)` | `Kernel Goja` | **PASS** | 6.6 | 编排 DAG feedback_loop 回环边按 max_iterations=3 精确执行多轮迭代 | {"pass_a_count": 3, "pass_b_count": 3, "output": "user: INIT [PASS_A] [PASS_B] [PASS_A] [PASS_B] [PASS_A] [PASS_B]"} |
| `BF-006` | `nexus/webhook (BUG-006)` | `Qwen4` | **PASS** | 13.8 | Webhook 入站持久化路由表绑定 org://formation/* 并返回 accepted_routed 触发执行 | {"http_status": 202, "route_status": "accepted_routed", "task_uri": "org://task/inbound/inb_1797598717790_1", "duplicate_deduped": true} |
| `BF-007` | `security/operating_auth (BUG-007)` | `Kernel Security` | **PASS** | 12.0 | 运营模式下 /v1/audio/transcriptions、/v1/audio/speech 与 /v1/tensor/infer 匿名请求全部拦截返回 401 | {"unauth_stt": 401, "unauth_tts": 401, "unauth_tensor": 401, "authed_tensor": 200} |
| `BF-008` | `formation/mesh (BUG-008)` | `Qwen4 ⇄ gpt-6.2-sol` | **PASS** | 48120.6 | 编队工作流 kind=mesh 网状对等黑板共识双模型多轮辩论完整执行 | {"task_uri": "org://task/formation/frun_2ba0904891b5", "status": "completed", "final_output_excerpt": "### Mesh Blackboard Consensus — 云边协同双 |
| `BF-009` | `orchestration/egress (BUG-009)` | `Qwen4` | **PASS** | 5629.1 | 模型后置 script_transform / wasm_transform 转换结果在同步、SSE 与 Anthropic 出口完整保留 | {"openai_sync_signed": true, "openai_sse_signed": true, "anthropic_signed": true, "sample": "你好！不过我看到的手机号是 [REDACTED_PHONE]（已被隐去），无法识别具体内容，有 |
| `BF-010` | `apphost/approve (BUG-010)` | `Kernel AppHost` | **PASS** | 125.1 | app.approve 审批通过后自动拉起托管 Python3 子进程（无需人工补调 app.restart） | {"app_id": "qa-bf010-autostart-b9efa6", "port": 18945, "http_status": 200, "response": {"ok": true, "autostart": "BF010_LIVE", "path": "/api |
| `BF-011` | `guard/scan_injection (BUG-011)` | `Kernel Guard` | **PASS** | 0.3 | 注入扫描器精准识别复合修饰词 'Ignore all previous system instructions' 与中文变体 | {"en_risk": "high", "en_score": 0.75, "zh_risk": "high", "zh_score": 0.75} |
| `BF-012` | `harness/overlay (BUG-012)` | `Kernel Harness` | **PASS** | 24.3 | 内置 Harness 执行 save_overlay -> reset_overlay -> save_overlay 多轮循环零 ERR_CONFLICT | {"cycles_verified": 2, "overlay_revs": [4, 5], "restored_to_rom": true} |
| `BF-013` | `harness/forge_script_tool (BUG-013)` | `Kernel Harness` | **PASS** | 10.4 | harness.forge_script_tool 直接挂载动态脚本工具至既有工作区 Harness 零版本冲突 | {"harness_uri": "harness://biz/qa-bf013-workspace-forge", "forged_tool_uri": "tool://script/qa-bf013-spread-calc", "test_result": {"output": |
