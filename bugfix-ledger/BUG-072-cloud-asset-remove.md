# BUG-072 云资产删除成功后对象仍存在

在 Spark B 用 ST-06 先迁移已知文件并覆盖，再经 SwappableAssetNode.Control(remove) 删除，返回成功，直接对实际对象执行 Stat 仍存在。COS、七牛及 OSS 授权调整后均可复现。见 [COS 和七牛记录](../runs/spark-1223-baseline/traces/storage-kqqa-base-wwkrpq-driver.jsonl)、[七牛 S3](../runs/spark-1223-baseline/traces/storage-kqqa-base-alias-driver.jsonl)、[OSS](../runs/spark-1223-baseline/traces/storage-kqqa-base-oss2-driver.jsonl) 的 asset.cloud-gone 及清理检查。直接调用层没有 RPC Trace ID，记录纳秒时间和操作名。

internal/vfs/cloud_node.go 的 Control 只委派本地节点，云对象遗留。驱动还允许云读出错时回落到迁移前的旧副本，可能掩盖读取失败。

修复后 Control 按实际后端删除云对象及迁移遗留的本地副本。控制器保留调用者权限，云读仅在对象确实不存在时回落本地。迁移写入失败不切换绑定。[三家云回归](../runs/spark-1223-retest/traces/storage-kqqa-guard-final-driver.jsonl)的 asset.cloud-gone、cleanup.empty 均通过。其他授权失败和迁移失败由内核 TestCloudAssetRemovalAndReadFailure、TestCloudControlKeepsCapability 覆盖。
