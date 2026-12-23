# BUG-070 · Cortex 总结消息缺少只读 SDUI 汇报卡片

**状态**　已修复，两轮 Linux arm64 候选在 Spark A 隔离实例复测通过。

## 复现

在 Spark A 的隔离实例上使用 `6a0d1d2d` 和本地 Qwen4。按 [CARD-01](../cases/spark-cards/README.md) 提供 12 条归档样本，要求在最后一条消息中显示汇报卡片。浏览器请求 `POST /cortex/stream` 正常结束，追踪号 `trc_1a2a30306a1_ab7651caf861`。

[原始截图](../runs/spark-1223-baseline/screenshots/cards-qwen4.png) 显示 9 条通过、3 条失败、成功率 75%，但助手只输出了普通表格。检查 [实际挂载的 SDUI 节点](../runs/spark-1223-baseline/traces/cards-qwen4.json) 仅见 `ChatPresentation` 和 `ChatMarkdown`。没有模型或工具报错。

## 原因

`prompts/system/cortex.console.prompt.md` 介绍了共享视图的发布及回滚，没有与单轮汇报对应的格式。前端 `apps/console-prototype/src/live/chatMarkdown.tsx` 对少数专用交互卡片提供代码块解析，缺少只读报告入口。既有 `cortex.history` 可以回放已存的回复，无需发布页面、修改工作区布局或另行保存应用。

## 修复与预演

在隔离工作树的 Cortex 提示词中增加可选 `kernuq-report` 格式说明。控制台助手仅将一个完整的汇报块映射到静态指标、进度、表格、提示节点，复用页面使用的 SDUI 组件。禁止动作、外部数据源、模型传入的组件名和样式。展示失败时可展开原文。模型偶尔会在汇报后追加说明，预演时修正了必须以代码块结束整条回复的假设，并加入回归测试。

在 Spark A 独立节点保留原二进制，通过单独提示词目录载入候选提示，浏览器经 Vite 使用候选 UI。[三轮预演](../runs/spark-1223-retest/traces/cards-preview-zh-CN.json) 用本地 Qwen4 验证了[指标及异常建议](../runs/spark-1223-retest/screenshots/cards-preview-zh-CN-wide.png)、[延迟排序和表格筛选](../runs/spark-1223-retest/screenshots/cards-preview-zh-CN-table.png)、普通短答和刷新回放，均无工具调用。该记录单独标记为预演。自动刷新开发服务器时首轮试跑的浏览器连接中断，关闭热更新后完成上述三轮。

[中文 Demo](../runs/spark-1223-retest/traces/cards-demo-zh-CN.json)和[英文 Demo](../runs/spark-1223-retest/traces/cards-demo-en.json)使用相同渲染路径。首版指标角线使容器多出一像素，明细数值左对齐。移除角线并对齐数值后，截图中的表格按列对齐，浏览器记录所有卡片和消息区横向溢出均为 0。明暗主题、窄浮层、紧凑间距、减少动效、390 像素经典壳及刷新回放均通过。前端定向测试共 30 项通过，包括协议示例、正文尾注、注入字段拒绝、缺失闭合符、格式和长度边界、表格与媒体兼容性。

## 成品复测

候选二进制的 SHA-256 为 `41ffecb1ef3143c437c70cb354f6b249dafaf7d9c85e8ec8b41eb90f86431892`。新建空数据库、独立工作目录，使用内置控制台和本地 Qwen4。核实 `prompt.list` 返回 `cortex.console` 的版本为 `1.10.0`，来源为 `embedded_default`。[四轮追踪记录](../runs/spark-1223-retest/traces/cards-live-zh-CN.json)确认只处理给定数据，未调用任何工具，也没有浏览器或 RPC 错误。

| 用例 | 复测证据 |
| --- | --- |
| CARD-01 | [归档巡检](../runs/spark-1223-retest/screenshots/cards-live-zh-CN-context.png)显示 12 条中通过 9 条，进度条为 75%，3 条失败均因网络超时。 |
| CARD-02 | [队列最高延迟](../runs/spark-1223-retest/screenshots/cards-live-zh-CN-table.png)按 115、57、25 毫秒降序，[筛选东区后](../runs/spark-1223-retest/screenshots/cards-live-zh-CN-filtered.png)只保留 57 毫秒的一行。 |
| CARD-03 | [刷新后](../runs/spark-1223-retest/screenshots/cards-live-zh-CN-history.png)归档巡检的正文及组件保持一致。 |
| CARD-04 | 只要求回复“已收到”时没有生成无关卡片。中断格式回退由组件测试覆盖。 |
| CARD-05 | 组件测试直接渲染提示词示例，覆盖未经许可的动作和数据源、脚本转义、表格行列和消息大小边界。 |
| CARD-06 | [窄浮层](../runs/spark-1223-retest/screenshots/cards-live-zh-CN-narrow.png)、[390 像素经典壳](../runs/spark-1223-retest/screenshots/cards-live-zh-CN-phone.png)均完整显示，卡片与消息区无横向溢出。 |
| CARD-07 | 未指定卡片或格式，助手[自主组合四种 SDUI 节点](../runs/spark-1223-retest/screenshots/cards-live-zh-CN-automatic.png)，给出总完成率 90%（162/180）、三类对比、18 条超时和处理建议。此轮追踪号为 `trc_1a2a31e4851_8416c0e89a07`。 |

首轮候选仍可见模型把同一比例分别写入数值指标和百分比进度的情况。数字值以模型输出为准，进度组件标注单位。

## RC 复验

首轮后增加了表格筛选器的可访问名称和进度条独立的读屏标签，并将同名、同值且明确标注百分号的重复指标交由进度条展示。第五项专项用例检验纯数值、不同单位和不同标签原样保留。提示词要求只在进度条展示总体完成率，把分项比例放到表格。

RC 的 SHA-256 为 `9002942f576e364a639a04fe8a3180ed2a385a92c28fb4bd6cbab7010e05f402`。在另一个空数据库以英文界面、中文输入和本地 Qwen4 重跑。对照 [追踪记录](../runs/spark-1223-retest/traces/cards-live-en.json)、[筛选结果](../runs/spark-1223-retest/screenshots/cards-live-en-filtered.png) 与[未指定格式时的自主汇报](../runs/spark-1223-retest/screenshots/cards-live-en-automatic.png)，四轮均正常结束，无额外工具、控制台或 RPC 错误。自主汇报准确列出 162 条已处理、18 条待处理，合同完成率 20% 最低。追踪号为 `trc_1a2a3282415_a5c11e44c0bd`。

模型仍可能在不同标签下表达同一指标，或用明细表复述计数。渲染端不会把“整体完成率”和“整体完成”强行合并，也不会把裸数字 90 解释成 90%。窄屏长报告可在对话内纵向滚动查看，截图只显示当前可见区域。
