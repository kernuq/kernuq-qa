# Kernuq 五支柱长程智能体引擎（Long-Horizon Agent Harness）架构演进与多智能源实战验收报告

- **验收日期**：2026-12-08
- **主仓架构决策档案**：[`kernuq/.agents/notes/implemented/architecture/2026-12-08-long-horizon-open-loop-tiered-compaction-and-completion-gate.md`](../kernuq/.agents/notes/implemented/architecture/2026-12-08-long-horizon-open-loop-tiered-compaction-and-completion-gate.md)
- **实战验收自动化套件**：[`suites/long_horizon_claude_grade_e2e.py`](./suites/long_horizon_claude_grade_e2e.py)
- **最新全绿留痕批次**：[`runs/20261208-182652-long-horizon-claude-grade`](./runs/20261208-182652-long-horizon-claude-grade/)（软链 [`runs/latest`](./runs/latest/)）
  - 结构化指标摘要：[`summary.json`](./runs/20261208-182652-long-horizon-claude-grade/summary.json)
  - 可视化交互战报：[`report.html`](./runs/20261208-182652-long-horizon-claude-grade/report.html)
  - 脱敏全链路轨迹：[`traces/long-horizon-live-traces.jsonl`](./runs/20261208-182652-long-horizon-claude-grade/traces/long-horizon-live-traces.jsonl)
  - 双壳层截图与 2K AIGC 产物：[`screenshots/`](./runs/20261208-182652-long-horizon-claude-grade/screenshots/) · [`artifacts/lh02-aurora-emblem.png`](./runs/20261208-182652-long-horizon-claude-grade/artifacts/lh02-aurora-emblem.png)

---

## 1. 背景与核心架构命题：为什么单纯放大 `maxCortexToolSteps = 24` 不足以打造顶级 Agent？

在第一阶段针对本机 `7701` 实例聚合源报错的止血优化（`BUG-031` ~ `BUG-035`）后，我们深入对标了 **Claude Code / OpenAI Codex / Antigravity** 等一线自主智能体的底层运行时机制。分析表明：顶级智能体之所以能够一气呵成完成 `40~150+` 步复杂工程任务而“不迷路、不早退、不爆窗、不烧穿成本”，绝非简单把循环上限改成无限循环，而是依赖**循环治理、KV-Cache 上下文生命周期、工作账本完工门禁、子栈帧上下文垃圾回收（Context GC）与多厂商协议容灾**的协同闭环。

旧版 `kernuq` 在这五个维度上存在明确瓶颈：

| 维度 | 改造前旧实现 | 核心症结 | 五支柱新架构方案 |
| :--- | :--- | :--- | :--- |
| **1. 工具循环治理与进展守卫** | 各入口硬编码低上限（Cortex `10->24`、UserAgent `12` 步/`3 min`、`loop.Engine` `16`、Coding `48`）；`step == MaxSteps` 工具后直接退出不合成；`L2/L3` 普通工具报错整轮中断 | 复杂全栈构建在 20+ 步被强行腰斩；末步工具观测被静默吞没；无法识别 `A <-> B` 乒乓死锁 | **开放式软地平线**（Cortex `128`、Coding `160`/`45m`、UserAgent `96`/`30m`、`loop.Engine` `L2/L3` `96`）+ **末步 `tools=nil` 确定性收尾合成** + `L2/L3` 工具错误转结构化观测自愈 + 窗口 `12` 的 **`ProgressGuard` 重复/振荡/连错熔断器** |
| **2. KV-Cache 友好的三层上下文引擎** | `loop.Engine` 沿用早期 `12 KB` 触发摘要、`2 KB` 工具截断、`2 KB` 摘要容量、`400 B` 分页；Cortex 完全无摘要压缩 | 每 3~4 步改写前缀导致上游 **KV-Cache 彻底失效**；`2 KB` 截断导致翻页空耗与早期 URI 失忆 | **Tier 1**：`32 KiB` 内联预算（`18 KiB` Head + VFS 溢出指针 + `10 KiB` Tail）与 `16~32 KiB` 分页；<br>**Tier 2**：`75%` 窗口水位线 + 至少 5 步迟滞冷却，**`<75%` 前缀 100% 不可变**；<br>**Tier 3**：沿 `[assistant(tool_calls), tool...]` **原子边界**切分，保留最近原子组 + 根指令 + `TodoLedger`，生成 `16 KiB` 五段式英文检查点 |
| **3. 工作账本与防早退完工门禁** | 无内置结构化待办原语；模型修完一个局部报错后极易因近因效应（Recency Bias）遗忘后续需求提前输出总结 | 用户交代 7 件事，Agent 做完前 3 件遇到一次报错修好后便直接宣布“已完成” | 全 `L2/L3` 与 Cortex 原生挂载 **`todo_write`（`TodoLedger`）** + **`CheckCompletionGate` 防早退门禁**（存在 `pending`/`in_progress` 时有界拦截早退并注入核验提醒，`blocked` 放行）+ Rotor 双壳层 `.knq-todo-board` 实时进度条 |
| **4. 栈帧级子任务委派与 Context GC** | 仅支持持久化 `spawn_and_run` / `dispatch_formation`，一次性调研需建 `harness://temporary/*` | 临时调研在数据库中遗留垃圾记录，或将几十步中间日志全部塞进父会话撑爆窗口 | 新增内存栈帧级 **`delegate_subtask(goal, role, tier, read_only)`**（默认 `read_only=true` 物理剥离写工具，深度上限 `2`，返回时自动回收子循环原始工具输出，**0 条临时 DB 记录**，Flight Recorder 完整嵌套 `subagent_run` Span） |
| **5. 多厂商工具流协议与 Gearbox 容灾** | `GeminiProvider` 历史工具退化为 `[Invoked tools: ...]` 文本且丢弃 `thoughtSignature`；HTTP 无 `503/EOF` 退避；`provider://llm/auto/*` 运行期丢弃 `FallbackURIs` | Gemini 第 5 步起纯文本伪造工具调用；云端瞬态 `503`/`EOF` 直接断流；主源 `403` 欠费时 Coding Harness 不切后备源 | Gemini 原生 `functionCall` + `thoughtSignature` + `functionResponse`；DeepSeek `reasoning_content` 保真；流前 `429/502/503/504` 与连接池 `EOF` 指数退避重放；**`FailoverChainProvider`** 跨厂商粘性自动容灾链 |

---

## 2. 真实多智能源长程实战验收矩阵（`LH-01` ~ `LH-06` 全绿留痕）

使用 `kernuq-qa/.env.local` 中的真实云端凭据（全程内存态加载、全输出经 `verify-qa-redaction.mjs` 零明文校验），在完全隔离的沙箱端口与数据目录上完成了 6 大高复杂度实战场景验证（[`runs/20261208-182652-long-horizon-claude-grade`](./runs/20261208-182652-long-horizon-claude-grade/)）：

| 场景 ID | 实战任务与测试目标 | 驱动智能源 / 协议 | 关键实测指标 | 结果 |
| :--- | :--- | :--- | :--- | :--- |
| **`LH-01`** | **六大协议与多厂商智能源接入矩阵**：直连原生协议、思考模型多步工具链、聚合供给站自动发现与模态分拣、跨国路由与 Goja ES2020 自定义编解码脚本 | 1. Google Gemini Native (`gemini_generate_content` · `gemini-3.5-flash-lite`)<br>2. DeepSeek R1 (`deepseek-reasoner`)<br>3. APIYI 聚合供给站 (`251` 模型自动发现 + Gearbox)<br>4. OpenRouter (`openai/gpt-4o-mini`)<br>5. SiliconFlow (`Qwen/Qwen2.5-72B-Instruct`)<br>6. Pure-Go ES2020 `custom_script` (`res://script/qa_deepseek_codec`) | **6 / 6 协议全部实测工具调用成功**；`deepseek-reasoner` 多步 `reasoning_content` + `tool_calls` 零 `400`；APIYI 单站自动发现 `251` 模型并分流认知/生图槽位 | **PASS** |
| **`LH-02`** | **单轮超长链路企业级全栈子系统构建（「极光财务运营与风控指挥中心」）**：单轮对话内一次性完成任务规划、3 部门 + 活跃员工开户、自定义 RBAC 角色与 `ui://biz/*` 授权、3 个 JS 脚本自测与 `/x/aurora-kpi` 守护端点挂载、沙箱 ESM SVG 铜色仪表盘发布、双自定义业务 SDUI 大屏 + WebOS 桌面快捷入口演化、2 套岗位 Harness、封面视觉产物、VFS 清单落盘及独立只读子智能体终检 | `provider://llm/auto/flagship-reasoning`<br>（主源 `gpt-4.1` + 额度耗尽时 Gearbox 粘性容灾至 `deepseek-chat`） | 单轮连续完成 **`66` 次工具调用**（`137` 个飞行记录仪 Span、`24` 项权威状态变更、`11` 次 `todo_write` 实时进度推送直至 **`10/10 done`**）；输入 `1,403,626` Tokens 中 **`1,181,824` Tokens 命中上游 KV-Cache（缓存命中率 `84.2%`）**；`/x/aurora-kpi` 实测 `HTTP 200`；生图管线在额度充足轮次实测产出 `5.26 MB` 2K 封面图（[`lh02-aurora-emblem.png`](./runs/20261208-182652-long-horizon-claude-grade/artifacts/lh02-aurora-emblem.png)），在主源配额耗尽轮次自主降级手绘 SVG 并绑定路由零死锁完钻 | **PASS** |
| **`LH-03`** | **`>32 KiB` 大输出 VFS 溢出、注入故障自愈与显式结构化压缩召回**：生成 `38,000` 字节带首尾金丝雀标记的审计账本触发 Tier-1 溢出，调用预置双 Bug 的 `broken_vat_engine` 捕获运行时异常并源码级修复至 `grand_total=325`，再显式调用 `context_compact` 后核验首尾双标记与修复值记忆 | Google Gemini Native (`gemini-3.5-flash-lite` · 原生 `functionCall` + `thoughtSignature` + `functionResponse`) | 单轮 `12` 次工具调用零纯文本伪造；KV-Cache 命中率 **`58.9%`**（`68,331 / 116,093`）；跨越 `>32 KiB` VFS 溢出与五段式 `context_compact` 后 **100% 精确召回**首部 `AURORA-HEAD-8821`、尾部 `AURORA-TAIL-9942` 与修复结果 `325` | **PASS** |
| **`LH-04`** | **内存栈帧级 `delegate_subtask` 三域扇出审计与零数据库污染验证**：父 Cortex 通过 `todo_write` 规划组织/RBAC、SDUI/脚本、供应链/内核三域只读巡检，分派 3 个 `read_only=true` 子智能体独立取证并汇总高管审计表 | DeepSeek V3 (`deepseek-chat`) | 父循环仅用 **`5` 次工具调用**（含 `3` 次 `delegate_subtask`）即完成三域深度核验；子循环中间日志在栈帧返回时 100% Context GC，父会话 KV-Cache 命中率 **`75.2%`**，SQLite `harness://temporary/*` 记录数为 **`0`** | **PASS** |
| **`LH-05`** | **员工门户内置 `harness://builtin/coding-harness` 多文件软件工程排障闭环**：正式员工登录 `/rpc`，面对含 `>3.2 KB` 冗长失败横幅的 Python 计费包（折扣加减颠倒、超额取整截断、`seats==0` 除零崩溃三处缺陷），自主运行 `unittest`、阅读多文件、`fs_edit` 手术刀修复并复跑测试 | `provider://llm/auto/coding`<br>（实测触发 `BUG-045` `FailoverChainProvider` 从 `403` 欠费主源秒级粘性切换至 `deepseek-chat`） | **`13` 次工具调用**（耗时 `21.4s`）一次性定位并修复 `ledger.py` 全部 3 处根因缺陷（未篡改 `test_ledger.py`），宿主机独立复跑 `python3 -m unittest -v` **`5 / 5 OK`** | **PASS** |
| **`LH-06`** | **Headless Playwright 双壳层（Classic + WebOS）视觉核验与 SQLite 飞行记录仪审计**：验证 Classic Omnibar、演化出的 `ui://biz/aurora_finops`（含沙箱 SVG 铜色仪表盘与对象列 `DataTable`）、Cortex 飞行记录仪瀑布流以及 WebOS 桌面窗口同构渲染 | Headless Chromium (`1480×960` · `zh-CN`) + SQLite 直连审计 | 浏览器 `pageerror = 0`、`ViewBoundary` 报错 `= 0`；双壳层 4 张高分屏截图完整呈现 4 列指标卡、沙箱铜色仪表盘与责任中心预算表；SQLite 确认 `temporary_harnesses = 0` 且完整记录 `context_compaction`、`subagent_run`、`cortex_tool`、`llm_step` 全谱系 Span | **PASS** |

---

## 3. 边测边修（Test-and-Fix）真实缺陷清零台账（`BUG-036` ~ `BUG-047`）

在本次真实多智能源高强度压测中，我们坚持“发现一处、根因定位一处、单测固化一处”，共计捕获并彻底修复 **12 项**仅在真实云端多厂商、长步数、配额耗尽及自定义 SDUI 演化场景下才会暴露的深层缺陷（累计台账已达 `BUG-001` ~ `BUG-047`，详见 [`bugfix-ledger/README.md`](./bugfix-ledger/README.md)）：

1. **[`BUG-036`](./bugfix-ledger/BUG-036-gemini-default-model-3-5-flash-lite.md)**（High）：Google Gemini 官方对新密钥退役 `models/gemini-2.5-flash`（返回 `HTTP 404`），将内核与目录的 Gemini 缺省模型升级至 `gemini-3.5-flash-lite`。
2. **[`BUG-037`](./bugfix-ledger/BUG-037-provider-hub-rpc-uri-alias-and-protocol-inference.md)**（Medium）：`provider.hub.upsert` / `discover` / `models.set` 补齐 `uri <-> hub_uri` 参数别名对称性与按 `base_url` 默认协议推断。
3. **[`BUG-038`](./bugfix-ledger/BUG-038-script-port-app-id-snake-case-support.md)**（Medium）：`scripthost`、`portreg` 与 `apphost` 的 `idPattern` 放行 `snake_case` 下划线命名，消除大模型创建 `aurora_burn_calc` 等脚本时的格式报错。
4. **[`BUG-039`](./bugfix-ledger/BUG-039-gemini-native-function-call-and-thought-signature.md)**（**Critical**）：`GeminiProvider` 废除 `[Invoked tools: ...]` 文本拼装，完整实现原生 `functionCall`、`thoughtSignature`（透传至 `kcf.ToolCallSpec`）与 `functionResponse`，彻底根除 Gemini 多步循环中的纯文本工具伪造。
5. **[`BUG-040`](./bugfix-ledger/BUG-040-access-grant-sdui-view-targets-and-subject-kind-aliases.md)**（High）：`accessTargets` 完整纳入 `sdui_view`（支持 `ui://biz/*` 预授权）、`ui_widget` 与 `asset`，并将 `grant_resource` 中的 `human`/`org_unit` 自动归一化至 `member`/`unit`。
6. **[`BUG-041`](./bugfix-ledger/BUG-041-upstream-transient-503-429-exponential-backoff.md)**（Medium-High）：为全部 HTTP 智能源流建立前、聚合站 `/models` 目录发现及签名媒体下载接入 `doRequestWithTransientRetry`（`800ms -> 1800ms -> 3200ms` 指数退避与请求体重放），无感自愈云端瞬态 `HTTP 429/502/503/504` 算力尖峰与 Keep-Alive 连接池 `EOF`。
7. **[`BUG-042`](./bugfix-ledger/BUG-042-vfs-catalog-write-text-uri-and-content-shorthand-normalization.md)**（Medium）：`manage_vfs_and_assets(write_text)` 与 `catalogUpload` 支持从 `uri`/`path` 提取文件名并自动序列化 JSON 对象 `content`，将 VFS 清单写入从 15 次试错降至 1 次即成。
8. **[`BUG-043`](./bugfix-ledger/BUG-043-generate-image-model-ksp-uri-resolution.md)**（High）：`GenerateConsoleImage` 自动识别并剥离 `model` 参数误传的 `provider://aigc/*` KSP URI，防止字面量 URI 透传至上游 `/v1/images/generations` 报 `HTTP 503`。
9. **[`BUG-044`](./bugfix-ledger/BUG-044-sdui-rotor-screen-custom-view-fallback-and-title-backfill.md)**（High）：`SduiRenderer.tsx` 对自定义 `ui://biz/*` 视图使用的 `RotorScreen` 根容器回退渲染 `<SduiPageWidget />` 子树，且 `evolveSDUIView` 自动补齐缺省顶层 `title`。
10. **[`BUG-045`](./bugfix-ledger/BUG-045-gearbox-slot-runtime-failover-chain-provider.md)**（**Critical**）：`ResolveConsoleProviderURI` 为 `provider://llm/auto/*` 语义槽位返回 `FailoverChainProvider`，当首选上游在运行中遭遇 `HTTP 402/403 insufficient_user_quota` 欠费或 `5xx` 故障时，自动重算目标窗口预算并粘性切换至健康后备源。
11. **[`BUG-046`](./bugfix-ledger/BUG-046-compaction-hysteresis-8k-tool-output-and-rotorlayout-sdui.md)**（High）：为 `75%` 高水位上下文压缩引入低水位字节预算与 5 步迟滞冷却窗口锁死 Prefix KV-Cache；将 64K+ 模型默认单步输出上限放宽至 `8192` Tokens 防大体积 SDUI JSON 参数截断；并在 `SduiRenderer.tsx` 补齐 `RotorLayout` 与 `RotorPart(PageHeader)` 分支。
12. **[`BUG-047`](./bugfix-ledger/BUG-047-sdui-datatable-object-columns-and-inline-statcard-props.md)**（High）：修复 SDUI `StandardDataTable` 对行业通用的对象型列定义 `columns: [{key, label}]` 渲染抛异常触发 `<ViewBoundary>` 的问题，并补齐 `StatCard` 内联 `value/label/foot`、`Grid` `cols-N` 列数推断及 `CustomWidgetMount` `props.custom_widget_uri` 兼容。

---

## 4. 视觉快照与产物索引（`runs/20261208-182652-long-horizon-claude-grade/`）

1. [`screenshots/01-classic-shell-cortex-long-horizon.png`](./runs/20261208-182652-long-horizon-claude-grade/screenshots/01-classic-shell-cortex-long-horizon.png) — **Classic Shell · Cortex Omnibar 长程三域子智能体扇出审计报告与状态胶囊**
2. [`screenshots/02-evolved-aurora-finops-sdui.png`](./runs/20261208-182652-long-horizon-claude-grade/screenshots/02-evolved-aurora-finops-sdui.png) — **Classic Shell · 单轮 66 步演化生成的 `ui://biz/aurora_finops` 指挥大屏（4 列 KPI 卡 + 沙箱铜色 SVG 风险仪表盘 `AURORA RISK GAUGE` + 对象列责任中心预算表 + 风控告警横幅）**
3. [`screenshots/03-cortex-flight-recorder-long-horizon.png`](./runs/20261208-182652-long-horizon-claude-grade/screenshots/03-cortex-flight-recorder-long-horizon.png) — **Cortex 全链路黑匣子与产线试车台（完整呈现 `1.4M tok · 137 spans` 全栈构建轮次、`118.3k tok` Gemini 溢出压缩轮次及 `75%` 缓存命中三域扇出轮次的因果拓扑瀑布流）**
4. [`screenshots/04-webos-desktop-shell-parity.png`](./runs/20261208-182652-long-horizon-claude-grade/screenshots/04-webos-desktop-shell-parity.png) — **WebOS Desktop Shell · 窗口化同构渲染 `ui://biz/aurora_finops` 及右侧桌面实时算力体征小组件**
5. [`artifacts/lh02-aurora-emblem.png`](./runs/20261208-182652-long-horizon-claude-grade/artifacts/lh02-aurora-emblem.png) — **Cortex 在 `LH-02` 长程构建中调用 `generate_image` 真实产出的 2K 工业铜金风格指挥中心徽章封面图（`5.26 MB`）**

---

## 5. 一键复跑与门禁核验命令

```bash
# 1. 运行多智能源五支柱长程智能体 E2E 实战套件（自动从 kernuq-qa/.env.local 内存加载凭据并全链路脱敏）
/Users/payhon/.venv/3.12/bin/python /Users/payhon/project/kernuq-qa/suites/long_horizon_claude_grade_e2e.py

# 2. 执行 kernuq-qa 仓库零明文密钥脱敏门禁审计
node /Users/payhon/project/kernuq-qa/scripts/verify-qa-redaction.mjs
```
