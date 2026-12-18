# Kernuq 浏览器全模块黑盒功能测试与前端 UI 视觉优化审计报告（Cortex + 本地 Qwen4）

- **测试时间**: `2026-12-18 23:05` ～ `2026-12-19 00:26 (CST)`
- **测试实例**: `http://192.168.1.23:20261/console` · `http://192.168.1.23:20261/portal` · `http://192.168.1.23:20261/`（节点 `knq-qa-01`，`operating` 运营模式，已部署 13 项内核修复版二进制）
- **Cortex 主力智能供给源**: 本地 **`Qwen4-35B-A3B-UD-Q4_K_XL`**（`provider://llm/local/qwen4-35b-a3b`，1M 上下文窗口，DGX Spark 128G 本地推理）
- **执行方式**: 100% 通过内置真实浏览器操控，在控制台 **Cortex 智能导管（`Kernuq 对话`）** 与门户 **UserAgent / 个人助理 `Ke`** 输入自然语言用例，观察 Qwen4 工具调用、内联 HITL 审批卡确认、输出结果渲染及对应前端模块界面的真实状态变化。
- **总体战绩**: 共执行 **22 个全模块端到端黑盒用例（`BB-01`～`BB-22`）**，**21 项通过 / 1 项失败（通过率 `95.5%`）**；共挖掘出 **12 项黑盒功能 / Cortex+Qwen4 交互问题** 以及 **18 项前端 UI 排版与视觉体验优化项**。

---

## 一、全模块浏览器黑盒测试用例执行总表（`BB-01`～`BB-22`）

| 编号 | 模块域 | 状态 | Cortex / 门户实测操作与本地 Qwen4 表现 | 控制台 / 门户 UI 状态变化核验 |
| :--- | :--- | :---: | :--- | :--- |
| `BB-01` | 系统自省与总览面板 | **PASS** | 输入自然语言自省指令，`Qwen4` 调 4 次工具（35s, 38.0k tok）输出 4 张结构化表格（`operating`、`knq-qa-01`、`0.0.0.0:20261`、`SQLite 3.54.1 + sqlite-vec v0.1.6`、`NVIDIA GB10`）。 | `#/dashboard` 总览版本、监听地址、运行时长与桌面 `Token 电流` 小组件（跳升至 `38.0k tok/min`）完全一致。 |
| `BB-02` | 模型供给源与向量目录 | **PASS** | `Qwen4` 列出 `Qwen4`（当前默认）、`gpt-6.2-sol`、4 个 Gearbox 槽位与 `local-bge-small-zh`（512 维）；期间 `manage_model_pool` 空 `model_id` 报错 1 次后自愈。 | `#/settings -> 智能供给源` 与 `#/ai-infra` 中 `Qwen4` 显示 `当前模型` 徽章，向量与算力槽位状态一致。 |
| `BB-03` | 保险箱（Vault）凭据盲封 | **FAIL** | 输入创建 `Browser-QA-Webhook-Secret` 指令，内联审批卡正确隐藏密钥（`[REDACTED_VAULT_SECRET]`），但点击批准后 `Qwen4` 在 `vault://secrets` / `vault://secret` 与 `api_key` / `api_credential` 间循环猜测 6 次未能完成 `seal`。 | `#/resources -> 平台账号与凭据` 未出现新凭据（仅原有 TikTok 与 Cloudflare 凭据）；点开既有凭据抽屉验证密钥脱敏正常。 |
| `BB-04` | 算力底座、设备与本地模型 | **PASS** | `Qwen4` 准确汇总 2 个算力底座（`local_host`、`cloudflare`）、4 台在线 `Things` 设备（91°C / 阀门正常）与 `llama.cpp CUDA` 保命电状态。 | `#/resources -> 执行层与云沙盒` 展示 2 个底座，`#/ai-infra` 展示本地池与保命电；发现 `Things` 尚无独立前端视图（`#/things` 跳回总览）。 |
| `BB-05` | 运行态 WorkUnits 与遥测电表 | **PASS** | `Qwen4` 查询 58 协程、38 MicroAgent、5 经典任务及当日遥测统计，并严谨说明网关别名回落统计边界。 | `#/agents`（53 工作单元）与 `#/analytics`（今日 `198.5万` tok，`Qwen4` 占 `121.1万` tok）实时递增。 |
| `BB-06` | 经典壳 ⇄ WebOS 桌面双壳切换 | **PASS** | 在 `个人中心 -> 界面偏好` 完成 WebOS → 经典壳 → WebOS 往返切换与多窗口并排开启。 | 双壳状态保持完整，捕获 Cortex 三段容器不等宽、宽表格横向裁切及 WebOS 窗口/Dock 重叠等核心视觉问题。 |
| `BB-07` | 组织架构与员工席位创建 | **PASS** | `Qwen4` 调 `manage_organization`（经 1 次内联审批，0 报错）创建 `org://unit/group_hq/bqa_dept` 与席位 `bqa_chen`。 | `组织与通讯录` 单元数更新为 `13 个单元`（`15 人 · 2 数字员工`），树节点 `浏览器黑盒测试部` 与成员 `前端质检员小陈` 即刻可见。 |
| `BB-08` | RBAC 角色与细粒度资源授权 | **PASS** | `Qwen4` 查询 6 种角色策略并为 `human://group_hq/bqa_dept/bqa_chen` 授予 `Qwen4` 的 `level=use` 权限。 | `#/access` 的 `资源授权` 统计从 `0` 变为 `1`，检索 `qwen4` 准确显示对 `前端质检员小陈` 的 `可调用` 授权行。 |
| `BB-09` | 一句话生成业务线编队与画布 | **PASS** | `Qwen4` 创建并部署 3 节点 `org://formation/bqa-refund-flow`（`退款初审员` → `n_approve` 创始人审批 → `退款通知专员`）。 | `#/sessions?tab=design` 渲染 3 节点与 2 条 `pipe` 有向边，点击各节点右侧属性检查器准确联动。 |
| `BB-10` | 业务线运行、UI 签批与轨迹回放 | **PASS** | `Qwen4` 启动退款流程（`frun_38b7d3f4e6a2`），Stage 1 初审完成后挂起于 Stage 2；在浏览器 `通知与待办` 输入批注并点击 `批准执行`。 | 待办计数递减（`5 -> 4`），Stage 3 自动恢复引用人工批注生成通知并沉淀资产 `ast_frun_38b7d3f4e6a2`，`轨迹回放` 完整展示 9/9 帧与 `KCF 四区块透视`。 |
| `BB-11` | 三态微智能体编排与沙盒试跑 | **PASS** | `Qwen4` 创建对外 API 编排 `bqa-api-guard`（`knq-bqa-guard`，含前置手机号脱敏脚本 + `Qwen4` 直连节点）并自跑 `dry_run`。 | `#/orchestrations` 对外 API 增至 `12`，4 节点画布完整渲染；在 UI 点击交互 `试跑` 输入 `13912345678` 耗时 `2.69s` 成功脱敏返回。 |
| `BB-12` | 智能导管定制与悬浮球预览 | **PASS** | `Qwen4` 创建 `res://conduit/bqa-smart-conduit`（默认算力 `Qwen4`，定制欢迎语与占位提示）并回读全局 3 条作用域绑定。 | `#/conduits` 导管数增至 `11`，皮肤、欢迎语、`<kernuq-conduit>` 嵌入代码及底部实时预览悬浮球全部同步呈现。 |
| `BB-13` | 五元组配额策略与导管挂载 | **PASS** | `Qwen4` 创建 `res://quota/bqa-daily-quota`（3600s 滑动窗 ≤ 50 次拒绝），尝试 `conduit_bind` 碰壁后自动自纠改用 `conduit_save` 完成 `quota_uris` 挂载。 | `#/conduits -> 限额策略` 增至 `3` 条，`bqa-smart-conduit -> 治理绑定` 显示 `已挂载 1` 且复选框选中。 |
| `BB-14` | Webhook 入站路由与邮件通道 | **PASS** | `Qwen4` 调 `manage_channels` 保存并启用 `channel://webhook/ingress/bqa_alert_hook`（Bearer 鉴权 + `target_uri` 指向退款编队）。 | `#/settings -> 驱动与通道` 新增 `浏览器告警Webhook`（`已绑定凭据`、`已启用`），同时检视了 SMTP/IMAP 邮件配置弹窗；发现前端弹窗缺少 `target_uri` 选择器。 |
| `BB-15` | 定时任务、域名绑定与端口网关 | **PASS** | `Qwen4` 列出既有定时任务、域名与 5 个端口，并新建 `0 9 * * *` 定时任务 `每日黑盒健康巡检`。 | `#/schedules` 显示 `每日黑盒健康巡检` 与下次执行时间 `2026/12/19 09:00:00`；`#/domains` 与 `#/scripts -> 端口资源 (5)` 状态完全吻合。 |
| `BB-16` | Harness 转子工坊与工具锻造 | **PASS** | `Qwen4` 锻造 JS 工具 `res://script/bqa-tax-calc` 并创建工作区转子 `harness://biz/bqa-finance-harness@v2` 挂载该工具。 | `#/harnesses` 显示 `浏览器黑盒财务核算转子`（`自建`、`@v2`），提示词视图与 `工具与脚本` 标签页均准确展示 `tool://script/bqa-tax-calc`。 |
| `BB-17` | 内置应用、白板、脚本与 WASM | **PASS** | `Qwen4` 列出 7 个应用、脚本与 WASM 容器，并经内联审批新建 `res://script/bqa-ping-api`。 | `#/apps` 成功启动 `QA 内置协作白板应用` 画布；`#/scripts` 显示 9 个脚本含 `bqa-ping-api`；WASM 页显示 `qa-orch-wasm` (`ABI v2 running`)。 |
| `BB-18` | SDUI 组件工坊与提示词目录 | **PASS** | `Qwen4` 并发自省读取 2 个自定义视图、系统提示词版本与 14 个内置目录。 | `#/sdui-studio` 检视 54 类节点目录、`.node.html` 双栏熔炉 IDE 与版本回滚页；发现系统提示词与目录尚无独立 `#/prompts` 页面。 |
| `BB-19` | VFS 文件资产、Git 仓库与沙箱 | **PASS** | 规避输入框 `@mention` 自动芯片拦截后，`Qwen4` 创建 `bqa-notes` 并写入 `hello.md`（65 B），同时列出 Git 仓库（`feat-1m` 分支）与云沙盒底座。 | `#/assets` 与 `#/resources -> 文件资源` 均可看到并打开 `hello.md` 预览抽屉；发现 `#/git` 尚无独立前端视图。 |
| `BB-20` | 运营商业化（套餐/商品/客户） | **PASS** | `Qwen4` 列出既有套餐、短剧解锁商品与 4 名外部客户，并新建免费套餐 `res://plan/bqa-free-trial`。 | `#/operations -> 套餐与计费` 与 `/portal` 的 `我的 -> 订阅套餐` 同步出现 `浏览器黑盒体验套餐`（`¥0`）。 |
| `BB-21` | AI Foundry 与张量在线推理台 | **PASS** | `Qwen4` 列出 2 个防污染数据集、2 条 DPO 标注产线与张量端点 `provider://tensor/qa-bf007-jepa`。 | `#/foundry` 5 大标签页数据完整，在 UI 张量测试台点击在线推理耗时 `1 ms` 返回 `decision_score: 0.5692`；`#/drama` 跳回总览无独立入口。 |
| `BB-22` | 公开官网 `/` 与门户 `/portal` | **PASS** | 访问 `/` 检视 AI Hub 落地页；进入 `/portal` 用策略锁定的 `Qwen4` 完成对话，检视常驻 L3 个人助理 `Ke`、`我的 / API 密钥` 及门户经典/WebOS 双壳切换。 | `/` 渲染清晰高对比；`/portal` 对话流式响应正常（3621 tok），3 把活跃 `sk-knq-*` 密钥与新套餐实时展示，经典门户壳零遮挡。 |

---

## 二、黑盒测试新发现的功能与 Cortex + Qwen4 交互缺陷（12 项）

### P0 / 高优先级（直接阻断用户操作流或导致任务失败）

1. **`BQA-BUG-01`（`BB-03`）— 本地 Qwen4 调用 `manage_vault_credentials` 在审批后陷入参数枚举猜测死循环未能落库**
   - **现象**: 用户让 Cortex 保存新保险箱凭据并点击批准内联 HITL 卡片后，`Qwen4` 连续 6 轮在 `vault://secrets/*` vs `vault://secret/*`、`credential_kind: "api_key"` vs `"api_credential"` 及 `get_meta`/`list_public` 间反复试探并重复弹审批卡，最终未执行有效 `seal` 落库。
   - **优化建议**: 在 `protocols/catalogs/cortex_tools.yaml` 的 `manage_vault_credentials` 工具 Schema 中显式声明 `action`（含 `seal`）、合法 URI 前缀正则（`^vault://`）及 `credential_kind` 枚举示例，并在工具报错文本中直接提示合法示例格式。
2. **`BQA-BUG-02`（`BB-19`）— Cortex 输入框自动将用户输入的未创建 `vfs://` 目标路径转换为 `@mention` 上下文芯片，提交即前置报错**
   - **现象**: 在 Cortex 输入框键入“请写入文件 `vfs://local/bqa-notes/hello.md`”时，富文本编辑器自动把该 URI 转为绿色资源引用芯片；点击发送后前置资源解析器因文件尚不存在直接判定该轮任务 `失败`（连大模型都未进入）。
   - **优化建议**: 仅当用户显式通过 `@` 弹窗选择既有资源时才生成强校验资源芯片；粘贴/手打含 `vfs://` 的纯文本，或预检发现 URI 不存在时应自动退化为普通提示词文本传给 Cortex，绝不应前置硬阻断新建类需求。
3. **`BQA-BUG-03`（`BB-01` 登录流）— 控制台登录成功后首次跳转偶发 `POST /rpc` 中断冻结在登录页，需手动刷新页面**
   - **现象**: 在 `/console` 提交正确 `founder` 账号密码后，登录 RPC 返回 `200 OK`，紧随其后的初始化 `POST /rpc` 被浏览器取消（`status=0`），密码框被清空但界面停留在登录页，手动刷新后即正常进入已登录桌面；此外未登录态访问 `/console` 会提前发起 `GET /events/sse` 报 `401`。
   - **优化建议**: 登录成功写入 Cookie/Session 后统一执行确定性路由跳转或状态切换，避免未登录态提前挂载 `/events/sse`。
4. **`BQA-BUG-04`（`BB-14` 前后端契约缺口）— 控制台 Webhook 编辑弹窗缺少 `target_uri` 目标路由选择器**
   - **现象**: 内核 `BUG-006` 修复后后端与 Cortex 均已支持为 Webhook 持久化绑定 `target_uri`（如 `org://formation/bqa-refund-flow`），但 `#/settings -> 驱动与通道` 的 Webhook 编辑弹窗只有名称、路径、认证方式与密钥，无法在 UI 查看或选择目标编队/智能体。
   - **优化建议**: 按 `AGENTS.md` Selector-First 规范，在 Webhook 列表卡片展示路由目标徽章，并在编辑弹窗增加 `ResourcePicker`（候选集：已部署 `org://formation/*`、`res://orchestration/*`、`agent://*` 及 `Cortex`）。

### P1 / 中优先级（体验摩擦、冗余审批、监控归因偏差或管理视图缺失）

5. **`BQA-BUG-05`（`BB-13`）— Cortex 工具在 Schema 参数校验前就弹出人工审批卡（无效参数白点一次批准）**
   - **现象**: `Qwen4` 误向 `conduit_bind` 传入非法 `scope_kind: "conduit"` 时，前端先弹出了 HITL 人工审批卡，用户点击「仅批准这一次」后后端才返回参数非法错误。
   - **优化建议**: 在触发 HITL 挂起前先执行无副作用的参数 Schema / 枚举预校验（Preflight Validation），非法参数直接返回给模型自纠，仅合法写操作才打扰人类审批。
6. **`BQA-BUG-06`（`BB-02/04/05`）— 本地 Qwen4 调用 `manage_model_pool` 列举本地模型池时频繁漏传 `model_id` 触发 `ERR_INVALID_ARGUMENT`**
   - **现象**: 跨 3 个独立用例，`Qwen4` 想“查看本地模型列表”时均先调了无 `model_id` 的 `manage_model_pool` 动作，报错 `model_id cannot be empty` 后才改用列表操作，白白多花 1～3 轮推理。
   - **优化建议**: 当 `manage_model_pool` 的 `op` 为空或为只读查询且 `model_id` 为空时，默认降级返回模型池列表概览，或在 Schema 中将 `list` 设为显式枚举首项并标注 `model_id` 仅在 `start/stop/download` 时必填。
7. **`BQA-BUG-07`（`BB-14`）— Cortex 输出盲封脱敏器误伤普通协议词 `Bearer`**
   - **现象**: 当用户输入的新密钥值里恰好包含子串 `bearer`（如 `bqa-bearer-token-2026`）或命中大小写不敏感匹配时，Cortex 回答正文与表格中的正常鉴权协议名 `Bearer` 全部被替换成了 `[REDACTED_TOKEN]`（如 `Authorization: [REDACTED_TOKEN]`）。
   - **优化建议**: `KeyRing.Redact` 仅对完整注册的密钥原文（长度阈值且精确匹配）做替换，避免对通用短词/协议关键字做宽泛正则抹除。
8. **`BQA-BUG-08`（`BB-07`～`BB-21`）— `Kernuq 对话`（Cortex 窗口）缺少「新建话题 / 清空会话」入口且不支持 `Esc` 关闭**
   - **现象**: Cortex 悬浮窗顶栏（`话题：...`）与 `/` 命令菜单均无「新建话题」按钮，长测绘累积几十万 Token 无法在 UI 一键开新帖；按 `Esc` 键也无法收起对话窗（而在 `/portal` 按 `Esc` 关弹出菜单时却会连整个 WebOS `对话` 窗口一起误关掉）。
   - **优化建议**: 在 Cortex 顶栏增加 `+ 新话题` 与历史话题下拉切换器；统一键盘 `Esc` 事件冒泡栈（优先关闭顶层 Popover，无 Popover 时关闭模态浮层，不误关常规桌面窗口）。
9. **`BQA-BUG-09`（`BB-05` & `BB-10`）— 本地 `Qwen4`（`127.0.0.1:11434`）在算力电表与会话回放中被归类为「算力来源：未知 / 未记录」**
   - **现象**: `#/analytics` 将本地 `Qwen4` 计入 `算力来源: 未知`，且 `#/session` 轨迹回放顶栏 `COMPUTE` 显示 `未记录`。
   - **优化建议**: 对 `provider://llm/local/*` 或回环地址（`127.0.0.1` / `localhost`）推理端点自动标注 `supply = "local_host"`（本机算力）。
10. **`BQA-BUG-10`（`BB-04/18/19/21`）— 4 项后端已具备完整能力的模块缺少控制台 GUI 视图（路由静默跳回 `#/dashboard`）**
    - **现象**: 访问 `#/things`（物联网与客户端设备）、`#/prompts`（系统提示词与目录覆盖）、`#/git`（内置 Git 仓库列表）、`#/drama`（短剧媒体工坊）均静默重定向回 `#/dashboard` 总览，而在内核 RPC 与 Cortex 工具中这些模块均有实时数据。
    - **优化建议**: 在「资源中心 / 创造工坊」补齐对应子标签页视图（如在 `#/resources` 增加 `设备 (Things)` 与 `Git 仓库` 标签页，在 `#/sdui-studio` 或 `#/settings` 增加 `提示词与目录` 标签页）。

### P2 / 低优先级（细节一致性）

11. **`BQA-BUG-11`（`BB-10`）— 顶栏铃铛角标数字（`24`）与「通知与待办」抽屉标题（`4 项待你处理`）口径不一致**
    - **优化建议**: 铃铛角标仅展示「待处理（Pending HITL + 未读重要通知）」数量，或在抽屉顶栏明确区分 `待审批 (4) · 未读通知 (20)`。
12. **`BQA-BUG-12`（`BB-10` & `BB-19`）— 交付资产抽屉 `业务线` 元数据为空白，且 Cortex 创建 VFS 子目录写文件时在 `#/assets` 落入 `uploads/` 平铺列表**
    - **优化建议**: `publishFormationAsset` 写入资产记录时回填 `FormationURI` 关联字段，资产详情为空时渲染 `—`；统一 `#/assets` 与 `#/resources -> 文件资源` 的目录层级展示。

---

## 三、前端 UI 排版、信息层级与视觉体验优化清单（18 项）

> 以下所有视觉问题均已在 `1280×800` 标准桌面视口下通过真实浏览器截图复核（实测证据归档于 [`artifacts/browser_blackbox/`](artifacts/browser_blackbox/)）。

### （一）P0 级视觉缺陷：容器错位、表格横向裁切与 WebOS 程序坞遮挡（必改）

1. **`UI-OPT-01` — Cortex 智能导管（`Kernuq 对话`）三段悬浮容器宽度错位 + 左侧悬空刻度线**
   - **实测截图**: [`batch1_cortex_qwen4_geometry.png`](artifacts/browser_blackbox/batch1_cortex_qwen4_geometry.png)
   - **视觉问题**: 顶部标题栏（`~780px`）、中间消息流卡片（仅 `~640–665px`）和底部输入框（`~780px`）渲染成三个宽度不一致的分离悬浮块；且消息卡片左侧半空中悬空漂浮着一列无背景衬底的黑色短横线进度刻度，底部输入框的模型胶囊 `Qwen4-35B-U…` 在右侧仍有大量留白时被过早截断。
   - **优化方案**: 将顶栏、消息滚动区、内联审批卡与底部 Composer 收拢进统一宽度的弹性面板外壳（如 `max-w-[820px] w-full`），统一左右内边距并将左侧时间轴刻度内嵌进消息流侧边槽；放宽底部模型选择胶囊 `max-width` 至 `220px–260px`。

2. **`UI-OPT-02` — Cortex 消息气泡内宽 Markdown 表格横向溢出并直接裁切右侧列**
   - **现象**: 在 `BB-01`、`BB-02`、`BB-08`、`BB-15` 中，`Qwen4` 输出的 4～6 列 Markdown 表格实际宽度达 `850px–1460px`，超出 `~640px` 消息气泡后右侧文字被硬生生切断（如 `GPU: NVIDIA GB10 (...`、`协议` 只剩半个 `协` 字），且无横向滚动条提示。
   - **优化方案**: 为 Markdown 渲染器产出的 `<table>` 外层统一包裹 `<div class="knq-md-table-wrap">`（`max-width: 100%; overflow-x: auto; border-radius: var(--radius-md);`），并对表内长 `code`/URI 胶囊设置 `word-break: break-all; max-width: 240px;`。

3. **`UI-OPT-03` — WebOS 桌面窗口（含最大化状态！）底部被悬浮 Dock 程序坞遮挡关键操作按钮**
   - **实测截图**: [`batch2_formation_replay_dock_overlap.png`](artifacts/browser_blackbox/batch2_formation_replay_dock_overlap.png)
   - **视觉问题**:
     - 默认打开窗口（`算力与电表`、`总览`）既压住右侧桌面体征小组件，又超出 `1280×800` 右边界与底部 Dock；
     - **即使将窗口最大化**，`业务线` DAG 画布底部的缩放工具栏（`− 100% +`、`适应画布`）、右侧节点抽屉底部的 `删除节点` 按钮、会话回放底部的 `工具耗时` 面板、`成员与权限` 的 `新增授权` 按钮、`组件工坊` 与 `AI Foundry` 底部的测试输出框，全部被悬浮在最顶层的 WebOS Dock 挡住！
   - **优化方案**: WebOS 窗口管理器计算最大化高度与默认安全区时必须扣除顶栏与底部 Dock 高度（`max-height: calc(100vh - var(--webos-topbar-h) - var(--webos-dock-safe-h))`），且非全屏默认窗口初始坐标限制在右侧桌面小组件栏左侧安全区内。

4. **`UI-OPT-04` — 审批中心（`通知与待办`）与会话回放（`轨迹回放` / `运行记录` / `成果`）直接裸露未解析的 Markdown 源码，且审批卡重复渲染两次正文**
   - **实测截图**: [`batch2_formation_replay_dock_overlap.png`](artifacts/browser_blackbox/batch2_formation_replay_dock_overlap.png)
   - **视觉问题**:
     - `通知与待办` 中的人工审批卡把 Stage 1 产出的 Markdown 报告**一字不差地上下重复渲染了两遍**（摘要区一遍 + `风险等级 medium` 预览区又一遍），且未经过 Markdown 渲染器（满屏裸露 `###`、`**`、`|---|---|` 甚至把换行压扁成一整坨密文），导致单张卡片高达 `2000px+`，把底部的 `批注` 输入框与 `批准执行` 按钮顶出屏幕之外；
     - `业务线` 的 `运行记录`、`成果` 与 `轨迹回放`（`llm_chunk_final`）同样直接显示裸 Markdown 源码（`# Stage #3`、`**依据链**`、`> **主题**`）。
   - **优化方案**: 接入与 Cortex 一致的富文本 Markdown 渲染组件；在 `通知与待办` 审批卡中去除重复的 `diff_or_preview_markdown` 冗余块，对长报告设置 `max-height: 280px; overflow-y: auto` +「展开全文」，并将底部的 `批注 + 驳回 / 批准执行` 操作栏设为 `position: sticky; bottom: 0` 吸底常驻。

5. **`UI-OPT-05` — 多张核心管理表格超出卡片宽度，右侧操作按钮与指标列被硬裁切**
   - **波及页面**:
     - `#/settings` 单模型直连端点表（宽 `1145px`）：右侧 `编辑 / 删除` 按钮被截掉；
     - `#/agents` WorkUnits 任务表（宽 `1576px`）：`启动时间` 与右侧列被截掉；
     - `#/resources` 凭据表：`测试` 按钮被截掉；
     - `业务线 -> 历史归档`：`AGENT` 列全空占宽，反而把右侧 `TOKEN 入 / 出` 与 `耗时` 挤出屏幕裁切；
     - `#/access`（成员与权限）：创始人行的 `Owner` 角色徽章被窄列挤压截断成 `Own`！
   - **优化方案**: 所有数据表格包裹 `overflow-x: auto` 并将右侧操作列设为 `position: sticky; right: 0` 带柔和阴影；为所有徽章（Badge/Pill）强制加上 `white-space: nowrap; flex-shrink: 0`；折叠或自动收缩全空列（如空白 `AGENT` 列）。

---

### （二）P1 级排版与交互结构优化：分栏效率、导航可读性与信息过载治理

6. **`UI-OPT-06` — `#/conduits`（智能导管配置页）在桌面宽屏下仍将「实时预览」垂直堆叠在长表单最底部**
   - **视觉问题**: 用户修改欢迎语、皮肤或悬浮球图标时，看不见下方的「实时预览」，必须反复大幅上下滚动；且左侧 `导管列表` 过窄，标题超过 7～9 个汉字即被截断。
   - **优化方案**: 在 `>=1180px` 宽屏采用经典三栏工作台布局（左：`240px` 导管列表 | 中：`1fr` 独立滚动配置表单 | 右：`340px` `position: sticky` 实时悬浮球与对话窗预览画布）。

7. **`UI-OPT-07` — `/portal` 对话窗右侧栏「上下文与环境 217」平铺倾泻 217 条 UUID 静态资源路径**
   - **视觉问题**: 右侧栏将 217 个内置应用静态资源 UUID（`043fc4d1-d3a0-...`）逐行展开，把真正重要的 `任务规划与编排` 和 `产出物与变更` 彻底挤出视口。
   - **优化方案**: 对 `vfs://app-assets/*` 等系统级资产默认按目录折叠为 1 行摘要（如 `应用静态资源 (217) [展开]`），默认仅展开当前会话主动挂载的文件与产出物。

8. **`UI-OPT-08` — 经典壳（Classic Shell）顶栏在 `1280px` 宽度下拥挤碰撞，右侧铃铛图标被角标遮挡**
   - **视觉问题**: `1280×800` 经典壳顶栏中，面包屑截断成 `Kernuq / 能力底座… / 资…`，`⌘K` 搜索框占位文字与图标挤压，最右侧 `收件箱` 铃铛被 `24` 数字角标裁切出视口右缘；点击右上角用户头像弹出的菜单在 `800px` 高度下底部 `退出登录` 被裁切。
   - **优化方案**: 在 `<1366px` 下将次要顶栏胶囊（`打开演示沙盘`、`RSS`）收起为紧凑图标，给右侧铃铛按钮预留 `padding-right: 12px; flex-shrink: 0`，并为顶栏下拉菜单添加 `max-height: calc(100vh - 56px); overflow-y: auto`。

9. **`UI-OPT-09` — WebOS 亮色主题下「启动台（Launchpad）」背景遮罩透明度过高，底层窗口文字严重透字干扰**
   - **优化方案**: 提升亮色主题下 Launchpad 遮罩不透明度与模糊半径（如 `background: color-mix(in srgb, var(--bg-canvas) 88%, transparent); backdrop-filter: blur(24px)`）。

10. **`UI-OPT-10` — `#/access -> 资源授权` 左栏仅罗列裸 UUID/URI 且不标注哪些资源已有授权**
    - **优化方案**: 左栏主标题展示资源可读中文名、副标题展示浅色等宽 URI，在已有授权的资源行右侧显示授权人数角标，并增加「仅看已授权」快捷筛选开关。

11. **`UI-OPT-11` — `#/orchestrations`（智能编排画布）默认 `56%` 缩放字号过小，且右上角「试跑 / AI / 全屏」纯图标按钮无文字提示**
    - **优化方案**: 节点数 `<=6` 时将 `fitView` 最小缩放下限提高至 `0.78–0.85`，并为画布高频主操作按钮保留紧凑文字标签（`试跑`、`AI 生成`）。

12. **`UI-OPT-12` — `/portal`「我的」页面向下滚动时左侧套餐卡片被吸顶个人信息栏半截遮挡呈现空白感**
    - **优化方案**: 为吸顶头部下方内容区设置实色背景遮罩与合理的 `scroll-margin-top`，保持并排套餐卡片顶部标题对齐（`align-items: stretch` 内部顶对齐而非底对齐）；同时为 `sk-knq-*` 密钥列设置 `white-space: nowrap` 避免密钥串中途断行。

---

### （三）P2 级国际化（i18n）、品牌一致性与微交互打磨

13. **`UI-OPT-13` — 历史代号 `"Rotor / 转子"` 品牌词残留（高可见度）**
    - **实测截图**: [`batch3_webos_desktop_telemetry.png`](artifacts/browser_blackbox/batch3_webos_desktop_telemetry.png)
    - **出现位置**: (1) `/portal` 启动加载屏显示 `Rotor Shell · 工作台`；(2) WebOS 桌面中央大字显示 `转子已就绪`（建议统一为 `Kernuq 已就绪`）；(3) `个人中心 -> 界面偏好 -> 主题` 说明文案与 `#/sdui-studio` 副标题仍写有 `浏览 60+ 内置 Rotor 原子与布局节点` / `Rotor 设计令牌注入`。

14. **`UI-OPT-14` — 简体中文界面下的多处英文未翻译残留（i18n 漏翻）**
    - **实测截图**: [`batch4_portal_assistant_ke.png`](artifacts/browser_blackbox/batch4_portal_assistant_ke.png)
    - **出现位置**:
      1. `/portal` 常驻个人助理 `Ke` 顶部简介整句英文：`A thoughtful, capable and proactive personal assistant; warm and natural, conclusion first, key points clear.` 及 `L3 Autonomous` 标签；
      2. `/console` 登录页左侧大标题 `Operations admin` 及 3 张特性说明卡片全英文；
      3. `#/settings -> 智能供给源` 中 Gearbox 槽位与 Embedding 描述英文、`#/sdui-studio` 组件卡片描述英文；
      4. `#/access` 中的 `UserHarness` / `User`、`#/conduits` 与 `/portal` 中的 `UserAgent`、`#/assets` 预览侧栏的 `asset_type` / `creator_uri` / `storage_uri` / `lineage_trace_id` 原始字段名。

15. **`UI-OPT-15` — 空白图标按钮与重复顶栏图标**
    - **实测截图**: [`batch2_formation_replay_dock_overlap.png`](artifacts/browser_blackbox/batch2_formation_replay_dock_overlap.png)
    - **出现位置**:
      1. WebOS 顶栏右上角（无论 `/console` 还是 `/portal`）重复渲染了**两个完全相同的插头图标**（`本机文件夹/屏幕桥接...`）；
      2. `#/harnesses`（Harness 转子详情抽屉）右上角关闭按钮旁边的方形按钮、`#/conduits -> 悬浮球图标` 第 4 个单选框（自定义 SVG）内部渲染为空白方块，缺少可见图标或文字颜色令牌。

16. **`UI-OPT-16` — `#/scripts -> 端口资源` 直接将后端内部错误码 `[ERR_CONFLICT]` / `[ERR_IMMUTABLE_RESOURCE]` 暴露在卡片说明文字中**
    - **优化方案**: 将底层 KSP 错误码映射为友好自然语言（如 `受保护：主监听端口运行中不可移除`）。

17. **`UI-OPT-17` — `#/assets` 文件深色缩略图内超大白字标题生硬截断 & `#/apps` 同名应用卡片缺少唯一 ID 副标题**
    - **优化方案**: 资产缩略图改用 `12px` 字号 + `line-clamp: 3` + 充足内边距；`#/apps` 应用卡片补充浅色 `res://app/<id>` 副标题以区分同名测试/多版本应用。

18. **`UI-OPT-18` — 按钮边框层级不一致与 WebOS Dock 悬停放大图标轻微碰撞**
    - **出现位置**: `#/schedules` 行内 `取消` 按钮无边框夹在两个有边框按钮中间；`/portal -> 我的` 顶部 `官网首页` 与 `控制台` 样式不对称；KPI 小卡片 `3 小时前` 折成两行（`3 小时` / `前`）；Dock 图标悬停放大倍率略大导致相邻图标边缘重叠。
    - **优化方案**: 统一行内次级按钮 ghost/outline 尺寸，时间与数字标签加 `white-space: nowrap`，Dock 悬停缩放收敛至 `scale(1.12)` 并联动邻近间距。
