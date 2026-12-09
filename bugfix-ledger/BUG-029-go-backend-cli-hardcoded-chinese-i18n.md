# BUG-029: Go 后端与 CLI 源码硬编码中文文案及 `/portal/rpc` 缺失上下文语言注入导致多语言切换残留中文

- **发现阶段 / 战役**：Code Review & 战役 8（`FC-10` 全栈多语言 `en` / `zh-CN` 浏览器与接口实测）
- **严重级别**：**High**（破坏 `en` / `zh-CN` / `res://locale/*` 动态语言包全栈切换能力）
- **涉及文件**：
  - `kernuq/internal/i18n/{catalog.go,backend.go,backend_test.go,catalogs/en.json,catalogs/zh-CN.json}`
  - `kernuq/internal/storage/store.go`
  - `kernuq/internal/transport/{rpc_gateway.go,employee.go,locales.go,...}`（共 59 个传输网关文件）
  - `kernuq/internal/admin/*` 及 `internal/{provider,drivers/builtin,computeruse,tunnel,cluster,scripthost,loop,formation,...}/*`（共 80 个内核文件 + 3 份独立 `//go:embed` HTML 模板）
  - `kernuq/pkg/kernuqcli/{help.go,main.go,listen_cli.go,instances.go,domain_wasm_cli.go,trace_cli.go,codex_acp.go}`
  - `kernuq/scripts/verify-oss-boundary.mjs`

## 1. 现象复现

1. 当客户端携带 `X-Kernuq-Locale: en`、`Accept-Language: en-US` 或用户保存英文偏好调用 `/rpc` 与 `/portal/rpc`（如 `portal.composer.powers`、权限拒绝提示、参数校验报错、审计摘要、虚拟工位 HITL 通知、`/c/{lease_id}` 与 `/t/{tunnel_id}` 门户页）时，响应体中仍返回大量硬编码在 `.go` 源码中的中文字符串。
2. 在命令行设置 `KERNUQ_LANG=en` 执行 `kernuq ps`、`kernuq stop`、`kernuq listen status` 等生命周期命令时，部分状态提示仍输出硬编码中文。
3. `internal/i18n` 原先直接依赖 `*storage.Store`，导致 `internal/storage`、`internal/provider`、`internal/drivers/*` 等底层子包若引用 `internal/i18n` 会产生 Go 包循环依赖；同时 `/portal/rpc`（`handleEmployeeRPC`）及普通 HTTP 入口尚未注入 `i18n.WithLocale`。

## 2. 根因与修复方案

1. **解耦 `internal/i18n` 消除循环依赖并补齐动态语言包缓存**：在 `internal/i18n/catalog.go` 中以轻量 `LocaleStore` 接口替代 `*storage.Store` 直接依赖，新增线程安全动态语言包内存缓存（`Publish` / `Notify` 时自动失效刷新），并暴露 `i18n.CtxT`、`i18n.CLIT`、`i18n.DefaultT` 与 nil-safe `(*Service).Preference`。
2. **全入口请求语言上下文注入**：在 `rpc_gateway.go`（全 HTTP 请求与 `/rpc`）及 `employee.go`（`/portal/rpc` 与员工端 SSE）统一按 `X-Kernuq-Locale > 用户持久化偏好 > Accept-Language > Default` 注入 `i18n.WithLocale(ctx, locale)`。
3. **全仓 140+ Go 文件词条 1:1 迁移与双门禁固化**：将 CLI 与后端全部用户可见文案抽离并 1:1 对齐写入 `en.json` 与 `zh-CN.json`（新增 1,656 条词条，双语词库总计 8,064 条，0 `<`/`>` 违规与 100% `{placeholder}` 参数对齐），将 `/c/{lease_id}` 与 `/t/{tunnel_id}` 内联 HTML 抽离为独立 `//go:embed` 资产；在 `TestZeroHardcodedCJKAcrossGoSourceTree` 与 `scripts/verify-oss-boundary.mjs` 中启用全仓 `cmd/`、`pkg/`、`internal/` Go AST 零硬编码中文强制门禁。
