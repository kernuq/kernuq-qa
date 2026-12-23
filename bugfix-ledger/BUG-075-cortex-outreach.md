# BUG-075　控制台预约的提醒进入员工助理，无法在 Cortex 主动跟进

Spark A 隔离实例，6a0d1d2d，founder。浏览器发送 /schedule-create，个人输入为 cortex://outreach/ 后接复查文件提示。[创建凭据](../runs/spark-1223-baseline/traces/flow-21-create.json)。此管理命令不启动模型调用，以计划 ID 6c97fe0c-256b-4716-ad57-1568ef1af616 和领取 ID a60ea183-6556-4286-a770-5751feddce00 追踪。到期后 [ERR_FAIL_CLOSED](../runs/spark-1223-baseline/traces/flow-22-live.json) 要求先配置 UserHarness，[截图](../runs/spark-1223-baseline/screenshots/flow-22-live.png)中 Cortex 未收到消息。

`internal/transport/schedules.go` 过去将普通计划送往员工对话。现在复用计划领取、历史和取消机制，在 cortex_outreach.go 区分本人明文提醒和指定任务跟进。agent_runs.go 的终态事务提前唤醒已订阅计划。交付重检授权，按领取 ID 去重，纯文本消息不调用模型与工具，不进入下轮指令。前端通过会话刷新事件显示来源标签。支持用户主动回复。仅响应已预约的时间或任务，不主动扫描未订阅任务。

[用例 21–27](../cases/spark-flow/README.md) 与 cortex_outreach_test.go 覆盖服务端投递、权限和重放，控制台 tests/cortex-outreach.test.mjs 验证 Demo。

候选 41ffecb1 的定时任务 2a15c3b8-b6a8-41e0-b13a-296aa3108bc4 在一分钟后[实时显示带来源的新消息](../runs/spark-1223-retest/screenshots/flow-22-live.png)，[单次领取](../runs/spark-1223-retest/traces/flow-22-live.json)耗时 7 ms、模型字段为空。[刷新后保留](../runs/spark-1223-retest/screenshots/flow-23-refresh.png)。[越权和非法参数](../runs/spark-1223-retest/traces/flow-24-boundary.json)四项均拒绝。[已完成任务的后补订阅](../runs/spark-1223-retest/screenshots/flow-25-follow-up.png)立即送达，[用户回复](../runs/spark-1223-retest/screenshots/flow-26-reply.png)返回 CONFIRMED 且没有新工具调用。首次取消检查未取得错误码，[按同一计划 ID 复核](../runs/spark-1223-retest/traces/flow-27-cancel-verify.json)返回 ERR_CONFLICT，执行历史与投递数量均为零。

在任务 run_c1e9d47e-7a9b-4f7b-8706-38f8057a84de 还在排队时创建两个独立订阅。[限时检查](../runs/spark-1223-retest/traces/flow-29-deadline.json)在第 5 秒报告仍未结束。第 27 秒任务完成，原定 10 分钟后的计划[提前送达](../runs/spark-1223-retest/traces/flow-28-watch.json)。每个订阅各投递一次，消息没有模型和工具调用。[浏览器截图](../runs/spark-1223-retest/screenshots/flow-28-watch.png)。

通过菜单显式切换布局后，检查 [WebOS](../runs/spark-1223-retest/screenshots/flow-30-webos-1536-menu.png)、[Classic](../runs/spark-1223-retest/screenshots/flow-30-classic-1060-menu.png) 和 [680px 窄窗口](../runs/spark-1223-retest/screenshots/flow-30-classic-680-menu.png)，气泡横向溢出均为零，来源标签保留计划编号。早期测试仅传 shell=classic 参数时 1060px 仍沿用 WebOS，已改为通过 UI 菜单验证桌面布局。

另测自然语言调用 [trc_1a2a33431fd_8fef31287c95](../runs/spark-1223-retest/traces/flow-31-schedule.json)。首版已支持正确的地址前缀，但模型先尝试了三种错误参数，最后创建普通任务并[误报为个人提醒](../runs/spark-1223-retest/screenshots/flow-31-schedule.png)。[实际回读](../runs/spark-1223-retest/traces/flow-32-misroute.json)确认没有 Cortex 目标。测试在执行前已取消，无员工消息产生。补充工具动作 remind、follow_up 和嵌套 job 字段声明，由内核设置目标前缀，普通 create 仍按原规则处理。

候选 551bb04a 在隔离实例[重跑相同自然语言](../runs/spark-1223-retest/traces/flow-31-schedule-next.json)。trc_1a2a33738c7_5f27b9e19179 通过单次 manage_schedules.remind 创建本人提醒。核对原始毫秒时间、目标、正文后，通过计划的立即运行入口提前交付。[回读](../runs/spark-1223-retest/traces/flow-32-delivery-next.json)与[实时截图](../runs/spark-1223-retest/screenshots/flow-32-delivery-next.png)均确认只显示一条，来源指向原计划。
