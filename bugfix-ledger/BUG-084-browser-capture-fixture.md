# BUG-084　模拟浏览器未应答首帧请求导致 VFS 用例超时

Linux amd64 4090 在 9772ec44f2 上运行 `go test -race -count=30 ./internal/drivers/builtin -run '^TestBrowserComputerUseToolCompactSchemaAndFullLifecycle$'`，与全包测试相同的 [fs_list 超时](../runs/spark-1223-cloud-chain/traces/client-failure.txt)复现一次。这是进程内测试，没有会话 Trace ID。

在 `computer_use_tools_test.go` 中模拟端确认连接后，第一帧有时尚未到达，驱动请求 screen.capture_once，模拟端没有应答。截图消耗整个上下文时限，下一次 vfs.stat 才暴露错误。如今模拟端在该请求到达后发送图像，再按同一个 ID 应答。移除应答可重复触发错误。没有改变生产驱动和五秒限时。

4ed338dd24 在同一 4090 上以 `-count=100` [连续通过](../runs/spark-1223-cloud-chain/traces/client-rerun.txt)。本机同样通过 100 次。另以 1.5 秒的首帧延迟验收两次，fs_list 前的上下文仍然有效。
