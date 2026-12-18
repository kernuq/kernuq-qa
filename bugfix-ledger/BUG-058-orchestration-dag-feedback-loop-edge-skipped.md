# BUG-058 (BUG-005): 编排 DAG 中的 `feedback_loop` (`max_iterations: 3`) 回环边在运行时被拓扑排序直接跳过，仅执行单次前向传递

- **严重程度 (Severity)**: `Medium`
- **所属模块 (Module)**: `tri_modal_orchestration / feedback_loop`
- **发现套件 (Suite)**: `suite_02`
- **发现时间**: `2026-12-18T16:22:57.684569`

## 1. 问题现象 (Symptom)
Schema 与校验器允许配置 `edge_kind: "feedback_loop"` 及 `max_iterations: 1..5`，但在实际执行编排管线时，回环节点仅被执行 1 次（`[PASS_A]` 计数为 1），未按 `max_iterations` 进行迭代返工。

## 2. 复现步骤 (Reproduction Steps)
1. 保存包含 `l_s1 -> l_s2` 及 `l_s2 -> l_s1 (edge_kind='feedback_loop', max_iterations=3)` 的 `api_service` 编排；
2. 调用 `POST /v1/chat/completions` (`model='knq-api-loop-check'`)；
3. 返回内容中 `[PASS_A]` 与 `[PASS_B]` 仅出现 1 次。

## 3. 实测证据 (Live Evidence)
```json
{
  "output": "user: START [PASS_A] [PASS_B]",
  "pass_a_count": 1
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/orchestrations.go:523`：`topologicalPrimaryOrder` 为防止死循环直接跳过了 `feedback_loop` 边，且 `executeOrchestrationPipeline` 未在子图上按 `max_iterations` 执行回环迭代。
