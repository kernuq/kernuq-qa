# BUG-018：`console.access.role_save` 新建自定义角色时传入可读 Slug ID 被误判为更新不存在对象

- **发现阶段**：Phase 3 · 战役 6 预审（`internal/transport/access_policy.go`）
- **严重级别**：Medium（Cortex 权限编排 `manage_access_control(save_role)` 可用性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

`mutateAccessRole`（`internal/transport/access_policy.go`）在 `id != ""` 时无条件执行 `requireCustomRole`，导致 Cortex 通过 `manage_access_control(action="save_role", id="qa_dept_operator", ...)` 创建带语义化 ID 的新角色时直接命中 `sql.ErrNoRows` 返回“对象不存在”。

## 2. 修复方案

更新 `mutateAccessRole`：
1. 若传入 `id` 命中系统内置角色（`group_owner`、`company_admin`、`dept_lead`、`member`、`external_guest`），明确拒绝覆写；
2. 若 `access_roles` 中已存在该 `id`，校验其 `workspace_unit == root` 防止跨租户覆写；
3. 若 `sql.ErrNoRows`，允许以该自定义 `id` 在当前企业根组织下新建角色。
