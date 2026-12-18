# 套件 03：一句话生成业务线、组织架构与复杂 Agent 工作流编排测试 (`suite_03`)

- **开始时间**: `2026-12-18T16:56:40.468945`
- **结束时间**: `2026-12-18T16:57:47.860674`
- **总用例数**: `15` | **统计**: `{"PASS": 15}` | **发现 BUG 数**: `1`

| 用例 ID | 模块 | 模型 | 状态 | 耗时(ms) | 用例标题 | 关键结果摘要 |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| `SC03-01` | `cortex/bizline` | `Qwen4 (Local)` | **PASS** | 37463.2 | 一句话生成业务线 (/new-team 命令 @ 本地 Qwen4 规划并原子实例化) | {"plan_id": "4609661f-fa1c-433c-a796-67ac3b81f27b", "team_name": "AI商业研报与竞品情报分析业务线", "roles_synthesized": ["情报搜集员（组长）", "财务建模师", "主编终审"], "f |
| `SC03-02` | `cortex/bizline` | `gpt-6.2-sol` | **PASS** | 114414.9 | 纯自然语言一句话生成跨境客服业务线并直接投产跑通真实工单 (@ gpt-6.2-sol) | {"formation_uri": "org://formation/team-dc903cec-332a-4dc0-b50c-9cec2269ab4a", "agents": 4, "task_uri": "org://task/formation/frun_f2233dc59 |
| `SC03-03` | `runs/cortex` | `Qwen4 (Local)` | **PASS** | 12851.2 | 后台连续任务 (runs.start/events/get) 一句话驱动 Cortex 自动建部门 | {"run_id": "run_1d429de1-f9b7-4c9f-beea-02dd5877f6f5", "status": "succeeded", "events_count": 6, "runs_listed": 5} |
| `SC03-04` | `console.workload` | `Qwen4 ⇄ gpt-6.2-sol` | **PASS** | 16.6 | 业务线向导模板实例化、SOP 阶段、审批尾节点自动装配与幂等去重校验 | {"formation_uri": "org://formation/team-7b468613-44a8-4ab1-a3ab-841b0f3d3c54", "idempotent_dedup": true, "node_kinds": ["micro_agent", "micr |
| `SC03-05` | `organization` | `Kernel` | **PASS** | 149.3 | 四级集团组织树、三类席位 (active/contact/agent)、原地转正与移动撤销 (undo) | {"hierarchy_levels": 4, "contact_upgraded_and_logged_in": "human://group_hq/sub_fintech/dept_risk/ext_auditor_3996", "agent_seat_mounted": t |
| `SC03-06` | `iam/rbac` | `Kernel` | **PASS** | 102.6 | 三级作用域 RBAC 跨子公司隔离、自定义角色授权即时吊销与跨租户 IDOR 拦截 | {"own_subtree_allowed": true, "sibling_company_blocked": true, "global_role_escalation_blocked": true, "custom_role_grant_and_revocation_ok" |
| `SC03-07` | `formation_swarm` | `Qwen4 -> gpt-6.2-sol` | **PASS** | 58486.5 | 异构双模型串行 pipe 工作流 (Stage1 本地 Qwen4 起草 -> Stage2 云端 gpt-6.2-sol 审计) | {"task_uri": "org://task/formation/frun_085e211459e9", "total_stages": 2, "final_output_excerpt": "## Q4 边缘算力采购预算审计意见\n\n**审计结论：退回修订，暂不建议提交审 |
| `SC03-08` | `formation_swarm` | `Qwen4 & gpt-6.2-sol` | **PASS** | 21295.9 | 条件分支路由工作流 (condition_expr 按 JSON 字段动态分流至 gpt-6.2-sol 或 Qwen4) | {"high_route_hit": "BRANCH_HIGH_GPT62", "low_route_hit": "BRANCH_LOW_QWEN4"} |
| `SC03-09` | `formation_swarm` | `Qwen4 || gpt-6.2-sol` | **PASS** | 161431.3 | 静态菱形双模型并发分叉与 barrier_all 汇聚工作流 (Qwen4 || gpt-6.2-sol -> Qwen4) | {"task_uri": "org://task/formation/frun_6760b30b9b79", "final_output_excerpt": "# 阶段 #4 · n_join ｜ 合流裁定（Diamond Join）\n\n> **裁定类型：有条件立项（Cond |
| `SC03-10` | `formation_swarm` | `Qwen4 -> gpt-6.2-sol` | **PASS** | 136938.0 | 动态数组裂变并发工作流 (fan_out $.modules[*] 3路并发 -> fan_in barrier_all) | {"task_uri": "org://task/formation/frun_d74029f6602b", "status": "completed", "final_output_excerpt": "# Stage #3：`n_reduce` 归约设计\n\n## 1. 上 |
| `SC03-11` | `formation_swarm` | `gpt-6.2-sol -> Qwen4` | **PASS** | 144424.8 | 金字塔主从委派编排 (kind=delegate, gpt-6.2-sol 主管委派本地 Qwen4 专员) | {"task_uri": "org://task/formation/frun_f5b1bef45ced", "status": "completed", "final_output_excerpt": "[DELEGATE_SUB_OK 前置交付 — Stage #2 / n_ |
| `SC03-12` | `formation_swarm/hitl` | `Qwen4 -> HITL -> gpt-6.2-sol` | **PASS** | 46948.0 | human_seat 驳回打回重做闭环 (return_to) + Magic Link 免登签批放行 | {"first_event_rejected": "evt_01a2885c15b578b0", "second_event_magic_link_approved": "evt_01a2885c500778fc", "final_output_excerpt": "## Ker |
| `SC03-13` | `formation_swarm` | `gpt-6.2-sol -> Qwen4` | **PASS** | 19472.4 | 父子嵌套业务线 (nested_formation) 跨层执行与环形嵌套死循环拦截 | {"nested_task_uri": "org://task/formation/frun_b5aa95f31533", "final_output_excerpt": "[SUB_FORMATION_SEALED] 已完成子编队归档封包。", "cycle_rejected" |
| `SC03-14` | `formation_swarm` | `Dual` | **PASS** | 6.5 | 对等黑板共识边 (kind=mesh) 部署 Schema 与运行期一致性核验 | {"deploy_accepted": true, "run_rejected_as_expected": "[ERR_INVALID_ARGUMENT] 当前无法执行网状连接（n_a → n_b），请使用明确的有向连线。"} |
| `SC03-15` | `formation_swarm/durability` | `Qwen4 -> Restart -> gpt-6.2-sol` | **PASS** | 67391.4 | 守护进程重启 (knq-qa-01) 后 HITL 审批断点持久化与跨进程唤醒恢复验证 | {"old_socket": "/home/hxm/.kernuq/run/kernuq-3119592.sock", "new_socket": "/home/hxm/.kernuq/run/kernuq-3120205.sock", "event_id_approved_po |

## 本套件发现的 BUG 列表

- **[`BUG-008`](../bugs/BUG-008.md)** (`Low`, `formation_swarm / mesh_edge`): `formation.deploy` 允许保存 `kind: "mesh"` 黑板共识边，但 `formation.run` 运行期尚未接线直接拒绝执行
