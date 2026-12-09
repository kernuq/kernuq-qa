# BUG-040: `accessTargets` 遗漏 `sdui_view` / `ui_widget` / `asset` 且 `grant_resource` 未将 `human` / `org_unit` 归一化至 `member` / `unit` 导致 `ui://biz/*` 授权报不存在或无效主体

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-02` 全栈子系统 RBAC 精细化资源授权步骤）
- **严重级别**：**High**（导致 Cortex 在为员工授予 `ui://biz/*` 自定义业务视图或 `vfs://ui-widgets/*` 组件权限时反复报无记录或主体类型错误）
- **涉及文件**：
  - `kernuq/internal/transport/access_policy.go`
  - `kernuq/internal/transport/console_cortex_crud_tools.go`

## 1. 现象复现

在 `LH-02` 中，Cortex 创建员工 `aurora_analyst` 后调用 `manage_access_control(action="grant_resource", target_uri="ui://biz/aurora_finops", subject_kind="human", subject_id="aurora_analyst", level="read")` 连续失败，被迫尝试多种变体与诊断查询。

## 2. 根因与修复方案

- **根因**：
  1. `access_policy.go` 的 `accessTargets` SQL 视图仅筛选了部分 `resources.category`，遗漏了 `sdui_view`（`ui://biz/*`、`ui://custom/*`）、`wasm`、`offer`、`plan`、`orchestration`、`domain` 以及 `ui_widget_registry`（`vfs://ui-widgets/*`）与 `assets`（`vfs://*`），且不允许在自定义 `ui://biz/*` 视图首次落盘前预登记授权；
  2. `saveEmployeeGrant` 仅接受 `"member" | "unit" | "role"` 三种 `subject_kind`，而大模型按 KSP URI 协议习惯高频传入 `"human" | "user"` 或 `"org_unit" | "org" | "department"`。
- **修复**：
  1. 扩展 `accessTargets` 完整覆盖 `sdui_view`、`wasm`、`offer`、`plan`、`orchestration`、`domain`、`ui_widget_registry` 与 `assets`，并允许对合法的 `ui://builtin/*`、`ui://biz/*`、`ui://custom/*` 视图 URI 执行预授权（归属当前工作区根组织）；
  2. 新增 `normalizeGrantSubjectKind`，在 `access_policy.go` 与 `console_cortex_crud_tools.go` 统一将 `human/user/employee -> member`、`org_unit/org/department -> unit` 无损归一化，并支持按用户名/显示名/部门 Slug 自动解析完整 KSP URI。
