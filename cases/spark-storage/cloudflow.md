# Spark A 上用 Qwen4 生成 OSS 附件

用真实用户语言验证从模型选择工具到会话交付。基础存储功能见[生命周期](lifecycle.md)。环境为一次性空数据库、独立 HOME、回环 22772 端口和节点名 `kq-qa-cloudflow`。不要在共享实例切换存储。仅使用本次临时 founder 会话及隔离的阿里云授权前缀，结束时销毁临时环境。

## 操作与断言

1. 从仓库外的私有目录运行 [cloudflow.py](../../scripts/spark-storage/cloudflow.py)。安装官方 oss2 SDK，在该目录下通过私有通道提供权限 0600 的 token 和 stores.json 文件，后者为仅含 oss 的对象存储配置。将本地 Qwen4 设为隔离节点的默认模型，数据库路径为 data/kernuq.db。执行 start，校验每次新建的随机前缀为空、探测可达、切换到云成功。禁止禁用 Python 断言。
2. 浏览器通过 SSH 回环转发登录，使用 [真实输入](../spark-office/prompts.json) 和 [浏览器脚本](../../scripts/spark-office/browser.cjs)，设置 KQ_URL、临时 KQ_PASSWORD、全新 KQ_BATCH 和 KQ_PREFIX。依次运行 text word excel pdf slides。所有任务等待附件，禁止审批意外删除。出现审批时保存截图，点击拒绝并等待 runs.respond 回包和 question.resolved，核对最终回复再继续下一项。
3. 在隔离节点执行 compare。核对每个标签恰好一个对象、一条资产、一张附件。工具完成轨迹须与资产及返回的 VFS 地址对应，V1 须通过 read_text 读回同一个文件的原文。按需跨暂停和恢复两段核对。比较 OSS SDK 取得的实际字节、/vfs/raw、会话下载、资产大小与摘要。
4. 将 links 作为标准输入传给 [verify.py](../../scripts/spark-office/verify.py)，保持该进程指向测试用回环端口。核对纯文本、Word 标题大纲和文字、Excel 数值与公式、PDF 正文、两页幻灯片。使用浏览器脚本的 cloud-preview 重新登录并逐个检查卡片数量，打开 Word、幻灯片和工作簿验证内容。
5. 在隔离节点执行 fallback 切回本地，保持旧文件可读。再次检验链接。执行 delete，仅按本轮会话输出和 UUID 对应的上传地址移除，确认原会话地址 404、SDK 对象不存在。执行 cleanup 核对前缀已空、资源注销、本地后端恢复。任一步证据失败都须单独记录。

## 结果

[复现与复测](../../runs/spark-1223-cloudflow/report.html)覆盖 [BUG-079](../../bugfix-ledger/BUG-079-cortex-vfs-repeat-delivery.md)。同一附件的多层核对和不同版本的复跑不累计为独立场景。仅在受控回归中强制重放同一写入，浏览器用例保留模型自行选择工具的行为。

## 暂存后交付的独立验证

五种文件已完成 compare 后，在同一实例的浏览器会话提交 [promote](../spark-office/prompts.json)。R1 明确要求先用 deliver=false 写入，再按返回地址读取，然后以同样的参数改用 deliver=true。执行 cloudflow.py promote，验证两次写回的资产和 URI 相同、第一次未附加、第二次复用、只有一张 R1 卡和一个对象。用 remove-promotion 核查并单独移除该文件，确认五份主样本未变，再继续 fallback。普通 V1 用例没有规定模型必须调用两次。

严检指标 .model 同时要求工具零错误。若模型传错参数后在同一轮自行恢复，保留首次错误和明确的模型检测失败记录，并另以文件结构和实际字节判定交付是否完成。独立复跑用新实例、新前缀和新的浏览器上下文。
