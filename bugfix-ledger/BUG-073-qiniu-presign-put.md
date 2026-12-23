# BUG-073 七牛原生上传凭证不能当作 HTTP PUT 地址

Spark B，6a0d1d2d，ST-05。七牛原生 storage_presign(method=PUT) 返回一个带上传凭证的链接。实际 HTTP PUT 返回 405。见 [2026-12-23T13:11:17.750708412Z](../runs/spark-1223-baseline/traces/storage-kqqa-base-wwkrpq-driver.jsonl)。同桶 S3 名称、华南-广东 S3 端点复测签名 PUT 及独立 Get 成功。

internal/objstore/qiniu_native.go 将表单上传用的 upToken 放入查询参数，没有对应的 PUT 语义。另有独立环境故障，用户下载域名 TLS 证书与域名不匹配，保留校验且使用相同桶的 S3 访问对照。

修复后原生协议明确拒绝不受支持的签名 PUT，并提示使用 S3。原生表单写入支持禁止覆盖，实际同名写入冲突，首份哈希和大小不变。[原生检查](../runs/spark-1223-retest/traces/storage-kqqa-guard-native-driver.jsonl) 9 项通过。同桶 S3 方式实际签名 GET、PUT、文件预览下载及工具交付均通过，见[驱动](../runs/spark-1223-retest/traces/storage-kqqa-guard-final-driver.jsonl)、[浏览器](../runs/spark-1223-retest/traces/storage-qns3-browser.jsonl)。用户自有下载域名证书仍需单独修正。本轮没有替换证书、关闭 TLS 校验或变更原桶配置。
