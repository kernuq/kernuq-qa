# BUG-071 显式云路径和云资产上传返回了本地文件

Spark B，6a0d1d2d，founder，隔离空数据实例。见 [用例 ST-02、03](../cases/spark-storage/lifecycle.md)。

选择 COS 后 console.infra.status 确认云端绑定（3ad9f89c-9abe-45f4-bc38-138785a85b11），资源中心上传中文名文本（a992a7e9-be6f-4b48-baa5-29c9c29a3e28）仍返回 vfs://local/uploads。预览、下载和删除成功全是在本地完成。[截图](../runs/spark-1223-baseline/screenshots/storage-opened.png)。显式 vfs.upload 指向 vfs://oss 同样返回本地 URI（53175e86-67ab-42cf-bc5e-4454ce8375df），原 URI 访问 404。详见 [基线](../runs/spark-1223-baseline/traces/storage-kqqa-base-wwkrpq-vfs.jsonl)。

internal/admin/console_catalog.go 的 catalogUpload 将目标 URI 拆成名称和目录后交给固定本地 UploadConsoleReader。OpenAuthorizedConsoleFile 和 catalogRemove 也只认识本地路径。Cortex manage_vfs_and_assets 共用这些调用。

## 修复与复测

上传链路统一识别显式云 URI 与默认资产后端，用资产索引中的原始绑定和对象位置摘要重新解析，读、预览、下载和删除均先验证文件授权。拒绝未授权桶、无效路径、重复对象及改指其他桶的旧绑定。云端拒绝删除时保留可重试索引。浏览器同样按来源和权限启用删除按钮。

首版修复又触发了条件创建差异。OSS 使用通用条件头返回 400，COS、七牛 S3 忽略该头并覆盖同名对象，见[首版冲突测试](../runs/spark-1223-retest/traces/storage-kqqa-guard-pre-driver.jsonl)及[首轮 Cortex 回归](../runs/spark-1223-retest/traces/storage-kqqa-candidate-wwkrpq-cortex.jsonl)。调整为厂商防覆盖头、同进程同键查重和可共享的对象租约。详见[复测 126 项](../runs/spark-1223-retest/traces/storage-kqqa-guard-final-driver.jsonl)和[会话附件 321 项](../runs/spark-1223-retest/traces/storage-kqqa-lease-final-cortex.jsonl)。

实机浏览器三家各 7 项通过，见 [COS WebOS](../runs/spark-1223-retest/screenshots/storage-opened.png)、[七牛 S3 Classic](../runs/spark-1223-retest/screenshots/storage-qns3-opened.png)、[OSS Classic](../runs/spark-1223-retest/screenshots/storage-oss-opened.png)。所有截图均对应同名 browser.jsonl 中的操作序列。

跨实例同名互斥要求共用 Redis 协调器及一致桶名。对象键包含配置前缀并剥离资源别名。显式写入限时 5 分钟，租约 6 分钟，删除请求上限 10 秒。七牛 S3 对其他直接写入者不能提供原子创建保证。租约失效、切换协调器、外部写入或超时后由服务端迟延执行的情况仍需隔离前缀，或使用七牛原生 insertOnly。

补充验证采用 B 的隔离实例。加入对象租约后，[三云 HTTP 路径 60 项](../runs/spark-1223-retest/traces/storage-kqqa-retest-wwkrpq-vfs-lease.jsonl)与[归档 27 项](../runs/spark-1223-retest/traces/storage-kqqa-retest-wwkrpq-archive.jsonl)均通过。最后[逐桶列举为空](../runs/spark-1223-retest/traces/storage-kqqa-retest-wwkrpq-clean-after-archive.jsonl)并[移除全部测试登记](../runs/spark-1223-retest/traces/storage-kqqa-retest-wwkrpq-clean.jsonl)。
