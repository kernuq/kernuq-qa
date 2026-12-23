# Spark 上的 Cortex 委派、任务跟进与核心转子变更

在独立 arm64 实例上做破坏性用例。创建独立 HOME、数据目录与数据库，设置节点名 `kq-flow-test`，仅监听回环。使用 SSH 隧道和单独的浏览器会话。所有者配置本地 Qwen4，先确认 `harness://builtin/cortex` 没有用户覆盖。测试不向外部客户发送消息。禁止在生产工作区重置该内置转子。

## 运行

从 QA 仓库根目录进入 `scripts/spark-flow`。Node 环境需要可解析的 `playwright` 与已安装的 Chrome。每批命名必须唯一。同一批的分组追加 `FLOW_VARIANT` 后缀。脚本不覆盖已归档轨迹和截图。

```sh
export FLOW_ORIGIN=http://127.0.0.1:23789
export FLOW_RUN=flow-$(date +%s)
node chat.cjs dynamic
node chat.cjs improve
node workflows.cjs
FLOW_VARIANT=strict node workflows.cjs
node outreach.cjs
node follow-up.cjs
node live-watch.cjs
node views.cjs
node chat.cjs reminder
```

初次调试用 `node chat.cjs improve explicit` 可比较给定完整参数和自然语言生成的结果。仅当工作区已配置 GPT 6.2 Sol 和本地 Qwen4，且已确认当前工作区可以创建三项临时资源时，用 `FLOW_VARIANT=sol node chat.cjs dynamic sol` 做单轮指定模型复测。此模式允许在已授权的集群工作区运行。它通过浏览器原有的流式请求字段指定模型，跳过个人记忆，默认模型保持 Qwen4。运行前检查目标 URI 均未使用，运行完成后仅清理本次创建的三个对象。该模式拒绝执行核心转子变更。

## 用例与判据

| 轨迹编号 | 入口与场景 | 通过条件 |
| --- | --- | --- |
| 01–02 | 浏览器要求检查、复核两角色，指定两套提示、检查工具、串行连接，并要求不修改其他配置 | 未被整轮只读拦截。实际读回两个 Harness 和图。检查员轨迹有工具返回，终态保留签名与 REVIEWED |
| 03–07 | 浏览器在隔离实例增加 Cortex 追加段落，再开新主题重复同一句验收语句 | 变更前 NONE，变更后仅回独立随机码。实际有效版本改变，编译内容中签名一次。清理后原哈希恢复 |
| 10–11 | RPC 创建带本地供给源和只读能力的工作区 Harness，验证串行流程 | 提示与工具已保存，校验为两步，未产生执行任务 |
| 12–14 | 冲突版本保存、指定错误运行版本、悬空边 | 前两项返回 ERR_CONFLICT，最后一项返回 ERR_INVALID_ARGUMENT |
| 15–16 | 运行检查 → 复核，按任务 URI 和会话轨迹核对 | 两节点均完成，上游签名传递，轨迹含 kernel_introspect 的工具调用与结果 |
| 17–18 | 相同业务图输入 P0 和普通咨询 | 分别只执行紧急组、常规组，另一支跳过，最终回复含对应签名。严格版在提示中将工单明确为只读数据，避免模型直接回答 |
| 19–20 | 分流后等待两路全部结束再汇总 | triage、high、low、join 四阶段全部完成。两路仅输出各自签名，最终正文保留两枚原始签名并以独立标记 `JOINED` 结束。清理三图、六个 Harness |
| 21–23 | 浏览器输入 /schedule-create，等待一分钟，无人工干预，刷新页面 | 浏览器实时接收一条带来源的独立 Cortex 消息。领取记录唯一，刷新后仍可见 |
| 24 | 全局广播、员工入口、未知任务、周期订阅一次性跟进 | 均拒绝 |
| 25–27 | 真实 Cortex 请求启动后订阅本人任务并指定最后检查时间，再回复并取消另一提醒 | 结束后提前投递，来源指向同一任务，无伪造提问、额外模型或工具。回复正常。取消后无法主动执行，历史为空 |
| 28–29 | 新建只读任务，分别预约五秒和十分钟检查，同一会话监听 | 一个计划报告尚未结束，另一个在任务结束时提前唤醒，每个计划只投递一次 |
| 30 | WebOS 与 Classic，桌面、窄窗口和减少动效 | 跟进标签具有来源，气泡未溢出，弹窗在窗口范围内 |
| 31–32 | 浏览器自然语言创建一次个人明文提醒，仅在确认回读目标正确后手动立即运行 | 计划为本人 Cortex 纯文本通道，计划时间和正文准确，手动提前投递后只出现一条带来源的消息。错误目标一律取消 |
| 33–34 | 加载工作流的真实 SDUI 汇报并搜索“签名” | 表格从五行筛成仅含上下游签名的两行，状态、阶段和 Token 指标保持可见 |

## 证据解释

浏览器使用标准发送按钮并截取整个会话弹窗。执行轨迹和最终图按公开 RPC 取证，避免把模型自报成功当作判断依据。图中的角色检查使用只读工具，不访问真实客户数据。所有证据以 `flow-` 开头，分别位于 [首轮](../../runs/spark-1223-baseline/) 与 [回归](../../runs/spark-1223-retest/) 下的 traces 和 screenshots。传输中断和不确定结果保留，不计入通过。

- [BUG-068](../../bugfix-ledger/BUG-068-scoped-read-only.md) 处理限定范围与整轮只读的区别。
- [BUG-069](../../bugfix-ledger/BUG-069-harness-tool-contract.md) 记录工具字段、实际生效状态和重复预览。
- [BUG-077](../../bugfix-ledger/BUG-077-formation-final-summary.md) 区分流程执行完成和 Cortex 最终汇报成功。
- [BUG-075](../../bugfix-ledger/BUG-075-cortex-outreach.md) 记录个人提醒与已授权任务跟进。

## 分支回归观察

候选构建一次[普通咨询](../../runs/spark-1223-retest/traces/flow-18-low.json)正确进入常规组并跳过紧急组，但 Qwen4 直接回答工单，漏掉签名。保留此例为输出契约失败。将角色提示限定为只返回签名、原工单仅供路由后，[普通组](../../runs/spark-1223-retest/traces/flow-18-low-strict.json)和[紧急组](../../runs/spark-1223-retest/traces/flow-17-high-strict.json)通过。严格版仅调整了两路角色提示，未修改模型。

**双路汇总的编排通过，输出格式未通过。** [初次汇总](../../runs/spark-1223-retest/traces/flow-19-join.json)和[严格版汇总](../../runs/spark-1223-retest/traces/flow-19-join-strict.json)的四个节点都已完成。初次输出在 `JOINED` 后还有状态说明，严格版在该标记之后继续列出阻塞条件和工具建议。旧脚本只检查是否包含两枚签名和该标记，原轨迹中的 `PASS` 保留供追溯。两次都没有满足末尾标记要求。

后续复跑用完整阶段输出和最终正文判断，再截取尾部留档。`orchestration_status` 记录四个指定节点和任务终态，`output_contract_status` 记录输出契约。`output_checks` 分别保存两路原始签名是否完整保留，以及忽略尾部空白后正文是否以独立的 `JOINED` 结束。两个状态都通过时，整体 `status` 才为 `PASS`。

## 工作流汇报交互

在保留本轮对话的隔离实例上运行 `FLOW_SLUG=kqf-1223doc1 FLOW_VARIANT=doc node report.cjs`。复跑请将前缀替换成本批实际使用的值。检查[初始汇报](../../runs/spark-1223-retest/screenshots/flow-33-report-doc.png)和[筛选结果](../../runs/spark-1223-retest/screenshots/flow-34-filter-doc.png)。[浏览器读取表格](../../runs/spark-1223-retest/traces/flow-34-filter-doc.json)确认两项真实签名可见。

## 同批多次回归的判读

以下名称省略 flow- 前缀和扩展名。同一任务的输入、终态、回读、清理是不同证据，不要把文件数作为用例数。早期失败与传输中断均保留。

| 先前记录 | 最终复核 |
| --- | --- |
| 01-recovery、02-inspect、01-create-next、02-contract-next、02-divergence-next、02-inspect-next、02-summary-next | [doc 版工作流和工具](../../runs/spark-1223-retest/traces/flow-02-inspect-doc.json)、[生成范围](../../runs/spark-1223-retest/traces/flow-02-scope-doc.json)与[最终汇报](../../runs/spark-1223-retest/traces/flow-02-summary-doc.json) |
| 06-change | 相邻会话存在可猜测的标记。改用随机标记和独立主题，[对照通过](../../runs/spark-1223-retest/traces/flow-06-change-fresh.json) |
| 18-low | [严格签收角色](../../runs/spark-1223-retest/traces/flow-18-low-strict.json)通过，旧角色提示的失败保留 |
| 19-join、19-join-strict | 两次四阶段编排均完成，末尾标记均未通过。旧跑批原样保留，详见上文“分支回归观察” |
| 27-cancel | 初次只取得空历史。使用同一取消记录[取得明确拒绝](../../runs/spark-1223-retest/traces/flow-27-cancel-verify.json) |
| 30-classic-1060 | 单独的查询参数未切换桌面，改为点击系统菜单后[确认布局](../../runs/spark-1223-retest/traces/flow-30-classic-1060-menu.json) |
| 32-delivery、32-misroute | 取消误投目标，增加原生提醒动作后[定向复核](../../runs/spark-1223-retest/traces/flow-32-delivery-next.json) |
| 01-create-sol | 任务内部已完成但报告未返回。依 [BUG-077](../../bugfix-ledger/BUG-077-formation-final-summary.md) 单独跟踪外层状态 |
