# 套件 04：内置应用、创作工坊与 AI 铸造厂全链路验证 (`suite_04`)

- **开始时间**: `2026-12-18T17:02:35.936951`
- **结束时间**: `2026-12-18T17:02:37.656823`
- **总用例数**: `10` | **统计**: `{"PASS": 10}` | **发现 BUG 数**: `1`

| 用例 ID | 模块 | 模型 | 状态 | 耗时(ms) | 用例标题 | 关键结果摘要 |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| `SC04-01` | `apps_scripts_ports` | `Kernel` | **PASS** | 39.3 | App Studio 构建、审核、审批、Lease 激活、文档存储与媒体资产全链路 | {"app_id": "qa-wb-84555", "url": "/apps/qa-wb-84555/1NXS3-9Z4ft4rTNoKfq_lmsPTr3IruWO/", "board_js_bytes": 20915, "doc_saved": true, "asset_i |
| `SC04-02` | `apps_scripts_ports/app_ai` | `Qwen4 ⇄ gpt-6.2-sol` | **PASS** | 19723.5 | Qwen4 一句话构建 Web 应用 + 受管 AI 能力槽位双步 HMAC 确认推理 | {"ai_built_app_id": "qa-aiapp-84282", "tamper_rejected": true, "ai_output_excerpt": "[APP_AI_CONFIRMED_OK]"} |
| `SC04-03` | `apps_scripts_ports` | `Kernel` | **PASS** | 1626.3 | 进程型 Python3 内置应用托管拉起与沙箱租约反向代理 | {"app_id": "qa-pyapp-84555", "port": 36733, "proxied_response": {"ok": true, "runtime": "python3", "path": "/api/ping"}} |
| `SC04-04` | `whiteboard` | `Qwen4 & gpt-6.2-sol` | **PASS** | 50179.1 | 内置白板画布 CRUD、多媒体上传及双模型智能导管 AI 卡片生成 | {"whiteboard_id": "wb_8f181658784a", "media_url": "/whiteboard/media/00110095d783be24c6d518f53eeb4b3ed9e6b678.png", "ai_outputs": {"qwen4":  |
| `SC04-05` | `office/parsers` | `Qwen4 (Local)` | **PASS** | 47503.2 | Office 四件套合成、二进制结构化解析 (parsers.inspect)、/v1/ocr 与 VFS 预览 | {"docx_parsed": true, "xlsx_parsed": true, "ocr_http_200": true, "vfs_preview_xlsx": "text", "vfs_preview_pdf": "pdf", "cortex_pptx_reply":  |
| `SC04-06` | `tabular/olap` | `Kernel` | **PASS** | 3.0 | 纯 Go Tabular/OLAP 内存引擎 CSV/XLSX 聚合查询与写 SQL 拦截 | {"csv_agg_top_rev": 434000, "xlsx_olap_ok": true, "mutating_sql_blocked": true} |
| `SC04-07` | `console.drama` | `gpt-6.2-sol & Kernel` | **PASS** | 63.1 | 短剧制作工坊六阶段编队创建与内置分镜垂直切片实跑 | {"drama_team_created": true, "drama_team_detail": {"formation_uri": "org://formation/drama-7ce227a5-6198-4f64-956b-7249cafc0e99", "name": "Q |
| `SC04-08` | `sdui_engine` | `Kernel` | **PASS** | 21.8 | 组件工坊 SDUI 2.0 自定义节点模板、渲染预览、视图演进 Diff、回滚与重置 ROM | {"custom_node_rendered": true, "revisions_diff_ok": true, "rolled_back_to_v1": true, "rom_reset_ok": true} |
| `SC04-09` | `sdui_engine/stagecraft` | `Kernel` | **PASS** | 10.6 | 对话舞台 Stagecraft 强制试运行门禁 (未试运行禁止发布 -> trial -> publish -> reset) | {"stage_id": "6b231faa-e3ae-4b68-9e4e-7154a7c8ee46", "untrialed_publish_blocked": true, "trial_publish_reset_ok": true} |
| `SC04-10` | `autonomous_ai_foundry` | `Kernel` | **PASS** | 21.0 | AI Foundry 主动学习标注、蜜罐质检、数据集物化、对象预签名流与 /v1/feedback 闭环 | {"campaign_id": "qa-dpo-84557", "silver_auto": 1, "dataset_id": "ds-qa-dpo-84557", "obj_broker_ok": true, "feedback_ingested": true} |

## 本套件发现的 BUG 列表

- **[`BUG-010`](../bugs/BUG-010.md)** (`Medium`, `apps_scripts_ports / process_app_lifecycle`): `app.approve` 审批通过进程型内置应用 (`runtime: python3/node/custom_command`) 后未自动拉起子进程，`app.launch` 打开即报 `503 application is not running`
