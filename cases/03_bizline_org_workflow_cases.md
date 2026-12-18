# 测试套件 03：一句话生成业务线、组织架构与复杂 Agent 工作流编排 (`suite_03_bizline_org_workflow`)

本套件深度覆盖**一句话生成业务线（Omnibar `/new-team`、自然语言识别、Cortex 后台连续任务 `runs.*`、行业向导模板 `create_business_line`）**、**企业四级组织架构树与三类席位生命周期**、**三级作用域 RBAC 与跨子公司越权红队**，以及**全拓扑 Agent 工作流编排（串行异构双模型、数据驱动条件路由、静态并发菱形汇聚、动态数组裂变 `fan_out`/`fan_in`、主从委派 `delegate`、多人签批与驳回打回 `return_to`、魔法链接审批、父子嵌套 `nested_formation` 与死循环拦截、`mesh` 黑板预检审计）**，全程交替运行本地 `Qwen4-35B-A3B-UD-Q4_K_XL` 与云端 `gpt-6.2-sol`。

| 用例编号 | 覆盖模块 | 运行模型 | 测试场景 | 预期结果与判定标准 |
| :--- | :--- | :--- | :--- | :--- |
| `SC03-01` | `cortex` / `formation` | `Qwen4` (Local) | 一句话生成业务线（`/new-team` 命令合成多角色方案并原子实例化） | `cortex.interact("/new-team ...")` 返回 `TEAM_PLAN` 与角色分工，`cortex.confirm_team` 原子创建 `org://formation/team-*`、专属 `harness://teams/*` 与常驻智能体 |
| `SC03-02` | `cortex` / `formation` | `gpt-6.2-sol` (Cloud) | 一句话自然语言生成跨境客服业务线并直接投产运行 | 不带斜杠命令，输入“组建一个跨境电商多语种客服与客诉升级业务线”触发 `TEAM_PLAN`，确认落库后直接 `formation.run` 跑通真实客诉工单 |
| `SC03-03` | `runs` / `cortex` | `Qwen4` (Local) | 脱离浏览器的后台连续运行任务 (`runs.start`) 一句话自动创建业务部门与工作流 | `runs.start` 异步驱动 Cortex 调用组织与编队工具完成任务，验证 `runs.get`、`runs.events`、`runs.list` 全生命周期状态 |
| `SC03-04` | `console.workload` | `Qwen4` ⇄ `gpt-6.2-sol` 交替 | 多行业业务线向导 (`create_business_line`) SOP 阶段、审批尾节点自动挂载与请求幂等去重 | 交替使用双模型创建“AI短剧制作线”与“企业财报合规审计线”，自动挂载 `human_seat` 审批节点；相同 `request_id` 重复提交严格幂等不重复建队 |
| `SC03-05` | `organization` | Kernel | 四级集团组织树（集团→子公司→部门→团队）、三类席位（`active`/`contact`/`agent`）、原地转正 (`upgrade_seat`)、节点移动与一键撤销 (`undo`) | 完整构建双子公司四级架构；外部联系人 `contact` 原地升级为 `active` 后立即可登录；挂载 `agent` 席位；执行移动后 `org.undo` 精确回滚 |
| `SC03-06` | `iam` / `rbac` | Kernel | 三级作用域 RBAC 隔离、自定义角色、前缀资源授权吊销与跨子公司 IDOR 红队测试 | 子公司 A 管理员可在自己子树建 Harness，越权改子公司 B 或建全局角色均被拒；普通员工获授自定义角色与 `provider://llm/*` 后可操作，吊销后立即失效；跨员工读取会话严格拦截 |
| `SC03-07` | `formation_swarm` | `Qwen4` → `gpt-6.2-sol` | 异构双模型串行 `pipe` 工作流（Stage 1 本地 Qwen4 起草 → Stage 2 云端 GPT-6.2 审计签发） | 先通过 `validate_only: true` 零 Token 预检，再实跑两阶段流水线，下游 `gpt-6.2-sol` 准确继承并核验上游 `Qwen4` 生成的唯一业务校验码 |
| `SC03-08` | `formation_swarm` | `Qwen4` & `gpt-6.2-sol` | 数据驱动条件分支工作流 (`condition_expr`: `$.severity == "high"` vs `"low"`) | 上游分诊 Agent 输出 JSON 严重度，高危工单自动路由至 `gpt-6.2-sol` 应急节点（跳过常规节点），普通工单自动路由至本地 `Qwen4` 常规节点（跳过应急节点） |
| `SC03-09` | `formation_swarm` | `Qwen4` ∥ `gpt-6.2-sol` → `Qwen4` | 静态菱形并发分叉与汇聚工作流（技术评审与商业评审双模型并行 → 总编汇聚） | `n_brief` 同时触发 `n_tech (Qwen4)` 与 `n_biz (gpt-6.2-sol)` 并行执行，汇聚节点 `n_synth` 同时融合两路评审标记 |
| `SC03-10` | `formation_swarm` | `Qwen4` (Local) | 动态数组裂变并行 Map-Reduce 工作流 (`fan_out: $.modules[*]` + `fan_in: barrier_all`) | 上游拆解出 3 个子模块 JSON 数组，`fan_out` 动态并发裂变执行 3 个分支并经 `barrier_all` 全部汇聚至下游总结节点 |
| `SC03-11` | `formation_swarm` | `gpt-6.2-sol` → `Qwen4` | 金字塔主从委派编排 (`kind: "delegate"`) | 主管节点 (`gpt-6.2-sol`) 通过 `delegate` 边向下属节点 (`Qwen4`) 委派子任务并汇总交付 |
| `SC03-12` | `formation_swarm` / `hitl` | `Qwen4` ⇄ `gpt-6.2-sol` | 人机协同 `human_seat` 驳回打回重做闭环 (`return_to`) 与 Magic Link 免登签批放行 | 首次到达 `human_seat` 时人工驳回并要求补充 `[REVISED_PASS_V2]`，编队自动退回上游 Agent 重写并再次送审；第二次使用 `org.issue_magic_link` 签发魔法链接审批通过直至完结 |
| `SC03-13` | `formation_swarm` | `gpt-6.2-sol` → `Qwen4` | 父子嵌套业务线 (`nested_formation`) 跨层扁平化执行与环形自嵌套死循环拦截 | 父编队内嵌子编队完整跑通三阶段交付；构造 A→B→A 环形嵌套时被内核确定性拦截 (`ERR_LOOP_DETECTED` / `ERR_INVALID_ARGUMENT`) |
| `SC03-14` | `formation_swarm` | Kernel / Dual | `mesh` 对等黑板共识边部署与运行期预检审计 | 验证 Schema 允许部署的 `kind: "mesh"` 编队在 `formation.run` 时的运行期支持状态，若存在 Schema 与运行期不一致则记录规范 BUG |
| `SC03-15` | `formation_swarm` / `durability` | `Qwen4` → Restart → `gpt-6.2-sol` | 守护进程重启 (`knq-qa-01`) 后 HITL 审批断点持久化与跨进程唤醒恢复验证 | 工作流在 `human_seat` 挂起期间重启 `knq-qa-01` 守护进程，验证 SQLite WAL 检查点状态保留，并在新进程上调用 `event.respond` 核验跨进程恢复能力 |
