# Kernuq canary 全模块实测报告

- **运行批次**：[runs/20261215-121601-canary-full-modules](./runs/20261215-121601-canary-full-modules/)（可视化报告：[report.html](./runs/20261215-121601-canary-full-modules/report.html) · 机器汇总：[summary.json](./runs/20261215-121601-canary-full-modules/summary.json) · 对话轨迹：[traces/](./runs/20261215-121601-canary-full-modules/traces/) · 命令输出：[logs/](./runs/20261215-121601-canary-full-modules/logs/) · 截图：[screenshots/](./runs/20261215-121601-canary-full-modules/screenshots/)）
- **被测版本**：kernuq 1.0.0-canary.20261214.14.g7815c0a [canary] (KSP 1.0.0, linux/amd64, tier=std)，程序 ~/.kernuq/bin/kernuq
- **测试时间**：2026-12-15 12:01–12:20（UTC+8）
- **测试范围**：用户决定「所有模块都走一遍」。模块清单取自 kernuq inspect --json 的 42 个运行模块，另补充 things、控制台界面路由、配置导出校验、VFS 四项。
- **测试隔离方式**：另起一个隔离实例 127.0.0.1:7691，使用独立的 --db、--data-dir 和独立 HOME（/workspace/kernuq/qa/_iso/），写入类测试都在该实例上进行。用户实例 127.0.0.1:7680 只做只读检查和 1 轮免费模型冒烟对话，没有改动它的配置。
- **模型与费用**：隔离实例使用免密钥免费网关 provider://llm/kilo/free（kilo-auto/free）；7680 冒烟使用已配置的 OpenRouter 免费模型 nvidia/nemotron-3.5-lightning:free。未使用任何收费模型，未产生费用。
- **报告格式**：沿用 kernuq-qa 仓库已有格式：runs/<run_id>/ 下的 summary.json、report.html、traces/*.jsonl、screenshots/*.png，以及仓库根目录风格的中文 Markdown 总报告（本文件，对应仓库中的 *-QA-REPORT.md）。仓库通过 HTTPS 匿名克隆只读查看，HEAD 为 0af8f50。
- **上传状态**：未上传。SSH 访问 git@github.com 返回 Permission denied (publickey)。

---

## 1. 模块测试结果总览（共 46 项：通过 16 · 部分通过 26 · 失败 1 · 受阻 1 · 未测 2）

| ID | 模块 | 测试深度 | 结论 | 主要问题 |
| :--- | :--- | :--- | :---: | :--- |
| **M01** | 自适应 HTTP/HTTPS 监听与外网 IP 发现（network_listener） | 只读检查 | **通过** | — |
| **M02** | 可插拔 Web UI 界面（ui_surface） | 只读 + 页面加载 | **通过** | 未测试 ui set 热切换（会改变界面模式，本轮未做） |
| **M03** | SDUI 2.0 四层同构与 Stagecraft（sdui_engine） | 读写闭环 | **通过** | 帮助示例中的节点名 HostMetrics_CPU 在 dashboard 中不存在（实际为 HostMetrics_CPUStat），照抄示例会报 ERR_NOT_FOUND（文档/示例问题，轻微） |
| **M04** | MicroAgent 调度、L0–L3 Loop 与 Cortex 对话（scheduler_loop） | 真实免费模型对话 | **部分通过** | 未配置任何原生模型时，默认 provider 为 ACP Claude Code，其 command 是占位路径 /absolute/path/to/claude-agent-acp，对话直接报错 open /absolute/path/to/workspace: no such file or directory（错误信息不易理解）。L0–L3 多智能体并发编排未深入测试 |
| **M05** | 分层编队与 L3 任务编排（formation_swarm） | 校验 + 实际运行 | **失败** | 内置种子编队自身无法通过校验、无法运行（QA-BUG-01）。该编队 script_writer → storyboard_painters 只有一条入边且带 fan_in.strategy=barrier_all，错误原因需开发确认 |
| **M06** | 邮件/Webhook 通讯通道（communication_channels） | 只读 | **部分通过** | 未配置邮箱，SMTP/IMAP/POP3 收发与邮件 HITL 未测（没有可用的测试邮箱凭据，且不应使用他人邮箱） |
| **M07** | SQLite WAL + sqlite-vec 存储与备份（storage_sqlite_vec） | 只读 + 重启持久化 | **部分通过** | storage status 默认 --endpoint 为 http://127.0.0.1:7680/rpc，在 HOME 隔离、实例监听 7691 时返回的是 7680 实例的数据库路径；需显式 --endpoint 才指向目标实例（QA-BUG-03）。另外 storage status 显示 table_count=0，而该库实际有 226 张表，含义不明。备份 backup list 需要 --storage，未配置对象存储，备份/恢复未测 |
| **M08** | 语言包（locales） | 只读 | **部分通过** | locale progress --tag zh-CN 返回 Invalid language tag（手册说明内置 zh-CN/en 只读，行为可解释，但提示不清晰）。语言包生成需要翻译模型，未执行 |
| **M09** | Cortex 飞行记录仪与调试（cortex_flight_recorder） | 只读 | **部分通过** | testbench、replay、diff、promote、断点 gates 未测（testbench 帮助注明即使 --dry-run 也可能计费，且需要更多场景设计） |
| **M10** | 托管应用、脚本与端口（apps_scripts_ports） | 读写闭环 | **部分通过** | 直接 GET /apps/qa-ideas/ 返回 404；手册说应用在控制台内的 frame 中启动，因此 404 可能是预期行为，但未能在界面中实际启动验证。脚本与端口（res://script、res://port）、域名绑定未测 |
| **M11** | 支付网关与账本（payment_gateways_and_ledger） | 只读 | **部分通过** | 配置支付通道需要真实商户密钥，未配置；下单/退款未测 |
| **M12** | 商品与媒体 Offer（conversational_commerce_and_offers） | 只读 | **部分通过** | 新建/发布/下单/履约未测 |
| **M13** | 对外运营模式、自动 TLS 与集群（operating_cluster_tls） | 只读 | **部分通过** | 未启动 --operating 实例，运营模式、登录保护、集群部署未测 |
| **M14** | MCP Server 与 ACP 桥接（mcp_acp_krbp） | 协议握手 | **部分通过** | 未实际调用 MCP 工具；ACP / KRBP 桥接未测 |
| **M15** | 协议模板库（protocol_templates） | 只读 | **通过** | — |
| **M16** | 服务器探测与隔离命令（shell） | 实际执行 | **通过** | 离线项目 create/build 未测 |
| **M17** | 交互式终端标签页（terminal） | CLI 准备 + 界面 | **部分通过** | 交互连接需要已登录用户通过 WebSocket，未登录，终端实际输入输出未测 |
| **M18** | 个人记忆（personal_memory） | 读写闭环 | **通过** | 编辑/删除/clear 未测；对话中的自动学习与召回未验证（本轮对话显示 personal_memory_status=skipped） |
| **M19** | 白板（whiteboard） | 读写闭环 | **通过** | AI 生成白板内容未测 |
| **M20** | 个人建议（insights） | 只读 | **部分通过** | 建议生成与控制操作未测 |
| **M21** | 持续工作 Runs（runs） | 只读 | **部分通过** | runs start 会调用模型执行任务，本轮未执行 |
| **M22** | 后台下载（downloads） | 实际下载尝试 | **受阻未完成** | 本机 DNS 将公网域名解析到 198.18.0.0/15（出口代理的 fake-ip 段），curl 可正常访问这些地址；下载器的 blocked_address 很可能是把该网段判为非公网地址，属于测试环境因素，未能完成成功下载的验证。需在普通网络环境下复测 |
| **M23** | Power & Usage 用量分析（usage_analytics） | 只读 | **通过** | breakdown/export 等子操作未测 |
| **M24** | Lifeline Grid 与 Peer Power（lifeline_grid） | 只读 | **部分通过** | lend/borrow 凭证流程未测 |
| **M25** | 资源与模型目录（resource_catalogs） | 只读 | **通过** | — |
| **M26** | 只读 SQL Schema 与 KSP Schema（sql_physical_schemas） | 只读 | **通过** | kernuq schema list 会把 list 当作 schema 名并报 unknown schema kind（用法是不带参数列出，非缺陷） |
| **M27** | WASM 微容器、Docker 与局域网网关（containers_ops_gateway） | 只读 | **部分通过** | 未创建/启动 WASM 容器，未启用网关 |
| **M28** | WASM-POSIX Linux 沙箱与 L3 VNC 工位（wasm_linux_and_l3_vnc_workstations） | 实际执行 | **部分通过** | L3 VNC/Chrome 虚拟工位的 wake/freeze/VNC 未测 |
| **M29** | 本地专用模型运行池与解析器（local_ai_and_binary_parsers） | 只读 | **部分通过** | 未下载任何本地模型，OCR/STT/TTS 推理未测 |
| **M30** | 实时数字人、交互世界与 SIP（realtime_avatar_world_and_sip） | — | **未测** | 依赖本地 avatar/媒体引擎（均 missing）或外部服务，本轮未覆盖 |
| **M31** | SKILL.md 内化（skill_internalizer） | 只读 | **部分通过** | internalize / search / acquire 未测 |
| **M32** | 联邦搜索与正文提取（hypersearch_and_readability） | 实际联网 | **通过** | 结果与查询相关性一般（首条为 WASI 相关，其余多为 Go 语言泛结果），仅作观察 |
| **M33** | 表格 SQL 分析等（security_guard_tabular_olap_and_semcache） | 实际执行 | **通过** | PII 脱敏与语义缓存未单独测试 |
| **M34** | 音频分离、视觉渲染、PDF 与日历（diarization_visual_pdf_and_ecosystem_life） | — | **未测** | 本轮未覆盖 |
| **M35** | 浏览器 Computer Use 与 helper（browser_computer_use） | 只读 | **部分通过** | 未创建协助链接，未进行实际屏幕/浏览器控制 |
| **M36** | 客户 360 CRM（customers） | 只读 | **部分通过** | 客户创建、标签、分群、邮件触达未测 |
| **M37** | 商业套餐与 /v1 中继（commercial_plans_and_relay） | 读写闭环 | **部分通过** | 带 API key 的 /v1 中继调用未测（需要创建访问令牌，本轮未创建）；兑换码未测 |
| **M38** | 签名自更新与遥测（lifecycle_updates_and_telemetry） | 只读 | **部分通过** | 未执行升级（不改动安装）。用户实例的 telemetry 为关闭状态，而新建隔离实例按 canary 默认开启，提示新数据目录默认会上报匿名遥测（仅观察） |
| **M39** | 内置纯 Go Git（builtin_gitkern） | 读写闭环 | **通过** | clone/push/PR、vfs:// 仓库未测 |
| **M40** | 三模态编排与 WorkUnit（tri_modal_orchestration_and_workunits） | 只读 + dry run | **部分通过** | 编排真实执行、分配与解析未测 |
| **M41** | AI Foundry 与张量端点（autonomous_ai_foundry_and_tensor_mesh） | 只读 | **部分通过** | 标注、数据集、训练任务、基准未创建（部分需要 GPU 或模型） |
| **M42** | 统一运行环境（compute_environments） | 只读 | **部分通过** | compute:// 环境的创建与管理未单独测试 |
| **M43** | things:// 设备影子（补充）（things_devices） | 读写闭环 | **部分通过** | 注册结果中 online=true，但端点 127.0.0.1:9 上没有服务，在线状态可能未实际探测（QA-OBS-02）。actuate 未测 |
| **M44** | 控制台界面各页面（补充）（console_ui_routes） | 页面加载 + 截图 | **通过** | 仅验证页面加载与渲染，未在界面中逐项点击操作；WebOS 窗口会叠加保留先前打开的窗口 |
| **M45** | 配置导出与校验（补充）（config_export_validate） | 只读 | **通过** | — |
| **M46** | VFS 上传与读取（补充）（vfs_assets） | 读写闭环 | **通过** | 最初用 multipart 表单上传返回 文件名无效，按前端实现改为查询参数 filename + 原始字节后成功（属调用方式问题） |

说明：**通过** = 本轮计划的检查全部符合预期；**部分通过** = 只完成了只读/冒烟检查，或核心流程的一部分，未覆盖的写在「主要问题」；**失败** = 实际执行结果不符合预期；**受阻** = 受测试环境影响未能完成；**未测** = 本轮没有执行。

## 2. 各模块测试详情

### M01 自适应 HTTP/HTTPS 监听与外网 IP 发现（network_listener）— 通过

- **测了什么**：kernuq listen status；确认隔离实例仅监听 127.0.0.1:7691，列出本机/局域网访问地址
- **步骤**：kernuq listen status
- **结果**：输出与实际监听一致（loopback），退出码 0
- **发现的问题 / 未覆盖**：无
- **证据**：[cli_listen.txt](./runs/20261215-121601-canary-full-modules/logs/cli_listen.txt)

### M02 可插拔 Web UI 界面（ui_surface）— 通过

- **测了什么**：kernuq ui status；无头浏览器加载 / 、/_kernuq/console/、/portal.html、/staff
- **步骤**：kernuq ui status；Chrome headless 经 CDP 打开各入口并截图
- **结果**：ui status 为 builtin；四个入口均 HTTP 200 并正常渲染，无 JS 异常、无 4xx/5xx 资源请求
- **发现的问题 / 未覆盖**：未测试 ui set 热切换（会改变界面模式，本轮未做）
- **证据**：[cli_ui.txt](./runs/20261215-121601-canary-full-modules/logs/cli_ui.txt) · [13-portal-signin.png](./runs/20261215-121601-canary-full-modules/screenshots/13-portal-signin.png)

### M03 SDUI 2.0 四层同构与 Stagecraft（sdui_engine）— 通过

- **测了什么**：sdui nodes list（53 个节点）、sdui render site/hero、drafts、patch → 发布 → 回滚
- **步骤**：1) sdui nodes list；2) sdui render site/hero --props；3) sdui patch ui://builtin/dashboard --node HostMetrics_CPUStat --op merge_props（生成草稿 drf_…）；4) sdui drafts publish；5) 再次 --publish 生成 rev 2；6) sdui rollback --rev 1
- **结果**：草稿创建、发布成功；回滚生成 rev 3，其 sha256 与 rev 1 相同，回滚生效
- **发现的问题 / 未覆盖**：帮助示例中的节点名 HostMetrics_CPU 在 dashboard 中不存在（实际为 HostMetrics_CPUStat），照抄示例会报 ERR_NOT_FOUND（文档/示例问题，轻微）
- **证据**：[sdui_nodes.txt](./runs/20261215-121601-canary-full-modules/logs/sdui_nodes.txt) · [sdui_patch_draft2.txt](./runs/20261215-121601-canary-full-modules/logs/sdui_patch_draft2.txt) · [sdui_publish.txt](./runs/20261215-121601-canary-full-modules/logs/sdui_publish.txt) · [sdui_rollback.txt](./runs/20261215-121601-canary-full-modules/logs/sdui_rollback.txt) · [sdui_revisions5.txt](./runs/20261215-121601-canary-full-modules/logs/sdui_revisions5.txt)

### M04 MicroAgent 调度、L0–L3 Loop 与 Cortex 对话（scheduler_loop）— 部分通过

- **测了什么**：POST /cortex/stream：英文冒烟、中文问答、工具调用（切换浅色主题）并切回深色；agent.list
- **步骤**：在隔离实例注册免密钥免费模型 provider://llm/kilo/free（kilo-auto/free）并设为默认；依次发送 4 轮对话；用无头浏览器核对 data-theme
- **结果**：4 轮全部 completed，0 错误；中文提问得到中文回答；set_console_theme 调用成功，页面 data-theme 变为 light，重启后仍为 light，切回后为 dark。另在用户实例 7680 上用 OpenRouter 免费模型 nvidia/nemotron-3.5-lightning:free 做了 1 轮只读冒烟，回复 OK
- **发现的问题 / 未覆盖**：未配置任何原生模型时，默认 provider 为 ACP Claude Code，其 command 是占位路径 /absolute/path/to/claude-agent-acp，对话直接报错 open /absolute/path/to/workspace: no such file or directory（错误信息不易理解）。L0–L3 多智能体并发编排未深入测试
- **证据**：[iso_cortex_kilo_smoke.jsonl](./runs/20261215-121601-canary-full-modules/traces/iso_cortex_kilo_smoke.jsonl) · [iso_cortex_zh.jsonl](./runs/20261215-121601-canary-full-modules/traces/iso_cortex_zh.jsonl) · [iso_cortex_theme.jsonl](./runs/20261215-121601-canary-full-modules/traces/iso_cortex_theme.jsonl) · [iso_cortex_theme_dark.jsonl](./runs/20261215-121601-canary-full-modules/traces/iso_cortex_theme_dark.jsonl) · [iso_cortex_nomodel.jsonl](./runs/20261215-121601-canary-full-modules/traces/iso_cortex_nomodel.jsonl) · [live_cortex_smoke.jsonl](./runs/20261215-121601-canary-full-modules/traces/live_cortex_smoke.jsonl) · [10-theme-light-persisted-after-restart.png](./runs/20261215-121601-canary-full-modules/screenshots/10-theme-light-persisted-after-restart.png)

### M05 分层编队与 L3 任务编排（formation_swarm）— 失败

- **测了什么**：formation list / get / runs；对内置种子编队 org://formation/ancient-mystery-drama 执行 --validate-only 与实际 run
- **步骤**：formation list；formation get <uri>；formation run <uri> --validate-only；formation run <uri> --prompt ... --wait-seconds 60；formation runs <uri>
- **结果**：list/get/runs 正常（runs 为空）。--validate-only 与实际 run 均失败，退出码 1：ERR_INVALID_ARGUMENT 请确认 script_writer → storyboard_painters 的所有入边采用一致的汇总策略。在用户实例 7680 上只读 --validate-only 得到同样错误
- **发现的问题 / 未覆盖**：内置种子编队自身无法通过校验、无法运行（QA-BUG-01）。该编队 script_writer → storyboard_painters 只有一条入边且带 fan_in.strategy=barrier_all，错误原因需开发确认
- **证据**：[formation_list.txt](./runs/20261215-121601-canary-full-modules/logs/formation_list.txt) · [formation_validate.txt](./runs/20261215-121601-canary-full-modules/logs/formation_validate.txt) · [formation_run.txt](./runs/20261215-121601-canary-full-modules/logs/formation_run.txt) · [formation_validate_live.txt](./runs/20261215-121601-canary-full-modules/logs/formation_validate_live.txt) · [formation_get.txt](./runs/20261215-121601-canary-full-modules/logs/formation_get.txt)

### M06 邮件/Webhook 通讯通道（communication_channels）— 部分通过

- **测了什么**：channel list；channel status
- **步骤**：channel list；channel status
- **结果**：list 显示 channel://webhook/ingress/github（未启用、无密钥）；status 返回 ERR_NOT_FOUND 此工作区尚未启用邮件接收（退出码 1）
- **发现的问题 / 未覆盖**：未配置邮箱，SMTP/IMAP/POP3 收发与邮件 HITL 未测（没有可用的测试邮箱凭据，且不应使用他人邮箱）
- **证据**：[channel_list.txt](./runs/20261215-121601-canary-full-modules/logs/channel_list.txt) · [channel_status.txt](./runs/20261215-121601-canary-full-modules/logs/channel_status.txt)

### M07 SQLite WAL + sqlite-vec 存储与备份（storage_sqlite_vec）— 部分通过

- **测了什么**：doctor、storage status、停止并重启隔离实例后检查数据
- **步骤**：kernuq doctor；kernuq storage status；kernuq stop --pid；重新 serve；再查白板/记忆/套餐/应用/trace
- **结果**：doctor HEALTHY；重启后白板、个人记忆、套餐、应用审批状态、Cortex trace、provider 配置全部保留
- **发现的问题 / 未覆盖**：storage status 默认 --endpoint 为 http://127.0.0.1:7680/rpc，在 HOME 隔离、实例监听 7691 时返回的是 7680 实例的数据库路径；需显式 --endpoint 才指向目标实例（QA-BUG-03）。另外 storage status 显示 table_count=0，而该库实际有 226 张表，含义不明。备份 backup list 需要 --storage，未配置对象存储，备份/恢复未测
- **证据**：[cli_doctor.txt](./runs/20261215-121601-canary-full-modules/logs/cli_doctor.txt) · [cli_storage.txt](./runs/20261215-121601-canary-full-modules/logs/cli_storage.txt) · [persist_after_wb.txt](./runs/20261215-121601-canary-full-modules/logs/persist_after_wb.txt) · [persist_after_trace.txt](./runs/20261215-121601-canary-full-modules/logs/persist_after_trace.txt) · [cli_backup.txt](./runs/20261215-121601-canary-full-modules/logs/cli_backup.txt)

### M08 语言包（locales）— 部分通过

- **测了什么**：locale limits；locale progress --tag es；GET /locales、/locales/zh-CN、/locales/en
- **步骤**：执行上述命令与 HTTP 请求
- **结果**：limits 正常；es 进度 idle（total 13239）；/locales 列出 zh-CN 与 en，两个语言包 HTTP 200
- **发现的问题 / 未覆盖**：locale progress --tag zh-CN 返回 Invalid language tag（手册说明内置 zh-CN/en 只读，行为可解释，但提示不清晰）。语言包生成需要翻译模型，未执行
- **证据**：[locale_limits.txt](./runs/20261215-121601-canary-full-modules/logs/locale_limits.txt) · [locale_progress2.txt](./runs/20261215-121601-canary-full-modules/logs/locale_progress2.txt) · [locale_zh.txt](./runs/20261215-121601-canary-full-modules/logs/locale_zh.txt) · [locales_http.txt](./runs/20261215-121601-canary-full-modules/logs/locales_http.txt)

### M09 Cortex 飞行记录仪与调试（cortex_flight_recorder）— 部分通过

- **测了什么**：trace list；trace get <trace_id>；界面 #/cortex-debugger
- **步骤**：对话后执行 trace list / trace get --json；浏览器打开 Flight Debugger
- **结果**：trace 列表包含本轮 4 条对话；trace get 返回 spans（cortex_turn、kcf_assembly、llm_step、cortex_tool、creator_mutation）与 mutations；界面正常渲染，无轨迹时显示空状态
- **发现的问题 / 未覆盖**：testbench、replay、diff、promote、断点 gates 未测（testbench 帮助注明即使 --dry-run 也可能计费，且需要更多场景设计）
- **证据**：[trace_list.txt](./runs/20261215-121601-canary-full-modules/logs/trace_list.txt) · [trace_theme.json](./runs/20261215-121601-canary-full-modules/logs/trace_theme.json) · [04-console-flight-debugger.png](./runs/20261215-121601-canary-full-modules/screenshots/04-console-flight-debugger.png)

### M10 托管应用、脚本与端口（apps_scripts_ports）— 部分通过

- **测了什么**：app prepare / build（whiteboard 模板，无需模型）/ delivery.get / review.get / review.request / approve / status / list
- **步骤**：按 kernuq manual apps 的示例流程创建 qa-ideas，提交审核并以 --confirm 批准
- **结果**：草稿保存 → review_state requested → approved，enabled=true，can_launch=true
- **发现的问题 / 未覆盖**：直接 GET /apps/qa-ideas/ 返回 404；手册说应用在控制台内的 frame 中启动，因此 404 可能是预期行为，但未能在界面中实际启动验证。脚本与端口（res://script、res://port）、域名绑定未测
- **证据**：[app_build.txt](./runs/20261215-121601-canary-full-modules/logs/app_build.txt) · [app_review_req.txt](./runs/20261215-121601-canary-full-modules/logs/app_review_req.txt) · [app_approve.txt](./runs/20261215-121601-canary-full-modules/logs/app_approve.txt) · [app_status.txt](./runs/20261215-121601-canary-full-modules/logs/app_status.txt) · [app_route.txt](./runs/20261215-121601-canary-full-modules/logs/app_route.txt)

### M11 支付网关与账本（payment_gateways_and_ledger）— 部分通过

- **测了什么**：payment channels；payment orders；RPC payment.channels.list
- **步骤**：执行上述命令
- **结果**：列出 5 个内置驱动 alipay、hmac_checkout、paypal、stripe、wechat_pay_v3；无已配置通道；无订单
- **发现的问题 / 未覆盖**：配置支付通道需要真实商户密钥，未配置；下单/退款未测
- **证据**：[payment_channels.txt](./runs/20261215-121601-canary-full-modules/logs/payment_channels.txt) · [payment_orders.txt](./runs/20261215-121601-canary-full-modules/logs/payment_orders.txt)

### M12 商品与媒体 Offer（conversational_commerce_and_offers）— 部分通过

- **测了什么**：offer list；offer get res://offer/drama-season-pass；界面 #/offers
- **步骤**：执行上述命令
- **结果**：列出 1 个种子 Offer（990 CNY，published），get 返回完整规格
- **发现的问题 / 未覆盖**：新建/发布/下单/履约未测
- **证据**：[offer_list.txt](./runs/20261215-121601-canary-full-modules/logs/offer_list.txt) · [offer_get.txt](./runs/20261215-121601-canary-full-modules/logs/offer_get.txt)

### M13 对外运营模式、自动 TLS 与集群（operating_cluster_tls）— 部分通过

- **测了什么**：cluster nodes；pwa status（TLS 状态）
- **步骤**：执行上述命令
- **结果**：cluster nodes 返回 []；pwa status 显示 auto_tls=off、lan_ca_ready=true
- **发现的问题 / 未覆盖**：未启动 --operating 实例，运营模式、登录保护、集群部署未测
- **证据**：[cluster_nodes.txt](./runs/20261215-121601-canary-full-modules/logs/cluster_nodes.txt) · [pwa_status.txt](./runs/20261215-121601-canary-full-modules/logs/pwa_status.txt)

### M14 MCP Server 与 ACP 桥接（mcp_acp_krbp）— 部分通过

- **测了什么**：kernuq mcp-serve stdio：initialize + tools/list
- **步骤**：通过管道发送 JSON-RPC 初始化与 tools/list
- **结果**：initialize 返回 serverInfo kernuq-kernel-mcp 1.0.0，protocolVersion 2025-03-26；tools/list 返回 12 个工具
- **发现的问题 / 未覆盖**：未实际调用 MCP 工具；ACP / KRBP 桥接未测
- **证据**：[mcp_init.txt](./runs/20261215-121601-canary-full-modules/logs/mcp_init.txt)

### M15 协议模板库（protocol_templates）— 通过

- **测了什么**：protocol list
- **步骤**：kernuq protocol list
- **结果**：列出 envelopes=61、cortex_tools=102、manuals=39、scripts=4
- **发现的问题 / 未覆盖**：无
- **证据**：[protocol.txt](./runs/20261215-121601-canary-full-modules/logs/protocol.txt)

### M16 服务器探测与隔离命令（shell）— 通过

- **测了什么**：shell inspect；shell run（python3 --version、echo hello）；shell list
- **步骤**：执行上述命令
- **结果**：inspect 正常；python3 --version 在 server_host 执行成功；echo hello 在 linux_sandbox 执行成功，输出 hello
- **发现的问题 / 未覆盖**：离线项目 create/build 未测
- **证据**：[shell_inspect.txt](./runs/20261215-121601-canary-full-modules/logs/shell_inspect.txt) · [shell_run.txt](./runs/20261215-121601-canary-full-modules/logs/shell_run.txt) · [shell_run_echo.txt](./runs/20261215-121601-canary-full-modules/logs/shell_run_echo.txt) · [shell_list.txt](./runs/20261215-121601-canary-full-modules/logs/shell_list.txt)

### M17 交互式终端标签页（terminal）— 部分通过

- **测了什么**：terminal list；terminal prepare --kind local；界面 #/terminal
- **步骤**：执行命令并截图
- **结果**：prepare 创建 pending 状态的本地终端；list 显示该条目，signed_in=false；界面显示 Sign in to use Terminal
- **发现的问题 / 未覆盖**：交互连接需要已登录用户通过 WebSocket，未登录，终端实际输入输出未测
- **证据**：[terminal_prepare2.txt](./runs/20261215-121601-canary-full-modules/logs/terminal_prepare2.txt) · [terminal_list3.txt](./runs/20261215-121601-canary-full-modules/logs/terminal_list3.txt) · [03-console-terminal-signin-required.png](./runs/20261215-121601-canary-full-modules/screenshots/03-console-terminal-signin-required.png)

### M18 个人记忆（personal_memory）— 通过

- **测了什么**：personal-memory save / list；重启后复查
- **步骤**：保存 fact_key=qa_pref；list；重启实例后再 list
- **结果**：保存成功并出现在列表；重启后仍存在，semantic_indexed 变为 true
- **发现的问题 / 未覆盖**：编辑/删除/clear 未测；对话中的自动学习与召回未验证（本轮对话显示 personal_memory_status=skipped）
- **证据**：[pm_save.txt](./runs/20261215-121601-canary-full-modules/logs/pm_save.txt) · [pm_list2.txt](./runs/20261215-121601-canary-full-modules/logs/pm_list2.txt) · [persist_after_pm.txt](./runs/20261215-121601-canary-full-modules/logs/persist_after_pm.txt)

### M19 白板（whiteboard）— 通过

- **测了什么**：whiteboard create / add-card / get / list；重启后复查
- **步骤**：创建 QA Board，添加 Markdown 卡片，读取文档
- **结果**：创建成功 rev 1，加卡片后 rev 2、card_count=1，get 返回卡片内容；重启后保留
- **发现的问题 / 未覆盖**：AI 生成白板内容未测
- **证据**：[wb_create.txt](./runs/20261215-121601-canary-full-modules/logs/wb_create.txt) · [wb_addcard.txt](./runs/20261215-121601-canary-full-modules/logs/wb_addcard.txt) · [wb_get2.txt](./runs/20261215-121601-canary-full-modules/logs/wb_get2.txt) · [persist_after_wb.txt](./runs/20261215-121601-canary-full-modules/logs/persist_after_wb.txt)

### M20 个人建议（insights）— 部分通过

- **测了什么**：insights list
- **步骤**：kernuq insights list
- **结果**：返回 enabled=false、items=[]
- **发现的问题 / 未覆盖**：建议生成与控制操作未测
- **证据**：[insights_list.txt](./runs/20261215-121601-canary-full-modules/logs/insights_list.txt)

### M21 持续工作 Runs（runs）— 部分通过

- **测了什么**：runs list
- **步骤**：kernuq runs list
- **结果**：返回 items=[]
- **发现的问题 / 未覆盖**：runs start 会调用模型执行任务，本轮未执行
- **证据**：[runs_list.txt](./runs/20261215-121601-canary-full-modules/logs/runs_list.txt)

### M22 后台下载（downloads）— 受阻未完成

- **测了什么**：downloads start 下载 https://example.org/、https://kernuq.com/、raw.githubusercontent.com 文件，以及本机 http 地址
- **步骤**：downloads start --url ...；downloads list 查看状态
- **结果**：三个公网 HTTPS 任务均进入队列后失败：status=failed，error_code=blocked_address，failure_stage=policy。本机 127.0.0.1 地址被直接拒绝（ERR_INVALID_ARGUMENT）
- **发现的问题 / 未覆盖**：本机 DNS 将公网域名解析到 198.18.0.0/15（出口代理的 fake-ip 段），curl 可正常访问这些地址；下载器的 blocked_address 很可能是把该网段判为非公网地址，属于测试环境因素，未能完成成功下载的验证。需在普通网络环境下复测
- **证据**：[dl_start.txt](./runs/20261215-121601-canary-full-modules/logs/dl_start.txt) · [dl_list2.txt](./runs/20261215-121601-canary-full-modules/logs/dl_list2.txt) · [dl_kernuq.txt](./runs/20261215-121601-canary-full-modules/logs/dl_kernuq.txt) · [dl_github.txt](./runs/20261215-121601-canary-full-modules/logs/dl_github.txt) · [dl_list3.txt](./runs/20261215-121601-canary-full-modules/logs/dl_list3.txt) · [dl_loopback.txt](./runs/20261215-121601-canary-full-modules/logs/dl_loopback.txt)

### M23 Power & Usage 用量分析（usage_analytics）— 通过

- **测了什么**：kernuq usage；界面 #/analytics
- **步骤**：执行命令并打开页面
- **结果**：初始 0 attempts；对话后显示 10 attempts、0 failed，语言模型 6 次、输入 53518 / 输出 458 tokens；页面正常渲染
- **发现的问题 / 未覆盖**：breakdown/export 等子操作未测
- **证据**：[usage_overview.txt](./runs/20261215-121601-canary-full-modules/logs/usage_overview.txt) · [02-analytics.png](./runs/20261215-121601-canary-full-modules/screenshots/routes/02-analytics.png)

### M24 Lifeline Grid 与 Peer Power（lifeline_grid）— 部分通过

- **测了什么**：power status / probe / presets / list
- **步骤**：执行上述命令
- **结果**：状态为 local_guidance_fallback 待命；列出 4 个免费额度预设；借出/借入均为 0
- **发现的问题 / 未覆盖**：lend/borrow 凭证流程未测
- **证据**：[power_status.txt](./runs/20261215-121601-canary-full-modules/logs/power_status.txt) · [power_probe.txt](./runs/20261215-121601-canary-full-modules/logs/power_probe.txt) · [power_presets.txt](./runs/20261215-121601-canary-full-modules/logs/power_presets.txt) · [power_list.txt](./runs/20261215-121601-canary-full-modules/logs/power_list.txt)

### M25 资源与模型目录（resource_catalogs）— 通过

- **测了什么**：catalog list
- **步骤**：kernuq catalog list
- **结果**：列出 15 个内置目录及条目数
- **发现的问题 / 未覆盖**：无
- **证据**：[catalog.txt](./runs/20261215-121601-canary-full-modules/logs/catalog.txt)

### M26 只读 SQL Schema 与 KSP Schema（sql_physical_schemas）— 通过

- **测了什么**：kernuq schema；kernuq schema harness
- **步骤**：执行命令
- **结果**：列出 24 种 schema；harness schema 输出完整 JSON Schema
- **发现的问题 / 未覆盖**：kernuq schema list 会把 list 当作 schema 名并报 unknown schema kind（用法是不带参数列出，非缺陷）
- **证据**：[schema_nokind.txt](./runs/20261215-121601-canary-full-modules/logs/schema_nokind.txt) · [schema_harness.txt](./runs/20261215-121601-canary-full-modules/logs/schema_harness.txt)

### M27 WASM 微容器、Docker 与局域网网关（containers_ops_gateway）— 部分通过

- **测了什么**：RPC wasm.list；gateway status；GET /net/proxy.pac
- **步骤**：执行命令与请求
- **结果**：wasm.list 为空并返回 1 个模板；gateway status 正常返回；proxy.pac HTTP 200
- **发现的问题 / 未覆盖**：未创建/启动 WASM 容器，未启用网关
- **证据**：[wasm_list.txt](./runs/20261215-121601-canary-full-modules/logs/wasm_list.txt) · [gateway_status.txt](./runs/20261215-121601-canary-full-modules/logs/gateway_status.txt)

### M28 WASM-POSIX Linux 沙箱与 L3 VNC 工位（wasm_linux_and_l3_vnc_workstations）— 部分通过

- **测了什么**：sandbox runtimes / list；sandbox exec 执行 uname、ls、写文件并读取
- **步骤**：sandbox exec -c '...'
- **结果**：沙箱内 uname 显示 Linux kernuq-sandbox ... wasm32；写文件并读回 hi 成功
- **发现的问题 / 未覆盖**：L3 VNC/Chrome 虚拟工位的 wake/freeze/VNC 未测
- **证据**：[sandbox_runtimes.txt](./runs/20261215-121601-canary-full-modules/logs/sandbox_runtimes.txt) · [sandbox_list.txt](./runs/20261215-121601-canary-full-modules/logs/sandbox_list.txt) · [sandbox_exec1.txt](./runs/20261215-121601-canary-full-modules/logs/sandbox_exec1.txt)

### M29 本地专用模型运行池与解析器（local_ai_and_binary_parsers）— 部分通过

- **测了什么**：model engines；model list；model recommend --task ocr
- **步骤**：执行命令
- **结果**：仅内置 kernuq_pure_go_bert 为 builtin_ready，其余引擎 missing；recommend 给出适配主机的 OCR 模型建议
- **发现的问题 / 未覆盖**：未下载任何本地模型，OCR/STT/TTS 推理未测
- **证据**：[model_engines.txt](./runs/20261215-121601-canary-full-modules/logs/model_engines.txt) · [model_list.txt](./runs/20261215-121601-canary-full-modules/logs/model_list.txt) · [model_recommend.txt](./runs/20261215-121601-canary-full-modules/logs/model_recommend.txt)

### M30 实时数字人、交互世界与 SIP（realtime_avatar_world_and_sip）— 未测

- **测了什么**：无
- **步骤**：—
- **结果**：未执行
- **发现的问题 / 未覆盖**：依赖本地 avatar/媒体引擎（均 missing）或外部服务，本轮未覆盖

### M31 SKILL.md 内化（skill_internalizer）— 部分通过

- **测了什么**：skill export
- **步骤**：kernuq skill export
- **结果**：输出 kernuq-operator SKILL.md
- **发现的问题 / 未覆盖**：internalize / search / acquire 未测
- **证据**：[skill_export.txt](./runs/20261215-121601-canary-full-modules/logs/skill_export.txt)

### M32 联邦搜索与正文提取（hypersearch_and_readability）— 通过

- **测了什么**：search engines；search "golang wazero"；search reader https://example.org/
- **步骤**：执行命令
- **结果**：列出搜索引擎；查询 625ms 返回 5 条结果；reader 正确提取 Example Domain 正文
- **发现的问题 / 未覆盖**：结果与查询相关性一般（首条为 WASI 相关，其余多为 Go 语言泛结果），仅作观察
- **证据**：[search_engines.txt](./runs/20261215-121601-canary-full-modules/logs/search_engines.txt) · [search_query.txt](./runs/20261215-121601-canary-full-modules/logs/search_query.txt) · [search_reader.txt](./runs/20261215-121601-canary-full-modules/logs/search_reader.txt)

### M33 表格 SQL 分析等（security_guard_tabular_olap_and_semcache）— 通过

- **测了什么**：tabular 分析 CSV；聚合 SQL；写操作拦截
- **步骤**：对 3 行 CSV 执行 profile 与 GROUP BY；尝试 DELETE
- **结果**：列类型识别正确；GROUP BY 结果 East=2/15、West=1/20 正确；DELETE 被拒绝（forbidden sql keyword）
- **发现的问题 / 未覆盖**：PII 脱敏与语义缓存未单独测试
- **证据**：[tabular_profile.txt](./runs/20261215-121601-canary-full-modules/logs/tabular_profile.txt) · [tabular_sql.txt](./runs/20261215-121601-canary-full-modules/logs/tabular_sql.txt) · [tabular_write_guard.txt](./runs/20261215-121601-canary-full-modules/logs/tabular_write_guard.txt)

### M34 音频分离、视觉渲染、PDF 与日历（diarization_visual_pdf_and_ecosystem_life）— 未测

- **测了什么**：无
- **步骤**：—
- **结果**：未执行
- **发现的问题 / 未覆盖**：本轮未覆盖

### M35 浏览器 Computer Use 与 helper（browser_computer_use）— 部分通过

- **测了什么**：computer-use status；computer-use ice-servers
- **步骤**：执行命令
- **结果**：status 正常返回；列出 5 个 STUN 与官方 TURN
- **发现的问题 / 未覆盖**：未创建协助链接，未进行实际屏幕/浏览器控制
- **证据**：[cu_status2.txt](./runs/20261215-121601-canary-full-modules/logs/cu_status2.txt) · [cu_ice.txt](./runs/20261215-121601-canary-full-modules/logs/cu_ice.txt)

### M36 客户 360 CRM（customers）— 部分通过

- **测了什么**：customer list；RPC customers.list；界面 #/customers
- **步骤**：执行命令
- **结果**：Total customers: 0，界面正常渲染
- **发现的问题 / 未覆盖**：客户创建、标签、分群、邮件触达未测
- **证据**：[customer_list.txt](./runs/20261215-121601-canary-full-modules/logs/customer_list.txt) · [19-customers.png](./runs/20261215-121601-canary-full-modules/screenshots/routes/19-customers.png)

### M37 商业套餐与 /v1 中继（commercial_plans_and_relay）— 部分通过

- **测了什么**：plan save --dry-run / save / get / list；/v1/models、/v1/chat/completions、/v1/messages
- **步骤**：创建免费套餐 qa-starter 并读取；不带凭据请求 /v1/*
- **结果**：套餐 dry-run、保存、读取、列表均成功，重启后保留；/v1/* 三个端点未带凭据时均返回 401 authentication_error
- **发现的问题 / 未覆盖**：带 API key 的 /v1 中继调用未测（需要创建访问令牌，本轮未创建）；兑换码未测
- **证据**：[plan_dry.txt](./runs/20261215-121601-canary-full-modules/logs/plan_dry.txt) · [plan_save.txt](./runs/20261215-121601-canary-full-modules/logs/plan_save.txt) · [plan_get.txt](./runs/20261215-121601-canary-full-modules/logs/plan_get.txt) · [plan_list2.txt](./runs/20261215-121601-canary-full-modules/logs/plan_list2.txt) · [openai_models.txt](./runs/20261215-121601-canary-full-modules/logs/openai_models.txt) · [openai_chat.txt](./runs/20261215-121601-canary-full-modules/logs/openai_chat.txt) · [anthropic_msg.txt](./runs/20261215-121601-canary-full-modules/logs/anthropic_msg.txt)

### M38 签名自更新与遥测（lifecycle_updates_and_telemetry）— 部分通过

- **测了什么**：upgrade --check；upgrade status；telemetry status / inspect
- **步骤**：执行命令
- **结果**：upgrade --check 提示可升级到 1.0.0-canary.20261215.18.gadc5e98；upgrade status 正常；隔离实例遥测默认开启（canary_default），outbox 记录 0 批
- **发现的问题 / 未覆盖**：未执行升级（不改动安装）。用户实例的 telemetry 为关闭状态，而新建隔离实例按 canary 默认开启，提示新数据目录默认会上报匿名遥测（仅观察）
- **证据**：[cli_upgrade.txt](./runs/20261215-121601-canary-full-modules/logs/cli_upgrade.txt) · [upgrade_status.txt](./runs/20261215-121601-canary-full-modules/logs/upgrade_status.txt) · [telemetry_status.txt](./runs/20261215-121601-canary-full-modules/logs/telemetry_status.txt) · [cli_telemetry.txt](./runs/20261215-121601-canary-full-modules/logs/cli_telemetry.txt)

### M39 内置纯 Go Git（builtin_gitkern）— 通过

- **测了什么**：git init / add / commit / status / diff / branch / checkout / merge / log / worktree list；用系统 git fsck 与 log 交叉验证
- **步骤**：在测试目录建仓并完成两次提交与一次分支合并
- **结果**：全部成功；系统 git fsck 无错误，git log 与 kernuq 输出一致
- **发现的问题 / 未覆盖**：clone/push/PR、vfs:// 仓库未测
- **证据**：[git_init.txt](./runs/20261215-121601-canary-full-modules/logs/git_init.txt) · [git_commit.txt](./runs/20261215-121601-canary-full-modules/logs/git_commit.txt) · [git_merge.txt](./runs/20261215-121601-canary-full-modules/logs/git_merge.txt) · [git_native_fsck.txt](./runs/20261215-121601-canary-full-modules/logs/git_native_fsck.txt) · [git_native_log.txt](./runs/20261215-121601-canary-full-modules/logs/git_native_log.txt)

### M40 三模态编排与 WorkUnit（tri_modal_orchestration_and_workunits）— 部分通过

- **测了什么**：orchestration list / get；RPC orchestration.dry_run；workunits list
- **步骤**：执行命令
- **结果**：列出 4 个内置编排；dry_run 走完 DAG 步骤，但输出为 Lifeline 引导文案（未配置可用模型时的回退）
- **发现的问题 / 未覆盖**：编排真实执行、分配与解析未测
- **证据**：[orch_list_short.txt](./runs/20261215-121601-canary-full-modules/logs/orch_list_short.txt) · [orch_get.txt](./runs/20261215-121601-canary-full-modules/logs/orch_get.txt) · [orch_dryrun_rpc.txt](./runs/20261215-121601-canary-full-modules/logs/orch_dryrun_rpc.txt) · [workunits_list.txt](./runs/20261215-121601-canary-full-modules/logs/workunits_list.txt)

### M41 AI Foundry 与张量端点（autonomous_ai_foundry_and_tensor_mesh）— 部分通过

- **测了什么**：foundry overview / dataset / job / model / benchmark / annotation / tensor list；界面 #/foundry
- **步骤**：执行命令
- **结果**：各列表均为空，命令正常；界面正常渲染
- **发现的问题 / 未覆盖**：标注、数据集、训练任务、基准未创建（部分需要 GPU 或模型）
- **证据**：[foundry_overview.txt](./runs/20261215-121601-canary-full-modules/logs/foundry_overview.txt) · [foundry_dataset.txt](./runs/20261215-121601-canary-full-modules/logs/foundry_dataset.txt) · [foundry_jobs.txt](./runs/20261215-121601-canary-full-modules/logs/foundry_jobs.txt) · [07-console-ai-foundry.png](./runs/20261215-121601-canary-full-modules/screenshots/07-console-ai-foundry.png)

### M42 统一运行环境（compute_environments）— 部分通过

- **测了什么**：kernuq probe；RPC system.probe
- **步骤**：执行命令
- **结果**：正确识别 linux/amd64、8 核、工具链
- **发现的问题 / 未覆盖**：compute:// 环境的创建与管理未单独测试
- **证据**：[cli_probe.txt](./runs/20261215-121601-canary-full-modules/logs/cli_probe.txt)

### M43 things:// 设备影子（补充）（things_devices）— 部分通过

- **测了什么**：things register / get / delete / list / rules
- **步骤**：注册指向 127.0.0.1:9（无服务）的 HTTP 设备，读取后删除
- **结果**：注册、读取、删除成功，删除后列表为空
- **发现的问题 / 未覆盖**：注册结果中 online=true，但端点 127.0.0.1:9 上没有服务，在线状态可能未实际探测（QA-OBS-02）。actuate 未测
- **证据**：[things_reg.txt](./runs/20261215-121601-canary-full-modules/logs/things_reg.txt) · [things_get.txt](./runs/20261215-121601-canary-full-modules/logs/things_get.txt) · [things_del.txt](./runs/20261215-121601-canary-full-modules/logs/things_del.txt)

### M44 控制台界面各页面（补充）（console_ui_routes）— 通过

- **测了什么**：25 个控制台路由：dashboard、analytics、assets、organization、settings、sessions、agents、apps、terminal、whiteboard、orchestrations、capabilities、studio、operations、foundry、wasm、cortex-debugger、sdui-studio、customers、offers、domains、probe、schedules、scripts、conduits；390×844 移动端 dashboard/settings
- **步骤**：Chrome headless 通过 CDP 逐个打开 #/<route>，收集 JS 异常、失败请求、页面文本并截图
- **结果**：25 个路由全部渲染出对应页面标题，0 个 JS 异常，0 个 4xx/5xx 请求；移动端正常显示
- **发现的问题 / 未覆盖**：仅验证页面加载与渲染，未在界面中逐项点击操作；WebOS 窗口会叠加保留先前打开的窗口
- **证据**：[routes.json](./runs/20261215-121601-canary-full-modules/screenshots/routes/routes.json)

### M45 配置导出与校验（补充）（config_export_validate）— 通过

- **测了什么**：export 隔离实例数据库；validate --dry-run 导出结果
- **步骤**：kernuq export --db ...；kernuq validate --config ...
- **结果**：导出成功；校验通过（harnesses=4, formations=1, computes=3, catalog=4）
- **发现的问题 / 未覆盖**：无
- **证据**：[export_check.txt](./runs/20261215-121601-canary-full-modules/logs/export_check.txt) · [validate_export.txt](./runs/20261215-121601-canary-full-modules/logs/validate_export.txt)

### M46 VFS 上传与读取（补充）（vfs_assets）— 通过

- **测了什么**：POST /vfs/upload；GET /vfs/raw；RPC vfs.preview；路径穿越尝试
- **步骤**：上传 note.txt，再读取比对
- **结果**：上传成功；raw 与 preview 返回内容与原文件一致；vfs://local/../../../../etc/passwd 返回 404
- **发现的问题 / 未覆盖**：最初用 multipart 表单上传返回 文件名无效，按前端实现改为查询参数 filename + 原始字节后成功（属调用方式问题）
- **证据**：[vfs_upload2.txt](./runs/20261215-121601-canary-full-modules/logs/vfs_upload2.txt) · [vfs_raw.txt](./runs/20261215-121601-canary-full-modules/logs/vfs_raw.txt)

## 3. 发现的问题

| 编号 | 严重度 | 模块 | 问题 | 说明 | 证据 |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **QA-BUG-01** | 高 | formation_swarm | 内置种子编队 org://formation/ancient-mystery-drama 无法通过校验，也无法运行 | formation run <uri> --validate-only 与实际 run 都返回 ERR_INVALID_ARGUMENT：请确认 script_writer → storyboard_painters 的所有入边采用一致的汇总策略。隔离实例与用户实例 7680 结果相同。该编队中指向 storyboard_painters 的入边只有 script_writer 一条，且带 fan_in.strategy=barrier_all。 | [formation_validate.txt](./runs/20261215-121601-canary-full-modules/logs/formation_validate.txt) · [formation_run.txt](./runs/20261215-121601-canary-full-modules/logs/formation_run.txt) · [formation_validate_live.txt](./runs/20261215-121601-canary-full-modules/logs/formation_validate_live.txt) |
| **QA-BUG-02** | 中 | scheduler_loop | 未配置模型时默认 ACP provider 指向占位路径，对话报错信息难以理解 | 全新实例默认 provider 为 provider://acp/local/claude-code，其 command/workspace 为 /absolute/path/to/... 占位值。POST /cortex/stream 返回 open /absolute/path/to/workspace: no such file or directory，没有提示用户去配置模型。 | [iso_cortex_nomodel.jsonl](./runs/20261215-121601-canary-full-modules/traces/iso_cortex_nomodel.jsonl) |
| **QA-BUG-03** | 中 | storage_sqlite_vec / apps | 部分 CLI 默认连接 127.0.0.1:7680，不跟随实例注册表或 HOME | storage status 的帮助写明默认 --endpoint http://127.0.0.1:7680/rpc；app 命令同样默认 7680。隔离实例监听 7691 且 HOME 不同，直接执行 storage status 得到的是 7680 实例的数据库路径。多实例或非默认端口时容易看错实例，建议与其他命令一样按本地实例注册表匹配，或在输出中标明目标实例。 | [cli_storage.txt](./runs/20261215-121601-canary-full-modules/logs/cli_storage.txt) · [app_help4.txt](./runs/20261215-121601-canary-full-modules/logs/app_help4.txt) |
| **QA-OBS-01** | 低 | sdui_engine | sdui patch 帮助示例中的节点 HostMetrics_CPU 不存在 | 照抄示例报 ERR_NOT_FOUND；dashboard 中实际节点为 HostMetrics_CPUStat。 | [sdui_patch_draft.txt](./runs/20261215-121601-canary-full-modules/logs/sdui_patch_draft.txt) |
| **QA-OBS-02** | 低 | things | things register 对不可达端点返回 online=true | 注册 endpoint http://127.0.0.1:9（无服务监听）后 online 为 true，在线状态可能没有实际探测。 | [things_reg.txt](./runs/20261215-121601-canary-full-modules/logs/things_reg.txt) |
| **QA-OBS-03** | 低 | CLI i18n | 英文 CLI 帮助下部分输出和错误信息为中文 | 例如 doctor 检查项、listen status 说明、formation 校验错误、downloads 参数错误均为中文，与英文帮助混用。 | [cli_doctor.txt](./runs/20261215-121601-canary-full-modules/logs/cli_doctor.txt) · [formation_validate.txt](./runs/20261215-121601-canary-full-modules/logs/formation_validate.txt) |
| **QA-OBS-04** | 低 | lifecycle_updates_and_telemetry | 新建数据目录的 canary 遥测默认开启 | 隔离实例 telemetry 显示 enabled (source=canary_default)；用户实例为关闭（env_disabled）。outbox 记录 0 批。仅观察。 | [telemetry_status.txt](./runs/20261215-121601-canary-full-modules/logs/telemetry_status.txt) |
| **QA-ENV-01** | 环境 | downloads | 下载任务全部以 blocked_address 失败 | 本机 DNS 将公网域名解析到 198.18.0.0/15（出口代理 fake-ip），curl 可访问；下载器判定为 blocked_address。判断为环境因素，需在普通网络复测。 | [dl_list3.txt](./runs/20261215-121601-canary-full-modules/logs/dl_list3.txt) |

本轮只测试、记录，没有修改 kernuq 主仓库，也没有修复任何问题。

## 4. 未覆盖项

- 邮件通道（SMTP/IMAP/POP3）收发与邮件 HITL：没有测试邮箱凭据。
- 支付通道配置、下单与退款：需要真实商户密钥。
- 对外运营模式、集群部署、自动 TLS：未启动 operating 实例。
- 下载成功路径：受本机 DNS fake-ip 影响全部 blocked_address。
- 终端交互输入输出：需要登录后的 WebSocket 连接。
- 员工门户登录后的功能：没有门户账号密码，只确认登录页正常显示。
- 界面逐项点击操作：只验证了 25 个控制台路由的加载与渲染（无头浏览器截图）。
- Flight Debugger 的 testbench / replay / diff / promote / 断点：未测。
- Formation 实际执行与 HITL：种子编队校验失败，无法继续。
- 实时数字人/SIP、音频分离/PDF 渲染/日历：未测。
- 本地 OCR/STT/TTS 模型：未下载模型。
- 带 API key 的 /v1 中继调用、备份恢复、升级：未测。

## 5. 复跑说明

    HOME=/workspace/kernuq/qa/_iso/home kernuq serve --ui --bind 127.0.0.1:7691 \
      --db /workspace/kernuq/qa/_iso/data/kernuq.db --data-dir /workspace/kernuq/qa/_iso/data --node-id knq-qa-iso

之后用 HOME=/workspace/kernuq/qa/_iso/home 执行各项 kernuq 命令；app/storage 等命令需加 --endpoint http://127.0.0.1:7691/rpc。

## 6. 脱敏检查

报告、日志、轨迹和截图中不应包含 API key、私钥、token 或其他秘密。写完后用关键词与 kernuq-qa 的 scripts/verify-qa-redaction.mjs 规则做过扫描。
