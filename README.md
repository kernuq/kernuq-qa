# Kernuq QA — 真实 Token 驱动 Cortex 自举自测总战报与回归证据库

本仓库（同级独立证据仓 `kernuq-qa`）专门归档 `../kernuq/e2e/cortex-selftest/` 在真实大模型 Token 驱动下生成的全链路飞行记录仪轨迹（`traces/*.jsonl`）、双壳层双主题高分屏截图画廊（`screenshots/*.png`）、自包含可视化战报（`report.html` / `summary.json`）以及边测边修缺陷台账（[bugfix-ledger/README.md](./bugfix-ledger/README.md)）。

## 1. 全阶段里程碑总览（100% 全绿闭环）

| 阶段 | 最新全绿运行批次 | 核心验证范围 | 通过指标 | 冷重启 / 灾备恢复 | 战报与证据入口 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Phase 1**<br>合规双擎供电 + 13 类 KSP 全原语 | [`runs/20261207-030654-phase1`](./runs/20261207-030654-phase1/) | **Preflight**（`OfficialTLSGuard`、DeepSeek OpenAI、Gemini Native、Anthropic `/v1/messages`、Goja `custom_script`、本机 `agy acp`）+ **战役 1**（内置全部 13 类 URI 创建/自省/调用/批次逆向回滚） | Preflight **6 / 6 PASS**<br>战役 1 **17 / 17 PASS**<br>`CLI == MCP == RPC` 对称通过 | **PASS**（冷重启持久化零丢失） | [report.html](./runs/20261207-030654-phase1/report.html) · [summary.json](./runs/20261207-030654-phase1/summary.json) |
| **Phase 2**<br>MicroAgent L3 + UserAgent + 智能导管 + 产线自愈 | [`runs/20261207-041231-phase2`](./runs/20261207-041231-phase2/) | **战役 2**（L0-L3 编排、`persona_switch`、`context_compact`、并发子智能体与会话分叉）+ **战役 3**（员工账号、自动分流与数字分身）+ **战役 4**（四级导管级联、KHLP 药丸、5 元组限流 429 与平滑降级）+ **战役 5**（嵌套 Formation、死环拦截、HITL 门禁强杀守护进程恢复与双分录零和审计） | 战役 2 **3 / 3 PASS**<br>战役 3 **3 / 3 PASS**<br>战役 4 **3 / 3 PASS**<br>战役 5 **2 / 2 PASS**<br>合计 **11 / 11 PASS** | **PASS**（`awaiting_hitl` 期间强杀进程重启恢复，无重复扣费/重放） | [report.html](./runs/20261207-041231-phase2/report.html) · [summary.json](./runs/20261207-041231-phase2/summary.json) |
| **Phase 3**<br>三级 RBAC 红队对抗 + Playwright 14 屏与 VLM 视觉质检 | [`runs/20261207-043943-phase3`](./runs/20261207-043943-phase3/) | **战役 6**（集团/子公司/员工三级 RBAC、自定义角色与前缀授权回收、跨租户 IDOR 严格 `404`、提示词注入提权拦截、SVG XSS 清洗）+ **战役 7**（真实生成 Office 四件套 `.docx`/`.xlsx`/`.pptx`/`.pdf`、动态交互舞台、L3 成果卡、双壳层双主题 14 屏快照与 Gemini VLM 多模态质检） | 战役 6 **3 / 3 PASS**<br>战役 7 **3 / 3 PASS**<br>Playwright **14 / 14 PASS**<br>Gemini VLM **6 / 6 PASS** | **PASS** | [report.html](./runs/20261207-043943-phase3/report.html) · [summary.json](./runs/20261207-043943-phase3/summary.json) · [screenshots/](./runs/20261207-043943-phase3/screenshots/) |
| **Phase 4**<br>边测边修总账、Agent Note 转正与全仓门禁 | 全局收官 | 35 项真实内核与前端缺陷闭环归档、开源主仓 Agent Note 转正、全量单测竞态门禁与零明文密钥脱敏审计 | **35 项缺陷 100% 闭环**<br>**全门禁 0 违规** | — | [边测边修总台账 (`BUG-001` ~ `BUG-035`)](./bugfix-ledger/README.md) |
| **战役 8**<br>接口驱动基础组件图鉴 + 全栈多语言（`en` / `zh-CN`）浏览器实测 | [`runs/20261207-181853-foundation-components`](./runs/20261207-181853-foundation-components/) | 通过 `/rpc` 与 `/portal/rpc` 动态创建、热修补、发布与回滚 **90 类 SDUI / Rotor / URC 四层同构基础组件**（原子布局、图表拓扑、零原生 `<select>` 表单、Shadow 微前端 + OffscreenCanvas + PyScript 多运行时、组件工坊、`Mobile*` 原语、`<RotorVncCanvas />` L3 虚拟工位），并实测 `KERNUQ_LANG=en` CLI + `X-Kernuq-Locale: en` RPC + `en-US` 浏览器零中文硬编码残留 | API 与多语言用例 **10 / 10 PASS**<br>Playwright 浏览器快照 **16 / 16 PASS**<br>覆盖组件 **90 类** | **PASS**（`sdui.rollback_view` 秒级回滚） | [report.html](./runs/20261207-181853-foundation-components/report.html) · [summary.json](./runs/20261207-181853-foundation-components/summary.json) · [screenshots/](./runs/20261207-181853-foundation-components/screenshots/) |
| **能力引用演示台 (Batch 1)**<br>[`demo/`](./demo/) WASM-Linux 与多模 VNC 交互门户 | [`runs/20261208-103732-demo-wasm-linux`](./runs/20261208-103732-demo-wasm-linux/) | 零构建依赖 Rotor Web 引用演示门户（`./demo/start-demo.sh`），直连真实运行中 `kernuq` 实例交互演示全部 **5 种 WASM-Linux 与虚拟工位模式**（`wasm_linux_only` 纯 POSIX 终端/极客剧本/FHS 编辑器、Mode 3B 外骨骼 Chrome RFB `003.008` VNC + `@e1` 语义点击 + 跨界 CSV 下载分析 + QR HITL 接力、Mode 3A Alpine Xvnc Fail-Closed 探测、Tier 2 `/_knq_wasm/vm_host.html` 同源算力舱与零上传边缘 DevBox、Auto 矩阵与多租户席位隔离） | 浏览器实测 **5 / 5 PASS**<br>快照 **6 / 6 PASS** | **PASS** | [demo/README.md](./demo/README.md) · [report.html](./runs/20261208-103732-demo-wasm-linux/report.html) · [screenshots/](./runs/20261208-103732-demo-wasm-linux/screenshots/) |
| **聚合智能源专项优化**<br>`7701` 实例取证、多轮工具加固与 AIGC 生图闭环 | [`runs/20261208-145500-cortex-7701-stability-and-aigc`](./runs/20261208-145500-cortex-7701-stability-and-aigc/) | 基于 `7701` 真实聚合源（252 模型）对话轨迹闭环修复 `BUG-031` ~ `BUG-035`：KCF `FitContext` 原子工具配对与根指令锚定、空文本 `tool_calls` `null` 序列化与 1 基索引兼容、四层统一 `provider.get` 与 `< 4.5 KiB` 目录投影、同组织同源 Vault 盲继承、24 步循环与跨 LLM 自动容错、`generate_image` + Seedream 2K 自适应生图与 Rotor 内联预览卡 | 真机场景 **4 / 4 PASS**<br>工具错误率 **0.0%**<br>真实 2K 生图 **3 / 3 PASS** | **PASS** | [专项测试与改进报告](./CORTEX-7701-QA-AND-OPTIMIZATION-REPORT.md) · [report.html](./runs/20261208-145500-cortex-7701-stability-and-aigc/report.html) · [summary.json](./runs/20261208-145500-cortex-7701-stability-and-aigc/summary.json) |
| **五支柱长程智能体引擎**<br>对标 Claude 级多源长链路完钻与 KV-Cache 压缩实战 | [`runs/20261208-182652-long-horizon-claude-grade`](./runs/20261208-182652-long-horizon-claude-grade/) | 落地开放式软地平线与 `ProgressGuard` 振荡熔断、三层 KV-Cache 友好上下文引擎（`32 KiB` 首尾溢出 + `75%` 迟滞触发 + 五段式原子压缩）、`todo_write` 防早退完工门禁 + Rotor 清单进度看板、内存栈帧级 `delegate_subtask`（0 DB 污染 Context GC）及 Gearbox `FailoverChainProvider` 跨厂商粘性容灾；使用 `.env.local` 六类真实链路闭环修复 `BUG-036` ~ `BUG-047` | 长程场景 **6 / 6 PASS**<br>单轮最高 **66 次工具 10/10 完钻**<br>KV-Cache 命中率 **84.2%**<br>Coding Harness **5 / 5 单测 PASS** | **PASS**（主源 `403` 欠费秒级切换后备源） | [长程架构与验收报告](./LONG-HORIZON-AGENT-ARCHITECTURE-AND-QA-REPORT.md) · [report.html](./runs/20261208-182652-long-horizon-claude-grade/report.html) · [summary.json](./runs/20261208-182652-long-horizon-claude-grade/summary.json) · [总台账 (`BUG-001` ~ `BUG-047`)](./bugfix-ledger/README.md) |
| **通讯通道基础设施与邮件 HITL**<br>真实 QQ 邮箱四协议矩阵 + 外部员工编队邮件审批闭环 | [`runs/20261210-110211-comms-email-channel-hitl`](./runs/20261210-110211-comms-email-channel-hitl/) | 独立隔离实例连接真实腾讯 QQ 邮箱（`qa-primary@qq.example.com` 与别名 `qa-alias@qq.example.com`，全覆盖 `SMTP 465 SSL`、`SMTP 587 STARTTLS`、`IMAP 993 SSL`、`POP3 995 SSL`）与真 Token `deepseek-chat`：验证双向收发闭环、`IMAP <-> POP3` 跨协议 Message-ID 零重复切换、Cortex 单轮 **11 步 0 报错**自动配邮 + 创建外部员工联系席位 + 虚拟工位 + 业务编队 HITL 启动、外部员工真实邮件回复（防伪拦截 / 预算变更 `AWAITING_RECONFIRM -> CONFIRM` 二次确认 / 驳回阻断 / `choice` 单选 / `form_input` 表单）、MCP 角色守卫及 Customer 360 双向邮件与 RFC 8058 一键退订；闭环修复 `BUG-048` ~ `BUG-053` | 通讯与 HITL 场景 **7 / 7 PASS**<br>Cortex 工具错误率 **0.0% (11/11)**<br>SQLite / 轨迹零密钥残留 **100% PASS** | **PASS**（`awaiting_hitl` 期间终止守护进程重启后收到外部邮件自动唤醒续跑产出 `ast_*`） | [通讯通道与邮件 HITL 实测报告](./COMMS-EMAIL-CHANNEL-AND-HITL-QA-REPORT.md) · [report.html](./runs/20261210-110211-comms-email-channel-hitl/report.html) · [summary.json](./runs/20261210-110211-comms-email-channel-hitl/summary.json) · [总台账 (`BUG-001` ~ `BUG-053`)](./bugfix-ledger/README.md) |

| **DGX Spark 双模型交替全模块实测**<br>本地 `Qwen4-35B` 1M ⇄ 云端 `gpt-6.2-sol` 覆盖全部 42 子模块 | [`runs/20261218-172400-dgx-spark-dual-model-42-modules`](./runs/20261218-172400-dgx-spark-dual-model-42-modules/) | 在 `192.168.1.23`（DGX Spark 128G）隔离运营实例 `knq-qa-01` 上交替运行本地 1M `Qwen4` 与 `gpt-6.2-sol`，跑通五大套件 **67 个端到端场景**：**Suite 01** 智能导管 5 格式多模态/配额降级/异构视觉桥接/外部 SDK、**Suite 02** 编排暴露 OpenAI & Anthropic 对外 API/WASM/Goja 微服务/OAuth2/L7 域名、**Suite 03** 一句话建业务线 (`/new-team` & 自然语言投产)/四级组织树/三级 RBAC/全拓扑工作流 (`pipe`/`condition_expr`/菱形并发/`fan_out`/`delegate`/`return_to` + 魔法链接/`nested_formation`/进程重启恢复)、**Suite 04** 内置应用与五大工坊 + AI Foundry、**Suite 05** 剩余全部内核子模块；深度定位归档 `BUG-054` ~ `BUG-066`（对应批次 `BUG-001` ~ `BUG-013`） | 五大套件 **67 / 67 PASS (100%)**<br>内核子模块 **42 / 42 覆盖 (100%)**<br>协议手册 **39 / 39 校验**<br>新发现缺陷 **13 项** | **PASS**（`human_seat` 挂起期间真实重启 `knq-qa-01` 守护进程后签批唤醒续跑完结） | [全量 42 模块双模型总报告](./DGX-SPARK-DUAL-MODEL-FULL-42-MODULES-QA-REPORT.md) · [summary.json](./runs/20261218-172400-dgx-spark-dual-model-42-modules/summary.json) · [缺陷索引 (`BUG-001`~`013`)](./bugs/BUG_INDEX.md) · [总台账 (`BUG-054`~`066`)](./bugfix-ledger/README.md) |
| **控制台 Cortex + 本地 Qwen4 浏览器全模块黑盒与 UI 审计**<br>22 项控制台全模块黑盒用例 + 30 项修复闭环 | [`artifacts/browser_blackbox`](./artifacts/browser_blackbox/) | 100% 浏览器操控在控制台 Cortex（本地 `Qwen4` 驱动）执行 `BB-01`~`BB-22` 全模块黑盒验证，挖掘并全量修复 `BQA-BUG-01`~`12` 与 `UI-OPT-01`~`18`（30 / 30 在线复测通过） | 控制台黑盒 **22 项覆盖**<br>修复复测 **30 / 30 PASS** | — | [控制台黑盒与 UI 审计报告](./BROWSER-CORTEX-QWEN4-BLACKBOX-AND-UI-AUDIT-REPORT.md) · [用例集](./cases/browser_cortex_qwen4_blackbox_cases.md) · [结果 JSON](./results/suite_07_browser_blackbox_results.json) |
| **运营 C 端 + 员工端 `/staff` + UserAgent + Personal Agent 专项黑盒与 UI 审计**<br>四重真实角色视角覆盖门户与双类个人智能体 | [`artifacts/browser_portal_staff`](./artifacts/browser_portal_staff/) | 以未登录访客、外部新注册 C 端客户（`c_qa_user01`）、普通员工（`bqa_chen_qa`）与超管四重身份，在浏览器完整测试公开官网 `/`、C 端 `/portal`（注册/隔离/兑换码/API Key/对话）、员工端 `/staff`（登录/RBAC 申请审批闭环/企业 IM/应用/定时任务/用量）、`UserAgent` 三态分流 + Workbench 四大工作台面板，以及 `Personal Agent`（对话改名 `小核桃`/长期记忆/主动巡检/虚拟工位/聊天接管边界） | 门户与智能体用例 **26 项全覆盖**<br>新发现功能/隔离缺陷 **22 项**<br>UI 视觉优化项 **18 项** | — | [门户与个人智能体审计报告](./BROWSER-PORTAL-STAFF-USERAGENT-PERSONAL-AGENT-AUDIT-REPORT.md) · [用例集](./cases/browser_portal_staff_useragent_personal_cases.md) · [结果 JSON](./results/suite_08_portal_staff_agents_results.json) |

## 2. 战役 7 视觉快照矩阵索引（`runs/20261207-043943-phase3/screenshots/`）

1. `01-console-live-webos-dark.png` — Live Console · WebOS 桌面壳层（`1440×900` · Dark + Gemini VLM 审计通过）
2. `02-console-live-webos-light.png` — Live Console · WebOS 桌面壳层（`1440×900` · Light 对比度 + Gemini VLM 审计通过）
3. `03-console-live-classic-dark.png` — Live Console · Classic 经典壳层（Rail + Topbar + Omnibar Dock）
4. `04-console-mobile-390x844-light.png` — 窄屏移动端自适应回退（`390×844` · 零横向滚动溢出）
5. `05-portal-live-home-conduit.png` — Live Portal · 员工工作台首页（智能导管皮肤 + `SessionEnvBar`）
6. `06-portal-live-session-cards.png` — Live Portal · 实时交互舞台（`LiveStageRenderer`）+ 交付物卡（`ArtifactMetaCard`）+ 轮次评价栏 + Gemini VLM 审计通过
7. `07-portal-live-artifact-dialog.png` — Live Portal · 点击 `.docx` 交付卡展开右侧 `WorkbenchDock` 原生渲染 `OfficeDocumentViewer` + Gemini VLM 审计通过
8. `08-portal-live-task-orchestration.png` — Live Portal · L3 任务编排看板（`TaskOrchestrationBoard`）与终态数据成果卡（`TaskDeliverableCard`）
9. `09-portal-live-resident-assistant.png` — Live Portal · 常驻个人数字分身工作台（`CuteBotAvatar` + 定时巡检 + 代答规则）
10. `10-console-live-office-preview.png` — Live Console · 资源抽屉原生 OOXML 四件套预览器与 `@[name](vfs://...)` 引用胶囊
11. `11-card-cortex-debugger.png` — Console · Cortex 飞行记录仪与产线试车台（拓扑瀑布流 + A/B Diff + Gemini VLM 审计通过）
12. `12-card-conduit-studio.png` — Console · 智能导管工作台（四级作用域级联 + SVG 悬浮球实时预览 + Gemini VLM 审计通过）
13. `13-card-offers-commerce.png` — Console · 商品与商业履行卡片矩阵（`Offers`）
14. `14-card-rbac-access.png` — Console · 三级作用域 RBAC 角色矩阵与前缀授权视图

## 3. 战役 8 基础组件与全栈多语言浏览器快照矩阵（`runs/20261207-181853-foundation-components/screenshots/`）

1. `01-fc01-atomic-layout-classic-dark.png` — `FC-01` 12 类原子与布局组件（`Page`/`Grid`/`SplitPane`/`Tabs`/`StatCard`/`ProgressBar`/`Badge`/`ResourceChip`/`AlertBanner` + 打开右侧 `Drawer`）
2. `02-fc01-atomic-layout-webos-light.png` — `FC-01` WebOS 桌面窗口 × Light 主题同构渲染对比度校验
3. `03-fc02-urc-isomorphic-nodes.png` — `FC-02` SDUI 2.0 四层同构 `.node.html` 节点（ROM `atomic/*` + 接口注册 Layer-2 `biz/qa-telemetry-tile`）
4. `04-fc03-data-telemetry-audit.png` — `FC-03` 数据表格、实时时序图、KCF 拓扑图、组织树、VFS 资产树与审计时间线
5. `05-fc04-forms-hitl-cards.png` — `FC-04` 低摩擦 Rotor `SchemaForm`（`0` 原生 `<select>` 门禁）与 KIEP `ApprovalCard`/`ChoiceCard`/`FileDropzone`
6. `06-fc05-multiruntime-widgets.png` — `FC-05` 多运行时自定义微件同屏挂载（Shadow DOM Micro-FE + Worker OffscreenCanvas + PyScript）
7. `07-fc05-component-studio.png` — `FC-05` 控制台组件工坊（`#/sdui-studio`）图鉴与点击节点展开在线 Props/SSR 调试抽屉
8. `08-fc06-stagecraft-patched-live.png` — `FC-06` `sdui.patch_node` 隔离草稿 → `sdui.publish_draft` 发布生效（并校验 `sdui.rollback_view` 秒级回滚）
9. `09-fc07-agent-bus-widgets.png` — `FC-07` Agent 观测组件（`LogStreamTerminal`/`KcfBlockInspector`/`TrajectoryTimelinePlayer`/`RemoteDesktopViewport`）
10. `10-fc07-console-wasm-sandboxes.png` — `FC-07` 控制台 WASM-Linux 与 L3 VNC 虚拟工位管理台（`#/wasm`）
11. `11-fc07-portal-vnc-classic.png` — `FC-07` 员工端 `<RotorVncCanvas />`（Classic 壳层 + 浏览器端触发 `uname -a` WASM-POSIX 执行）
12. `12-fc07-portal-vnc-webos.png` — `FC-07` 员工端 `<RotorVncCanvas />`（WebOS 桌面窗口双壳层对齐）
13. `13-fc08-mobile-pwa-390x844.png` — `FC-08` `390×844` 移动端原生 PWA 8 大原语（`MobileAppShell`/`MobileNavStack`/`MobileTabScaffold`/`MobileListGroup`/`MobileSwipeRow`/`MobileBottomSheet`/`MobileComposerDock`/`MobileFAB`）
14. `14-fc09-site-urc-nodes.png` — `FC-09` 门户官网同构节点集（`site/hero`、`site/feature-grid`、`site/model-matrix`、`site/pricing`、`site/api-docs`、`site/faq`、`site/footer`）
15. `15-fc10-console-en-studio.png` — `FC-10` 英文语言环境（`en-US`）控制台组件工坊全英文零中文残留渲染校验
16. `16-fc10-portal-en-workstation.png` — `FC-10` 英文语言环境（`en-US`）员工端 L3 助理虚拟工位全英文零中文残留渲染校验

## 4. 复跑命令速查

在 `../kernuq` 主仓或本仓根目录下即可一键按阶段或全量复跑：

```bash
# 独立一键运行战役 8（浏览器 + JSON-RPC 基础组件与全栈多语言 E2E 套件，无需外部大模型 API Key）
./scripts/run-foundation-components-qa.sh

# 或在 ../kernuq 主仓运行特定阶段（1 | 2 | 3 | 4 | components | all）
go run ./e2e/cortex-selftest/cmd/selftest --repo . --qa-dir ../kernuq-qa --phase 1
go run ./e2e/cortex-selftest/cmd/selftest --repo . --qa-dir ../kernuq-qa --phase 2
go run ./e2e/cortex-selftest/cmd/selftest --repo . --qa-dir ../kernuq-qa --phase 3
go run ./e2e/cortex-selftest/cmd/selftest --repo . --qa-dir ../kernuq-qa --phase components

# 执行产物脱敏红线门禁校验
node ../kernuq-qa/scripts/verify-qa-redaction.mjs

# 在 DGX Spark (192.168.1.23) 隔离 QA 实例上复跑双模型交替全量 42 模块五大套件
python3 -u ./scripts/suite_01_conduit_multimodal.py
python3 -u ./scripts/suite_02_external_api_orchestration.py
python3 -u ./scripts/suite_03_bizline_org_workflow.py
python3 -u ./scripts/suite_04_builtin_apps_studios.py
python3 -u ./scripts/suite_05_all_kernel_submodules.py
```
