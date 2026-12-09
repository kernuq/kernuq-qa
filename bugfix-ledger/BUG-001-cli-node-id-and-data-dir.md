# BUG-001：部分 `--config` 覆盖致 `node_id` 为空及 `kernuq serve` 缺少 `--data-dir` 参数

- **发现阶段**：Phase 1 · Preflight 三端自省对称校验（`CLI` == `MCP` == `RPC`）
- **严重级别**：Medium（配置与 CLI 契约完整性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与报错现象

在自测沙箱以最小化 `--config` 启动 `kernuq serve` 时：
1. `kernuq serve` 命令行不支持显式 `--data-dir` 标志（无法直接从命令行指定隔离实例的数据目录）；
2. 当 `config.yaml` 仅覆盖端口与模式而未显式填写 `kernel.node_id` 时，`system.introspect` 与 `kernuq inspect --json` 返回 `node_id: ""`，破坏节点标识非空不变量。

## 2. 根因代码定位

- `pkg/kernuqcli/main.go`：解析 `--config` 后未对空白 `cfg.Kernel.NodeID` 回填默认值 `"knq-node-hq-01"`，且 `serve` 参数解析器未绑定 `--data-dir`。
- `pkg/kernuqcli/help.go`：`serve` 结构化帮助缺少 `--data-dir` 说明。

## 3. 修复方案

1. 在 `pkg/kernuqcli/main.go` 中为 `kernuq serve` 增加 `--data-dir` 参数覆盖，并在 `strings.TrimSpace(cfg.Kernel.NodeID) == ""` 时回填默认节点 ID `"knq-node-hq-01"`。
2. 同步更新 `pkg/kernuqcli/help.go` 结构化帮助文档，确保 `kernuq serve --help` 完整披露该标志。

## 4. 回归验证

- `VerifySymmetricIntrospectionOracle` 校验 `CLI`、`MCP`、`RPC` 三端 `node_id == "knq-node-hq-01"`、13 个 KSP 协议族与 24 个运行时模块 100% 对称通过。
