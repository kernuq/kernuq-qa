# BUG-078　长文转 Word 后表格和强调标记原样显示

Spark A，founder，Qwen4，trc_1a2a3466e6b_8bcf529a22aa。在 [O0](../cases/spark-office/README.md) 指定的教程中，前言之后另有与文件标题相同的一级标题，包含三张 Markdown 表格、强调文字、行内代码和围栏示例。

[重登预览](../runs/spark-1223-retest/screenshots/history-preview-tutorial.png)显示两次标题、表格竖线和双星号。internal/office/office.go 的 renderDOCX 只按行识别标题或列表，其他文本由 docxParagraph 写入单一文字片段。原有 ZIP 完整性和全文匹配无法发现该问题。验收另查原生表格节点、表格行数、标题出现次数和未处理的强调标记。

构建 4ec5b267 把分隔行、列表、引用、粗体与代码块转为 Word 结构，并仅去除首个与文档标题同名的一级标题。trc_1a2a34d8af2_9ff1ed5094c1 一次调用 office_generate，0 错误，12.729 秒完成。[工具轨迹](../runs/spark-1223-retest/traces/office-layout-traces.json)。下载 8,834 字节，压缩包、XML、摘要和内容一致。仅有一次标题、三张真实表格，行数分别为 4、7、8。[独立版式检查](../runs/spark-1223-retest/traces/office-layout-final.jsonl)与[原文逐行核对](../runs/spark-1223-retest/traces/office-source-final.jsonl)均通过。未在桌面版 Word 打开。

但[会话里的长文预览](../runs/spark-1223-retest/screenshots/layout-preview-tutorial.png)仍只显示表格边线。文件内容正确和页面能显示需要分别验证。前端检查扩展到宽窄屏三个表格的实际行数、父容器可见高度和弹窗宽度。

## 长文表格预览复测

[旧布局测量](../runs/spark-1223-retest/traces/table-before-table.jsonl)显示 1480 和 390 像素宽度下三张表格父容器的 clientHeight 均为 0。纵向 flex 面板把允许横向滚动的子容器压缩为两条边框。officePreview.tsx 与 app.css 将表格设为不可纵向收缩，保留表内横向滚动。

最终版本 6a0d1d2d+9a2f727dd3 用相同已保存附件再次打开。[逐表数值](../runs/spark-1223-retest/traces/table-after-table.jsonl)确认桌面宽度下容器分别为 130、229、261 像素，窄屏下为 229、545、380 像素，都与实际表格高度一致。弹窗不溢出。对照[桌面截图](../runs/spark-1223-retest/screenshots/table-after-table-1480.png)和[窄屏截图](../runs/spark-1223-retest/screenshots/table-after-table-390.png)。
