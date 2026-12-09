# Kernuq QA & Self-Test Evidence Vault（`kernuq-qa`）Agent 规则

除非用户要求使用其他语言，默认用中文回复。

## 仓库定位与红线

本仓库为 **`github.com/kernuq/kernuq-qa`（独立测试产物、全链路轨迹、视觉黄金快照与边测边修台账库）**，与开源主仓 `../kernuq/e2e/cortex-selftest/` 配套运行：

1. **严禁提交任何明文凭据**：`.env.local`、`*.key`、`*.priv` 永久列入 `.gitignore`；所有落盘至 `runs/` 与 `bugfix-ledger/` 的 JSONL 轨迹、HTML 报告及日志，入库前必须通过 `node scripts/verify-qa-redaction.mjs` 零密钥残留扫描。
2. **边测边修强制留痕**：凡在真实 Token 自测中发现并修复的内核或前端缺陷，必须在 `bugfix-ledger/BUG-XXX-<slug>.md` 记录完整闭环（触发指令与 Trace ID -> 原始异常/截图 -> 根因代码定位 -> 修复方案 -> 复测回归通过证据）。
3. **运行批次不可变归档**：每次完整阶段自测在 `runs/<run_id>/` 生成自包含的 `summary.json`、`report.html`、`traces/` 与 `screenshots/`，并通过 `runs/latest` 软链或索引指向最新通过批次。
