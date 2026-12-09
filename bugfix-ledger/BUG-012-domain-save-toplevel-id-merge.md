# BUG-012：`domain.save` 在嵌套 `domain` 对象与顶层 `id`/`title` 混传时漏合入顶层标识致报 `invalid domain ID`

- **发现阶段**：Phase 1 · 战役 1（`C1-12c-res-app-wasm-domain`）
- **严重级别**：Medium（L7 域名资源 CRUD 参数兼容性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与复现证据

在 `C1-12c` 中，Cortex 调用 `manage_domains({"action": "save", "id": "qa-vhost", "title": "QA 门户域名", "domain": {"hostname": "qa-portal.kernuq.local", "target_kind": "script", "target_uri": "res://script/qa-echo"}})` 时：
- `domainRPC` 顶层已从 `p["id"]` 提取出 `rawID = "qa-vhost"` 用于权限校验；
- 但进入 `case "domain.save":` 后仅解码了内层 `p["domain"]`（其中不含 `id`），导致 `req.ID == ""` 触发 `invalid domain ID (use lowercase letters, digits, and hyphens)`。

## 2. 根因代码定位

`internal/transport/domains.go`（`case "domain.save":` 第 690–702 行）：解码 `p["domain"]` 后未将外层 `rawID`、`p["title"]`、`p["hostname"]`、`p["target_kind"]`、`p["target_uri"]` 回填至空缺字段。

## 3. 修复方案

在 `(&req.DomainSpec).Normalize()` 之前，对空缺的 `ID`、`Title`、`Hostname`、`TargetKind`、`TargetURI` 回填顶层同名参数，实现扁平与嵌套两种调用形态的无损兼容。
