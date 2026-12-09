# BUG-021：`console.access.grant_save` 权限等级枚举别名（`read`/`collaborate` vs `view`/`use`）不一致及跨子公司授权供给源默认回退缺失

- **发现阶段**：Phase 3 · 战役 6（`C6-01-three-tier-scoped-rbac`）
- **严重级别**：High（多子公司分级管理员 RBAC 资源前缀授权与供给源解析）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

在搭建多子公司分级权限沙盘时，集团超管向子公司管理员 `qa_admin_chen`（`org://unit/group_hq/sub_alpha`）授予 `provider://llm/*` 的 `collaborate` 权限：
1. KSP 标准权限枚举（`iam.PermissionLevel` 及 `protocols/catalogs/cortex_tools.yaml`）使用 `read` / `collaborate` / `manage`，但 `saveEmployeeGrant`（`internal/transport/access_policy.go`）仅校验内部 UI 存储值 `view` / `use` / `manage`，导致传入 `collaborate` 或 `read` 时被拒绝为“无效资源权限”；
2. 分公司管理员首次进入控制台尚未写入个人 `console_profiles.provider_uri` 时，`ResolveConsoleProviderURI`（`internal/admin/console_workspace_provider.go`）在 `uri == ""` 分支未从已获授权的可读 `records` 中回退选取可用供给源，报错 `[ERR_NOT_FOUND] selected model provider is unavailable`。

## 2. 修复方案

1. 在 `saveEmployeeGrant`（`internal/transport/access_policy.go`）中无损对齐 KSP 标准等级别名（`read -> view`、`collaborate -> use`）；
2. 在 `ResolveConsoleProviderURI`（`internal/admin/console_workspace_provider.go`）缺省回退链中，若当前作用域无显式槽位绑定，自动回退至当前调用者已获授权的首个可用供给源记录。
