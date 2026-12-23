# BUG-069　Cortex 改写内置转子时参数不明确并误报失败

Spark A 隔离实例，6a0d1d2d，founder，本地 Qwen4。要求为内置 Cortex 追加一条仅对验收触发词生效的规则。trc_1a2a309b61a_a89a6d23a104 使用了 content、format、type、text、kind 等非契约字段，四次 ERR_SCHEMA_INVALID。[调用证据](../runs/spark-1223-baseline/traces/flow-04-schema.json)通过只读调试树补录，测试浏览器在该轮[曾中断](../runs/spark-1223-baseline/traces/flow-04-attempt.json)。

对照 trc_1a2a30d9dce_3666a518946e 提供精确字段后保存成功，模型却依据 allow_customer_append=false [宣称未写入](../runs/spark-1223-baseline/screenshots/flow-04-overlay-explicit.png)。[新话题实际返回](../runs/spark-1223-baseline/screenshots/flow-05-after-explicit.png) OK-KQF-1223B。[恢复校验](../runs/spark-1223-baseline/traces/flow-07-restore-explicit.json)哈希一致。

`internal/transport/console_cortex_crud_tools.go` 原先仅暴露对象，且回读中混入只约束封存转子的标志。现在提供段落字段、供给源和能力结构，非封存内置转子显式返回 active_overlay。工具使用说明位于 protocols/catalogs/cortex_tools.yaml。internal/harness/types.go 对已应用的追加段落按 ID 去重，避免同一内容在编译预览中出现两次。

候选 41ffecb1 的 [trc_1a2a31e1df1_bd072842b34f](../runs/spark-1223-retest/traces/flow-04-overlay.json) 以自然语言完成 get → save → get，三次调用成功，正确报告 rev 2 与 db_overlay。[截图](../runs/spark-1223-retest/screenshots/flow-04-overlay.png)。本轮相邻测试的触发词遵循相同命名规律，变更前模型猜中了标记，故保留 [06 不通过记录](../runs/spark-1223-retest/traces/flow-06-change.json)，改用独立随机码重新进行对照。

复核通过。隔离实例重启新主题，[对照](../runs/spark-1223-retest/traces/flow-03-before-fresh.json)只回 NONE。trc_1a2a3266553_c161ab70be5d [自然语言改写](../runs/spark-1223-retest/screenshots/flow-04-overlay-fresh.png)完成 list、get、save、get，四次均成功。rev 3 的[编译预览](../runs/spark-1223-retest/traces/flow-06-change-fresh.json)只含一次独立随机签名。再次新建主题后发送相同探针，[仅返回预期签名](../runs/spark-1223-retest/screenshots/flow-05-after-fresh.png)。最终[恢复前后哈希](../runs/spark-1223-retest/traces/flow-07-restore-fresh.json)相同。

同一契约在首次动态流程复测还暴露另一处缺口。Qwen4 收到“请在 capabilities 授予 tool://builtin/kernel_introspect”后保存的角色没有工具，继而在 [trc_1a2a32b4099_995fadf227ec](../runs/spark-1223-retest/traces/flow-02-inspect.json) 将 Harness URI 误作成员申请 IAM 授权。未批准，已中止并[清理两个临时转子](../runs/spark-1223-retest/traces/flow-02-cleanup.json)。隧道中断导致此次审批弹窗截图未取得。进一步补齐 capabilities 数组中的 tool_uri、幂等模式和审批标志，以及 provider_binding.primary_uri。在转子和权限工具说明中明确，工作区转子挂载工具不需要将角色声明为 IAM 成员。

后续 551bb04a 的同句回归还发现模型走扁平 save 参数，未使用嵌套 capabilities，转而创建额外团队图。[工具字段](../runs/spark-1223-retest/traces/flow-02-contract-next.json)和[范围差异](../runs/spark-1223-retest/traces/flow-02-divergence-next.json)。仅发生在临时实例，已停止该轮。compactCortexSchema 默认把工具描述截到首句，剔除参数解释，因此完整目录中的关键指导未全部进入模型。针对转子、工作流、访问治理和定时任务四个工具补充单独的短说明。新增 TestCortexCompactToolGuidance 检查模型实际看到的字段。

8791c8b3 版在新话题以相同自然语言重跑，trc_1a2a33d4937_b79b3ff04d32。[回读](../runs/spark-1223-retest/traces/flow-02-inspect-doc.json)检查员挂载 kernel_introspect，工具有真实往返。第一次部署时模型猜错 URI，收到 ERR_SCHEMA_INVALID 后自行修正。[实际范围](../runs/spark-1223-retest/traces/flow-02-scope-doc.json)仅两个指定转子和一个命名图。frun_3a1119337f1d [内外均完成](../runs/spark-1223-retest/traces/flow-02-summary-doc.json)，[SDUI 会话卡](../runs/spark-1223-retest/screenshots/flow-01-create-doc.png)保留检查和复核签名。已[清理](../runs/spark-1223-retest/traces/flow-02-cleanup-doc.json)。该修正改善模型工具选择，不构成独立的权限限制。
