# BUG-082　指定云目录后，文件列表仍返回目录以外的资产

## 触发与证据

在 Spark A 隔离工作区让本地 Qwen4 组织 MicroAgent 从 OSS 的 incoming 目录读取入库单并复核。构建 6a0d1d2d+733ecf5c67 的[原始工具轨迹](../runs/spark-1223-cloud-chain/traces/natural-trace.jsonl)记录了 trc_1a2a384fe2c_167255eb4a33。模型先调用 manage_vfs_and_assets 的 list_files 指定 vfs://oss/ 下的 incoming/ 目录，随后读取了 vfs://asset/uploads/ 下的无关文本，最后用 vault://data/storage/ 下的资源 URI 再次列举。两次列表调用都报告 completed，整轮仍失败。该轨迹记录了调用参数，返回范围还需经独立断言验证。编排工具挂载问题另见 [BUG-081](BUG-081-formation-storage-tools.md)。

## 根因与验收

internal/admin/console_catalog.go 中 ConsoleCatalog 的 files 分支把调用者传入 catalogFiles，遗漏了 uri。Cortex 和 vfs.list 共用该入口，指定目录时依旧返回调用者能看到的全局目录。应保留无参数时的行为，提供目录时按完整路径段过滤已登记且有读取权限的资产，拒绝非法 URI、越界路径和凭据引用。未登记的对象不应因列目录而可见。复测覆盖跨桶、相邻前缀、空目录和权限边界。

## 修复与本地回归

files 入口现验证目录 URI，在已登记资产中按区分大小写的完整目录前缀筛选，继续逐项校验原有文件权限。指定目录无结果时返回空数组。未传 uri 时保留原行为。工具说明同步区分已登记资产查询与存储工作流。

[本地竞态检测结果](../runs/spark-1223-cloud-chain/traces/vfs-list-prefix-go.txt)中，TestCatalogFilesDirectoryScope 和 TestConsoleCloudUploadRoundTrip 均通过。前者验证桶、相邻目录、大小写、嵌套路径、空结果、非法 URI、无权限成员和单项授权。后者覆盖已登记云上传的原有生命周期。此处记录的是本地回归，集群结果单独核对。

## Spark A 隔离实例复测

在候选构建 `d8a6fe95dd` 上运行[只读验收脚本](../scripts/spark-storage/chain-vfs-list.py)。[首次验收](../runs/spark-1223-cloud-chain/traces/vfs-list-d8a6fe95dd.jsonl)共通过 45 项检查，其中两个接口各有 21 项业务断言，另有隔离节点、非空样本和汇总检查。两接口无参数均返回 5 条资产。以这批可见资产推导出 6 个含祖先的目录，分别带斜杠和不带斜杠查询，每项都按资产 ID 与 URI 的组合核对完整集合及重数。6 组结果依次为 5、2、3、1、1、1 条。两接口对未登记对象所在的 OSS incoming 目录和空白对照目录均返回空数组，对凭据引用、明文与编码越界路径、空字符串及 null 均返回 ERR_INVALID_ARGUMENT。

[再次只读验收](../runs/spark-1223-cloud-chain/traces/vfs-list-linked.jsonl)的 45 项检查全部通过，业务断言结果与首次一致。末行的 scope_sha256 和 source_sha256 均与[授权工作流轨迹](../runs/spark-1223-cloud-chain/traces/read02.jsonl)首行一致。该工作流实际列举并读取了同一对象，因此空数组符合文件目录仅列已登记资产的约定。列表验收只调用查询接口，未写入、删除或授予权限。真机验证覆盖当前账号，成员越权与单项授权由本地回归覆盖。
