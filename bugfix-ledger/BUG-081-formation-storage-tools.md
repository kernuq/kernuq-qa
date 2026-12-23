# BUG-081　编排角色保存了存储工具，却无法在任务中使用

构建 6a0d1d2d+733ecf5c67，Spark A 隔离工作区，founder、本地 Qwen4。OSS SDK 在全新测试前缀写入[带随机批次的入库单](../runs/spark-1223-cloud-chain/traces/seed.jsonl)。模型看不到文件名、批次号和数量。工具内省[四项缺失](../runs/spark-1223-cloud-chain/traces/before-ct.jsonl)。两个临时角色保存了 storage_list、storage_read 及精确 vault_refs，实际任务 frun_73a68d737dba 走完两步，但两段均无工具往返，未能读到入库单。[独立角色回归](../runs/spark-1223-cloud-chain/traces/read01.jsonl)明确区分配置、执行、回执以及业务结果。不可依据任务 completed 判定业务成功。

初查内省在无运行时解析器时不产生工具元数据，编排阶段只组装有限的基础工具，声明的存储能力无法从中选到。写工具需要保留人工审批与可恢复检查点，防止将有效暂停误报为失败。验收包括受限绑定的两个角色、业务流逐次读回、拒绝和越权边界及云端独立校验。

### 第二轮自主编排

[原始业务要求](../runs/spark-1223-cloud-chain/screenshots/natural2-request.png)在 8f0ec8ffc6 下重放。两段手工授权流程能读写，但 [trc_1a2a396c5c9_dfcb900fb671](../runs/spark-1223-cloud-chain/traces/natural2-trace.jsonl) 在二十八次调用后触发轮次预算限制。六次搜索把仅供阶段使用的存储工具当成直接工具查找。核对角色存档发现前两个有效绑定落在 L0_ONESHOT，无法执行工具。需在保存明确依赖时提前校验，区分编排与原始文件操作，搜索时按授权指向流程控制工具，并以同一自然语言要求验收。

### 第三轮自主编排

在 fcbb272eb5 上，本地 Qwen4 收到[未透露批次和数量的业务指令](../runs/spark-1223-cloud-chain/screenshots/natural3-request.png)。它自行设计提示词、角色和存储范围，期间创建了重复岗位，四个流程定义未通过部署校验。最终工作流 qa-flow-835516c4 只启动一次。第一段列举并读取原单，第二段申请写入。核对[实际轨迹](../runs/spark-1223-cloud-chain/traces/natural3-start.jsonl)和[云端结果](../runs/spark-1223-cloud-chain/traces/natural3-confirm.jsonl)，实收 19、破损 4、合格 15，批次一致。新发现的会话提前终止单列在 [BUG-083](BUG-083-formation-awaiting-approval.md)。重复岗位保留为模型行为观察，验收仅证明本次自主生成并执行了有效流程。
