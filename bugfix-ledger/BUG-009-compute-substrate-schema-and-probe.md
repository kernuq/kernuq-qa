# BUG-009：`compute://*` 计算基底简写归一化缺失与 `catalogProbe` 未实现 `compute` 连通性探测

- **发现阶段**：Phase 1 · 战役 1（`C1-03-compute-substrate`）
- **严重级别**：Medium（KCEP 计算基底 CRUD 与连通性探测闭环）
- **状态**：已修复并回归验证通过

## 1. 触发场景与报错现象

1. Cortex 调用 `manage_compute_substrates(action="save")` 传入常见简写 `{"kind": "local_posix", "workdir": "..."}` 时，被 `specs/compute.schema.json`（要求 `substrate_kind` + `local_host_config.workspace_root` 且 `additionalProperties: false`）拒绝；
2. 保存成功后继续调用 `manage_compute_substrates(action="probe")`（底层路由至 `resource.test` -> `catalogProbe`）时，`catalogProbe` 的 `switch r.Category` 未处理 `"compute"` 分支，落入 `default` TCP 探测分支报错 `该资源尚未配置可用的连通性探测驱动`。

## 2. 根因代码定位

- `internal/transport/console_cortex_crud_tools.go`（`case "manage_compute_substrates":`）：缺少 `normalizeCortexComputeDoc`；
- `internal/admin/console_catalog_resources.go`（`catalogProbe`）：缺少 `case "compute":` 基底探活分支。

## 3. 修复方案

1. 在 `console_cortex_crud_tools.go` 新增 `normalizeCortexComputeDoc` 与 `normalizeComputeSubstrateURI`，将 `kind`（`local_posix`/`local_host`/`sandbox`/`ssh`/`cloudflare`/`docker`/`wasm`）与 `workdir` 规范映射为符合 `compute.schema.json` `allOf` 约束的标准文档，并强制保持 `fail_closed: true`；
2. 在 `console_catalog_resources.go` 的 `catalogProbe` 中补齐 `case "compute":`（对 `local_host` 校验工作目录存在且可访问，对 `docker_container`/`cloudflare_sandbox`/`remote_ssh`/`custom_sandbox`/`browser_wasm` 校验对应端点/凭据配置），并将探活延迟写入 `console_resource_probes`。
