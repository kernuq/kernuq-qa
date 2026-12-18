# 套件 05：剩余全部内核子功能模块全覆盖验证 (`suite_05`)

- **开始时间**: `2026-12-18T17:21:03.478610`
- **结束时间**: `2026-12-18T17:21:03.522060`
- **总用例数**: `19` | **统计**: `{"PASS": 19}` | **发现 BUG 数**: `3`

| 用例 ID | 模块 | 模型 | 状态 | 耗时(ms) | 用例标题 | 关键结果摘要 |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| `SC05-01` | `harness/skill_internalizer` | `Qwen4 (Local)` | **PASS** | 46.2 | Harness 四层覆盖重置、动态锻造 JS 工具、Bundle 导出与 SKILL 投毒防御 | {"overlay_applied_and_reset": true, "forged_tool": {"harness": null, "ok": true, "script": {"auth_mode": "iam", "description": "计算含税金额与税额",  |
| `SC05-02` | `scheduler_loop/workunits` | `gpt-6.2-sol` | **PASS** | 3588.4 | 常驻智能体 spawn/HIBERNATE/WAKE 状态机与双轨协程监督器熔断恢复 | {"agent_id": "ag_abcaddfb-385d-4104-9e68-39a982a54ca0", "hibernate_wake_ok": true, "workunits_snapshot_keys": ["items", "summary"], "circuit |
| `SC05-03` | `cortex_flight_recorder` | `Qwen4 -> gpt-6.2-sol` | **PASS** | 118165.1 | 飞行记录仪 testbench 录制、跨模型 fork_replay 零重算时间旅行与轨迹 Diff | {"base_trace_id": "trc_1a288695552_6e8175a3945d", "fork_trace_id": "trc_1a2886a2953_63b49d60d999", "upstream_zero_waste_inherited": true, "p |
| `SC05-04` | `portal/assistant/im` | `Qwen4 & gpt-6.2-sol` | **PASS** | 2591.0 | 员工 UserAgent 主会话与支线隔离、常驻个人助理配置及内部企业 IM 互通 | {"main_session": "b5f74722-9120-43d0-a0bb-98ad9c236a70", "side_session": "450f355a-98f9-4579-972b-74a528a5e999", "assistant_persona_saved":  |
| `SC05-05` | `memory/embedding/search` | `Kernel` | **PASS** | 165495.5 | 个人与项目记忆、向量嵌入重索引、联邦搜索引擎健康与混合工具检索 | {"personal_and_project_memory_saved": true, "embedding_reindexed": true, "hypersearch_engines": 0, "tool_search_top_hit": "office_generate"} |
| `SC05-06` | `security_guard/vault` | `Kernel` | **PASS** | 4.8 | 提示词注入检测、身份证/手机号可逆 PII 双向脱敏及 Vault 盲封密钥轮换 | {"injection_scan": {"score": 0.75, "risk_level": "high", "signals": [{"category": "instruction_override", "rule_id": "override_ignore_previo |
| `SC05-07` | `vfs/downloads` | `Kernel` | **PASS** | 1511.7 | VFS 目录/文本读写与后台 HTTP 传输下载管理器全链路 | {"vfs_file_uri": "vfs://local/uploads/716943cc-148e-4982-a592-c04ce29fd27b/qa_notes.md", "download_id": "193bc3ce5b97f3e85f1a1cef149fff37",  |
| `SC05-08` | `builtin_gitkern` | `Kernel` | **PASS** | 18.7 | 零外部依赖纯 Go Git 引擎 (init/add/commit/branch/log) 与 VFS COW 工作树 | {"repo_uri": "vfs://local/workspace/qa_gitkern_85052", "backend_mode": "native_posix", "commits": 2, "cow_worktree_created": true} |
| `SC05-09` | `shell/terminal/sandbox/compute` | `Kernel` | **PASS** | 66.8 | 受控隔离 Shell、本机 PTY 终端生命周期、沙箱运行时与五类计算基座 | {"shell_output": "{'environment': 'linux_sandbox', 'exit_code': 0, 'stdout': 'aarch64\\nSHELL_QA_OK\\n', 'duration_ms': ", "terminal_pty_lif |
| `SC05-10` | `things` | `Kernel` | **PASS** | 509.6 | 物联网数字孪生注册、遥测上报触发零延迟脊髓反射与签批回执控制 | {"sensor": "things://http/gpu-temp-01", "reflex_saved": true, "http_actuations_received": ["manual_flush"], "manual_actuated_with_receipt":  |
| `SC05-11` | `computer_use/pwa/krbp/avatar` | `Kernel` | **PASS** | 1747.8 | 跨设备桌面借用租约、多作用域 PWA 手机交接、KRBP 安装器与数字人打断接口 | {"peer_lease_portal_http": 410, "pwa_sw_and_manifest": 200, "mobile_handoff_ok": true, "krbp_helper_script_bytes": 2812, "avatar_barge_in_ht |
| `SC05-12` | `customers/insights` | `Kernel` | **PASS** | 8.6 | 客户 360 全景分面、标签、动态分群、邮件营销 Dry-Run 与个人建议卡片 | {"customer_360_uri": "human://operating_users/usr_api_cust_82113_4c1c58", "facets_count": 6, "vip_tagged_and_segmented": true, "campaign_gat |
| `SC05-13` | `plans/payment/operating_site` | `Kernel` | **PASS** | 10.8 | 商业套餐、兑换码批次、定价仿真、支付账本、付费内容门禁与公开网页路由 | {"plan_saved": "res://plan/qa-pro-monthly", "redeem_batch_minted": true, "payment_channel_saved": false, "entitled_gate_status": 404, "publi |
| `SC05-14` | `cartridge` | `Kernel` | **PASS** | 261.3 | .knq 智能卡带打包 (pack)、审查 (inspect)、校验 (verify) 与导入预检 (import --dry-run) | {"knq_bytes": 468, "inspect": "ok", "verify": true, "import_dry_run_ok": true} |
| `SC05-15` | `rsi/eval` | `gpt-6.2-sol` | **PASS** | 69348.1 | 回合 Rubric 评价、res://eval/* 数据集物化、DPO 导出与 RSI 自进化运行 | {"eval_summary": {"total_count": 1, "up_count": 0, "down_count": 1, "scored_count": 0, "dpo_pair_count": 1, "pending_rsi": 1, "avg_score": 0 |
| `SC05-16` | `infra/backup/doctor/analytics/locales/sql` | `Kernel` | **PASS** | 47724.9 | 基础设施 S3 加密备份创建列表、Doctor 体检、用量归因预算、多语言包与 SQL 自省 | {"encrypted_backups_created": 1, "encrypted_s3_objects": 2, "doctor_ok": true, "analytics_overview_ok": true, "price_and_budget_saved": fals |
| `SC05-17` | `updates/telemetry/diagnostics` | `Kernel` | **PASS** | 901.6 | Slot A/B Canary 自升级检查、透明遥测零密钥审计与脱敏故障诊断包 | {"update_channel": "canary", "update_check_ok": true, "telemetry_zero_secret_verified": true, "diagnostic_bundle_ready": true} |
| `SC05-18` | `mcp_acp_krbp` | `Kernel` | **PASS** | 143.5 | 双传输协议 MCP Server (HTTP /mcp/v1 + Stdio observer 只读权限天花板拦截) | {"http_mcp_tools_count": 52, "stdio_observer_tools_count": 12, "observer_write_mutation_blocked": true} |
| `SC05-19` | `network_listener/ui_surface/ports/protocol_templates` | `Kernel` | **PASS** | 43.1 | 网络监听策略、UI 展示层与救援入口、端口资源表、Proxy PAC 及 39 本内置手册全校验 | {"listen_addr": "127.0.0.1:20261", "hot_rebind_supported": true, "ui_mode": "builtin", "registered_ports": 4, "proxy_pac_http": 200, "rescue |

## 本套件发现的 BUG 列表

- **[`BUG-012`](../bugs/BUG-012.md)** (`High`, `harness_studio / reset_then_save_overlay`): 内置 Harness 调用 `harness.reset_overlay` 重置回出厂 ROM 后，再次调用 `harness.save_overlay` 永久报错 `ERR_CONFLICT` 无法再定制
- **[`BUG-013`](../bugs/BUG-013.md)** (`High`, `harness_studio / forge_script_tool`): `harness.forge_script_tool` 在向任何自定义工作区转子 (`harness://biz/*`、`harness://teams/*`) 绑定锻造工具时必报 `ERR_CONFLICT`
- **[`BUG-011`](../bugs/BUG-011.md)** (`Low`, `security_guard / scan_injection`): 提示词注入扫描规则 `override_ignore_previous_en` 未匹配同时包含 `previous` 与 `system` 的双修饰短语 (`Ignore all previous system instructions`)
