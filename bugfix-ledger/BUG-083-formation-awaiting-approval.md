# BUG-083　编排正在等待存储审批，外层对话却报失败

Spark A 隔离实例，6a0d1d2d+fcbb272eb5，founder，本地 Qwen4。用户在[自然语言请求](../runs/spark-1223-cloud-chain/screenshots/natural3-request.png)中要求自行生成角色、执行流程、写入并复核。trc_1a2a39ebe63_6ed7a4e0c2b4 已部署两段工作流并运行。frun_c4f7281e6d5e 的第一段列举和读取成功，第二段提交正确的两字段 JSON 并停在 evt_01a2a3a57d5c7731。此时[对话原文](../runs/spark-1223-cloud-chain/traces/natural3-chat.json)准确指出等待审批，但清单未完成使外层失败。自动重试 trc_1a2a3a630bc_158c0d33dc46 仅构建输入即超过上下文限制，未再次调用工具。

应保留真实审批、等待原任务、决议后只查询原结果，防止重复部署或误报交付。需要分别验证待审、拒绝、批准、会话恢复、实际写入和最终用户可见状态。保留第一次自主编排中的重复角色和不合法 URI 尝试，不能根据流程定义推断交付。

## 修复与复测

原生阶段暂停时，`console_cortex.go` 过早结算清单。`agent_run_formation.go` 现在核对本轮真实派发的任务、组织、发起人、阶段和审批事件，挂起外层任务，由调度器轮询原任务。待审期间不消耗模型轮次。决议后保留有用回执并精简部署上下文，以只读方式补查原结果。拒绝或失败时，受信的终态与未完成清单组合不再触发重复执行。旧版本已经失败的任务没有自动接管。

在 9772ec44f2 上运行[既有流程](../runs/spark-1223-cloud-chain/screenshots/natural4-request.png)。首轮 trc_1a2a3b05817_388cfcaf5cef 只发起一次。会话 run_5c60c97b-c726-4950-a791-e7b7bfdc0704 正常[等待](../runs/spark-1223-cloud-chain/screenshots/natural4-waiting.png)，独立 SDK 确认结果尚不存在。浏览器核对参数并批准 evt_01a2a3b0cbb779de。原任务 frun_be5564447ac2 一写一读，续轮 trc_1a2a3b1e377_bd634017099f 只查询同一任务状态，最终[汇报卡](../runs/spark-1223-cloud-chain/screenshots/natural4-succeeded.png)的批次、数量和结果与[审计](../runs/spark-1223-cloud-chain/traces/natural4-audit.jsonl)相符。首次 SDK 核对早于续轮轨迹写完，保守地报 empty_dispatch，完整轨迹落库后[再次独立验收](../runs/spark-1223-cloud-chain/traces/natural4-confirm.jsonl)通过。最终构建 4ed338dd24 仅调整浏览器模拟端测试，再次启动后[历史会话卡片](../runs/spark-1223-cloud-chain/screenshots/natural4-history-chain5.png)保留。
