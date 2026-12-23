# 云端入库单复核、人工审批与写回

本用例在一次性隔离节点上验证一笔随机入库单。收货员查找并读取原单，复核员按 `accepted = received - damaged` 计算合格数。写回的唯一业务文件为 `checked/result.json`，正文只允许原始 `batch` 和整数 `accepted`。以下操作默认使用本地 Qwen4。

## 三条路径各自证明什么

| 路径 | 角色与工具 | 判定依据 |
| --- | --- | --- |
| [自然语言委派](../../scripts/spark-storage/business.cjs) | 浏览器提交业务目标，Cortex 自行决定如何创建角色、Harness 及流程 | 从会话、工具轨迹、实际流程和云端文件核对。单看回复、收到截图或脚本正常退出都不能判成功 |
| [显式绑定的只读流程](../../scripts/spark-storage/bound-flow.py) | 收货员和复核员各自用 `storage_list` 再用 `storage_read`。复核员接收上游原文后独立重读原单 | 两个会话分别有真实列举和读取结果，唯一键、内容、交接、两阶段输出和最终结果与隐藏单据一致 |
| [显式绑定的写回流程](../../scripts/spark-storage/bound-write.py) | 收货员列举和读取，复核员只可申请 `storage_write` 并在批准后 `storage_read` 读回结果 | 对照同一任务的暂停点、浏览器决议、恢复轨迹与独立 OSS 字节检查。复核员在此路径使用上游原文，不独立重读原单 |

两条显式路径均由测试脚本通过 RPC 新建并读回 Harness 和串行 `intake → verify` 流程。角色按 `L2_STEERED`、工具白名单、当前唯一 `vault_refs` 和独立提示词配置。写入能力要求人工审批。即便两条显式路径通过，仍须单独评价 Cortex 自主设计与运行流程的能力。

## 运行前准备

1. 参照[隔离云附件测试](cloudflow.md)单独创建空实例。限定回环端口 `22772`，节点名 `kq-qa-cloudflow`，独立工作目录、HOME 与 `data/kernuq.db`，仅使用测试 founder 和本轮授权的 OSS 命名空间。不要沿用附件测试的数据库或云前缀。
2. 在私有工作目录并排放置 [脚本](../../scripts/spark-storage/)，通过私有通道提供仅当前用户可读写的 `token` 和 `stores.json`。后者只需提供 `oss` 配置。安装 Python 3、带 JSON 函数的 SQLite 和 `oss2`，启用 Python 断言，设置 `umask 077`。以下 Python 命令均在该目录执行。不要把凭据、私有状态文件或数据库写入测试归档。
3. 浏览器侧在 QA 仓库中使用装有 Playwright 和 Chrome 的 Node 环境。将本机回环 `23779` 安全转发至该节点回环 `22772`，设 `KQ_URL=http://127.0.0.1:23779/`，注入一次性 `KQ_PASSWORD`。选全新的 `KQ_BATCH=spark-<批次>`，建立 `runs/<批次名>/traces` 与 `screenshots`。后文以这两个目录简称，批次名含 `spark-`。每个案例使用全新小写英数或短横线标签 `KQ_PREFIX`，不得覆盖旧文件。
4. 按顺序执行下列命令，分别保存标准输出。将 `scope` 的原值通过私有通道传给浏览器的 `KQ_SCOPE`。确认模型、空前缀、存储注册、探测、云端切换均通过。工具目录需列出 `storage_list/read/write/presign` 四项，逐项检查 `ok` 和写入审批声明。目录可见性不证明工具可执行。

```sh
python3 -B cloudflow.py start
python3 -B chain-catalog.py
python3 -B chain.py seed
python3 -B chain.py check-source
```

[chain.py](../../scripts/spark-storage/chain.py) 通过 OSS SDK 在随机前缀的 `incoming/` 下创建一张随机键 JSON 单据并保留私有 `plan`。把 **seed 单条标准输出** 原样保存为浏览器侧 `traces/seed.jsonl`，供审批脚本独立复算。随机文件名、批号、数量和计算结果均不得提前写入模型请求。

## 执行和验收

### 自然语言与只读路径

- 浏览器侧设 `KQ_PREFIX=natural`，运行 `node scripts/spark-storage/business.cjs`。保留请求及终态截图、`natural-chat.json` 和对应根轨迹。脚本遇到失败、等待审批也会正常留档。核实角色、真实工具、权限、实际读写和最终结果后再判定，未完成的步骤分别记失败或阻塞。下述审批程序只处理与显式流程启动证据匹配的申请。
- 隔离节点运行 `python3 -B bound-flow.py kqt-read01`。逐项检查 `binding.*`、`deployment`、`execution`、`trajectory.*`、`business` 和 `bound_flow`。记录返回的计划、任务、会话及保留资源标识。流程状态完成但工具未成功或输出不匹配，仍为失败。用 `python3 -B chain.py check-source` 检查原件完整且没有写回业务文件。
- 有已登记资产后运行 [chain-vfs-list.py](../../scripts/spark-storage/chain-vfs-list.py)。针对 `vfs.list`、`console.catalog.files`，比较全部资产及各级目录带斜杠和不带斜杠的 `(asset_id, uri)` 多重集。通过 SDK 写入的原单没有资产登记，因此查询 `vfs://oss/<scope>/incoming/` 必须为空。错误协议、路径穿越及编码形式、空串和空值应返回 `ERR_INVALID_ARGUMENT`。此检查只验证目录过滤，云对象实际存在性由 SDK 核对。

### 人工拒绝与批准

每次只允许一个待办写请求。先完成拒绝路径，再用新标签、新任务运行批准路径。下表中的每一行都要分别执行完整的启动、待审检查、浏览器决议、恢复检查和 OSS 检查。

| 目标 | 节点 slug | 浏览器 KQ_PREFIX | 浏览器动作 | 节点验收 |
| --- | --- | --- | --- | --- |
| 正确请求被拒绝 | `kqt-reject01` | `reject01` | `rejected` | `rejection.ok` 且 `check-source` 通过 |
| 正确请求获批准 | `kqt-write02` | `write02` | `approved` | `write_and_readback.ok` 且 `check` 通过 |

1. 在节点上执行 `python3 -B bound-write.py start <slug>`。将其完整 JSONL 原样保存为浏览器侧 `traces/<KQ_PREFIX>-start.jsonl`。私有目录中的 `bound-write-<slug>.json` 和同名 `.approval` 文件分别保存任务版本与计划摘要、事件与审批参数摘要。保留到检查结束。启动成功只证明进入待审状态。
2. 查验末行 `awaiting_browser` 的 `stage_event_match`、`card_match`、`payload_match`、`shadow`，核实云存储、键、正文及唯一事件。在点击前运行 `python3 -B chain.py check-source`，确认尚未写入。
3. 浏览器侧执行 `node scripts/spark-storage/approve.cjs rejected` 或 `node scripts/spark-storage/approve.cjs approved`。[审批脚本](../../scripts/spark-storage/approve.cjs) 校验唯一待办、事件、接收人、目标存储、键及规范化参数 SHA-256，随后从通知与待办点击对应按钮。保存待审和决议截图、标准输出 `<KQ_PREFIX>-ui.jsonl`。对照事件 ID、参数摘要和响应中的 `web_ui`。不得直接调用决议 RPC。
4. 在节点上运行 `python3 -B bound-write.py inspect <slug>`，保存为 `<KQ_PREFIX>-inspect.jsonl`。拒绝后须保持 `rejected`，且复核员仅有一次写请求和暂停，没有写或读回执。批准后允许恢复时重现同一调用 ID、同一参数的请求，要求只有一次成功写回执，时间不早于决议，后续同键读回字节完全一致，阶段和最终输出均准确。按表中动作运行 `python3 -B chain.py check-source` 或 `python3 -B chain.py check`，独立留存 `<KQ_PREFIX>-oss.jsonl`。
5. 若模型带出多余的 `received`、`damaged`，禁止批准。事件、目标和哈希一致且字段均在脚本许可范围内时，仍可按原标签用浏览器拒绝。保留启动及检查的失败记录，另验 `check-source`。安全拒绝不能把错误正文计为正确用例。重试时更换 slug 和标签，可在 **start 与 inspect 两次命令前均设置** `KQ_MINIMAL_OUTPUT=1`，提示复核员只生成两个字段。两次设置不同会导致读取的提示词校验失败。若事件或目标无法匹配，停止点击并排查。

## 清单、清理与边界

`chain.py` 每次以只读事务从当前数据库重建清单，核对 OSS 前缀中的完整键集合，再按大小与 SHA-256 验证正文。

- 原单与私有计划逐字节匹配。结果必须为严格双字段 JSON，拒绝重复键、布尔值和浮点数冒充整数。独立 SDK 结果检查验证 JSON 语义，轨迹中的写入和读回另做原文一致性检查。
- `asset/uploads/<UUID>/cortex_*.txt` 必须有对应工具调用的 `spill_uri`、调用 ID、输出大小、真实执行者、资产归属、云绑定和位置摘要。大输出轨迹可能截断，全量按数据库登记的摘要核对云端字节。
- `asset/formations/<run>.md` 须对应已完成的测试流程、任务、请求者和最终资产。按标题、流程和任务 URI、最终输出重建 Markdown 再比对。仅有 Markdown 文件不能证明业务核对成功。
- 缺失或未知对象、重复映射、摘要不符、清单截断均阻断清理。脚本只支持这组独立样本，单次最多列出 1000 项，系统资产上限 16 MiB，业务结果上限 64 KiB。发现异常时先保留现场，禁止按前缀通配删除。

后续还要复跑时，使用 `python3 -B chain.py reset` 仅移除已核验的业务结果，保留原单和系统文件。最终清理前停止产生新写入，处理完待办并保留任务及资产数据库。运行 `python3 -B chain.py remove`，确认 `prefix.remove` 通过且 `remaining=0`。此操作逐键复验后删除，无法保证并发变更下的原子性。若中途失败，核查已删除项与剩余对象，不得盲目重试。

最后执行 `python3 -B cloudflow.py cleanup`，逐条确认空前缀、注销资源和本地后端恢复。用已记录的本批资源 ID 核对临时角色、流程和任务，销毁本轮专用隔离实例与私有目录。云对象清理脚本不删除数据库记录。保存脱敏日志与截图，通过扫描后封存批次。

## 离线交接

在 QA 仓库根目录运行以下命令。模拟对象库、内存 SQLite、临时工作目录、模拟 RPC 和 Playwright 上下文均不接触真实云存储或集群。离线测试用于校验判定条件与安全边界，不能代替真实模型、页面和云端回归。

```sh
python3 -B -m unittest discover -s scripts/spark-storage -p 'test_chain*.py'
node --test scripts/spark-storage/test_chain_browser.cjs
node scripts/verify-qa-redaction.mjs
```

## 审批后能否继续原始对话

1. 依次跑自主建岗、原生审批及独立验收。对本批的 `[QA-natural3]` 运行 `python3 -B inspect-autonomous.py '[QA-natural3]'`，按事件 ID、原始部署回执、实际角色及单个存储授权匹配，不能只认命名前缀。即使外层会话提前失败，也应先记录失败和原审批，再单独核对内层是否真的执行。
2. 仅在确认前一次任务终结且同一条原始单据仍然存在后，按上述 reset 步骤移除已核实的结果。保留流程与角色。在新版本下设置 `KQ_PREFIX=natural4`、`KQ_REUSE_WORKFLOW` 为原始部署回执的流程 URI，运行同一浏览器脚本。输入中没有批号和数量。此步骤只复用已有的自主流程，不重新建岗。
3. 观察会话停在 `waiting_dependency`，没有向人追问缺失参数。用本次标签重复上述检查，确认一张真实待审卡、一次原生暂停、目标精确为 `checked/result.json`、字段和值均正确。独立运行 `chain.py check-source` 确认审批前没有写入，再执行 `approve.cjs approved`。保留原会话窗口，另开审批窗口。
4. 从已核验的审批前轨迹中取最后一行输给 `python3 -B chain-delivery.py`，核对同一事件和任务上一写一读。用 `chain.py check` 从 OSS 读回并核对完整文件集合。检查原会话终态、实际任务 ID、批号、合格件数和结果描述。续轮只能查询原任务或更新清单。任何第二次发起、写入、变更角色或重新部署均判失败。

## 实际结果与重复核验

从 QA 根目录执行 `python3 -B scripts/spark-storage/verify-autonomous.py runs/spark-1223-cloud-chain/traces`，对照单据、审批正文、写入摘要、任务 ID、续轮查询和汇报指标。原会话完成前抓到的缺失轨迹单独保留，不能作为通过证据。重启后在隔离实例仍保留云绑定期间，以 `KQ_PREFIX=natural4` 和新的 `KQ_HISTORY_ONLY` 标签再运行浏览器业务脚本。该模式只查看历史并定位同一任务的汇报组件，不发送新指令。

[图文报告](../../runs/spark-1223-cloud-chain/report.html)包含自主创建与复用两个独立步骤。自动化脚本的退出状态不代表所有模型尝试都成功。请同时检查 081 至 084 的台账和未通过的尝试。
