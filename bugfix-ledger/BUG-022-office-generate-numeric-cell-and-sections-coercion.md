# BUG-022：`tool://builtin/office_generate` 对 Excel 数字单元格（`sheets[].rows`）强绑定 `[][]string` 导致真实大模型报 JSON 反序列化错误且忽略 `headers`/`sections`

- **发现阶段**：Phase 3 · 战役 7（`C7-01-seed-live-cards-and-office-4suite`）
- **严重级别**：High（原生 Office 四件套商业交付核心工具链）
- **状态**：已修复并回归验证通过

## 1. 触发场景与问题现象

当真实大模型调用 `office_generate` 生成 `.xlsx` 财务报表并传入自然的数字单元格（如 `"rows": [["Pro", 1200, 540]]`）时，`internal/drivers/builtin/office_tools.go` 直接向 `office.Spec`（其中 `SheetSpec.Rows` 类型为 `[][]string`）执行严格 `json.Unmarshal`，立即报错：
`[ERR_INVALID_ARGUMENT] invalid office_generate parameters: json: cannot unmarshal number into Go struct field SheetSpec.sheets.rows of type string`。

此外，当模型传入结构化的 `sheets[].headers` 或 Word/PDF 常用的 `sections: [{heading, body}]` 时，未合并进 `rows` 首行与 `markdown` 正文，导致生成文档丢失表头或章节内容。

## 2. 修复方案

在 `internal/drivers/builtin/office_tools.go` 新增 `normalizeOfficeGenerateArgs`：
1. 将 `sheets[].headers` 与 `sheets[].rows` 中的数值、布尔及空值无损格式化为字符串数组（`office.Render` 内部自动识别数字字符串与 `=` 公式并输出标准 Excel `<c t="n">` 数值单元格）；
2. 在 `markdown` 缺省时自动将 `sections`（`heading` + `body`）或 `content` 组装为标准 Markdown 章节；对 `slides[].bullets` 同步支持非字符串标量归一化。
