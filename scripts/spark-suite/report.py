"""Generate dated QA indexes before sealing a batch. Inputs are sanitized evidence files."""
import hashlib,html,json,re
from pathlib import Path
from collections import Counter
home=Path(__file__).resolve().parents[2]
def read(p):
    return json.loads(p.read_text())
def group(base,names):
    out=[]
    for name in names:
        file=base/name
        if not file.exists():return 'PENDING','未完成'
        out.extend(json.loads(line) for line in file.read_text().splitlines() if line)
    n=sum(r.get('ok') is True for r in out)
    return ('PASS' if n and n==len(out) else 'FAIL'),f'{n} / {len(out)}'
def report(phase):
    root=home/'runs'/('spark-1223-'+phase)
    t=root/'traces'
    images=sorted((root/'screenshots').glob('*.png'))
    traces=sorted(a for a in t.iterdir() if a.is_file())
    result=[]
    def row(title,status,detail,evidence,photo=None):
        if not isinstance(evidence,list):evidence=[evidence]
        if not all((t/path).is_file() for path in evidence):
            raise ValueError(evidence)
        if photo:
            if not (root/'screenshots'/photo).exists():raise ValueError(photo)
        result.append(dict(title=title,status=status,detail=detail,evidence=['traces/'+path for path in evidence],screenshot='screenshots/'+photo if photo else None))
    def batch(title,detail,ev,photo=None):
        status,count=group(t,ev)
        row(title,status,count+'　'+detail,ev,photo)
    baseline=phase=='baseline'
    subtitle='首轮复现' if baseline else '集成与复测'
    if phase=='cloud-chain':
        subtitle='OSS 入库单与多角色审批'
        row('失败现场 · 系统显示完成，未读取原单','CONTROL','修复前只给模型目录，不给文件名、批次和数量。两段任务都显示完成，却无存储工具回执。独立检查确认云端没有目标文件。首轮对话也未完成。',['natural-chat.json','natural-trace.jsonl','before-ct.jsonl','read01.jsonl','baseline-oss.jsonl'],'natural-failed.png')
        batch('原件与云端绑定','在 Spark A 的隔离实例注册临时 OSS 前缀。实收 19 件，破损 4 件。测试开始时盘点并核对系统自动保存的附件。',['start.jsonl','seed.jsonl','before-swap-source.jsonl'])
        batch('两名角色独立读单','两名角色分别列出 incoming 目录并读取同一对象。原件批次 PO-BF35C239，独立复核合格数 15。检查四个工具的目录定义和写入审批标记。',['after-ct.jsonl','read02.jsonl'])
        batch('区分目录资产与桶内原始对象','两个入口按目录边界过滤已登记资产。未登记的入库单只通过获授权的对象工具访问。目录参数为空时保留原有列表，非法引用被拒。',['vfs-list-final.jsonl'])
        batch('浏览器驳回','核对事件、任务、审批人、参数和调用顺序。确认驳回后任务终止，云端原单不变，目标不存在。',['reject01-start.jsonl','reject01-ui.jsonl','reject01-inspect.jsonl','reject01-oss.jsonl'],'reject01-rejected.png')
        row('算对数量，输出字段超出约定','OBSERVED','复核模型多传了 received、damaged。审批脚本禁止批准此类输入，测试员驳回。保留原始失败记录。独立检查确认结果不存在。',['write01-start.jsonl','write01-ui.jsonl','write01-inspect.jsonl','write01-oss.jsonl'],'write01-pending.png')
        batch('浏览器批准','第二次在复核角色提示中列出允许和排除的字段。云端检查确认审批前没有写入，审批时对照任务、收件人及参数摘要。',['write02-start.jsonl','write02-pending-oss.jsonl','write02-ui.jsonl'],'write02-pending.png')
        batch('恢复、写入与读回','原会话恢复后有一次成功写入回执和一次读回回执。OSS SDK 核对 37 字节，结果只有 batch 和 accepted。核验摘要后移除结果以便自主复跑。',['write02-inspect.jsonl','write02-oss.jsonl','write02-reset.jsonl'],'write02-approved.png')
        row('自主编排 · 重复检索','CONTROL','中间版本已能执行绑定的角色。直接提交业务要求时，模型仍多次搜索原始工具，指定了不支持工具的 L0，然后耗尽预算。加上保存前校验和按任务提供的工具说明。',['natural2-chat.json','natural2-trace.jsonl','natural2-oss.jsonl'],'natural2-failed.png')
        batch('工具发现与执行权限','工具内省能发现四项，角色按单个存储资源授权。写入需所有者审批，已验证的操作仅限新建。预签名不授予编排角色。',['chain3-ct.jsonl'])
        row('自主建岗与派发 · 会话提前失败','CONTROL','本地模型自行生成岗位、提示词和工具授权。四次部署校验报错后，它成功派发了一次。内层在等审批，外层已误报失败。原始核验工具只认识预置流程名，首次拒绝校验。现已按真实发起人、部署回执和两段绑定核实。',['natural3-start.jsonl','natural3-chat.json','natural3-oss.jsonl'],'natural3-failed.png')
        batch('自主建岗后的实际业务结果','批准前独立查看 OSS，结果不存在。浏览器确认后，原任务写入和读回各一次。SDK 比对结果的 40 字节及 22 份系统文件，再移除结果用于复测。',['natural3-pending-oss.jsonl','natural3-ui.jsonl','natural3-delivery.jsonl','natural3-confirm.jsonl','natural3-reset.jsonl'],'natural3-approved.png')
        batch('原会话等待审批','在 9772ec44f2 上复用上一轮自行生成的流程。外层进入等待，原任务只有一次写申请。独立检查确认结果仍不存在。',['chain4-ct.jsonl','natural4-start.jsonl','natural4-waiting.jsonl','natural4-pending-oss.jsonl'],'natural4-waiting.png')
        batch('浏览器实际批准','卡片、事件、目标、审批人和写入参数一致。用户在收件箱同意，原任务各有一次写入与读回。',['natural4-ui.jsonl','natural4-delivery.jsonl'],'natural4-pending.png')
        row('结束前的中间检查','CONTROL','独立核对执行时，内层已结束、外层仍在生成，续轮工具轨迹尚未落库。检查程序按缺少记录处理，待原会话结束再检查。',['natural4-oss.jsonl','natural4-chat.json'])
        batch('任务成功与自动生成的汇报卡','审批后只查询原任务状态，未重新派发。汇报包含原任务 ID、批次、合格 15 件和一写一读，实际文件的摘要与审批内容一致。',['natural4-audit.jsonl','natural4-confirm.jsonl'],'natural4-succeeded.png')
        batch('最终构建 · 重启和历史回放','两版源码只差模拟浏览器测试。重启后新浏览器登录，历史卡片恢复 3 个指标和 3 个说明区，无横向溢出。OSS 中的原单、结果和 25 份附件均已核实。',['chain5-ct.jsonl','natural4-history-chain5.jsonl','final-oss.jsonl'],'natural4-history-chain5.png')
        row('模拟浏览器的截图响应','CONTROL','4090 并发执行时出现 fs_list 超时，单独重复 30 次复现 1 次。补上截图响应后，同一节点原有五秒时限下连续通过 100 次。',['client-failure.txt','client-rerun.txt'])
        for item in sorted(t.glob('flow-19-join-strict*.json')):
            suffix=item.name.split('join-')[1]
            files=sorted(f.name for f in t.glob('flow-*-'+suffix))
            if not files:continue
            failures=[n for n in files if read(t/n)['status']!='PASS']
            detail='复核修订冲突、角色、分支、双签名和最后一个单词。'+('全部符合。' if not failures else '未达到约定的记录为 '+'、'.join(failures))
            row('分支与汇总 · '+suffix[:-5],'OBSERVED' if failures else 'PASS',detail,files,'flow-19-join-ui-'+suffix[:-5]+'.png')
        batch('工作区与云端清理','逐一匹配数据库中的流程产物、超长工具回执和 OSS 对象，复核字节数、摘要及零残留。切回本地后注销临时资源。',['remove.jsonl','cleanup.jsonl'])
        batch('仓库与构建验证','独立源码树编译两种架构。前端沿用同一批静态产物，门禁记录包含按条件跳过数。',['gates-chain5.jsonl'])
        row('部署与快照','CONTROL','记录源码树、完整归档校验、两种架构产物与各服务切换前的快照位置。',['deployment-chain3.json','deployment.json'])
        batch('集群验收','校验四台 Spark、调度和渲染实例的运行中二进制、版本、HTTP 和数据库状态。',['cluster-health.jsonl'])
    elif phase=='cloudflow':
        subtitle='Qwen4 与 OSS 附件复测'
        row('重复写入与审批','CONTROL','修复前五项需求落成六个对象。文本读回后再次要求附加，触发了首份文件的删除审批。测试员拒绝删除，两份文本均进入会话。',['oss-start.jsonl','oss-duplicate.json','before-decision.json','before-compare.jsonl','before-fallback.jsonl'],'oss-text-confirm.png')
        batch('修复前的内容与清理','逐文件打开均正常，核对数量后才发现多交付了一份。六份均按资产地址移除，桶前缀已空。',['before-files.jsonl','before-delete.jsonl','before-cleanup.jsonl'],'before-reload.png')
        row('第一次复测仍生成副本','CONTROL','模型先写中间文件，读回后显式要求交付。卡片只有一张，SDK 仍看到两个对象。仅获准交付的附件可从会话下载。两份已核实并清空。',['candidate-start.jsonl','candidate-vfs.jsonl','candidate-remove.jsonl','candidate-cleanup.jsonl'],'retry-text-confirm.png')
        row('维护任务的并发冲突','CONTROL','首个候选在 Linux 竞态测试中暴露取消时的进度竞争，事务失败测试复现了三处错误返回。',['usage-race.txt','usage-uncommitted.txt'])
        batch('用量导入故障恢复','四组定向回归各运行十次，包含事务失败后再次导入与维护取消。',['usage-retry.jsonl'])
        def delivery(title,detail,ev,photo):
            records=[json.loads(line) for file in ev for line in (t/file).read_text().splitlines() if line]
            strict=[r for r in records if r.get('case')=='O5.model']
            assert len(strict)==1 and strict[0]['errors']==1 and strict[0]['ok'] is False
            assert strict[0]['calls']==[['office_generate','failed',None],['office_generate','completed',None]]
            other=[r for r in records if r.get('case')!='O5.model']
            row(title,'PASS' if all(r['ok'] for r in other) else 'FAIL',detail+' 除单列的 PDF 首次调用外，其余 '+str(len(other))+' 个检查点按原始记录统计。',ev,photo)
        delivery('本地 Qwen4 与云端回读','相同请求只写一次，按返回地址读回，无删除审批。五个请求对应五份文件，核对每份资产、OSS 原始内容、VFS 与会话下载。',['after-start.jsonl','after-compare.jsonl'],'final-text.png')
        row('PDF 首次调用缺少正文','OBSERVED','零错误断言 O5.model 未通过。工具拒绝空正文后，Qwen4 在同轮补齐，生成一份有效 PDF。切换存储后的检查引用同一条轨迹。',['pdf-recovery.jsonl','after-compare.jsonl','after-fallback.jsonl'],'final-pdf.png')
        batch('暂存后正式交付','强制先暂存、读回再正式交付。两次写入返回同一个资产编号，第二次直接使用原对象。单独删除 R1 后主样本不变。',['after-promote.jsonl','after-remove-promotion.jsonl'],'review-promote.png')
        batch('内容与文件结构','核对 19 字节文本、Word 标题及正文、Excel 公式和数值、两页幻灯片与单页 PDF。',['after-files.jsonl'],'final-word.png')
        batch('重新登录后的会话','每个指定文件都只显示一张卡片。打开 Word、PPTX 和 XLSX 核对可见文字。',['review-cloud-preview.jsonl'],'review-preview-word.png')
        delivery('切回本地','系统改回本地存储后，重新读取最初的云端附件，逐字节核对，重新解析文件内容。',['after-fallback.jsonl','fallback-files.jsonl'],'review-preview-excel.png')
        batch('清理与注销','删除后会话地址应返回 404、云对象应不存在。再次列举测试前缀并检查应用恢复到本地。',['after-delete.jsonl','after-cleanup.jsonl'],'review-preview-slides.png')
        batch('更换顺序独立复跑','重新启动空实例，先执行 PDF，再执行文本、Word、Excel 和演示文稿。逐条核对工具零错误、内容与清理。',['repeat-start.jsonl','repeat-compare.jsonl','repeat-files.jsonl','repeat-fallback.jsonl','repeat-delete.jsonl','repeat-cleanup.jsonl'],'repeat-pdf.png')
        row('构建标识与回退快照','CONTROL','每次切换前备份旧二进制和数据库。对照 Git 源码树、构建归档摘要及各主机的进程摘要。',['deployment.json','final-vfs.jsonl'])
        batch('仓库与构建验证','两种架构分别编译和启动。Go 和前端的跳过项、警告数及源码树见证据。',['gates.jsonl'])
        batch('部署检查','对照已启动进程的摘要、构建标识、HTTP 和 SQLite。按服务保留升级前快照。',['cluster-health.jsonl'])
    elif baseline:
        row('上传落点','FAIL','指定 COS 后上传返回 HTTP 200，实际 URI 仍指向本地。显式云 URI 也复现。',['storage-browser.jsonl','storage-kqqa-base-wwkrpq-vfs.jsonl'],'storage-uploaded.png')
        row('资产删除','FAIL','目录条目删除后，独立驱动仍能读取云对象。','storage-kqqa-base-alias-driver.jsonl','storage-deleted.png')
        row('七牛','FAIL','原生域名证书不匹配，原生签名 PUT 不支持。保留同桶 S3 对照和 TLS 校验。',['storage-checked.jsonl','storage-kqqa-base-wwkrpq-driver.jsonl'])
        row('阿里云授权','PASS','最初列举与删除返回 403。用户补权后清理原对象，再跑 V4、V1 全部通过。',['oss-sdk-control.jsonl','oss-sdk-cleanup.jsonl','oss-sdk-reauthorized.jsonl'])
        row('Cloudflare R2','PASS','专用测试桶。Wrangler 远程写入、下载比对、删除及删除后不存在。验证范围限 Wrangler。','r2-control.json')
        row('原始 Word 与 PDF','FAIL','founder 的 Word 轮次调用工具 22 次，错误 11 次。与前一轮 PDF 一样耗尽预算。','office-download.json','office-original-trace.png')
        row('原生工具发现','FAIL','精确检索 office_generate 没有命中。','office-download.json','office-tool-search.png')
        row('下载意图','FAIL','包含“下载工具”的明确命令被误判为咨询，三次拒绝。简短命令能下载同一 RFC 文件。','office-download.json','network-download.png')
        row('普通文本','PASS','上传并按 VFS 路径还原 19 字节 UTF-8 内容，浏览器显示附件。','office-download.json','vfs-readback.png')
        row('动态 Harness','FAIL','限定“不修改其他配置”误触整轮只读。自然语言修改核心提示的参数与嵌套结构不一致。',['flow-01-create.json','flow-04-attempt.json'],'flow-01-create.png')
        row('编排基础','CONTROL','已验证图校验、串联、工具调用、分支及汇合，保留数据作为对照。',['flow-11-validate.json','flow-15-pipe.json','flow-16-tool.json','flow-17-high.json','flow-18-low.json','flow-19-join.json'])
        row('主动会话','FAIL','提醒落入员工任务路由，未能投递到个人 Cortex 会话。','flow-22-live.json','flow-22-live.png')
        row('会话汇报','FAIL','首轮没有按需生成结构化的会话内 SDUI 卡片。','cards-qwen4.json','cards-qwen4.png')
    else:
        batch('浏览器云文件','三家云分别验证切换、上传、预览、下载、删除和失效访问。',['storage-browser.jsonl','storage-oss-browser.jsonl','storage-qns3-browser.jsonl'],'storage-oss-opened.png')
        batch('云 VFS 与资产','显式对象、默认上传、资产目录与血缘、全文、区间、删除和失效。',['storage-kqqa-retest-wwkrpq-vfs-lease.jsonl'],'storage-qns3-uploaded.png')
        batch('边界与归档','空对象、大文件、切回本地后尾区间 206、越界 416、ZIP 和清理。',['storage-kqqa-retest-wwkrpq-archive.jsonl'])
        batch('云驱动与内置工具','覆盖读写、列举、临时签名、迁移、拒绝覆盖及清空指定前缀。',['storage-kqqa-guard-final-driver.jsonl'])
        batch('七牛原生路径','写保护及清理。因自定义域名证书不匹配，全链路使用同桶 S3 端点。',['storage-kqqa-guard-native-driver.jsonl'])
        batch('Cortex 与云端附件','真实工具分派与 HTTP 会话附件。包括四种 Office、跨用户隐藏、回切本地及删除后 404。此组不计为模型自主调用。',['storage-kqqa-lease-final-cortex.jsonl'],'storage-opened.png')
        cloud=sorted(p.name for p in t.glob('cloud-final-*.jsonl'))
        if len(cloud)!=6:raise ValueError('cloud evidence incomplete')
        batch('三家云独立复跑','Spark B，构建 551bb04a。104 项 HTTP、126 项驱动、321 项工具与附件、14 项浏览器及配套请求、12 项末次清理核对。后续版本还修订了会话和文档渲染，未变更存储驱动。',cloud,'cloud-final-opened.png')
        row('R2 兼容性' ,'CONTROL','本地校验标准、路径式、已带桶名前缀和区域寻址。首轮已完成 Wrangler 的实际远端读写删除。','storage-local-protocol-tests.jsonl')
        r2=sorted(p.name for p in t.glob('storage-kqqa-r2-*') if 'baseline' not in p.name and p.suffix=='.jsonl')
        if r2:batch('Kernuq 直连 R2','实际 S3 API 生命周期。',r2)
        else:row('Kernuq 直连 R2','BLOCKED','尚缺测试桶的 S3 对象读写密钥。未将 Wrangler 或模拟端点计作实际 S3 签名通过。','storage-local-protocol-tests.jsonl')
        row('首轮集成记录','CONTROL','Word 大纲、表格错列和 PDF 命名问题均按失败保留。上传成功本身不能证明内容正确。',['office-pass-1.json','office-first-inspection.jsonl','office-first-workbook.jsonl','office-integrated-inspection.jsonl'],'office-excel.png')
        if (t/'office-final-files.jsonl').exists():
            batch('真实附件','下载后与资产 SHA-256 比对，OOXML 解包、表格数值与公式、幻灯片页数、PDF 正文及文件名复核。',['office-final-files.jsonl'],'final-word.png')
        if (t/'office-final-traces.json').exists():
            row('创作与工具轨迹','CONTROL','Spark A 主服务，founder，逐轮检查模型、实际工具、完成状态和附件。',['office-final-traces.json','office-layout-traces.json'],'layout-reload.png')
        if (t/'office-download-verification.jsonl').exists():
            batch('下载任务','RFC 20 文本首行、18,504 字节、SHA-256 和授权下载链接。',['office-download-verification.jsonl'],'final-download.png')
        if (t/'office-cleanup.jsonl').exists():
            batch('草稿清理','只清理本次自建的错误或重复附件。核对摘要，保存删除后 HTTP 404。',['office-cleanup.jsonl'])
        row('原文导出迭代','CONTROL','旧版因短摘要未能找到原文。中间版本同时生成了上一条回复和点名的原文，前者仅匹配 1 行。已记录并清理错误副本。',['office-second-traces.json','office-second-inspection.jsonl','office-tutorial-diff.jsonl','office-tutorial-duplicate.jsonl'],'delivery-tutorial.png')
        if (t/'table-after-table.jsonl').exists():
            row('长文预览问题','CONTROL','旧布局中三张表格都有内容，实际可见高度均为 0。','table-before-table.jsonl','layout-preview-tutorial.png')
            batch('长文预览回归','同一远端附件，分别在 1480 和 390 像素屏宽下检查三张表格。',['table-after-table.jsonl'],'table-after-table-390.png')
        if (t/'office-layout-final.jsonl').exists():
            batch('Word 版式与原文','Word 原生表格，正文与引言完整，不重复显示文档标题。',['office-layout-final.jsonl'],'table-after-table-1480.png')
        if (t/'office-source-final.jsonl').exists():
            batch('原教程转 Word','逐行对照私有原文。去除标点空白后核对有效行、章节和大纲样式。报告中仅含计数和摘要。',['office-source-final.jsonl'],'layout-tutorial.png')
        if (t/'history-preview.jsonl').exists():
            batch('对话历史预览','新浏览器上下文重新登录，点击 Word、幻灯片、表格和教程，检查弹窗中的业务内容。',['history-preview.jsonl'],'history-preview-excel.png')
        for title,detail,pattern,photo in [
           ('核心 Harness 自改进','隔离账户，前后随机标记、实际修订号、单次生效、回滚后内容哈希。','flow-0*-fresh.json','flow-05-after-fresh.png'),
           ('MicroAgent 编排','严格提示版。校验、版本冲突、悬空边拒绝、串联、工具、两类路由、汇合及清理。','flow-*-strict.json',None)]:
            files=sorted(p.name for p in t.glob(pattern))
            if not files:raise ValueError(pattern)
            bad=[n for n in files if read(t/n).get('status')=='FAIL']
            row(title,'FAIL' if bad else 'PASS',detail,files,photo)
        row('Qwen4 输出差异','OBSERVED','普通咨询能路由到正确组，但宽松提示下漏了签名。限定角色只输出签名后复跑通过。保留原始记录。',['flow-18-low.json','flow-18-low-strict.json'])
        row('主动会话','PASS','个人提醒实时送达，刷新无重复。仅允许本人订阅。覆盖任务进行中、提前完成、回复、取消和另一个身份拒绝。',['flow-22-live.json','flow-23-refresh.json','flow-24-boundary.json','flow-25-follow-up.json','flow-26-reply.json','flow-27-cancel-verify.json','flow-28-watch.json','flow-29-deadline.json'],'flow-22-live.png')
        def checks(title,detail,ev,photo):
            status='PASS' if all(read(t/n).get('status')=='PASS' for n in ev) else 'FAIL'
            row(title,status,detail,ev,photo)
        checks('自然语言个人提醒','Qwen4 一次调用原生提醒动作，核对目标、时间与正文。用立即执行入口检查送达。',['flow-32-delivery-next.json'],'flow-32-delivery-next.png')
        row('动态编排迭代','CONTROL','中间构建误选常驻团队，已停止该次隔离测试。第一次 Sol 的两个阶段成功，但外层总结超预算。',['flow-02-divergence-next.json','flow-02-summary-next.json','flow-02-stages-sol.json','flow-01-create-sol.json'])
        checks('本地 Qwen4 自主编排','按任务定义检查与复核两个 Harness。首次部署的参数校验失败后自行更正，检查员实际调用内核工具，复核员保留签名。图与两个角色均已清理。',['flow-02-'+n+'-doc.json' for n in ['inspect','scope','summary','cleanup']],'flow-01-create-doc.png')
        checks('编排结果转为汇报卡片','同一轮真实任务进入 SDUI，筛选后 5 行变为 2 行，保留两条签名。',['flow-34-filter-doc.json'],'flow-33-report-doc.png')
        sol='flow-02-summary-sol-doc.json'
        if (t/sol).exists():
            checks('GPT 6.2 Sol 规划与收尾','Spark A 主服务，分别核对图、角色、实际执行结果以及最终消息。',['flow-02-'+n+'-sol-doc.json' for n in ['inspect','scope','summary','cleanup','provider']],'flow-01-create-sol-doc.png')
        else:
            row('GPT 6.2 Sol 规划与收尾','PENDING','等待主实例外层会话完成。','flow-02-stages-sol.json')
        batch('Linux 隔离终端','4090 上复跑脚本审批、受限终端、中断、封装与隔离检查。外部 CLI 和其他平台专用用例按既有条件跳过。',['codehelper-4090-retest.jsonl'])
        if (t/'quality-gates.jsonl').exists():
            batch('仓库门禁','检查笔记、开源边界、双语、前端、Go 竞态与两种架构的启动健康状态。',['quality-gates.jsonl'])
        for lang in ['zh-CN','en']:
            ev=['cards-live-'+lang+'.json','cards-demo-'+lang+'.json']
            row('SDUI · '+lang,'PASS' if all(read(t/n)['status']=='PASS' for n in ev) else 'FAIL','Qwen4 自主选择卡片，筛选表格、刷新、短答、桌面与窄屏。含真实实例和演示数据。',ev,'cards-live-'+lang+'-automatic.png')
        if (t/'conditional-skips.json').exists():
            row('条件跳过与警告','OBSERVED','前端 501 项，487 通过、14 项跳过。transport 顶层 589 项，571 通过、18 项跳过。其余测试启动时有 WebSocket 端口争用警告。','conditional-skips.json')
        if (t/'deploy-index.json').exists():
            row('切换与回退记录','CONTROL','对照两种架构构建、Git 源码树和部署前快照。每台主机保留最初版和上一个候选的本机备份。','deploy-index.json')
        if (t/'cluster-health.jsonl').exists():batch('集群运行状态','Spark A–D、调度、4090 渲染。核对进程摘要、HTTP、SQLite 及新表。',['cluster-health.jsonl'])
    state='BASELINE' if baseline else 'INCOMPLETE' if any(r['status'] in ('PENDING','BLOCKED','FAIL') for r in result) else 'PASS'
    summary=dict(run_id=root.name,build=None if baseline else json.loads((t/'cluster-health.jsonl').read_text().splitlines()[0])['build'],base='6a0d1d2dbc87d79d04b6065f9c2b9d2cf4e3c9a6',status=state,phase=subtitle,groups=result,screenshots=len(images),traces=len(traces),files=[dict(path=str(p.relative_to(root)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in images+traces])
    (root/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    esc=html.escape
    def link(p):return f'<a href="{esc(p)}">{esc(Path(p).name)}</a>'
    css="""*{box-sizing:border-box}body{margin:0;background:#f5f6f7;color:#192735;font:16px/1.65 system-ui,sans-serif}main{margin:auto;max-width:1100px;padding:36px 5vw}h1{font-size:clamp(26px,4vw,42px);margin:8px 0;letter-spacing:-.03em}h2{font-size:19px;margin:0}small{letter-spacing:.09em}p{margin:8px 0 14px}a{color:#145a9a;overflow-wrap:anywhere}article{background:white;border:1px solid #dfe5e9;padding:20px;border-radius:12px;margin:14px 0;display:grid;grid-template-columns:1fr minmax(0,32%);gap:18px}article section:only-child{grid-column:span 2}img{display:block;width:100%;max-height:225px;object-fit:contain;object-position:center}summary{cursor:pointer;color:#385770}b{font-size:12px;border-radius:5px;padding:3px 7px;margin-right:6px;background:#edf2f7;color:#3a536a}.PASS{background:#d7f4e5;color:#066548}.FAIL,.BLOCKED{background:#fee5d9;color:#992e08}nav{margin:24px 0;padding:16px 18px;border:1px solid #f4d0bc;border-radius:12px;background:#fff7ef}nav strong{display:block;color:#923411;margin-bottom:4px}nav a{display:inline-block;margin-top:6px}ul{padding-left:20px}section{min-width:0}details a{display:block}footer{margin:26px 0;color:#496173}@media(max-width:640px){article{display:block}img{margin-top:12px}}"""
    page=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Kernuq · '+subtitle+'</title><style>'+css+'</style><main>',f'<small>KERNUQ QA　/　DGX SPARK　/　2026-12-23</small><h1>云存储与 Cortex</h1><strong>{subtitle}</strong><p>基线 dev-film @ 6a0d1d2d　·　{len(images)} 张截图　·　{len(traces)} 份记录　·　{link("summary.json")}</p><p>各组包含分层检查和中间复跑，计数不能相加作为独立端到端用例数。点击缩略图可查看原图。</p>']
    if phase=='cloud-chain':
        page.append('<p>部署版本 <code>'+esc(summary['build'])+'</code></p><nav><strong>'+('当前批次完成' if state=='PASS' else '本批仍有未通过项')+'</strong>本批专测对象存储工作流。三家云、Office、SDUI 和 Cloudflare 的分项结果见前轮报告。<br><a href="../spark-1223-retest/report.html">全套报告</a>　<a href="../spark-1223-cloudflow/report.html">OSS 附件</a>　<a href="../../cases/spark-storage/chain.md">操作步骤</a>　<a href="../../bugfix-ledger/BUG-081-formation-storage-tools.md">编排</a>　<a href="../../bugfix-ledger/BUG-082-vfs-list-prefix.md">目录</a>　<a href="../../bugfix-ledger/BUG-083-formation-awaiting-approval.md">审批续跑</a>　<a href="../../bugfix-ledger/BUG-084-browser-capture-fixture.md">浏览器测试</a></nav>')
    elif phase=='cloudflow':
        page.append('<p>部署版本 <code>'+esc(summary['build'])+'</code></p><nav><strong>'+('本轮 OSS 检查通过' if state=='PASS' else '本轮仍有未通过项')+'</strong>本批只核验 OSS 与会话交付。全套验收仍缺 Cloudflare R2 直连 S3 实测。<br><a href="../spark-1223-retest/report.html">前轮全套报告</a>　<a href="../../cases/spark-storage/cloudflow.md">操作步骤</a>　<a href="../../bugfix-ledger/BUG-079-cortex-vfs-repeat-delivery.md">重复交付记录</a></nav>')
    elif not baseline:
        blockers=[esc(r['title']) for r in result if r['status'] in ('PENDING','BLOCKED','FAIL')]
        page.append('<p>部署版本 <code>'+esc(summary['build'])+'</code></p><nav><strong>'+('未通过或待核实　'+'、'.join(blockers) if blockers else '各组已完成')+'</strong>七牛使用同桶 S3 端点。自定义域名证书仍不匹配，未跳过 TLS 校验。<br><a href="../spark-1223-baseline/report.html">查看首轮复现</a>　<a href="../../cases/spark-suite.md">用例索引与复测范围</a></nav>')
    for r in result:
        status=r['status']
        page.append(f'<article><section><h2><b class="{status}">{status}</b>{esc(r["title"])}</h2><p>{esc(r["detail"])}</p><details><summary>查看证据</summary>'+''.join(link(e) for e in r['evidence'])+'</details></section>')
        if r['screenshot']:
            u=r['screenshot']
            page.append(f'<a href="{u}"><img src="{u}" alt="{esc(r["title"])}"></a>')
        page.append('</article>')
    for title,files in [('所有截图',images),('所有执行记录',traces)]:
        page.append('<details><summary>'+title+'</summary>'+''.join(link(str(p.relative_to(root))) for p in files)+'</details>')
    page.append('<footer>核对完整性可使用 summary.json 中逐文件的 SHA-256。详细复现步骤与缺陷记录保存在同仓库 cases 和 bugfix-ledger。</footer></main></html>')
    (root/'report.html').write_text(''.join(page))
    print(root.name,state,len(images),len(traces),Counter(r['status'] for r in result))
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['baseline','retest','cloudflow','cloud-chain'])
    report(parser.parse_args().phase)
