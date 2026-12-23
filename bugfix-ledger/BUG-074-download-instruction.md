# BUG-074　指定来源的下载命令被误判为咨询

Spark A 主实例，6a0d1d2d。founder 在 [N1](../cases/spark-office/prompts.json) 说“请用下载工具下载”并提供完整 URL。trc_1a2a3070b6f_74134ec99248 的 start 两次、probe 一次都命中 ERR_PERMISSION_DENIED。[截图](../runs/spark-1223-baseline/screenshots/network-download.png)。同一个网址换作“请下载”后，trc_1a2a309dc5b_6e69eee015f5 成功入队，[确认页](../runs/spark-1223-baseline/screenshots/network-confirm.png)显示已完成，下载文件 18504 字节且 SHA-256 与独立请求一致。另存资产单次审批后 trc_1a2a30c2ba1_a31d1b3a258f 完成。

internal/transport/agent_run_downloads.go 的 downloadInfo 匹配到“下载工具”后直接返回，忽略后续明确下载动词和用户给出的链接。validateDownloadSource 因此拒绝正确请求。需要继续拒绝否定、咨询和来源替换。

第一版 seq 24 和 25 已能触发真实传输，N2 回执还包含实际字节数和摘要。N1 在推理恢复后混用了 filename、清单内 path 与浏览器下载 URL，并且在首次 read 漏传任务 ID。七次参数异常之后试图将 URL 作为保存路径，[审批界面](../runs/spark-1223-retest/screenshots/office-bad-read.png)已拒绝该无关的资产复制步骤。只读分页需按本轮唯一任务和精确清单路径解析参数，拒绝其他来源及不一致参数。

已通过主实例复测。N1 的 trc_1a2a3378577_7df704d13e57 在等待下载时释放推理槽，恢复后的 trc_1a2a337f204_aaacad8dcb10 以两次工具调用读回结果，零工具错误。两种措辞均可实际下载并核对 18,504 字节及摘要，N1 同时命中正确的首个非空行。[界面](../runs/spark-1223-retest/screenshots/final-download.png) · [独立下载核验](../runs/spark-1223-retest/traces/office-download-verification.jsonl) · [脱敏轨迹](../runs/spark-1223-retest/traces/office-second-traces.json)。指定来源、否定语义及审批检查保留。
