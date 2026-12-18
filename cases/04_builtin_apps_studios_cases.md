# 测试套件 04：内置应用、创作工坊与 AI 铸造厂全链路验证 (`suite_04_builtin_apps_studios`)

本套件覆盖 Kernuq 全部**内置应用（App Studio / App Delivery / App AI / 进程型托管应用）**、**内置白板画布（Whiteboard + 媒体 + 智能导管 AI 生成）**、**纯 Go Office 四件套（`.docx/.xlsx/.pptx/.pdf` 合成、公式计算与二进制解析 + `/v1/ocr`）**、**Tabular / OLAP 内存 SQL 分析引擎**、**短剧与多阶段分镜制作工坊（Drama Studio & Vertical Slice）**、**组件工坊 SDUI 2.0 与对话舞台 Stagecraft**，以及 **AI Foundry 主动学习标注（含蜜罐反作弊）、防污染数据集与评测铸造厂**，交替使用本地 `Qwen4-35B-A3B-UD-Q4_K_XL` 与云端 `gpt-6.2-sol`。

| 用例编号 | 覆盖模块 | 运行模型 | 测试场景 | 预期结果与判定标准 |
| :--- | :--- | :--- | :--- | :--- |
| `SC04-01` | `apps_scripts_ports` (`app.*`) | Kernel | App Studio 模板构建、送审、源码核验、审批上架、Lease 会话激活、文档乐观锁存储与媒体资产读写 | `app.prepare` -> `app.build(template="whiteboard")` -> `review.request` -> `review.get` -> `approve` -> `launch` -> `GET /apps/:id/:lease/` 激活租约 -> `documents.save/get` -> `assets.upload/read` 全链路无错 |
| `SC04-02` | `apps_scripts_ports` (`app.ai.*`) | `Qwen4` ⇄ `gpt-6.2-sol` 交替 | 一句话 AI 生成单页应用 + 受管 AI 能力槽位绑定 + 应用内双步 HMAC 确认 AI 生成 | `app.ai_capability.save` 注册双模型能力槽位；使用本地 `Qwen4` 执行 `app.build` 生成定制 Web 应用；绑定槽位后执行 `app.ai.submit`（第 1 步返回 `confirmation_required`，篡改提示词被拒，原词带 `confirmation` 第 2 步完成真实推理） |
| `SC04-03` | `apps_scripts_ports` (`process`) | Kernel | 进程型 Python 内置后端应用托管、自动拉起与安全反向代理 | `app.save` 保存 `runtime="python3"` (`server.py`) 应用，审批并启动 Lease 后通过 `/apps/:id/:lease/api/ping` 经 Kernuq 沙箱反向代理返回后端 JSON |
| `SC04-04` | `whiteboard` | `Qwen4` & `gpt-6.2-sol` | 白板画布 CRUD、Agent 卡片写入、多媒体上传读取与双模型导管驱动的 AI 卡片生成 | `whiteboard.save` 建板 -> `whiteboard.agent(op="add_card")` -> `POST/GET /whiteboard/media` 上传拉取 PNG -> 交替使用 `Qwen4` 与 `gpt-6.2-sol` 导管调用 `whiteboard.ai.submit(kind="text")` 生成结构化白板内容 |
| `SC04-05` | `office` / `local_ai_and_binary_parsers` | `Qwen4` (Local) | 纯 Go Office 四件套 (`.docx`/`.xlsx`/`.pptx`/`.pdf`) Agent 生成、二进制解析、`POST /v1/ocr` 与 `vfs.preview` | 驱动 Cortex/Agent 调用 `office_generate` 生成真实 `.docx`、带公式 `.xlsx`、多页 `.pptx` 与中英文 `.pdf`；全部通过 `system.parsers.inspect`、`POST /v1/ocr`（带鉴权）及 `vfs.preview` 结构化提取校验 |
| `SC04-06` | `tabular` (`olap`) | Kernel | 纯 Go Tabular/OLAP 内存 SQL 聚合引擎（CSV + XLSX 多维分析与写操作注入拦截） | 对 CSV 与 `.xlsx` 执行 `GROUP BY` 聚合 SQL 返回精确统计行；传入 `DROP TABLE` / `INSERT` 等非只读语句被安全拦截 |
| `SC04-07` | `console.drama` / `formation` | `gpt-6.2-sol` & Scripted | 短剧制作工坊 6 阶段编队装配 (`console.drama.create_team`) 与确定性分镜垂直切片 (`formation.run_demo_slice`) | 成功装配 6 阶段短剧编队并查询列表；运行 `formation.run_demo_slice` 全链路产出分镜交付物 |
| `SC04-08` | `sdui_engine` | Kernel | 组件工坊 SDUI 2.0 节点自省、自定义 URC 模板、视图演进、AST 补丁、修订 Diff、回滚与 ROM 重置 | `sdui.list_nodes/inspect_node` -> `save_node_template` -> `render_preview` -> `evolve_view` v1/v2 -> `diff_revisions` -> `rollback_view` -> `reset_to_rom` 全部校验通过 |
| `SC04-09` | `sdui_engine` (`chat.ui.*`) | Kernel | 对话界面舞台编排 Stagecraft（`stage -> trial -> publish -> rollback -> reset` 强制试运行门禁） | 验证未经 `trial` 直接 `publish` 被拦截；完成 `stage -> trial -> publish` 后 `portal.chat.ui.view` 生效，最后安全 `reset` 恢复 |
| `SC04-10` | `autonomous_ai_foundry` | Kernel | AI Foundry 主动学习标注（含蜜罐识别作弊者）、数据集防污染切分、零拷贝对象票据、Benchmark 评测与 `/v1/feedback` | 创建带蜜罐的 DPO 标注活动并灌入预标样本 -> 作弊账号踩中 2 个蜜罐被降信誉拦截 -> 正常账号认领提交 -> 物化数据集预览切分 -> 对象预签名上传下载 -> Benchmark 运行 -> `/v1/feedback` 落库 |
