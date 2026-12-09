# BUG-025: `manage_organization` 参数歧义导致子部门成员误挂根组织与 `department` 枚举拒收

- **发现阶段 / 战役**：Phase 3 · `C6-01-three-tier-scoped-rbac`
- **严重级别**：**Critical**（权限作用域落点漂移）
- **涉及文件**：
  - `kernuq/internal/transport/console_cortex_crud_tools.go`
  - `kernuq/internal/admin/console_workspace_directory.go`
  - `kernuq/protocols/catalogs/cortex_tools.yaml`

## 1. 现象复现

在 `C6-01` 多子公司三级 RBAC 测试中，真实大模型在执行“在子公司 `sub_alpha` 下开通分公司管理员 `qa_admin_chen`”指令时：
1. 先调用 `save_unit(kind="department")` 被 `saveConsoleUnit` 拒绝（仅接受缩写 `"dept"`），额外消耗一轮自省重试；
2. 随后调用 `save_member(id="qa_admin_chen", slug="sub_alpha", username="qa_admin_chen")`（将 `slug` 误解为父级组织单元简称并省略了 `parent`），导致 `save_member` 默认将 `parent` 兜底为根组织 `org://unit/group_hq`，使分公司管理员越级落入集团根节点，进而具备删除兄弟子公司 `sub_beta` 资源的越权范围。

## 2. 根因与修复方案

1. **枚举同义兼容**：在 `saveConsoleUnit`（`console_workspace_directory.go`）中同时接受 `"dept"` 与 `"department"` 并统一落盘为 `"department"`。
2. **父节点解析与 `id`/`slug` 智能消歧**：在 `console_cortex_crud_tools.go` 中新增 `resolveCortexOrgUnitParent`，支持简写父节点名自动关联已存在的 `org_units`；当 `save_member` 未传 `parent` 且 `slug` 命中已有组织单元而 `id`/`username` 为独立成员标识时，自动将 `parent` 还原为目标组织单元 URI，并将成员 `slug` 修正为账号自身标识。
3. **契约描述加固**：在 `protocols/catalogs/cortex_tools.yaml` 中明确标注 `parent` 与 `slug` 的语义边界。
