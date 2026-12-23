# BUG-077　编排完成后 Cortex 汇报阶段耗尽预算

Spark A 主实例，综合版 6a0d1d2d+da9b1012bf，单轮 GPT 6.2 Sol 规划、两名本地 Qwen4 执行。原输入及[首轮外层超时](../runs/spark-1223-retest/traces/flow-01-create-sol.json)。[两个阶段](../runs/spark-1223-retest/traces/flow-02-stages-sol.json)都实际完成，第一阶段有工具往返，后一阶段保留签名。不能据此把外层会话标为成功。

trc_1a2a3290f18_5a86363e66a6 的 run 和 run_status 均已返回同一份最终结果。累计 13 次工具调用，三次创建前读取返回资源不存在。输入 207904、输出 1892、缓存 82436，最后一次压缩后仍带着整套工具，超出保守请求预留，ERR_BUDGET_EXHAUSTED，seq 为 0。需要用现有预算依据完成回执收尾，保留失败、阻塞和未完成任务的原有判断。

## 修复与回归

`internal/transport/console_cortex.go` 对已核实的编排结果保留工具调用及对应回执。当剩余上下文不足且收尾条件成立时，使用该证据收尾。失败、未结束、空结果、模拟输出和有未处理任务的情况不能伪造完成。工具侧 `internal/transport/console_cortex_crud_tools.go` 只在返回给模型的已完成回执中消除阶段输出和 final_output 的重复副本，保留完整最终正文、任务标识和会话引用。底层 RPC 不变。

Spark A 主实例 8791c8b3 回归通过。浏览器单轮指定 GPT 6.2 Sol。trc_1a2a340246a_14a1961eebee 已完成，用时 271 秒，错误数 0。[原始输入与最终回复](../runs/spark-1223-retest/traces/flow-01-create-sol-doc.json)和[工具清单](../runs/spark-1223-retest/traces/flow-02-scope-sol-doc.json)可核对两次保存、两次回读、部署、运行与 run_status 检查。仅新建两个临时转子和一个命名流程。

- 内部任务 frun_b986c38778ef 为 completed。[两阶段轨迹](../runs/spark-1223-retest/traces/flow-02-inspect-sol-doc.json)确认执行者实际调用 kernel_introspect，本地 Qwen4 复核员保留上游签名并追加 REVIEWED。
- 外层 run_897e72b7-1cbf-4039-86e3-675ebf7b8f1c 为 succeeded。[最终汇报](../runs/spark-1223-retest/traces/flow-02-summary-sol-doc.json)明确包含任务 ID、OK-KQF-SOL-1223D 及 REVIEWED。[会话截图](../runs/spark-1223-retest/screenshots/flow-01-create-sol-doc.png)来自同一轮。原 SSH 隧道短暂断开，重连后只读回原任务，未重发用户消息。
- 已[删除三项临时定义](../runs/spark-1223-retest/traces/flow-02-cleanup-sol-doc.json)，[默认模型](../runs/spark-1223-retest/traces/flow-02-provider-sol-doc.json)始终为本地 Qwen4。最终使用较少工具调用，未证明该次线上运行一定触发极限预算分支。
