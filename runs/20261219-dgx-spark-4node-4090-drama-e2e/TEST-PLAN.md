# DGX Spark 四节点 + RTX 4090 全栈本地多模态短剧创作黑盒 E2E 测试计划

- **批次编号（Run ID）**：`20261219-dgx-spark-4node-4090-drama-e2e`
- **被测分支与基线提交**：`dev-film`（起始提交 `f15f14dc3f`）
- **测试方法**：浏览器全黑盒 UI 交互测试 + 真实本地 GPU 多模态推理 + 边测边修（Subagent 修复 → 重编部署 → 浏览器回归验证）

---

## 1. 集群拓扑与全栈本地模型配置矩阵

| 节点角色 | 主机别名 / 架构 | 硬件规格 | 控制面入口 | 本地大脑（LLM） | 本地多模态与专项分工 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **DGX Spark A** | `spark-a` (`aitopatom-db04`)<br>`linux/arm64` | NVIDIA GB10 (128GB UMA)<br>200G RoCE × 4 | 公网 `443` (`spark=a`) / `:20261`<br>内网 `:21768` & W30 `:21971` | `Qwen4-35B-A3B-UD-Q4_K_XL`<br>(`llama-server` 1M ctx) | **主控节点 A / 独立创作站 1**：Diffusers `z-image-turbo-diffusers` 文生图、`wan2.2-ti2v-5b` & `wan2.2-s2v-14b` 生视频、`qwen3-vl-8b-instruct` 审片、`qwen3-tts/asr/forcedaligner` 语音、`bge-small-zh-v1.5` 向量 + 联动 4090 H3 视频网关 |
| **DGX Spark B** | `spark-b` (`aitopatom-88b2`)<br>`linux/arm64` | NVIDIA GB10 (128GB UMA)<br>200G RoCE × 4 | 公网 `443` (`spark=b`) / `:20262`<br>内网 `:21768` | `Qwen4-35B-A3B-UD-Q4_K_XL`<br>(`llama-server` 1M ctx) | **辅节点 B / 制片协作者**：同构全套本地多模态模型池，参与 Spark A 主辅 Fleet 纳管与 Spark 拓扑协同 |
| **DGX Spark C** | `spark-c` (`aitopatom-8b3a`)<br>`linux/arm64` | NVIDIA GB10 (128GB UMA)<br>200G RoCE × 4 | 公网 `443` (`spark=c`) / `:20263`<br>内网 `:21768` | `Qwen4-35B-A3B-UD-Q4_K_XL`<br>(`llama-server` 1M ctx) | **辅节点 C / 算力分担站**：同构全套本地多模态模型池，参与主辅 Fleet 纳管与多节点调度验证 |
| **DGX Spark D** | `spark-d` (`aitopatom-8abc`)<br>`linux/arm64` | NVIDIA GB10 (128GB UMA)<br>200G RoCE × 4 | 公网 `443` (`spark=d`) / `:20264`<br>内网 `:21768` | `Qwen4-35B-A3B-UD-Q4_K_XL`<br>(`llama-server` 1M ctx) | **独立创作站 2 / 第二主节点**：同构全套本地多模态模型池 + 联动 4090 H3 视频网关，与 Spark A 并行承担不同短剧创作任务 |
| **RTX 4090 (48G)** | `render4090` (`hxm-AHX59`)<br>`linux/amd64` | RTX 4090 48GB VRAM | 内网 `:21973` / H3 `:18440` / 视频网关 `:17865` | 由主控节点调度 | **专职独立生视频渲染服务器**：常驻 `MiniMax-H3` (`minimax-h3-ref2va` 4-step Turbo / `minimax-h3-fl2va` 8-step Turbo 音画同生) 及 `wan2.2-ti2v-5b` / `wan2.2-i2v-a14b` 视频生成 |

---

## 2. 完备黑盒测试套件与验收标准（T0 – T5）

### T0 · 四节点统一入口、本地 Qwen4 大脑与多模态网关基线验收
- **T0.1 公网 `443` 四工作站切换与登录**：浏览器打开统一选择页，验证 A / B / C / D 四个工作站切换、会话隔离与仪表盘正常加载，控制台无未捕获 JS 异常或失败 RPC。
- **T0.2 四节点本地 Qwen4-35B 大脑与全能多模态网关探针**：在浏览器「模型与提供商 / AI 基础设施」检查 Spark A–D 均已激活本地 `Qwen4-35B-A3B-UD-Q4_K_XL`（1,048,576 上下文）及本地多模态短剧网关，实测对话响应正常。
- **T0.3 本地多模态模型池就绪检查**：浏览器进入「AI 基础设施 → 多模态模型」，验证 `bge-small-zh-v1.5`、`z-image-turbo-diffusers`、`wan2.2-ti2v-5b`、`wan2.2-s2v-14b` 及 `diffusers` CUDA 运行时绑定在 Spark A–D 全部显示已就绪，并在 UI 抽屉内实测向量/生图/生视频试跑。

### T1 · 多机主辅纳管（Fleet & Spark Topology）与 Spark A / Spark D 双主并行调度
- **T1.1 一主多辅节点纳管（Spark A 主控 → Spark B / Spark C / 4090 辅节点）**：开启 Spark A 内网 mTLS 监听，将辅节点纳管入集群，在浏览器「AI 基础设施 → 本地推理中心 → 节点舰队 & Spark 拓扑」黑盒检查在线节点列表、GPU/内存实时采样、环形/直连拓扑校验结果。
- **T1.2 Spark A 与 Spark D 独立并行任务 + 共享 4090 专职生视频**：在 Spark A 与 Spark D 浏览器控制台中分别安排不同题材的短剧生产与画布素材生成任务，验证两台主站同时调用各自本机 Qwen4 大脑 + Z-Image 生图，并排队调用 4090 独立生视频服务器完成 MP4 交付，互不覆盖、无锁死。

### T2 · Cortex Agent 短剧团队编排与真实本地多模态成片生产（浏览器黑盒）
- **T2.1 Cortex 自然语言建队编排**：在浏览器 Cortex 对话面板输入建队指令（“为我搭建一个短剧创作团队，编排编剧、分镜生图、配音、视频生成和剪辑交付的业务流水线”），验证 Cortex 识别意图并创建绑定本地多模态网关的原生短剧剧组（`showrunner` + `audio_mode=native`）。
- **T2.2 Cortex 驱动端到端本地多模态短剧生成**：在 Spark A 与 Spark D 浏览器 Cortex 对话框分别下达短剧创作指令（如 1–2 集 × 10 秒科幻/悬疑短剧），全流程验证：
  1. 本机 `Qwen4-35B` 自动生成剧本圣经（Bible）、人物设定与分镜脚本；
  2. 本机 `z-image-turbo-diffusers` 真实渲染主角 `S1`、对手 `S2`、关键道具 `prop`、场景 `location` 四张高清定妆参考图；
  3. **RTX 4090 (48G)** 独立生视频节点接收参考图与台词分镜，通过 `minimax-h3-ref2va` / `fl2va` 渲染出带角色口型对白、9:16 竖屏 `1080×1920` 字幕合成的真实有声 MP4 短剧成片；
  4. 浏览器对话流原位展示进度与最终短剧视频卡片，点击播放、下载及刷新页面后会话资产不丢失；后台以 `ffprobe` 校验视频流（`1080×1920`, `24fps`）与音频流（`48000 Hz`, 真实非静音语音能量）。
- **T2.3 短剧独立应用（Drama Studio）手动审阅门禁（Hold / Approve / Resume）**：在浏览器短剧团队与运行管理界面测试手动审阅模式（`review_mode=manual`）、检查点暂停、批准继续与状态刷新。

### T3 · 短剧工坊工作台（`StudioWork`）与沉浸式空间片场（`CinemaStudioWorkspace`）深度黑盒测试
- **T3.1 短剧工作台 7 大子视图全量交互**：在浏览器打开「短剧工坊（`short-drama-studio`）」，逐一黑盒测试：
  - **工单队列（Work）**：新建项目、新建制作需求工单、指派成员、状态流转与复制深链；
  - **造型与声线档案（Profiles）**：创建演员（`studio.actor`）、角色外观（`studio.appearance`）、声线档案并校验槽位完整性与年龄推导；
  - **媒体素材库（Library）**：将本机 Z-Image 生成的角色/场景 PNG、Qwen3-TTS 合成的对白 WAV、4090 生成的镜头 MP4 真实上传入库，验证在线预览、SHA-256 摘要、修订版本升级与批准采用；
  - **前期筹备（Prep）、导演板（Board）、剧组动态（Company）与镜头溯源（Trace）**：创建/检查筹备项、导演板分镜检查与溯源查询。
- **T3.2 沉浸式空间片场画布（`SpatialCanvasView`）**：
  - 点击“载入教程示例《夜班》”，验证 12 场次卡（30:00 预算）、4 幕泳道、`03-01`…`03-08` 镜头卡、`scene_breakdown` 连线与粗剪时间线完整生成；
  - 点击顶栏分集选择器“新建分集（`E02`）”，选择竖屏 `9:16 (1080×1920, 24fps)` 起步模板，测试新建场次卡（`B`）、新建泳道（`L`）并拖动泳道带动内部卡片移动；
  - 打开左侧**剧组磁吸工具箱**，把真实入库的角色定妆照、场景图、道具、配音轨吸附到复合镜头卡多值/单值槽位，验证撤销（`⌘Z`）、连线属性编辑、空间图钉评论与“AI 再加工（转化为工坊需求 `need.create`）”。
- **T3.3 空间智能导管（`res://conduit/cinema-spatial`）编排与 AI 拍摄版本（`shoot_take`）**：
  - 在画布打开空间智能导管，输入镜头创作提示词，分别测试 `plan_only` / `draft_shots` / `rough_cut` 停止门禁，验证画布自动新增复合镜头卡、自动生成 3D 舞台与粗剪并实时刷新修订号；
  - 选中单个镜头卡点击 **“AI 拍摄”**（`shoot_take`），验证生成就绪的 3D 预演拍摄版本（`takes`）、弹出版本播放器预览、点击“采用版本”与“进剪辑精修”联动跳转剪辑台。
- **T3.4 3D 导演台（`DirectorStageView`）与有理帧非线编（`RotorCutNleView`）**：
  - 按 `2` 或顶栏切入 **3D 导演台**：切换构图预设（全景/双人/过肩/特写）、调整演员朝向与姿态、拖动顶视雷达摄影机打关键帧、验证 180° 越轴警告与 9:16 安全框、执行“保存草稿”与“烘焙预演”；
  - 按 `3` 或顶栏切入 **剪辑台**：执行“自动组装粗剪”、测试片段移动/修剪/分割、验证锁定对白轨防误删免疫、在标尺选中帧区间唤起智能导管输出**四档局部返修提案**、执行“保存修订”与“画面锁定（只读保护）”。

### T4 · 短剧业务线任务与多智能体剧组编队（Business Lines & Formations）
- **T4.1 预置古风悬疑短剧剧组编队（`org://formation/ancient-mystery-drama`）与四个专有 Harness**：在浏览器「编排与剧组 / 业务线」查看并校验总导演（`chief-director`）、编剧（`script-writer`）、分镜画师（`storyboard-painter`）、后期合成（`remote-vfx-finisher`）配置。
- **T4.2 创建并运行短剧业务线任务（Business Line Run）**：在浏览器使用选择器表单（Selector-First）新建一条短剧创作业务线并派发真实任务，由本地 Qwen4 大脑驱动执行，在浏览器查看运行轨迹（Line Runs）、步骤状态与产出文档/素材。

### T5 · 双壳一致性（Classic / WebOS Desktop）、双语（zh-CN / en）与异常鲁棒性
- **T5.1 Classic 壳与 WebOS 桌面壳双壳切换**：在 WebOS 桌面模式下从 Dock / Spotlight 打开短剧工坊与空间片场，验证全屏 Portal 挂载、退出返回窗口与窄屏抽屉布局无溢出。
- **T5.2 中英双语热切换**：切换 `简体中文` 与 `English`，检查新增本地推理中心、短剧工坊、空间片场画布与智能导管界面无裸 i18n Key、无中英混杂硬编码。

---

## 3. 边测边修（Bugfix-Driven Loop）与质量红线
1. 每发现一处前端交互异常、RPC 报错、模型网关兼容缺陷或跨机调度问题，立即在 `kernuq-qa/bugfix-ledger/BUG-05X-<slug>.md` 建立缺陷档案（记录触发步骤、Trace ID / 报错原文、截图）。
2. 派生代码修复 Subagent 基于 `dev-film` 分支修复源码并通过单测/类型门禁，重新编译 `linux/arm64` 与 `linux/amd64` 二进制部署至 5 台服务器，随后在浏览器执行黑盒回归验证。
3. 所有写入 `kernuq-qa` 的报告、日志、JSON 轨迹在入库前必须通过 `node scripts/verify-qa-redaction.mjs` 零密钥泄漏扫描。
