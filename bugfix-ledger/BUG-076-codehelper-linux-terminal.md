# BUG-076 Linux 受限终端启动即退出

状态为已修复，4090 独立副本验证通过。未修改宿主安全策略、系统工具、运行服务或既有构建目录。该专项验证的是 Linux 进程及真实 HTTP RPC 交互，外部 CLI 用测试夹具替代，不涉及浏览器。

## 复现与根因

在 Ubuntu 24.04.5 LTS、Go 1.26.9、amd64 上，原始 run-0 第 84 行在 resize 时返回 ERR_CONFLICT，run-2 第 74 行在 interrupt 后写入时返回 ERR_CONFLICT，第 133 行执行已审阅脚本返回 terminal_unavailable。三个终端均未持续存活，见[原始结果和中间版本](../runs/spark-1223-retest/traces/codehelper-4090-diagnosis.jsonl)。

1. 系统 /usr/bin/bwrap 存在且可执行。启用 PID、IPC、UTS、网络隔离及丢弃全部能力执行只读 true 探针时，报告 loopback 初始化操作被拒绝。宿主已配置专用 AppArmor profile 和管理员安装的 /usr/local/libexec/kernuq-sandbox/bwrap，同参数探针通过。两份 Bubblewrap 0.9.0 的 SHA-256 一致。专用目录和文件权限均为 0750，属于 root，普通账号无法修改。
2. 使用专用副本后，中断恢复和脚本执行通过。受限终端仍在进入 ready 之前退出。独立隔离测试给出 exit 14，表示测试夹具可以向合成文件系统中的工作副本父目录写入。宿主父目录没有暴露给进程。

## 修复和验收

仅 Linux codehelper 优先选用通过固定路径、逐级所有权、权限、文件类型、无额外文件能力和内容一致性检查的受限副本。专用目录或二进制对其他用户开放、存在可写祖先或链接、与发行版不同均不采用。未采用时仍执行原系统 Bubblewrap。沙箱启动失败不会改为无隔离命令。使用非递归只读重挂载约束合成根和 /tmp，保留既有工作副本与临时 HOME 的挂载模式、TMPDIR 以及原网络隔离策略。

在独立源码副本中，使用项目提供的 CGO 头文件参数和以下命令。终端、脚本、中断恢复均实际执行两次，六次全部通过。codehelper 全包 89 个顶层用例通过，另 16 个真实第三方 CLI 或其他平台专用用例由原测试条件跳过。见[回归证据](../runs/spark-1223-retest/traces/codehelper-4090-retest.jsonl)。

```sh
eval "$(./scripts/build-matrix.sh cgo-env)"
CGO_ENABLED=1 go test -race -p 4 -tags sqlite_omit_load_extension -count=1 -v ./internal/codehelper
CGO_ENABLED=1 go test -race -p 4 -tags sqlite_omit_load_extension -count=2 -run '^(TestCodeFleetRPCRestrictedTerminal|TestCodeFleetReviewedScript|TestCodeFleetRPC)$/^interrupt$' -v ./internal/transport
```

若主机没有可用的 Bubblewrap，或发行版升级后专用副本没有同步，宿主仍可能阻止启动。该修复不负责安装工具或变更命名空间策略。
