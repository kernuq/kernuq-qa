# BUG-013：`cortex_pipeline_debugger.go` 编队拓扑解析未展开 `nested_formation` 且未处理 `human_seat` 节点

- **发现阶段**：Phase 2 · 战役 5（`C5-01-hybrid-nested-formation-and-cycle-guard`）
- **严重级别**：High（人机混编与嵌套流水线试车调试执行器）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

`specs/formation.schema.json` 定义了三种合法编队节点类型：`micro_agent`、`human_seat`（`human_seat_spec`）与 `nested_formation`（`sub_formation_uri`）。但在 `internal/transport/cortex_pipeline_debugger.go` 的 `resolvePipelineTopology` 中：
1. 仅解析了 `harnesses` 字段，遇到 `nested_formation` 节点时未递归加载 `sub_formation_uri` 子编队，也缺少循环嵌套防死锁检测；
2. 遇到 `human_seat` 节点时将其误当作无 Harness 的 `micro_agent` 调用大模型，而非挂起等待人工审批门禁或模拟人工席位放行。

## 2. 修复方案

1. 新增 `resolvePipelineTopologyVisited`（携带 `visitedFormations` 环路检测集合，命中自环或互环立即返回 `ERR_LOOP_DETECTED`），对 `nested_formation` 递归展开子编队节点并保留拓扑边类型；
2. 对 `human_seat` 节点解析 `human_seat_spec`（`assignee_uri`、`interaction_kind`），在 `runPipelineTestbench` 中支持实时人工审批断点门禁挂起、改写交接意见及检查点 VFS 归档。
