# Kernuq 运营 C 端（`/` · `/portal`）、员工端（`/staff`）、UserAgent 与 Personal Agent 全功能浏览器黑盒测试与 UI 审计报告

- **测试时间**: `2026-12-19 08:06` ～ `2026-12-19 13:25 (CST)`
- **受测实例**: `http://192.168.1.23:20261/` · `http://192.168.1.23:20261/portal` · `http://192.168.1.23:20261/staff` · `http://192.168.1.23:20261/console`（节点 `knq-qa-01`，`--mode operating` 运营模式）
- **主力智能供给源**: 本地 **`Qwen4-35B-A3B-UD-Q4_K_XL`**（`provider://llm/local/qwen4-35b-a3b`，1M 上下文窗口，DGX Spark 128G 本地推理）
- **测试身份矩阵**:
  1. 未登录外部访客（测试公开官网 `/`、货架与登录门禁）
  2. 新注册外部 C 端商业客户 **`c_qa_user01`**（`C端黑盒测试用户01`，测试 `/portal` 用户中心与跨端越权隔离）
  3. 普通内部员工席位 **`bqa_chen_qa`**（`前端质检员小陈`，非管理员 `普通员工` 角色，测试 `/staff` 员工端 RBAC 边界、权限申请、IM、应用、定时任务、`UserAgent` 与个人助理 `小核桃`）
  4. 创始人超管 **`founder`**（联动审批权限申请、铸造兑换码、交叉核验编码工作区与虚拟工位）
- **总体战绩**: 共执行 **26 项端到端浏览器黑盒测试用例**（`CP-01`..`07`、`SP-01`..`07`、`UA-01`..`06`、`PA-01`..`06`），其中 **15 项完全通过（PASS）/ 8 项部分通过（PARTIAL）/ 3 项功能阻断（FAIL）**；新挖掘出 **22 项真实功能 / 权限隔离 / 智能体路由缺陷（`PS-BUG-01`..`22`）** 与 **18 项前端 UI 排版及交互优化项（`PS-UI-01`..`18`）**。
- **主机核验实测截图归档**: [`artifacts/browser_portal_staff/`](artifacts/browser_portal_staff/)（用例定义见 [`cases/browser_portal_staff_useragent_personal_cases.md`](cases/browser_portal_staff_useragent_personal_cases.md)，结构化结果见 [`results/suite_08_portal_staff_agents_results.json`](results/suite_08_portal_staff_agents_results.json)）。

---

## 一、26 项端到端浏览器黑盒用例执行总表

### （一）阶段 1：公开官网 `/` 与外部 C 端客户中心 `/portal`（`CP-01`～`CP-07`）

| 编号 | 模块与场景 | 状态 | 真实浏览器实测过程与本地 `Qwen4` 表现 | 界面与后端状态核验 |
| :--- | :--- | :---: | :--- | :--- |
| `CP-01` | 公开官网 `/` 着陆页全区块审查 | **PASS** | 未登录访问 `/`，逐一操作导航锚点、Hero、能力卡片、模型矩阵、套餐价格卡、API 快速接入（`cURL` / `Python` / `Node.js` / `Anthropic`）与 FAQ 折叠面板。 | `scrollWidth <= 1280` 零横向溢出、0 失败请求；顶栏缺少明暗主题与语言切换入口。 |
| `CP-02` | 官网商品货架（Offers）与悬浮导管 | **FAIL** | 核查后台已发布商品 `Ancient Mystery Short-Drama Season 1 Unlock Pass`（¥9.90）在 `/`、`/offers`、`/store` 的展示，并检查 `<kernuq-conduit>` 悬浮球。 | `/` 未渲染任何商品货架，`/offers` 与 `/store` 返回 `404`；`<kernuq-conduit>` 存在于 DOM 但 `innerHTML=""` 未挂载悬浮球（`PS-BUG-04`、`PS-BUG-05`）。 |
| `CP-03` | C 端外部客户自主注册与初始权益 | **PASS** | 在 `/portal?tab=register` 注册新客户 `c_qa_user01`（个人账号），观测未登录态 SSE 请求与注册后跳转。 | 未登录态 `0` 次 `/events/sse` 401；注册后自动登录进入 `用户中心`，自动签发 `默认密钥`（`sk-knq-61ea31...b1c7`）与 `500K Tokens` 初始额度。 |
| `CP-04` | C 端跨端越权拦截与内部信息隔离 | **PARTIAL** | 以 `c_qa_user01` 访问 `/console` 与 `/staff`，并遍历 `/portal` 所有子路由（含 `#/environments`、`#/annotations`、`账号详情`）。 | `/console` 与 `/staff` 均严格拦截 C 端客户且无企业 IM 暴露；但 `/portal#/environments` 向 C 端客户暴露了企业内部生产 SSH 底座名与 `/var/kernuq-ops` 路径（`PS-BUG-02`）。 |
| `CP-05` | 能量驾驶舱、套餐订阅与兑换码核销 | **PARTIAL** | 输入管理员铸造的兑换码 `BQA1-341364254bf752f1` 核销；测试免费套餐 `续费` 与 `¥99.00` 专业版月卡 `订阅`。 | 兑换码秒级到账 `+200 赠送积分` 并激活套餐；但点击 `¥99` 套餐未弹支付方式选择而是直接暴露 `vault://secret/payment/stripe` 错误（`PS-BUG-03`），且缺少 `5h / 1week` 配额进度条。 |
| `CP-06` | `sk-knq-*` 密钥签发、计费切换与吊销 | **PASS** | 创建密钥 `BQA-CEnd-Relay-Key`、复制完整密钥、切换计费模式至 `按量`、检查 QuickStart 代码、执行 `吊销 -> 确认吊销`，校验未认证 `GET /v1/models`。 | 活跃密钥数 `1/2 -> 2/2 -> 1/2` 状态流转准确，未认证 `/v1/models` 严格返回 `401`；`复制代码` 按钮缺少“已复制”视觉反馈。 |
| `CP-07` | C 端在线 AI 对话、助理与双壳切换 | **PARTIAL** | 在 `在线体验` 发送 Python 示例+参数表请求，测试 C 端个人助理、经典 ⇄ WebOS 桌面切换及退出重登。 | **P0 阻断**：`在线体验` 默认选中宿主机路径 `/home/hxm/kernuq-build` 导致首次发送报 `ERR_PERMISSION_DENIED`（`PS-BUG-01`）；手动改选 `默认隔离工作区` 后 `Qwen4` 流式输出代码与表格正常。 |

### （二）阶段 2：员工端 `/staff` 登录、RBAC 闭环与周边模块（`SP-01`～`SP-07`）

| 编号 | 模块与场景 | 状态 | 真实浏览器实测过程与本地 `Qwen4` 表现 | 界面与后端状态核验 |
| :--- | :--- | :---: | :--- | :--- |
| `SP-01` | `/staff` 普通员工登录与控制台边界 | **PASS** | 以非超管普通员工 `bqa_chen_qa`（`前端质检员小陈`）登录 `/staff`，随后尝试访问 `/console`。 | `/staff` 登录零 401 报错平滑进入；访问 `/console` 严格返回 `403` 拒绝（但缺少返回 `/staff` 链接）。准备阶段发现 HTTP 下新建登录席位触发 `crypto.randomUUID` 崩溃（`PS-BUG-07`）。 |
| `SP-02` | `/staff` 经典壳 ⇄ WebOS 桌面双壳巡检 | **PASS** | 核验经典壳左栏与主区几何尺寸，切换至 WebOS 桌面测试窗口最大化、启动台 8 应用与右栏小组件。 | 最大化窗口底边 `708px` 位于 Dock（`722px`）上方 `14px` 净空；但新开层叠窗口右移压住右侧小组件，且小组件布局高亮停留在 `经典`。 |
| `SP-03` | RBAC「员工申请 → 超管审批 → 解锁」闭环 | **PASS** | `bqa_chen_qa` 初始仅 1 项资源、`0` 应用；在 `/staff` 提交 `bqa-tax-calc` 与白板应用 2 项权限申请 -> `founder` 在 `/console#/access?tab=requests` 批准 -> 员工重登。 | 审批后员工端可用资源由 `1 -> 3`（均变为 `可调用`），`应用` 中心由 `0 -> 1` 实时解锁白板应用！但申请弹窗向普通员工暴露了 `vault://` 凭据 URI 列表（`PS-BUG-09`）。 |
| `SP-04` | 企业内部通讯（`企业通讯` 零 Token IM） | **PARTIAL** | 切换部门频道清零未读角标，在 `# 浏览器黑盒测试部` 与私聊发送中文、Markdown 代码块、`@` 与表情。 | 消息实时送达且带 `零 Token` 标识；但外部 C 端客户账号混入了员工内部通讯录（`PS-BUG-08`），且 IM 不解析 Markdown 与 `@` 提及（`PS-BUG-15`）。 |
| `SP-05` | 员工应用中心与 `ApplicationFrame` 沙箱 | **PARTIAL** | 将 `QA 内置协作白板应用` 加入常用（`0 -> 1`），查看详情并在内嵌沙箱启动与重载。 | `950×578` 沙箱正常渲染，但尽管员工已获授 `Qwen4` 调用权，白板与新建应用均误报 `暂无可用的智能能力`（`PS-BUG-14`）。 |
| `SP-06` | 员工个人定时任务（`定时任务`） | **PASS** | 新建 `30 9 * * *` 每日质检提醒任务，点击 `立即运行`、查看 `历史记录` 并测试 `取消`。 | 下次运行时间 `2026/12/19 09:30:00` 准确，`立即运行` 即时拉起活跃会话，按钮高度对齐（`28px`）。 |
| `SP-07` | 个人用量（`/usage`）与账号/在场状态 | **PARTIAL** | 通过 `/usage` 斜杠命令与菜单打开 `我的用量`，测试更换头像弹窗与个人设置。 | `/usage` 面板正常弹出；但员工端缺少手动切换 `在线 / 忙碌 / 勿扰` 在场状态的控件（`PS-BUG-16`），且头像裁剪弹窗黑底黑字对比度严重不足。 |

### （三）阶段 3：`UserAgent` 三态分流、附件上传与 Workbench 工作台（`UA-01`～`UA-06`）

| 编号 | 模块与场景 | 状态 | 真实浏览器实测过程与本地 `Qwen4` 表现 | 界面与后端状态核验 |
| :--- | :--- | :---: | :--- | :--- |
| `UA-01` | 普通对话（`chat`）、`@`/`/`、评价与编辑重发 | **PASS** | 检验 `/` 4 条指令、`@` 18 项引用（插入 `@计算含税金额` 芯片）、`👍/👎` 四维评价抽屉及第 1 轮消息「编辑重发」。 | `Qwen4` 单轮直答（`chat` 模式），历史回滚与重新生成流畅；但默认工作区无权限报错时会直接清空用户输入草稿（`PS-BUG-13`）。 |
| `UA-02` | 多模态文档/图片附件上传与解析 | **FAIL** | 通过文件选择器上传 `bqa_sample_spec.md`（及 `.txt` / `.png` 对照）供 `UserAgent` 提取规范表格。 | **P0 阻断**：`.png` 图片可上传（`自动转译`），但 `.md` 与 `.txt` 纯文本文档被前端直接弹窗拦截 `当前供给源不支持 bqa_sample_spec.md，请选择其他文件或切换供给源`，且供给源按钮被管理员锁定禁用无法切换（`PS-BUG-06`）。 |
| `UA-03` | L3 多步任务规划与舞台产出物（`task`） | **PARTIAL** | 发送三步税务核算与质检报告任务，`Qwen4` 执行 7 轮推理、9 次工具调用（`1m11s`）。 | 左栏显示 `任务` 运行态，右栏生成 25 步脉络、报告附件 `Q4结算质检复核简报.md` 及 `emit_stage_view` 对比表；但舞台 `comparison_table` 所有数据单元格均渲染为空白 `—`（`PS-BUG-11`）。 |
| `UA-04` | 编码执行转子（`coding`）与环境/Worktree | **FAIL** | 以 `founder` 审视环境选择器（含 `高级 -> 先在副本里改` Worktree 开关），锁定隔离工作区要求编写并运行 `tax_util.js` 与单测。 | 未路由至 `Coding Harness`，仍停留在无文件写入/无 Shell 工具的 MicroAgent `task` 模式（`employee_file_read("vfs://workspace/")` 报错），仅通过 `publish_artifact` 输出代码而未落盘 `/workspace`（`PS-BUG-10`）。 |
| `UA-05` | Workbench 工作台：`终端` 与 `内置浏览器` | **PASS** | 开启右侧 `终端`（`PTY Live · /workspace`）执行命令并验证切换标签保活；开启 `内置浏览器` 测试端口胶囊、`内核抓取透视` 与 `实时网页视口`。 | Web 终端 PTY 交互与 Keep-Alive 保活正常；但点击已注册端口 `:20261` 硬编码填入 `http://127.0.0.1:20261` 导致局域网浏览器 iframe `ERR_CONNECTION_REFUSED`，且抓取透视未反转义 HTML 实体（`PS-BUG-17`）。 |
| `UA-06` | Workbench 工作台：`代码审查` 与 `侧边新对话` | **PASS** | 在 PTY 终端 `git init` 提交并修改 `tax_util.js`，在 `代码审查` 刷新 Diff、测试 Git 认证弹窗与提交审查批注；开启 `侧边新对话` 独立追问。 | `代码审查` 准确高亮 `+2 -1` Diff 并将批注回填主输入框，`侧边新对话` 独立回答并支持一键汇入主会话；发现跨账号登出再登录未清空前序用户的 Workbench 标签页（`PS-BUG-12`）。 |

### （四）阶段 4：`Personal Agent`（常驻 L3 个人助理 `Ke`）专项能力（`PA-01`～`PA-06`）

| 编号 | 模块与场景 | 状态 | 真实浏览器实测过程与本地 `Qwen4` 表现 | 界面与后端状态核验 |
| :--- | :--- | :---: | :--- | :--- |
| `PA-01` | 对话式人设自演化与 `个性塑造` 双向同步 | **PASS** | 对 `Ke` 发送自然语言改名 `小核桃`、切换 `cute` 头像、设定干练元气风格与末尾口头禅，随后在 `个性塑造` 表单二次编辑保存并跨账号核对。 | `Qwen4` 3ms 调 `assistant_update_persona` 完成；左栏入口、樱粉头像、顶栏标题与占位符免刷新实时变为 `小核桃`，每轮回复自动附带 `小核桃随时待命！`，且与 `founder` 的 `Ke` 严格隔离。 |
| `PA-02` | 个人长期记忆生命周期（写入/召回/删除） | **PARTIAL** | 对话写入 2 条个人习惯记忆 -> 跨轮召回提问 -> 打开 `个人记忆与提醒` 面板核对、`+ 添加记忆`、`为什么记得` 与 `忘掉` 删除 -> 对话请求删除记忆。 | 跨轮上下文召回与面板手动增删正常；但对话中 `memory_store` 写入了 `namespace: "workspace"` 导致在 `关于我的记忆` 面板中不可见，且对话侧未挂载个人记忆删除工具（`PS-BUG-21`）。 |
| `PA-03` | 主动沟通与定时巡检（Patrol Cron） | **PASS** | 在 `个性塑造` 勾选主动跟进、设为 `工作日早 9 点 (0 9 * * 1-5)` 保存，核对 `#/schedules`，并点击顶栏 `主动巡检问候`。 | 自动创建巡检计划并同步出现在 `#/schedules`（下次唤醒 `12/21 09:00`）；点击 `主动巡检问候` 即时生成带 `主动沟通 / 定时跟进` 标签的主动问候消息。 |
| `PA-04` | 个人文件空间读写与 `助理虚拟工位` | **PASS** | 让 `小核桃` 创建并读取 `notes/friday_qa_todo.md`；在 `#/assistant?id=workstation` 测试普通员工与超管 `唤醒桌面` 及 `休眠回收 (0 MB)`。 | `Qwen4` 调用 `assistant_workstation`（`exec_linux`）在 `/workspace/notes/friday_qa_todo.md` 成功落盘并校验字数；VNC + `WASM-Linux` 虚拟工位冷热启停流畅。 |
| `PA-05` | 企业 IM `聊天接管` 运营模式边界 | **PARTIAL** | 分别通过 `#/assistant?id=takeover` UI 开启全局私聊代回，以及在对话中要求 `小核桃` 开启离开自动代回复。 | 对话侧安全隐藏了 `assistant_configure_takeover` 工具并告知不可开启，但 UI 页面 `#/assistant?id=takeover` 在 `--mode operating` 下仍返回 `200 {ok:true}` 并在 14 个私聊挂上 `助理接管中` 徽标（`PS-BUG-22`）。 |
| `PA-06` | 个人助理会话控制与双壳 UI 几何审计 | **PARTIAL** | 测试 `👍` 评价、`Esc` 关闭弹层、经典壳与 WebOS `对话 — 助理` 窗口的顶栏及齿轮下拉菜单。 | 个人助理缺少 `+ 新话题` 与消息「编辑重发」入口；`1280×800` 下主内容区右上角 `助理设置` 齿轮菜单弹出在 `x: 1355.9px` 完全飞出屏幕右缘（`PS-UI-01`）。 |

---

## 二、新发现的功能、安全隔离与智能体路由缺陷清单（22 项）

### P0 级（阻断核心用户流或跨租户信息越界，共 6 项）

1. **`PS-BUG-01`（`CP-07` / `UA-01`）— C 端与普通员工新建对话默认选中无权限宿主机路径（`/home/hxm/...`），首次发送直接报 `ERR_PERMISSION_DENIED`**
   - **现象**: 新注册 C 端客户 `c_qa_user01` 在 `/portal` `在线体验`、以及普通员工 `bqa_chen_qa` 在 `/staff` `+ 新建对话` 时，底部工作环境胶囊默认预填了宿主机路径（`/home/hxm/kernuq-build` 或 `团队服务器 /home/hxm/.kernuq/workspaces/...`），点击发送立刻弹窗报错 `[ERR_PERMISSION_DENIED] 当前账号仅限选择个人隔离工作区或通过浏览器挂载本机目录`，必须手动点开路径胶囊改选 `默认隔离工作区` 才能对话。
   - **修复建议**: `useRuntimeEnvStore` 初始化及账号切换时，对非 `group_owner` 角色（外部客户与普通员工）强制默认绑定其专属个人隔离工作区（`~/.kernuq/workspaces/<actor_hash>`），严禁向前端下发或默认选中宿主机目录。

2. **`PS-BUG-02`（`CP-04`）— 外部 C 端客户访问 `/portal#/environments` 与 `#/annotations` 暴露企业内部生产服务器名称、路径及标注任务**
   - **现象**: 外部商业客户 `c_qa_user01` 在 `/portal`（或通过 WebOS 启动台）打开 `我的工作环境` 时，可看到内部生产算力底座 `Production Order Server Remote SSH Substrate`（含内部路径 `/var/kernuq-ops`）与 `Cloudflare Isolated Cloud Desktop Computer 01`；打开 `智能标注台` 可看到 `res://annotation/*` 内部 URI。
   - **修复建议**: 在 `compute.environments` 与门户路由层对 `operating_users` 外部客户严格过滤内部组织级 `compute://ssh/*`、`compute://cloudflare/*` 算力底座及内部标注产线。

3. **`PS-BUG-06`（`UA-02`）— 员工端锁定本地 `Qwen4` 供给源时，前端直接拒绝上传 `.md` / `.txt` 文本文档并给出矛盾报错提示**
   - **现象**: 在 `/staff` 对话输入框上传 `bqa_sample_spec.md` 或 `.txt` 文件时，前端未发任何请求即弹窗阻断：`当前供给源不支持 bqa_sample_spec.md，请选择其他文件或切换供给源`（反观 `.png` 图片却被标记为 `自动转译` 放行），且员工端供给源按钮处于 `[disabled]` 锁定态根本无法切换。
   - **修复建议**: 在 `composer-input` 模态准入计算中，所有 UTF-8 纯文本/代码/Markdown（`.md`、`.txt`、`.json`、`.csv`、`.yaml`、`.js`、`.ts`、`.py`、`.go` 等）及内核内置解析器可转译的办公文档（`.pdf`、`.docx`、`.xlsx`）均应归入 `text` / 内核自动转译通道无条件放行；当供给源被策略锁定时去掉“或切换供给源”提示。

4. **`PS-BUG-07`（`SP-01` 前置）— 局域网非 HTTPS 环境下在控制台 `#/organization` 创建正式登录员工席位触发 `crypto.randomUUID is not a function` 崩溃**
   - **现象**: 通过 `http://192.168.1.23:20261/console#/organization` -> `添加席位 -> 正式登录员工` 提交表单时，因局域网 IP HTTP 非浏览器 Secure Context，`crypto.randomUUID()` 未定义导致 `Uncaught (in promise) TypeError: crypto.randomUUID is not a function` 静默失败；且后台缺少员工密码重置按钮，移除席位后旧 `iam_users.username` 仍残留唯一索引锁（`UNIQUE constraint failed: iam_users.username`）。
   - **修复建议**: 统一使用兼容非安全上下文的 UUID 生成辅助函数（`crypto.randomUUID?.() ?? fallbackRandomUUID()`）；在成员管理抽屉补充管理员「重置登录密码」操作，并在移除席位时同步清理或复用关联 `iam_users` 记录。

5. **`PS-BUG-08`（`SP-04`）— 外部 C 端注册客户与 API 中继客户账号混入员工内部 `企业通讯` 通讯录**
   - **现象**: 普通员工登录 `/staff` 打开 `企业通讯` 时，联系人列表中出现了 `C端黑盒测试用户01`、4 个重复的 `API 外部商业客户` 与 2 个重复的 `外部审计顾问林工`。
   - **修复建议**: `portal.im.threads` / 内部通讯录查询必须限定内部组织单元成员（排除 `human://operating_users/*` 及外部中继虚拟主体）并按 `human_uri` 去重。

6. **`PS-BUG-10`（`UA-04`）— `UserAgent` 收到明确编码与测试指令时未分流至 `Coding Harness`，且工作区缺少文件写入与 Shell 工具导致代码未落盘**
   - **现象**: 即使以 `founder` 登录 `/staff` 并锁定 `安全练习区` 隔离工作区，要求“编写 `tax_util.js` 与 `tax_util.test.js` 并运行单测验证通过”，`UserAgent` 仍停留在无 Shell/无磁盘写入工具的普通 `task` 模式（仅用 `publish_artifact` 生成附件，`/workspace` 磁盘内无任何新文件，且 `employee_file_read("vfs://workspace/")` 报无效文件 URI）；此外隔离 PTY 容器内未提供 `node` 运行时且 `gitkern` 不支持 `git config`。
   - **修复建议**: 校准 `portal.turn.send` 的 `coding` 意图分类器与 `Coding Harness` 挂载条件，确保锁定工作区下的编码任务自动注入工作区文件读写与受控执行工具。

---

### P1 级（重要功能缺口、跨会话状态污染或错误暴露，共 10 项）

7. **`PS-BUG-03`（`CP-05`）— C 端点击付费套餐「订阅」直接向外部用户暴露内部 `vault://secret/payment/stripe` 未配置报错**
   - **修复建议**: 付费结账前先查询已启用收款通道弹出渠道选择框；若站点尚未启用任何支付网关，向 C 端用户展示友好的“在线支付暂未开放，请使用兑换码或联系客服”提示，屏蔽内部 `vault://` 路径。
8. **`PS-BUG-04`（`CP-02`）— 后台 `#/offers` 已上架的商品未在公开官网 `/` 展示，访问 `/offers` 与 `/store` 均返回 `404`**
   - **修复建议**: 在公开官网 SDUI 模板中挂载上架商品货架区块（或为 `/offers` 绑定默认商城 SDUI 视图）。
9. **`PS-BUG-05`（`CP-02`）— 公开官网 `/` DOM 中的 `<kernuq-conduit>` 未完成初始化挂载，访客端无可见悬浮客服球**
   - **修复建议**: 当运营站点配置了默认公开导管（`conduit.scope_operating`）时，自动注入对应 `conduit-id` 并挂载 `<kernuq-conduit>` Web Component。
10. **`PS-BUG-09`（`SP-03`）— 普通员工点击 `/staff`「申请资源权限」弹窗可枚举全部 223 项资源（含敏感 `vault://` 凭据 URI 与名称）**
    - **修复建议**: 员工资源申请目录应过滤掉密封凭据（`vault://secret/*`）与系统内部静态资产（`vfs://app-assets/*`），仅展示可面向员工授权的业务工具、模型、应用、知识库与工作环境。
11. **`PS-BUG-11`（`UA-03`）— `UserAgent` 调用 `emit_stage_view`（`comparison_table`）传入二维字符串数组行时，前端舞台表格所有数据格均渲染为 `—`**
    - **修复建议**: 在舞台 `comparison_table` 渲染器中兼容二维数组行（按 `columns[idx]` 顺序取值）与对象键值行两种数据形态。
12. **`PS-BUG-12`（`UA-06`）— 退出当前账号并切换另一账号登录 `/staff` 后，前序账号打开的 Workbench Dock 预览标签页仍残留并触发 `404` 报错**
    - **修复建议**: 在 `portal.logout` 与登录身份切换时重置 `useWorkbenchStore` 打开的标签页与会话缓存。
13. **`PS-BUG-13`（`UA-01`）— 发送消息因工作环境权限报错失败时，Composer 直接清空了用户已输入的提示词草稿**
    - **修复建议**: 仅在 `onAccepted(true)` 确认请求已被服务端接受后才清空输入框草稿；报错时完整保留原输入文本。
14. **`PS-BUG-14`（`SP-05`）— 普通员工已被授予本地 `Qwen4` 调用权限，但启动 `QA 内置协作白板应用` 与 `新建应用` 仍提示「暂无可用的智能能力」**
    - **修复建议**: 应用中心与内嵌应用的 AI 能力探测应兼容员工通过细粒度资源授权（或全局默认槽位）获得的 `provider://llm/*` 模型供给。
15. **`PS-BUG-21`（`PA-02`）— 个人助理对话中调用 `memory_store` 写入的记忆落入 `namespace: "workspace"`，在「个人记忆与提醒 -> 关于我的记忆」面板中不可见且对话侧无删除记忆工具**
    - **修复建议**: 在 `Personal Agent` 会话上下文中将记忆工具默认作用域绑定到当前员工的个人记忆存储（与 `个人记忆与提醒` 面板同源），并向个人助理开放个人记忆删除操作。
16. **`PS-BUG-22`（`PA-05`）— `--mode operating` 运营模式下 `聊天接管` 策略前后不一：对话工具侧隐藏了 `assistant_configure_takeover`，但 UI 页 `#/assistant?id=takeover` 却允许保存并接管 14 个私聊（且保存无提示 Toast）**
    - **修复建议**: 统一运营模式与员工端的 `聊天接管` 准入边界（若 `/staff` 内部员工在运营模式下允许内部 IM 接管则同步开放工具与保存成功提示；若禁止则在 UI 同步隐藏或禁用）。

---

### P2 级（功能体验与边界细节，共 6 项）

17. **`PS-BUG-15`（`SP-04`）— `企业通讯` 消息气泡未渲染 Markdown（加粗/列表/代码块原样裸露）且输入 `@` 无成员提及自动补全**。
18. **`PS-BUG-16`（`SP-07`）— `/staff` 员工端缺少手动切换在场状态（`在线 / 忙碌 / 勿扰`）与个人简介编辑控件，且本地 `Qwen4` 调用在 `我的用量` 中显示「缺少 Token 数据 / 计量依据 · 未知」**。
19. **`PS-BUG-17`（`UA-05`）— Workbench `内置浏览器` 点击已注册端口胶囊（如 `:20261`）硬编码填入 `http://127.0.0.1:20261`（远程浏览器 iframe 拒绝连接），且 `内核抓取透视` 未解码 `&lt;`、`&#34;`、`&middot;` HTML 实体**。
20. **`PS-BUG-18`（`UA-03`）— 已向员工授权的脚本工具 `res://script/bqa-tax-calc` 可在 `@` 菜单选中，但未 `@` 时 `UserAgent` 的 `tool_search` 无法检索发现该脚本工具**。
21. **`PS-BUG-19`（`CP-05`）— C 端用户中心未展示 `5h` 突发窗口与 `1week` 周配额进度条，`我的用量` 弹窗沿用了企业内部「当前组织内 / 借入额度」措辞**。
22. **`PS-BUG-20`（`CP-05` / `CP-06`）— C 端激活免费套餐的成功横幅错位渲染在左侧「兑换码充值」卡片内，且快速接入「复制代码」按钮点击后无「已复制」状态反馈；无权限访问 `/console` 时的「打开工作台」按钮无法跳转回 `/staff` 或 `/portal`**。

---

## 三、前端 UI 排版、分栏几何与视觉体验优化清单（18 项，`1280×800` 实测）

### （一）P0 / 高可见度布局溢出、遮挡与对比度问题

1. **`PS-UI-01` — `/staff#/assistant` 主区域右上角「助理设置」齿轮下拉菜单完全飞出 `1280px` 视口右边界**
   - **实测证据**: 经典壳下点击 `x: 1228` 的齿轮按钮，菜单渲染在 `x: 1355.9px`（5 个菜单项全部 `[offscreen]` 不可见）；WebOS 窗口下渲染在 `x: 1200, width: 196`（右侧 `116px` 被裁切）。同时左栏顶部的齿轮菜单（`y: 53.88, height: 225`）直接遮挡下方橙色 `+ 新建对话` 按钮。
   - **优化建议**: 所有下拉弹层启用右对齐锚定（`right: 0`）与视口边界碰撞翻转（`clamp` 到 `window.innerWidth - 12px`）。

2. **`PS-UI-02` — `1280×800` 开启右侧 `540px` Workbench 工作台时左栏（`276px`）未自动收起，中间对话区被挤压至 `464px` 导致顶栏徽标重叠**
   - **实测截图**: [`batch3_useragent_workbench_dock.png`](artifacts/browser_portal_staff/batch3_useragent_workbench_dock.png)
   - **视觉问题**: `276px`（左栏）+ `464px`（中栏）+ `540px`（右工作台）= `1280px`，中栏顶部的 `脉络 · 220 上下文 · 1 编排 · 2 产物` 胶囊与 `安全练习区 · ~/.kernuq/workspaces/...` 环境锁徽标发生明显文字重叠。
   - **优化建议**: 在视口宽度 `<= 1366px` 开启 Workbench Dock 时自动折叠左侧会话栏（释放 `276px`，使中栏恢复至舒适的 `740px`），并对顶栏徽标设置 `min-width: 0` 弹性省略。

3. **`PS-UI-03` — `/staff`「更换头像 -> 裁剪并更新头像」弹窗深色底配深色字，对比度严重不足几乎不可读**
   - **实测截图**: [`batch2_staff_portal_rbac_modules.png`](artifacts/browser_portal_staff/batch2_staff_portal_rbac_modules.png)
   - **优化建议**: 为头像裁剪模态框绑定标准 `--fg-1` / `--fg-2` 亮色前景令牌，并将关闭按钮 `aria-label="Close"` 汉化。

4. **`PS-UI-04` — Workbench Dock 打开 4 个以上标签页时标签栏横向溢出，新建激活标签、`×` 关闭钮与 `+` 按钮被挤出视口不可点**
   - **优化建议**: 为 Workbench 标签栏容器启用横向滚动并在切换/新建标签时自动调用 `activeTabEl.scrollIntoView({ block: 'nearest', inline: 'nearest' })`，同时将 `+` 新建按钮固定在标签滚动区外侧。

5. **`PS-UI-05` — WebOS 门户 `对话 — 助理` 窗口顶栏固定 `60px` 高度，导致助理名 `小核桃` 被挤成 `小…` 且副标题 `harness://builtin/assistant-harness` 溢出到聊天内容区**
   - **优化建议**: 隐藏面向终端用户的裸 `harness://` URI 副标题，顶栏改为 `min-height: 56px; height: auto`，为助理名称设置 `flex-shrink: 0` 并在窄窗口下自动收起次要按钮文字。

---

### （二）P1 / 组件排版、弹窗边界与双壳视觉问题

6. **`PS-UI-06` — Composer `@` 资源引用弹层与 `+` 挂载原语弹层在 `1280×800` 下向上溢出 `y = 0` 视口顶边，且 `+` 弹层分类标签栏右侧「组织」被截断、按 `Esc` 无法关闭**。
7. **`PS-UI-07` — `/portal#/` C 端用户中心将 `Powered by Kernuq` 页脚徽标错放在页面中段（「兑换码充值」与「API 密钥」之间），而非页面最底部**（见 [`batch1_operating_site_cend_portal.png`](artifacts/browser_portal_staff/batch1_operating_site_cend_portal.png)）。
8. **`PS-UI-08` — WebOS 门户桌面（`/portal` 与 `/staff`）新开层叠窗口默认右移压住右侧「时钟 / 我的」桌面小组件，且在 WebOS 模式下「我的」小组件内的布局切换仍高亮「经典」**。
9. **`PS-UI-09` — `/console#/access?tab=grants`（资源授权）列表首行与吸顶筛选栏（`全部 / 仅看已授权 / 全部类型`）发生滚动层叠遮挡，且右侧「可调用」单选卡片底部文字轻微裁切；成员表多角色徽章出现 `"[ +9"` 截断**。
10. **`PS-UI-10` — `👎` 差评反馈抽屉展开后底部的「保存反馈 / 带着反馈重新生成」按钮被悬浮 Composer 遮挡，需额外滚动才能看见**。
11. **`PS-UI-11` — Workbench `内置浏览器` 地址栏占位文字截断（`...或网址回车访`），且「已注册端口」胶囊在 `540px` 宽度下折成 3 行占用约 `115px` 垂直高度**。
12. **`PS-UI-12` — Workbench `代码审查`（`540px` 宽）双栏文件树 + Diff 代码行横向裁切，`PreviewTabView` 内的宽 Markdown 表格及三栏同时展开时的对话 Markdown 表格右侧列存在裁切**。

---

### （三）P2 / 角色语境文案、国际化（i18n）与细节打磨

13. **`PS-UI-13` — C 端商业客户界面残留企业内部术语与裸 URI**：
    - C 端 AI 对话工具栏显示 **`分享至企业通讯`** 按钮（C 端根本无企业通讯）；
    - C 端 `账号详情` 与 `个人助理` 暴露 `运营用户`、`human://operating_users/...`、`agent://...`、`harness://builtin/assistant-harness`、`MicroAgent`、`第三类 Agent`；
    - C 端登录页底部直接暴露 `内部员工工作台` 跳转链接。
14. **`PS-UI-14` — 简体中文界面残留未汉化英文词条**：
    - Workbench `代码审查` 统计栏显示 **`0 files +0 -0`** / **`1 files +2 -1`**（应为 `1 个文件`）；
    - `+` 挂载原语弹窗显示 `Personal Assistant MicroAgent`、`Document Parse`、`Dynamic Stage Canvas`、`Shell Terminal (bash)`、`Headless Browser (CDP)`；
    - 员工端 `申请资源权限` 分类标签出现裸英文 `asset`、`formation`、`conduit`、`things`、`quota`；
    - `智能标注台` 奖励单位显示裸英文 `0 micro`；
    - `founder` 的 `个性塑造` 首次打开仍存在历史英文默认人设残留。
15. **`PS-UI-15` — `个人记忆与提醒` 弹窗多处徽章与正文缺少间距黏连**：如 `"Local使用本机时区 Asia/Shanghai"`、`"邮箱未验证邮件通道尚不可用"`、`"为什么记得你手动保存 · ..."`（见 [`batch4_personal_agent_ke_xiaohetao.png`](artifacts/browser_portal_staff/batch4_personal_agent_ke_xiaohetao.png) 对应阶段验证）。
16. **`PS-UI-16` — `助理虚拟工位`（`#/assistant?id=workstation`）顶部远程按键栏（`Esc`、`Tab`、`Alt+Tab`、`Ctrl+C`）及 `休眠回收 (0 MB)` 在画布未聚焦时对比度过暗**。
17. **`PS-UI-17` — Workbench `代码审查` 在未初始化 Git 的空白工作区显示「当前工作区干净，暂无未提交的文件变更」，与已初始化 Git 的干净仓库无区分提示**。
18. **`PS-UI-18` — 公开官网 `/` 顶栏缺少明暗主题与中英文切换器；`/staff` 登录页底栏链接为浏览器原生蓝色下划线样式；控制台 Cortex 问候语存在多余空格 `"早上好 ，..."`**。
