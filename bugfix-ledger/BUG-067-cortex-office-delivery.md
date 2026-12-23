# BUG-067　Cortex 无法生成 Office 附件

Spark A 主实例，6a0d1d2d，founder，本机 Qwen4。原问题“做成 WORD 格式的文档”对应 trc_1a2a2e037ab_32b98cb26f7e，共 22 次工具调用、11 个错误。隔离 shell 中 base64 报 Permission denied，脚本中 atob 不存在，最后 ERR_BUDGET_EXHAUSTED。前一轮 PDF 也耗尽预算。调试台[截图](../runs/spark-1223-baseline/screenshots/office-original-trace.png)和[脱敏轨迹](../runs/spark-1223-baseline/traces/office-download.json)。

浏览器 [O1](../cases/spark-office/README.md) 另行验证。trc_1a2a30624cf_91c67ce15167 精确检索 office_generate 返回 0，能力检索只匹配了应用和模式切换，见[截图](../runs/spark-1223-baseline/screenshots/office-tool-search.png)。原生生成器位于 internal/drivers/builtin/office_tools.go，Cortex 的 buildCortexTools 未注册对应工具。缺少使生成结果进入资产和会话的交付逻辑。

首轮集成版 6a0d1d2d+140fa2bce5 在原主实例重试 O2，seq 18。本地 Qwen4 仅调用一次 office_generate，零失败。下载、字节数、摘要、解压、中文正文及预览均正确，[独立检查](../runs/spark-1223-retest/traces/office-first-inspection.jsonl)仍发现一级标题缺少大纲样式。工具实际提交了 Markdown 一级标题，但 internal/office/office.go 的 docxParagraph 丢弃了样式参数，只通过字号和加粗模拟标题。

首轮 O3 的模型输入把部分列分隔符写成了单元格，还把合计公式挤到下一行。结果为一次交付三份工作簿，指定文件名的那份缺少两个数值。另两份修正了数值却改了文件名。[工作簿逐份检查](../runs/spark-1223-retest/traces/office-first-workbook.jsonl)及[界面](../runs/spark-1223-retest/screenshots/office-excel.png)。工具将工作簿当纯文本回读导致一次 ERR_INVALID_ARGUMENT。

首轮 O5，seq 21。生成的 PDF 正文正常，Qwen4 传递了标题和正文但没有指定 filename。原接口从标题推断出的“抽检.pdf”漏掉用户明确要求的文件名前缀。修订面向模型的必填字段并要求原样保留明确文件名。

第二轮 O3，seq 27。首次不等宽被拒，第二次虽为等宽，模型仍把数组分隔符当作内容。逐项检查发现数值缺失。单表补充明确的制表符分列、换行分行入口，保留多表结构，拒绝误入单元格的数组边界。

## 回归结果

- Cortex 挂载原生 office_generate，按当前存储与调用者权限上传，并据文件回执绑定附件。未提高 founder 的宿主机权限。第二轮 Word 大纲、PDF 文件名与正文、两张幻灯片通过，见[独立检查](../runs/spark-1223-retest/traces/office-final-files.jsonl)。
- trc_1a2a338474c_7138981d6c39 针对原教程的转换耗尽预算。其原文在第 13 轮，最近六轮摘要不含该文。新增按标题匹配本次授权历史快照及引用上一轮的入口。trc_1a2a33d2dd4_370db56936c8 先选上一轮，再按标题取到原文，[错误地交付两个同名附件](../runs/spark-1223-retest/screenshots/delivery-tutorial.png)。[逐行核验](../runs/spark-1223-retest/traces/office-tutorial-diff.jsonl)发现前者只匹配 1 行，后者匹配 118 行。标题匹配时现已禁止相邻回复替代。
- 构建 99c39207 中 trc_1a2a3466e6b_8bcf529a22aa 仅一次调用，工具错误为零，[生成单份教程](../runs/spark-1223-retest/screenshots/verified-tutorial.png)。[六章、118 行和全部大纲的比对](../runs/spark-1223-retest/traces/office-source-ready.jsonl)通过。表格、粗体与重复标题的版式问题单列 [BUG-078](BUG-078-docx-markdown-layout.md)。
- trc_1a2a346ae6e_69c7a4e3ae72 一次调用交付一份库存工作簿，打开 XML 校验 12、3 和 SUM(B2:B3)，[重新登录预览](../runs/spark-1223-retest/screenshots/history-preview-excel.png)一致。[工具次数](../runs/spark-1223-retest/traces/office-final-traces.json)与[错误和重复草稿清理](../runs/spark-1223-retest/traces/office-cleanup.jsonl)分开核对。
