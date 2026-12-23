# BUG-080　用量维护取消时读取仍在写入的游标状态

在 4090 Linux amd64 上对隔离构建 6a0d1d2d+d798231cb2 执行 go test -race，TestUsageWriterFailureRepair 触发数据竞争。[竞态记录](../runs/spark-1223-cloudflow/traces/usage-race.txt)显示维护协程在 usage_invocations.go 第 209 行读导入进度时，批写协程仍在第 182 行执行 SQL Scan。验收需通过故障恢复用例、取消路径和 storage 全包竞态测试。

SubmitAuthoritativeTx 能在调用方取消时提前返回，事务闭包仍可能在使用 done。两个调用点原先无条件读取该变量。令最后的进度 UPDATE 失败，旧版 [Cortex、员工和应用三个子用例](../runs/spark-1223-cloudflow/traces/usage-uncommitted.txt)均在事务回滚时错误返回 finished=true。借电路径原本已在失败时提前返回。

在 6a0d1d2d+733ecf5c67 中，调用记录和两类参考历史仅在事务成功提交后读取 done。保留全局批写与取消机制。新增四类导入失败及重试断言，[本机定向竞态用例](../runs/spark-1223-cloudflow/traces/usage-retry.jsonl)各十次成功。4090 上 storage 全包及[其他包的竞态门禁](../runs/spark-1223-cloudflow/traces/gates.jsonl)通过。
