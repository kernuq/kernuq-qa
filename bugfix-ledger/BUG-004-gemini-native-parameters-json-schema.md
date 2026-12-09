# BUG-004：Google Gemini 原生 REST 适配器对复杂 Tool JSON Schema 返回 `HTTP 400`

- **发现阶段**：Phase 1 · Preflight 动力矩阵（`gemini_generate_content`）
- **严重级别**：High（多模型原生协议兼容性）
- **状态**：已修复并回归验证通过

## 1. 触发场景与报错现象

通过 `generativelanguage.googleapis.com/v1beta` 原生 `:streamGenerateContent` 驱动挂载完整 Cortex 工具目录的 `GeminiProvider` 时，上游返回 `HTTP 400`。

## 2. 根因代码定位

`internal/provider/gemini.go`：
- 原实现将标准 JSON Schema 放入旧版 OpenAPI 子集字段 `functionDeclarations[].parameters`；
- Gemini 旧版 `parameters` 字段拒绝未声明子属性的嵌套开放对象（如 `{"type": "object"}` 无 `properties`）及部分数值校验关键字，而 Gemini `v1beta` 专门提供了完整支持标准 JSON Schema 的 `parametersJsonSchema` 字段。

## 3. 修复方案

1. 在 `internal/provider/gemini.go` 中将 `FunctionDeclaration` 切换为 `parametersJsonSchema`，配合 `cleanGeminiJSONSchema` 递归清理 `$schema` / `$id` 元字段；
2. 对非 2xx 响应读取受限错误体并脱敏 API Key，提升协议排障可观测性。

## 4. 回归验证

- Preflight `engine-gemini-native`（`gemini-3.5-flash-lite`）挂载全量 Cortex 工具目录一次流式调用 `kernel_status` 在 ~2.3s 内通过。
