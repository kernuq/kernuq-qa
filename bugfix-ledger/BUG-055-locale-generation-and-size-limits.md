# BUG-055 语言包生成不完整与整包容量不足

## 触发与证据

在设置页通过 Cortex 创建西班牙语语言包。原测试批次 `20261213-1542-dgx-qwen4-settings` 的 [locale.generate 记录](../runs/20261213-1542-dgx-qwen4-settings/traces/locale-runs.json) 显示模型输出解析失败、缺键回放被当成有效语言包，完整目录回放则触发大小限制。原调用没有保留独立 Trace ID，使用测试批次与方法定位。

## 原因与修复

- `internal/i18n/catalog.go` 原有固定 512 KiB 整包限制。整包与模型回复改为独立的运行时参数，范围与默认值在 `internal/i18n/locale_limits.json` 声明。三个管理入口共用持久化设置。
- `internal/transport/locales.go` 原有同步循环未校验全量键集合，模型输出失败会丢失已完成批次。`locale_generation.go` 加入结构化输出、逐批核验、重试拆分、断点及按来源摘要复用。
- 复测 `TestDGXQwenBatch` 还捕获到[脚本模板校验失败](../runs/20261213-1642-dgx-locale-limits/traces/template-before.log)。8 个可执行示例复用内置英文模板，旧包在前端也沿用内置代码。

## 复测

在 [DGX 独立实例](../runs/20261213-1642-dgx-locale-limits/report.html) 验证 Cortex 首批翻译、跨请求续跑和补译发布。最终目录 11,045 条，764,778 字节。预置 11,020 条，QWEN4 补译 17 条，8 条由内置模板提供。全量从零生成流程使用回放供给源。真实模型测试未覆盖全部文案的翻译质量。原有测试机服务保持原样。
