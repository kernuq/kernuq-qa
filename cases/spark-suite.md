# DGX Spark 云存储与 Cortex 集成验收

2026-12-23 至 24 日。测试以 dev-film 的 6a0d1d2dbc87d79d04b6065f9c2b9d2cf4e3c9a6 为基线。日常推理使用本地 Qwen4，复杂的双角色编排另选一轮 GPT 6.2 Sol 主导。首轮复现与逐次修订分开保存。失败时保留原始判断，检查员必须核验实际对象、文件和任务结果后才能判通过。

[R2 与视频最终验收](../runs/spark-1224-r2/report.html) · [首轮报告](../runs/spark-1223-baseline/report.html) · [集成复测](../runs/spark-1223-retest/report.html) · [集成复测摘要](../runs/spark-1223-retest/summary.json) · [OSS 附件补测](../runs/spark-1223-cloudflow/report.html) · [审批续跑与部署](../runs/spark-1223-cloud-chain/report.html)

| 场景 | 关键验收条件 | 缺陷记录 |
|---|---|---|
| [存储、资产与 VFS](spark-storage/lifecycle.md) | 默认与显式云落点、资源切换、真实字节与摘要、独立回读、归档、删除、访问失效、权限隔离 | [071](../bugfix-ledger/BUG-071-cloud-upload-target.md)、[072](../bugfix-ledger/BUG-072-cloud-asset-remove.md)、[073](../bugfix-ledger/BUG-073-qiniu-presign-put.md) |
| [Office、文本与下载](spark-office/README.md) | 工具命中、目标内容、文件格式、授权下载、刷新、删除和否定指令 | [067](../bugfix-ledger/BUG-067-cortex-office-delivery.md)、[074](../bugfix-ledger/BUG-074-download-instruction.md)、[078](../bugfix-ledger/BUG-078-docx-markdown-layout.md) |
| [动态角色与流程](spark-flow/README.md) | 角色权限、能力和提示词、上下游签名、条件路由、审批与修订回滚、外层收尾 | [068](../bugfix-ledger/BUG-068-scoped-read-only.md)、[069](../bugfix-ledger/BUG-069-harness-tool-contract.md)、[077](../bugfix-ledger/BUG-077-formation-final-summary.md) |
| [Cortex 主动会话](spark-flow/README.md) | 本人的定时提醒、订阅任务、提前唤醒、刷新去重、取消和越权防护 | [075](../bugfix-ledger/BUG-075-cortex-outreach.md) |
| [SDUI 汇报](spark-cards/README.md) | 中英文、窄屏、两种控制台、历史恢复、筛选、无脚本与真实任务数据 | [070](../bugfix-ledger/BUG-070-cortex-inline-sdui-report.md) |
| [Linux 工作区](../bugfix-ledger/BUG-076-codehelper-linux-terminal.md) | 受限 PTY、脚本审批、中断与沙箱外层只读 | [076](../bugfix-ledger/BUG-076-codehelper-linux-terminal.md) |

## 环境与回归范围

- Spark A 主服务负责原始日志、founder 对话、文件交付和 Sol 编排。A 的一次性隔离实例验证不同身份、核心 Harness 生效及回滚、主动会话和卡片，未替换主实例的核心提示词。
- Spark B 使用一次性实例对三家云做真实对象和域内工具分派测试。浏览器、API 和工具级断言存在交集，不能把数量相加当作独立用户场景。仅同一 Redis 协调域内的并发写入受租约保护。
- 七牛自定义域名证书不匹配。对同一存储桶使用可验证的 S3 端点。阿里云补权后重新测试并清空前缀。Cloudflare 的 Wrangler 远端测试和 Kernuq 的 S3 接口分别判定。
- 首批 41ffecb1 产物验证基础交付和会话。d421e75f 修订大纲、下载和文件名。551bb04a 补验提醒，8791c8b3 回归动态角色、Qwen4 与 Sol 双模型、基于原文的交付。上述短号为二进制 SHA-256 前缀。部署版本串由基线提交短号与构建源码树短号组成。
- [三云 577/577 个检查点](spark-storage/lifecycle.md#最后候选实机复验)属于 Spark B 隔离实例的 next 候选，二进制 SHA-256 前缀为 `551bb04a`。其中 HTTP 104 项、驱动 126 项、Cortex 工具及附件 321 项、COS 浏览器及配套请求 14 项、末次清理核对 12 项。该统计含准备和清理，不含 R2。后续最终版单独补测 OSS，没有重跑整套 577 项。
- [双路汇总复核](spark-flow/README.md#分支回归观察)确认两次四阶段编排完成，但汇总正文均未以 `JOINED` 结束。旧批次按包含关系记录的通过结果不能用作末尾格式达标的证据。
- 重新执行请使用新批次目录。按批次调用 `python3 scripts/spark-suite/report.py cloudflow` 汇编未封存的补测记录。历史报告保持原样。运行 `node scripts/verify-qa-redaction.mjs` 后再归档。部分通过的批次不更新 runs/latest。

## 集成复测阶段

- 集成复测阶段曾在六个服务上部署 `6a0d1d2d+9a2f727dd3`。详见该阶段[部署与回退清单](../runs/spark-1223-retest/traces/deploy-index.json)和[运行检查](../runs/spark-1223-retest/traces/cluster-health.jsonl)。随后在此版本复现了 OSS 重复交付。
- 99c39207 解决了历史误选和表格错列。4ec5b267 按相同原文修正 Word 表格及样式，354913f2 再用相同的远端附件核对长文预览。该阶段最后一次改动只涉及前端、测试和笔记，Go 工具与云驱动未变。
- 验收时使用已安装的 Chrome。附加浏览器用例曾遇到本机没有对应的默认无头可执行文件，改为显式指定 Chrome。全套并行运行时，原资产预览测试还出现了动态模块加载超时，单独运行可以通过。Vite 测试启用独立缓存后重新执行，未改动媒体、隔离或窄屏断言。
- 该阶段部署后单独修改了测试文件 tests/asset-preview.test.mjs，重新执行全套 Chrome 测试并构建，确认前端产物字节未变。其他测试启动的 WebSocket 服务仍有端口争用警告。见[门禁结果](../runs/spark-1223-retest/traces/quality-gates.jsonl)。

## OSS 附件补测

附件补测阶段部署了 `6a0d1d2d+733ecf5c67`，使用授权 worktree 的源码树构建。A、B、C、D、A 调度和 4090 渲染共六个服务的[部署与回退清单](../runs/spark-1223-cloudflow/traces/deployment.json)和[运行检查](../runs/spark-1223-cloudflow/traces/cluster-health.jsonl)单独归档。

[Qwen4 实际生成 OSS 附件](spark-storage/cloudflow.md)覆盖文本读回、四种 Office 输出、重登与切换后读取，并检查一个请求只能交付一个目标文件。[重复交付](../bugfix-ledger/BUG-079-cortex-vfs-repeat-delivery.md)修复后，暂存再交付复用了原资产。首次 PDF 调用漏传正文，同轮重试后成功，另起空实例更换顺序复跑通过 60/60 个检查点。[补测报告](../runs/spark-1223-cloudflow/report.html)与原始批次独立存放。

补测中通过 Go 竞态检测发现并修复[维护任务取消时误读进度](../bugfix-ledger/BUG-080-usage-repair-race.md)。

## 云端实际业务流程

[入库单编排、审批和角色授权](spark-storage/chain.md)使用一个模型事先不知道批次及数量的 OSS 对象，按权限区分工作区目录和原始对象。真实轨迹、浏览器决议和独立 SDK 检查分开记录。参见[工具挂载](../bugfix-ledger/BUG-081-formation-storage-tools.md)、[目录前缀](../bugfix-ledger/BUG-082-vfs-list-prefix.md)和[审批后续跑](../bugfix-ledger/BUG-083-formation-awaiting-approval.md)。

首轮业务流程生成有效定义后，内层工作完成，外层会话曾误报失败。修复后复用同一流程，续轮只查询原任务。核对[实际工作流](../runs/spark-1223-cloud-chain/traces/natural4-audit.jsonl)、[终态汇报卡](../runs/spark-1223-cloud-chain/screenshots/natural4-succeeded.png)和[重启后回放](../runs/spark-1223-cloud-chain/screenshots/natural4-history-chain5.png)。首次自主尝试有多次无效部署和重复角色，复用通过不能证明每次首次建岗都能无错完成。条件分支与汇合另以 17 份记录验证，要求两条真实上游标记都出现且最后一词准确。另修复[文件系统用例的模拟浏览器应答](../bugfix-ledger/BUG-084-browser-capture-fixture.md)。

跨阶段结果请参考各自报告中的构建号。R2 直连签名已在 12 月 24 日独立验收。12 月 23 日报告中的待测状态保留为当时记录。七牛自定义域名证书问题仍存在，操作同桶时使用区域 S3 地址。未经验证的外部配置不计通过。

2026-12-24 00:25，六个服务都已切到 `6a0d1d2d+4ed338dd24`。结合[构建与快照](../runs/spark-1223-cloud-chain/traces/deployment.json)、[六端运行检查](../runs/spark-1223-cloud-chain/traces/cluster-health.jsonl)和[复测报告](../runs/spark-1223-cloud-chain/report.html)查看。构建后缀为源码树缩写，工作区内容还未提交。

## 12 月 24 日 R2 实桶和视频

[最新图文报告](../runs/spark-1224-r2/report.html) · [测试用例](spark-storage/lifecycle.md#r2-扩展场景) · [预览修复](../bugfix-ledger/BUG-085-r2-encoded-preview.md) · [视频拖动取证](../runs/spark-1224-r2/screenshots/storage-finalseries-seek.png)

05:22 完成六端切换，版本 `6a0d1d2d+ed11a97145`，服务的[HTTP、摘要和 SQLite](../runs/spark-1224-r2/traces/cluster-health.jsonl)均正常。WebOS、Classic 各通过 195 项，另验 19 项文本边界。两份授权 MP4 共跑通四次，每份分别覆盖两种界面。文件下载、分段读取与独立 SDK 比对成功，清理完成。Qwen4 自然语言附件在修复前独立通过，修复后的两轮均有直接工具调用和附件读取。旧报告中的 R2 缺项由该阶段补齐，历史报告未重写。

## 12 月 24 日 S3 修复后三云回归

[三云图文报告](../runs/spark-1224-three-cloud/report.html) · [复跑步骤](spark-storage/lifecycle.md#s3-驱动修改后的三云交叉回归) · [视频证据校验](../runs/spark-1224-three-cloud/traces/video-checks.jsonl) · [源码与构建记录](../runs/spark-1224-three-cloud/traces/build-verification.jsonl)

本轮测试在 Spark A 从运行中的服务复制同一份二进制，分别使用 9 个隔离工作目录。实测构建为 `6a0d1d2d+ed11a97145`。对照源码树 `ed11a97145d429ec6d03c6c95c98c5f828223d6b`，覆盖 [BUG-085](../bugfix-ledger/BUG-085-r2-encoded-preview.md) 修改后的共享驱动。Spark B 的共享实例当时为另一份 dev 构建，未用于这轮验收。

| 服务 | WebOS | Classic | 文本预览边界 | MP4 实传 | Qwen4 附件与暂存交付 |
|---|---:|---:|---:|---:|---|
| 七牛华南 S3 | 195/195 | 195/195 | 19/19 | 4/4 | 5 种格式和 1 次暂存交付均通过 |
| 阿里云深圳 OSS | 195/195 | 195/195 | 19/19 | 4/4 | 5 种格式和 1 次暂存交付均通过 |
| 腾讯云广州 COS | 195/195 | 195/195 | 19/19 | 4/4 | 5 种格式和 1 次暂存交付均通过 |

六轮合计 1,170 个底层检查点。两份 MP4 在每家云的双界面各经过一次完整上传、预览与跳转、分段及全文比对、删除与反查。浏览器收到上传成功状态后，用唯一匹配的资产索引补取回执，分别通过浏览器下载和独立 SDK 比对原文件。12 组的 36 张截图隐藏了视频画面和上传者。源视频、SDK 密钥和登录票据均未归档。

三家云的本地 Qwen4 实际输出均验证了文本读回、DOCX、XLSX、PDF、PPTX，逐个复核真实工具轨迹和内容。暂存后交付复用同一资产。切回本地后旧附件仍可下载，删除后原链接返回 404。所有测试前缀清空，测试登记已移除，临时进程和目录已清理。原有历史失败和阻塞仍保留在旧批次，按后续对应复测结论查阅。
