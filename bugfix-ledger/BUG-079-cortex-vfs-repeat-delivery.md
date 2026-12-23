# BUG-079　要求附上文本时重复上传并触发删除审批

Spark A 隔离实例，6a0d1d2d+9a2f727dd3，founder 和本地 Qwen4，阿里云 OSS。提交 [V1](../cases/spark-office/prompts.json) 要求写入、读回并交付同一文本。跟踪 trc_1a2a35da215_770ac7cbef5f 显示首次 write_text 未传 deliver，读回后又用相同参数加 deliver=true 调用，随后试图删除首份文件。[独立证据](../runs/spark-1223-cloudflow/traces/oss-duplicate.json)显示两份 19 字节对象。测试员在[审批卡](../runs/spark-1223-cloudflow/screenshots/oss-text-confirm.png)上选择[拒绝](../runs/spark-1223-cloudflow/screenshots/oss-vfs-deny.png)，未批准删除。下一条 Word 任务单独完成，旧审批仍在。

默认交付与显式要求交付在同一轮的效果相同，但原始参数不同，造成收据未命中，隐式上传再次分配 UUID。验收要求仅一个 OSS 对象、一个资产、一张可打开的附件卡，按返回的 URI 读回原文，且不要求删除。保留不同内容、不同轮次、明确不交付及删除审批的既有边界。

首次点击后页面还在提交，后续登录重试，确认 [runs.respond 的最终落库状态](../runs/spark-1223-cloudflow/traces/before-decision.json) 为 web_ui 拒绝、交互已解决。恢复后原请求交付两个相同的文本文件。Word、Excel、PDF、幻灯片各一个，[五项需求生成六个对象](../runs/spark-1223-cloudflow/traces/first-compare.jsonl)，[全部文件可打开](../runs/spark-1223-cloudflow/traces/before-files.jsonl)。验证时需要同时检查数量和内容。

## 第一次复测

6a0d1d2d+d798231cb2 已统一默认交付与显式 true。模型本次选择先用 deliver=false 写中间文件，读回后再明确 deliver=true。两个不同的写入收据仍产生两个等长、等摘要的上传，继而再次触发[删除审批](../runs/spark-1223-cloudflow/screenshots/retry-text-confirm.png)。[工具轨迹](../runs/spark-1223-cloudflow/traces/candidate-vfs.jsonl)显示交付意图改变时也需要复用同一明确文件内容。第一次试编版本保留在隔离节点验证，未部署到共享实例。

## 第二次复测

6a0d1d2d+733ecf5c67 以同轮隐式上传的内容、名字、目录等参数定位原始对象。默认交付和显式 true 等价。暂存与交付保留各自的授权及收据。交付前核对原收据、当前创建人和权限，打开对象验证字节长度与 SHA-256，通过后在事务里同时登记交付和会话附件。撤权、删除、同大小替换以及待审批的原请求均不能被当作已完成。已交付的文件再次传 false 不会撤销附件。

[相同原文自然语言](../runs/spark-1223-cloudflow/traces/final-vfs.jsonl)只写一次再读回，1 条资产、1 张卡、0 个审批。另做 [R1 分步指定写入](../runs/spark-1223-cloudflow/traces/after-promote.jsonl)，明确从 false 切换为 true，读回前后两个工具回执使用同一资产 ID，attached 由 false 变为 true，already_recorded 为 true。三次调用均成功，OSS 独立列举只找到一份 R1，19 字节与预期相同。见[实际会话](../runs/spark-1223-cloudflow/screenshots/review-promote.png)和[移除结果](../runs/spark-1223-cloudflow/traces/after-remove-promotion.jsonl)。
