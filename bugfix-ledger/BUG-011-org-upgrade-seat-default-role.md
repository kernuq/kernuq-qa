# BUG-011：组织架构 `org.upgrade_seat` 未设缺省角色致待激活联系人升级正式账号报 `ERR_PERMISSION_DENIED`

- **发现阶段**：Phase 1 · 战役 1（`C1-08a-org-and-human-seats`）
- **严重级别**：High（组织架构席位开通与转正核心流程）
- **状态**：已修复并回归验证通过

## 1. 触发场景与复现证据

在 `C1-08a` 第 4 步中，先创建 `seat_mode="contact"` 的待激活联系人席位（默认 `role="external_guest"`），随后调用 `manage_organization(action="upgrade_seat", id="human://group_hq/east_branch/qa_intern_wang", username="qa_intern_wang", password="...")` 将其升级为正式员工账号（未显式传 `role`），内核返回：
`ERROR: [ERR_PERMISSION_DENIED] cannot assign this account role`。

## 2. 根因代码定位

`internal/admin/console_workspace_directory.go`（`mutateConsoleDirectory` -> `case "org.upgrade_seat":`）：
- `addConsoleSeat` 对 `active` 席位写了 `if role == "" { role = iam.RoleMember }`；
- 但 `org.upgrade_seat` 漏掉了缺省角色回填逻辑，当调用方未传 `req.Role` 时直接拿空字符串 `""` 去调 `canManageDirectoryMember(caller, "")`，恒返回 `false` 并抛出权限拒绝！

## 3. 修复方案

在 `case "org.upgrade_seat":` 中增加缺省角色推导：若调用方未显式传 `req.Role`，当原联系人席位已预设合法内部角色（非 `external_guest`）时继承原角色，否则默认升级为 `iam.RoleMember`。
