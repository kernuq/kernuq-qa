# BUG-085　R2 文本资源预览只显示空白

2026-12-24，Spark A 隔离副本使用 6a0d1d2d+4ed338dd24。用 founder 在资源中心选择 R2，上传 59 字节的 UTF-8 文本并点击。WebOS、Classic 各复现一次。在另一轮 WebOS 的浏览器网络记录里，console.catalog.preview 于点击后约 1.9 秒返回 HTTP 200。重放同一 URI 得到 kind=text、mime_type=text/plain、text 为空。上传步骤、VFS URI、资产记录和区间读取都成功。未点到下载及删除按钮，测试脚本在 finally 中清理了当轮资产。

独立 SDK 上传相同内容。Spark A 上 Go 客户端自动请求 gzip 时，59 字节和 4096 字节对象解压后都能读出完整内容，但 ContentLength 为 -1。显式请求 identity 时两者长度都正确。空对象大小始终为零。internal/objstore/s3.go 的 parseS3Headers 把缺失的长度头按零处理，internal/admin/console_cloud_file.go 据此构造了零长度的 SectionReader。需要验证原始内容、真实空文件、压缩过的二进制、区间和未知长度响应，复测预览、下载、删除和对象清理。

## 修复与复测

对象完整与区间 GET 显式采用 identity，避免解压改变原始长度及已压缩文件本身。完整响应仍未知长度时追加 HEAD，已有 ETag 时携带 If-Match 并检查版本。长度为零的对象无需额外探测。首次浏览器上传的追踪编号 3ef133d8-6c1f-4b52-bed3-9e67c1fc62c2，见[失败截图](../runs/spark-1224-r2/screenshots/storage-kqqa-r2-7d815f4a02514c-failed-preview.png)、[网络记录](../runs/spark-1224-r2/traces/before-repeat.json)与[独立传输对照](../runs/spark-1224-r2/traces/representation.jsonl)。

6a0d1d2d+ed11a97145 在独立实例复跑 [WebOS](../runs/spark-1224-r2/traces/storage-kqqa-r2-9058d52d276445-browser.jsonl) 和 [Classic](../runs/spark-1224-r2/traces/storage-kqqa-r2-adfc8a96c68a4b-browser.jsonl)，两个界面都完成上传、[正文预览](../runs/spark-1224-r2/screenshots/storage-kqqa-r2-9058d52d276445-opened.png)、下载与删除后失效。另有 [19 个预览边界检查](../runs/spark-1224-r2/traces/text-preview.jsonl)通过。[本轮汇总](../runs/spark-1224-r2/report.html)保留原始失败与后续结果，部署时间及回退快照见[部署记录](../runs/spark-1224-r2/traces/deployment.json)。
