# DGX 云存储验收

以线上同一二进制在独立回环端口启动空数据实例，使用 founder 登录，先确认 console.infra.status.can_manage。每次使用独立的 kqqa- 前缀。只对测试实例切换默认资产存储。共享实例只验证登录和只读状态。

| 用例 | 操作与通过条件 |
|---|---|
| ST-01 | 每家通过 console.catalog.save 注册，resource.tree 校验密钥已封存，console.catalog.probe 返回可达，console.infra.backup_list 可以列举测试前缀。 |
| ST-02 | 浏览器「设置 → 存储与基建」选择云桶并应用。资源中心选择「文件资源」，上传带中文文件名的已知 UTF-8 文本，确认预览、上传账号、摘要、下载后内容一致。删除后页面条目消失，原地址 HTTP 404。 |
| ST-03 | 指定 vfs://oss/测试资源/文件 与 vfs://asset/uploads/测试资源/文件，验证实际落点、vfs.list、asset.query 摘要、asset.lineage、vfs.read_text、/vfs/raw 全量和 206 区间、console.catalog.remove 及删除后访问。禁止把另一个本地地址成功算为指定云路径成功。 |
| ST-04 | 直接驱动核验先确认单独前缀空，走 VFS 写入并检查 Close、Stat、内容、偏移读取、中文空格加号、空对象及超过 8 MiB 的二进制，逐字节比对。 |
| ST-05 | 真实 builtin 描述符执行 storage_list 限量、storage_read 截断、storage_write 覆盖、storage_presign 写保护和临时 GET/PUT 的实际 HTTP 请求与内容验证。此处不代表 LLM 自动选择了工具。 |
| ST-06 | 本地预置资产迁移，独立云 Get 校验，切换后修改并读回，Control(remove) 后直接查云 Stat 应为不存在，最后按白名单清空本次前缀并列举确认。 |
| ST-07 | 换回本地、只移除本次注册的资源、再次读回实例状态。 |

## 复跑方式

- 将每家供测试的 objectStorageSpec 以别名为键放入仓库外权限 0600 的 JSON 文件。端点与密钥由运行环境提供。七牛 [S3 空间名及访问端点](https://developer.qiniu.com/products/kodo/development-guidelines/aws-s3-compatible/0-s3-access-domainname) 与原生空间名可能不同，验证权属和地域后使用。禁止关闭 TLS 校验。
- scripts/spark-storage/live.py 使用 KQ_STORES、KQ_TEST_ID、KQ_QA_URL、KQ_SESSION_FILE、KQ_OUT。KQ_DISPOSABLE_URL 必须与隔离端口精确一致才允许切换资产。依次运行 prepare、vfs、clean。浏览器步骤可放在 prepare 后，结束时换回本地。
- 将 scripts/spark-storage/driver.go 复制至该版本的临时源码副本 cmd/qastore/main.go，按内核同架构编译，执行 qastore "$KQ_TEST_ID" < "$KQ_STORES"。直接驱动与 HTTP 分开统计，驱动使用专属 driver/ 子前缀，日志只保留检查项、错误类型与时间。
- 首轮 resource.list 方法名有误，三项 sealed 以 storage-checked.jsonl 中的 resource.tree 补测为准。七牛原生下载域名证书与域名不符，使用同桶 S3 名称后单独保留对照结果。阿里云授权调整后以 oss2 批次为准。

## 补充回归

| 用例 | 操作与通过条件 |
|---|---|
| ST-08 | 以同一对象键用 PutCAS 连续创建两次，第二次必须返回冲突，单独读取首份内容仍一致。原生七牛再对照上传哈希和长度，并确认拒绝不受支持的 PUT 预签名。 |
| ST-09 | 以空会话测试数据库调用 Cortex 的真实工具分派。每个云端分别走显式 vfs://oss、默认 write_text、office_generate 的 DOCX、XLSX、PPTX、PDF。直接云端读取内容，切回本地后校验文本或 Office，检查会话卡片去重、其他人不可见、附件 HTTP 下载内容一致、删除和删除后 HTTP 404。显式路径额外验证有其他持有者时拒绝写入。该层主动提供工具参数，不评估模型选工具。 |
| ST-10 | 校验真实浏览器和 HTTP 各家测试对象前缀最终为空，不只检查数据库索引。 |

- 在有 Node 和 Playwright 的环境，沿用 live.py 的环境变量，执行 `node scripts/spark-storage/browser.cjs`。KQ_BROWSER_STORE 为 cos、oss 或 qns3 等别名。KQ_BROWSER_PREFIX 设置不同截图前缀如 storage-oss。KQ_SHELL 可设 classic 或 webos。输出包括截图和请求追踪编号。每次运行前必须已注册同名资源且初始后端为本地。
- 将 cortex_test.go 放入临时副本的 internal/transport 下，编译 `go test -c -o qacortex ./internal/transport`，用 `KQ_TEST_ID=kqqa-独立英文标识 ./qacortex -test.run '^TestSparkCloudTools$' < "$KQ_STORES"` 执行。仅保留以 JSON 对象开头且含 case 的结果行。以真实云桶为外部依赖，工具调用者及对话记录使用进程内测试会话。Redis 分支由内核协调器测试的模拟服务覆盖，实机工具测试使用内存协调器。
- 运行 `KQ_NATIVE_ONLY=1 ./qastore "$KQ_TEST_ID" < "$KQ_NATIVE_SPEC"` 时只传七牛原生一项。运行 `KQ_VERIFY_EMPTY=1 ./qastore "$KQ_TEST_ID" < "$KQ_STORES"` 时只检查整组测试前缀，绝不写入。此时标识需与对应 live.py 一致。
- [七牛服务域名](https://developer.qiniu.com/products/kodo/development-guidelines/aws-s3-compatible/0-s3-access-domainname)、[七牛上传错误码](https://developer.qiniu.com/faq/kodo/upload-download-problem/3881-upload-the-common-failure-status-code-and-solve-method)、[OSS PutObject](https://www.alibabacloud.com/help/en/oss/developer-reference/putobject) 与 [COS PUT Object](https://cloud.tencent.com/document/product/436/7749) 用于解读各自接口。启用版本控制的桶可能不执行厂商防覆盖头，实测仅适用于本次配置。

### 大文件和打包

ST-11 在 prepare 后执行 `python3 scripts/spark-storage/live.py archive`。对各家上传空对象和 8 MiB + 256 字节的可重复二进制对象，使用中文文件名。切回本地后请求末 100 字节和无效区间，要求分别返回 HTTP 206 与 416。打包为 ZIP，解压逐字节比较两项内容。以原 URI 删除两项后执行 ST-10 确认测试前缀为空。[实机 27 项](../../runs/spark-1223-retest/traces/storage-kqqa-retest-wwkrpq-archive.jsonl)均通过。

### R2 复测入口

R2 的配置文件仅含别名 r2，值为一份 objectStorageSpec。使用 provider=cloudflare_r2、region=auto、path_style=true、use_ssl=true、bucket、endpoint、access_key_id、secret_access_key。endpoint 使用完整 HTTPS 账号 S3 API 端点，避免自定义下载域名。测试文件权限设为 0600，不写入仓库。按 ST-01 至 ST-11 复跑，跳过七牛专用步骤。未持有 S3 凭据时，任何本地用例均不算 R2 线上通过。

- [Cloudflare S3 兼容文档](https://developers.cloudflare.com/r2/api/s3/api/)说明 region=auto 和原子条件创建。[签名链接](https://developers.cloudflare.com/r2/api/s3/presigned-urls/)支持 GET 与 PUT。
- 静态检查 internal/objstore/s3.go。*.r2.cloudflarestorage.com 在未手动填写 region 时推断 auto；公网域名默认虚拟主机寻址，显式 path_style=true 生成 /bucket/key。已带桶名前缀的端点会去重。
- `go test -race -count=1 ./internal/objstore` 运行已有 S3 用例及新增 TestCloudflareR2AddressingAndPresign。标准地址、手动路径方式、重复桶名前缀、欧盟地域端点四组用例覆盖签名参数、URI 编码、创建、区间读取及删除。[本地模拟结果](../../runs/spark-1223-retest/traces/storage-local-protocol-tests.jsonl)不连接 Cloudflare，不验证远端接受签名。

运行入口为 `python3 scripts/spark-storage/run-r2.py /绝对路径/r2.json runs/新批次/traces --driver /绝对路径/qastore --cortex /绝对路径/qacortex --browser`。先设置 KQ_QA_URL、KQ_DISPOSABLE_URL 和仓库外权限 0600 的 KQ_SESSION_FILE。两个 URL 必须同为一次性实例的 HTTP 回环地址。命令默认仅测试 HTTP，三个开关分别增加对象驱动、Cortex 工具和浏览器验证。脚本生成唯一前缀，结束时移除测试配置，传入 driver 时独立列举该次前缀。2026-12-23 首轮缺少 S3 凭据。补齐后在 Spark A 的独立实例使用 12 月 24 日的[在线实桶测试](../../runs/spark-1224-r2/report.html)单独验收。

## 最后候选实机复验

Spark B 仅在隔离回环实例运行次轮集成候选 next，二进制 SHA-256 为 `551bb04adfde8a9102019172a139995f4bc6c8d615d48759febfd2a44f3259c9`。对象驱动和工具测试另外从同一份候选源码的独立副本构建。下列为 577 个通过的检查点，含准备和清理操作。未计入早期构建的重复验证、本地模拟或真实 R2。

| 类别 | 通过 | 结果 |
|---|---:|---|
| 三云 HTTP | 104 | [13 项准备、60 项 VFS、27 项空对象及 ZIP、4 项清理](../../runs/spark-1223-retest/traces/cloud-final-http.jsonl) |
| 三云对象和内置工具 | 126 | [实际上传、读取、冲突保护、临时签名、迁移与云删除](../../runs/spark-1223-retest/traces/cloud-final-driver.jsonl) |
| Cortex 工具分派和附件 | 321 | [18 份成果逐项检查，直接调用工具，未评估模型选工具](../../runs/spark-1223-retest/traces/cloud-final-cortex.jsonl) |
| 腾讯 COS 浏览器 | 14 | [7 项页面操作及 7 项准备、清理](../../runs/spark-1223-retest/traces/cloud-final-browser.jsonl)，[预览截图](../../runs/spark-1223-retest/screenshots/cloud-final-opened.png) |
| 独立检查测试前缀 | 12 | [三家主批次](../../runs/spark-1223-retest/traces/cloud-final-check.jsonl)，[浏览器批次](../../runs/spark-1223-retest/traces/cloud-final-browser-check.jsonl) |

全部对应测试前缀均为空，移除了测试登记。已停掉本次 Spark B 的隔离进程，清理其临时数据目录及 Spark A、4090 的独立构建副本。正式服务更新由集成流程负责。

### R2 扩展场景

使用 Spark A 上的独立 HOME、独立 SQLite、临时 founder 及 SSH 回环端口。支撑程序与应用来自同一源码树。驱动和 Cortex 进程在 Spark A 运行，本机 Playwright 通过 SSH 隧道使用同一节点的实际服务。每次使用新的随机前缀，先列举再注册。不要把测试凭据交给模型、填进受截图覆盖的区域或保存到 QA 仓库。

| 编号 | 验证方法 | 通过条件 |
|---|---|---|
| ST-12 | 以 WebOS 和 Classic 各运行一次完整的 run-r2.py，分别核对所有阶段 | 每轮 195 个底层检查点的名称、数量和结果都与预期一致。实际浏览器下载匹配，删除后 404，清理后前缀为空 |
| ST-13 | 在 prepare 和 clean 之间运行 [preview-r2.py](../../scripts/spark-storage/preview-r2.py) | 0、19、59、4096、524288、524289 字节的文本预览、原始文件和清理都正确。超过 512 KiB 只截断预览，真实字节总数不变。参见 [BUG-085](../../bugfix-ledger/BUG-085-r2-encoded-preview.md) |
| ST-14 | [视频浏览器测试](../../scripts/spark-storage/video.cjs)与[外部只读核验](../../scripts/spark-storage/video-sdk.py) | 校验视频 MIME、上传者、唯一资产、摘要、元数据、静音首帧解码、跳至后段后的帧回调、原生 206、最后 64 KiB、全文件、删除失效与本地后端恢复 |
| ST-15 | 参照 [Qwen4 附件](cloudflow.md)运行 cloudflow.py，改用仅含 r2 的配置及 boto3 | 五类输出按会话、附件、VFS、R2 对象和实际内容一一核实。暂存后交付只产生一个对象。重新登录和切换后仍能读取，再删除并核对空前缀 |

ST-14 使用两个经授权的 H.264 文件，大小为 5,942,134 和 99,124,834 字节。使用私有临时副本。浏览器自动生成上传别名，截图隐藏视频画面与上传者。检查到大文件浏览器调试端丢失响应体时，仅在 HTTP 200 且资产索引中的别名、创建人、URI、ID、字节数、MIME 和摘要全部一致的情况下恢复回执，记录 source=asset.query。响应明确失败、JSON 损坏或资源不唯一均失败。视频原件不随报告入库。

1. 沿用前面的实际环回参数，设置 KQ_TEST_ID 为 kqqa-r2- 后接 14 位随机十六进制，KQ_OUT 指向新目录的 traces，先执行 live.py prepare。KQ_VIDEO_FILE 指向私有副本，KQ_BROWSER_PREFIX 以 storage- 开头，KQ_VIDEO_GATE 指向私有目录中全新的绝对文件路径。
2. 启动视频浏览器脚本。等 upload-cloud 回执落盘后以相同变量执行 video-sdk.py。独立程序只读当前随机前缀下的精确对象，从首、中、尾各取 32 KiB，逐字节比较整文件并核对 SHA-256。全部相符才创建放行文件。
3. 浏览器完成删除和恢复后再运行 video-sdk.py deleted，确认列举为空且对象级 HEAD 返回 404。下一轮更换独立文件标签、放行路径和界面，全部结束后运行 live.py clean。所有截图、断言和失败尝试按批次归档。

复测前保留原始失败。按 [report-r2.py](../../scripts/spark-storage/report-r2.py) 定义的 index.json 列出本次两组运行与专项证据，生成后用 scripts/spark-suite/verify.cjs 检查哈希、链接和 390/1280 像素布局。浏览器与驱动、SDK、模型读回属于不同层级，计数不合并为端到端用例数。

### S3 驱动修改后的三云交叉回归

沿用 ST-01 到 ST-15。使用与发布候选二进制相同的源码树编译 driver.go 和 cortex_test.go。对七牛 S3、阿里云 OSS、腾讯云 COS 分别执行以下步骤。只在隔离实例使用临时 founder。每家分开使用全新的数据库和 HOME，登录票据和单云配置文件存放在仓库外，文件权限 0600。不要记录签名地址、凭据或原始视频。

| 编号 | 输入与步骤 | 必须观察到的结果 |
|---|---|---|
| ST-16 | 七牛使用原生接口上传随机标记，从厂商提供的华南区域 S3 端点读回，再用原生接口删除。另以 KQ_NATIVE_ONLY=1 测试禁止覆盖 | 两个接口访问同一个桶。原始字节一致，删除后列举为空。原生同名写入冲突且首份内容不变，原生 PUT 预签名明确拒绝，S3 GET 与 PUT 预签名成功 |
| ST-17 | 依次选择 qns3、oss、cos。分别以 webos 与 classic 发起 [完整流程](../../scripts/spark-storage/run-cloud.py)，使用六个随机前缀 | 每轮驱动 42、Cortex 107、注册和探测 5、浏览器 7、VFS 20、归档 9、清理 2、独立列举 3 项。校验用例名及出现次数、云资源绑定、预览截图、浏览器下载原文和删后 404 |
| ST-18 | 各云单独注册一次资源，执行 [边界预览](../../scripts/spark-storage/preview-cloud.py)，然后为同一资源执行 ST-14 | 每家文本 19 项。每个视频在两种界面各跑一次，形成 12 组。每组 19 条浏览器记录、6 条独立 SDK 证据、3 张脱敏截图。视频删除后再开始下一组 |
| ST-19 | 每家另起空实例，用本地 Qwen4 运行[真实模型附件流程](cloudflow.md)，包含暂存后交付 | 工具轨迹与对话中的资产一一对应。文本读回原文，Office 和 PDF 内容可解析，云上对象与会话下载、VFS 原始字节及资产摘要一致。切回本地后旧链接仍能读，最后删除并确认云前缀为空 |

三云按顺序使用 provider 值 qiniu、aliyun_oss、tencent_cos，region 值 cn-south-1、cn-shenzhen、ap-guangzhou，endpoint 值 s3.cn-south-1.qiniucs.com、oss-cn-shenzhen.aliyuncs.com、cos.ap-guangzhou.myqcloud.com。都启用 HTTPS 和虚拟主机寻址。七牛必须使用经验证的 S3 空间名。原生上传走华南节点，不能通过关闭 TLS 校验处理自有下载域名的证书问题。

运行前按 ST-12 设置隔离网址、登录文件和 Node 的 Playwright 模块。下面命令在 QA 仓库根目录执行，变量指向私有配置、全新输出目录与隔离环境程序。为每一家设置 KQ_BROWSER_STORE，并为每一轮单独设置 KQ_SHELL。

```sh
python3 -B scripts/spark-storage/run-cloud.py "$KQ_STORES" "$KQ_OUT" \
  --driver "$KQ_DRIVER" --cortex "$KQ_CORTEX" --browser
```

ST-18 中 KQ_TEST_ID 使用 kqqa-、服务别名、连字符和 14 位随机小写十六进制。先执行 live.py prepare 和 preview-cloud.py。KQ_BROWSER_PREFIX 按 storage-、KQ_TEST_ID、样本 demo 或 series、界面 webos 或 classic 用连字符拼接，示例为 `storage-kqqa-cos-0123456789abcd-series-classic`。按 ST-14 进行门禁和删除。七牛使用 boto3，OSS 使用 oss2，COS 使用 cos-python-sdk-v5。四轮视频结束后执行 live.py clean，随后开启 KQ_VERIFY_EMPTY 复核测试前缀。ST-19 调用 cloudflow.py 时用 KQ_CLOUDFLOW_PORT 指向已隔离的服务端口。

将视频来源元数据、界面和 SDK 证据按本次批次的命名归档。使用[独立校验程序](../../scripts/spark-storage/verify-videos.py)复核 12 组结果，按 [index.json](../../runs/spark-1224-three-cloud/traces/index.json) 约定关联六轮与专项。在新批次冻结前生成报告并检查。已归档的历史批次请勿覆盖。

```sh
python3 -B scripts/spark-storage/verify-videos.py runs/spark-1224-three-cloud
python3 -B scripts/spark-storage/report-cloud.py
node scripts/spark-suite/verify.cjs
node scripts/verify-qa-redaction.mjs
```
