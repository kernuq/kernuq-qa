# 测试套件 05：剩余全部内核子功能模块全覆盖验证 (`suite_05_all_kernel_submodules`)

本套件补齐全量 42 个内核模块中剩余的全部子系统，确保**没有任何一个子模块遗漏**，并在涉及大模型推理的环节（动态 JS 工具锻造、时间旅行轨迹重放、双 UserAgent 任务模式、RSI 递归自改进等）继续交替使用本地 `Qwen4-35B-A3B-UD-Q4_K_XL` 与云端 `gpt-6.2-sol`。

| 用例编号 | 覆盖模块 | 运行模型 | 测试场景 | 预期结果与判定标准 |
| :--- | :--- | :--- | :--- | :--- |
| `SC05-01` | `harness` / `skill_internalizer` | `Qwen4` (Local) | Harness 四层覆盖演进回滚、一句话锻造 JS 脚本工具 (`forge_script_tool`)、导出及 `SKILL.md` 内化与投毒拦截 | `save_overlay -> get_effective -> rollback -> reset_overlay` 生效；锻造并绑定动态 `tool://script/*`；合法 `SKILL.md` 内化成功，含危险投毒指令的 `SKILL.md` 被供应链守卫拦截 |
| `SC05-02` | `scheduler_loop` / `workunits` | `gpt-6.2-sol` (Cloud) | 常驻 MicroAgent 生命周期 (`spawn_and_run` / `HIBERNATE` / `WAKE`) 与双轨协程监督器 (`runtime.workunits.*`) | 智能体休眠与唤醒状态流转正常；`workunits.list/inspect` 对账活跃执行单元，熔断与恢复接口可用 |
| `SC05-03` | `cortex_flight_recorder` | `Qwen4` ⇄ `gpt-6.2-sol` | 时间旅行调试器（`testbench` 交接注入、`fork_replay` 零浪费复用上游节点、`diff` 对比与 `promote_patch` 转正） | `testbench` 捕获完整多节点轨迹；从下游节点 `fork_replay` 时上游节点 `is_inherited=true` 零重算，新模型输出补丁标记并通过 `diff` 校验 |
| `SC05-04` | `portal` / `resident_assistant` / `im` | `Qwen4` & `gpt-6.2-sol` | 员工 UserAgent 对话/L3任务双模式、锚点支线会话隔离、常驻个人助理人设接管与企业内部 IM | 主会话与锚点支线会话上下文互不污染；配置常驻助理与 IM 消息收发 (`portal.im.send/threads/messages`) 正常 |
| `SC05-05` | `personal_memory` / `embedding` / `hypersearch` | Kernel | 个人与项目记忆 CRUD、工作区向量嵌入重索引、联邦元搜索 (`/search` & `/v1/reader`) 与混合工具检索 | 个人与项目作用域记忆读写删除准确；`embedding.list/reindex` 正常；`system.tools.search` 混合检索命中目标工具 |
| `SC05-06` | `security_guard` / `semcache` / `vault` | Kernel | 提示词注入扫描、中国身份证/手机号双向可逆 PII 脱敏还原、语义缓存与 Vault 盲封密钥轮换 (`rotate_key`) | 越狱提示词被 `scan_injection` 检出；身份证与手机号脱敏为 `[PII:*]` 且 `restore_pii` 精确还原；`vault.seal` + `rotate_key` 后 `list_public` 零明文泄露 |
| `SC05-07` | `vfs` / `downloads` | Kernel | VFS 目录/文本读写/ZIP 批量打包归档与后台 HTTP 下载器 (`console.downloads.*`) 转存资产 | VFS 建目录、上传、读文本、打包 ZIP 成功；后台下载本机 HTTP 资源并校验读取及转存 VFS 资产成功 |
| `SC05-08` | `builtin_gitkern` | Kernel | 零外部依赖纯 Go Git 引擎 (`init/add/commit/branch/merge/diff/log`) 与 `vfs_cow_overlay` 写时复制工作树 | 纯 Go 完成仓库初始化、分支开发、三方合并、历史与差异查询，并成功创建 VFS COW 隔离工作树 |
| `SC05-09` | `shell` / `terminal` / `sandbox` / `compute` | `Qwen4` & Kernel | 受控工作区隔离 Shell 构建、本机 PTY 终端准备与 AI 命令草拟、沙箱运行时探测与五类计算基座 | `console.shell` 创建工作区并运行隔离命令；`console.terminal.prepare/resize/close` 生命周期完整；`sandbox.runtimes` 与 `compute.list` 正常 |
| `SC05-10` | `things` (IoT Digital Twin) | Kernel | 物联网数字孪生设备注册、遥测上报与零延迟脊髓反射规则自动执行 | 注册温度传感器与冷却阀，配置 `temp > 80` 脊髓反射规则，上报 `temp=95` 后自动触发冷却阀状态变更与执行回执 |
| `SC05-11` | `computer_use` / `pwa` / `krbp` / `avatar` | Kernel | 对等桌面借用租约 (`/c/:lease`)、多作用域 PWA 手机交接与 LAN 根证书导出、KRBP 安装脚本与实时数字人/SIP 接口 | 租约创建、访客页访问与吊销生效；PWA `sw.js`/`manifest`/`ca.pem`/`mobile_handoff` 全部 200；`/helper/install.sh` 与 `/avatar/barge-in` 正常响应 |
| `SC05-12` | `customers` / `insights` | Kernel | 客户 360 档案全景分面查询、标签管理、动态客户分群、邮件营销活动 Dry-Run 与个人建议卡片 (`insights.*`) | 精确查出外部客户 360 档案与 8 大分面；打标签与保存 AST 分群成功；营销活动 Dry-Run 预估人数准确；`insights.list/control` 正常 |
| `SC05-13` | `commercial_plans` / `payment` / `operating` | Kernel | 商业套餐、批量兑换码核销、定价仿真与提案、支付渠道与复式账本零和校验、402 付费内容门禁与自定义公开网页路由 | 新建订阅套餐与兑换码并由客户核销；定价仿真正常；复式账本借贷平衡；未购数字资产访问 `/vfs/entitled/*` 严格返回 402；`create_page` 绑定 `/qa-landing` 公开可访问 |
| `SC05-14` | `cartridge` (`.knq`) | Kernel | `.knq` 智能卡带打包、AES-256-GCM 加密、元数据审查、完整性校验与导入 Dry-Run | `kernuq cartridge pack` -> `inspect` -> `verify` -> `import --dry-run` 全流程 JSON 校验通过 |
| `SC05-15` | `rsi` / `eval` | `gpt-6.2-sol` (Cloud) | 回合多维评价落库、评测数据集同步 (`res://eval/*`)、DPO JSONL 导出与 RSI 递归自改进运行 | 提交带 Rubric 差评后 `eval.summary` 计数增长，`dataset.sync` 生成 `res://eval/*`，`export(format="dpo")` 导出样本，`rsi.run` 正常执行 |
| `SC05-16` | `infra` / `doctor` / `analytics` / `locales` / `sql` | Kernel | 基础设施状态与 `kernuq doctor` 体检、用量归因与预算价格管理、多语言包接口、生命线供给矩阵与 17 模块物理 SQL 不可变自省 | `doctor` 体检健康；`analytics` 总览/明细/预算/自定义单价/导出全通；`/locales` 与 `supply_matrix` 及 `sql` 物理 Schema 自省全部通过 |
| `SC05-17` | `updates` / `telemetry` / `diagnostics` | Kernel | Slot A/B Canary 升级状态检查、透明遥测批次零隐私泄露审计与脱敏故障诊断包生成 | `system.update.status/check` 正常识别 Canary 通道；`telemetry.inspect` 确认不含任何密钥或提示词明文；`diagnostic_bundle` 生成脱敏环境摘要 |
| `SC05-18` | `mcp_server` (HTTP + Stdio) | Kernel | 双传输协议 MCP Server (`/mcp/v1` + `kernuq mcp-serve`) 工具枚举调用与 `observer` 只读权限天花板校验 | HTTP `/mcp/v1` 完成 `initialize -> tools/list -> tools/call`；Stdio `--profile observer` 可调只读自省但调用写操作工具被严格拦截 |
| `SC05-19` | `network_listener` / `ui_surface` / `ports` / `protocol_templates` | Kernel | 网络监听热绑定策略、UI 展示层与救援控制台、专属端口目录 (`res://port/*`)、代理 PAC 与 39 本嵌入式协议手册校验 | `system.network.status` / `system.ui.status` / `port.list` / `GET /_kernuq/console/` / `GET /net/proxy.pac` / `kernuq manual --json` 全部校验通过 |
