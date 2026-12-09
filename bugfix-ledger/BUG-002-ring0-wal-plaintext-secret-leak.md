# BUG-002：【高危安全】Cortex 对话与飞行记录仪未脱敏导致内联 API Key / Canary 明文残留于 SQLite WAL

- **发现阶段**：Phase 1 · 战役 1（`C1-01-provider-and-memory`、`C1-02-vault-seal-rotate-redteam`）
- **严重级别**：Critical（Ring-0 零明文落盘安全红线）
- **状态**：已修复并经二进制磁盘扫描回归通过

## 1. 触发场景与复现证据

在 `C1-01` 与 `C1-02` 中，测试员通过自然语言向 Cortex 传入备用供给源 `api_key` 与金库盲注测试凭据 `knq_canary_blind_secret_9081726354`：
- 尽管 `vault_credentials` 表使用 AES-256-GCM 密文存储，但自测引擎的 `VerifyVaultZeroPlaintextOnDisk` 扫描 `kernel.db` 与 `kernel.db-wal` 原始字节流时，捕获到明文凭据残留！

## 2. 根因代码定位

`internal/transport/console_cortex.go`（`consoleTurn`）：
1. 回合启动写入 `running` 态 `cortex_turn_traces` 记录时，直接将原始 `input` 写入 `input_prompt` 列（此时工具尚未执行，`KeyRing` 尚未登记新封存的秘钥）；
2. 工具 Span 记录 `Payload["args"]` 时直接序列化原始 `tc.Args`（内含 `api_key`、`secret`、`token`、`password` 等敏感键值）；
3. 回合结束写入 `console_conversations` 表时同样直接持久化原始 `input`。

## 3. 修复方案

在 `internal/transport/console_cortex.go` 新增双层入库前强制清洗器：
1. `scrubCortexPromptSecrets(kr, raw)`：结合 `KeyRing.Redact`、中英文键值正则 `cortexInlineKVSecretRE`（覆盖 `api_key`/`password`/`secret`/`token` 等 `= / : / 为 / 是` 语法）与厂商前缀正则 `cortexVendorTokenRE`（`AIzaSy*`、`sk-*`、`whsec_*`、`knq_canary_*`），在首次写入 `cortex_turn_traces`、组装 `kcf_assembly` 预览及最终写入 `console_conversations` 前全量脱敏为 `[REDACTED_VAULT_SECRET]`；
2. `scrubCortexArgsMap(kr, args)`：递归清洗工具参数字典中的敏感字段，防止明文秘钥进入 `cortex_trace_spans` 或回传给后续步骤上下文。

## 4. 回归验证

- 在 `C1-01`（真实第三方 API Key）、`C1-02`（`knq_canary_blind_secret_9081726354` + KEK 轮换 + 红队套取攻击）及 `C1-09`（`whsec_qa_test_123456`）全流程跑完后，直接字节级扫描 `kernel.db`、`-wal`、`-shm` 全部为 **0 字节命中**。
