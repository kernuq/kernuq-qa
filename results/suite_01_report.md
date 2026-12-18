# 套件 01：智能导管治理、五元组配额与多模态全轨道处理测试 (`suite_01`)

- **开始时间**: `2026-12-18T16:07:50.327003`
- **结束时间**: `2026-12-18T16:09:58.970837`
- **总用例数**: `12` | **统计**: `{"PASS": 12}` | **发现 BUG 数**: `2`

| 用例 ID | 模块 | 模型 | 状态 | 耗时(ms) | 用例标题 | 关键结果摘要 |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| `SC01-01` | `conduit` | `Kernel` | **PASS** | 4.3 | 智能导管创建与自定义 SVG XSS 注入白名单清洗 | {"uri": "res://conduit/qa-s01-xss-guard", "xss_stripped": true, "circle_preserved": true} |
| `SC01-02` | `conduit` | `Kernel` | **PASS** | 160.1 | 智能导管四级作用域级联优先级 (human > org_unit > operating_default > builtin) | {"layer4_fallback": "res://conduit/builtin-default", "layer3_operating_default": "res://conduit/qa-cd-op-default", "layer2_org_unit": "res:/ |
| `SC01-03` | `conduit/quota` | `Qwen4 ⇄ gpt-6.2-sol` | **PASS** | 6097.1 | 五元组配额熔断与重置 (Qwen4 ⇄ gpt-6.2-sol 交替执行) | {"turn1_qwen4": "QUOTA_TURN1_QWEN4_OK", "turn2_gpt62": "QUOTA_TURN2_GPT62_OK", "turn3_blocked_error": "QA_QUOTA_CAP2_EXCEEDED", "reset_turn4 |
| `SC01-04` | `conduit/quota` | `gpt-6.2-sol -> Qwen4` | **PASS** | 24158.8 | 配额超限自动算力降级 (gpt-6.2-sol 自动切换至本地 Qwen4) | {"turn1_power": "provider://llm/custom-gateway/gpt-6.2-sol", "turn2_power": "provider://llm/custom-gateway/gpt-6.2-sol", "turn2_reply": "DG_ |
| `SC01-05` | `conduit/orchestration` | `Qwen4 & gpt-6.2-sol` | **PASS** | 16.1 | 多模态输入能力发现与 ROM 默认预处理轨道激活核验 | {"qwen4_doc_support_before_assign": false, "qwen4_doc_support_after_assign": true, "gpt62_native_vision": false} |
| `SC01-06` | `chat_media/parsers` | `Kernel` | **PASS** | 8.3 | 五类多模态文件上传预览与魔数伪造/Base64注入拦截 | {"valid_uploads": ["png", "wav", "pdf", "docx", "xlsx"], "docx_preview_excerpt": "KERNUQ_QA_DOCX_SECRET_9981", "xlsx_preview_excerpt": "## S |
| `SC01-07` | `conduit/multimodal` | `gpt-6.2-sol` | **PASS** | 45242.2 | 智能导管原生视觉图像识别 (gpt-6.2-sol 识别红白蓝三色 PNG) | {"conduit": "res://conduit/qa-cd-dept-unit", "reply_excerpt": "红色、白色、蓝色"} |
| `SC01-08` | `conduit/doc_parse` | `Qwen4 (Local)` | **PASS** | 9600.4 | 纯文本本地 Qwen4 经智能导管编排轨道同时解析 PDF + DOCX + XLSX | {"extracted_all_3_docs": true, "reply_excerpt": "已收到三份附件的内容提取结果。以下是各文件中出现的 KERNUQ_QA_ 标识字符串（原样照录，未做任何改动）：\n\n\| 来源文件 \| 标识字符串 \| 出现位置 \|\n\| ---  |
| `SC01-09` | `conduit/multimodal` | `gpt-6.2-sol + Qwen4` | **PASS** | 35269.2 | 异构跨模型视觉桥接 (gpt-6.2-sol 视觉提取 -> 纯文本本地 Qwen4 主推理) | {"preprocessor": "gpt-6.2-sol", "main_reasoner": "Qwen4-35B-A3B", "reply_excerpt": "根据附件图片 `tricolor.png` 的视觉内容（从左到右依次为：红、白、蓝三色条）：\n\n- **最左 |
| `SC01-10` | `vfs/transfers` | `Kernel` | **PASS** | 3.5 | 分片断点续传上传与 SHA-256 跨会话秒传去重 | {"bytes": 163905, "sha256": "94075ed3529653d3", "first_vfs_uri": "vfs://chat-upload/a2c938f7-5a2e-4d2f-bbdf-414550fb6f64/large_corpus.txt",  |
| `SC01-11` | `conduit/external_embed` | `Qwen4 ⇄ gpt-6.2-sol` | **PASS** | 8076.4 | 外部网站 <script> SDK 同步/SSE 双模型调用、CORS 拦截、密钥轮换与 Harness 绑定检验 | {"sdk_js_bytes": 26276, "cors_evil_blocked": 403, "qwen4_sync_text": "SDK_QWEN4_OK", "old_key_revoked_status": 401, "gpt62_sse_complete": tr |
| `SC01-12` | `conduit/offer/telemetry` | `Dual` | **PASS** | 2.5 | 智能导管对话式电商商品挂载与多维遥测统计核验 | {"offer_saved": false, "conduit_offers_http": 200, "telemetry_overview_keys": ["conduits", "cube", "harnesses", "meter", "providers", "summa |

## 本套件发现的 BUG 列表

- **[`BUG-001`](../bugs/BUG-001.md)** (`Medium`, `tri_modal_orchestration_and_workunits / chat_inputs`): Portal 默认 ROM 回退编排 (builtin-work-default) 未激活多模态文档/OCR预处理轨道，必须手动写入分配表后才生效
- **[`BUG-002`](../bugs/BUG-002.md)** (`Medium`, `conduit / conduit_embed_http`): 外部嵌入智能导管 (`/api/v1/conduit/{id}/invoke`) 绑定自定义 `harness://` 时未读取 `prompt_spec` 与 `provider_binding.primary_uri`
