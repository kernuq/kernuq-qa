# BUG-061 (BUG-008): `formation.deploy` 允许保存 `kind: "mesh"` 黑板共识边，但 `formation.run` 运行期尚未接线直接拒绝执行

- **严重程度 (Severity)**: `Low`
- **所属模块 (Module)**: `formation_swarm / mesh_edge`
- **发现套件 (Suite)**: `suite_03`
- **发现时间**: `2026-12-18T16:50:51.697055`

## 1. 问题现象 (Symptom)
`specs/formation.schema.json` 与 `formation.deploy` 均允许创建包含 `kind: "mesh"`（带 `topic` 与 `mesh_policy`）的编队且模块文档宣称“执行 pipe / delegate / mesh 多智能体超图”，但调用 `formation.run` 启动该编队时预检直接返回错误拒绝运行。

## 2. 复现步骤 (Reproduction Steps)
1. 调用 `formation.deploy` 部署含 `edges: [{"from":"n_a","to":"n_b","kind":"mesh","topic":"架构选型共识辩论"}]` 的合法编队（成功返回 `rev: 1`）；
2. 调用 `formation.run` 运行该编队，直接报错无法启动。

## 3. 实测证据 (Live Evidence)
```json
{
  "deploy_result": {
    "committed": true,
    "new_revision": 1,
    "rev": 1,
    "uri": "org://formation/qa-wf-mesh-debate"
  },
  "run_error": {
    "code": -32000,
    "ksp_code": "ERR_INVALID_ARGUMENT",
    "message": "[ERR_INVALID_ARGUMENT] 当前无法执行网状连接（n_a → n_b），请使用明确的有向连线。"
  }
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/formation` 与 `formation.run` 预检器：虽然 `Coordinator.ExecuteMeshBlackboard` 已有底层实现，但 `formation.run` 阶段展平器仍将 `mesh` 边拦截未接入正式调度。
