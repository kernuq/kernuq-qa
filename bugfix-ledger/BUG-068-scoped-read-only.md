# BUG-068　只保护其他配置却被判定整轮只读

Spark A 隔离实例，6a0d1d2d，founder，本地 Qwen4。浏览器要求创建两个工作区转子和串行流程，输入末尾为“只操作指定测试资源，不修改其他配置，不创建常驻团队、不外发”。[原始输入与轨迹](../runs/spark-1223-baseline/traces/flow-01-create.json)记录了重试 trc_1a2a3063898_4ee826cea041，初次 trc_1a2a30576eb_b12be637bd3d。

[工具返回](../runs/spark-1223-baseline/screenshots/flow-01-create.png)为 ERR_PERMISSION_DENIED 本任务只读。已中止自动重试。[回读](../runs/spark-1223-baseline/traces/flow-02-inspect.json)显示两个转子和流程都不存在。

`internal/transport/host_project.go` 的 projectReadOnlyRequest 直接匹配“不修改”，忽略限定宾语。现在只有存在明确资源写入动作时才忽略限定为其他资源的保护短语。整轮只读、明确禁止写入、运行策略与 RBAC 继续生效。审查用例见 host_project_test.go 与[复跑说明](../cases/spark-flow/README.md)。

复测通过。Spark A 的 GPT 6.2 Sol 收到同样的“不修改其他配置”限制，[trc_1a2a3290f18_5a86363e66a6](../runs/spark-1223-retest/traces/flow-02-inspect-sol.json) 实际写入两个工作区 Harness，分别绑定本地 Qwen4 的 L2_STEERED 和 L0_ONESHOT，部署 execute → verify 图。[执行轨迹](../runs/spark-1223-retest/traces/flow-02-stages-sol.json)显示检查员实调 kernel_introspect 并返回结果，复核员保留签名及 REVIEWED。已[移除本次图与两个临时转子](../runs/spark-1223-retest/traces/flow-02-cleanup-sol.json)，[默认模型未改变](../runs/spark-1223-retest/traces/flow-02-provider-sol.json)。这一轮最终汇报未完成，独立跟踪于 [BUG-077](BUG-077-formation-final-summary.md)。
