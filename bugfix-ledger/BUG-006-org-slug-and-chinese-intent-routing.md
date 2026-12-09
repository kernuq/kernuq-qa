# BUG-006：组织架构下划线 Slug 正则拦截、成员席位缺省值及中文领域意图词缺失

- **发现阶段**：Phase 1 · 战役 1（`C1-08a`、`C1-08b`、`C1-12b`）
- **严重级别**：Medium（组织架构 CRUD 与纯中文意图工具发现）
- **状态**：已修复并回归验证通过

## 1. 触发场景与报错现象

1. 创建子部门 `east_branch` 或成员 `qa_lead_li` 时，`consoleSlugRE` 仅允许连字符 `-` 而拒绝下划线 `_`，且 `save_unit` 在传入非 URI `id` 时误走更新分支、`save_member` 在自然语言未显式指定 `email` 时因空字段校验失败；
2. 用户以纯中文说出“智能导管”、“业务流水线”、“控制阀”、“隔离沙箱”而不带英文 `conduit` / `formation` 时，按需加载的二级工具目录未能命中对应领域工具。

## 2. 根因代码定位

- `internal/admin/console_workspace_directory.go`：`consoleSlugRE` 正则未包含 `_`；
- `internal/transport/console_cortex_crud_tools.go`：`manage_organization` 对 `save_unit` / `save_member` 缺少简写字段（`id` -> `slug`、缺省 `slug` / `email`）归一化；
- `internal/transport/console_cortex_tools.go` & `protocols/catalogs/cortex_tools.yaml`：按需意图激活关键词表缺少“智能导管”、“导管”、“流水线”、“产线”、“沙箱”、“阀门”、“控制阀”、“影子”等高频中文业务词。

## 3. 修复方案

1. 扩展 `consoleSlugRE` 允许下划线 `_`；在 `manage_organization` 中为新建部门与成员席位补齐 `id` -> `slug` 及缺省联系邮箱归一化；
2. 补齐中英文领域意图路由词，确保纯中文自然语言指令 100% 挂载对应 `manage_*` 工具。

## 4. 回归验证

- `C1-08b`（纯中文“业务流水线”）、`C1-12b`（纯中文“智能导管”）、`C1-04`（“控制阀/设备影子”）、`C1-08a`（多级部门与席位升级）全部命中正确工具并通过验证。
