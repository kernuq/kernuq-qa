# BUG-045: `ResolveConsoleProviderURI` 解析语义变速箱槽位（`provider://llm/auto/*`）时仅返回 `PrimaryURI` 单实例而丢弃 `FallbackURIs`，致主账号余额耗尽（`HTTP 403 insufficient_user_quota`）时 Coding Harness / MicroAgent 无法自动故障切换

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-05` Portal Coding Harness 连续压测耗尽主聚合源配额）
- **严重级别**：**Critical**（管理员虽为 `provider://llm/auto/coding` 配置了 `fallback_uris: ["provider://llm/custom/qa-deepseek-chat", "provider://llm/custom/qa-gemini-native"]`，但主模型在运行中触发 `HTTP 403: insufficient_user_quota` 时，`Portal Coding Harness`、`UserAgent` 及 `L2/L3 MicroAgent` 直接报错终止，未向后备链切换）
- **涉及文件**：
  - `kernuq/internal/provider/provider.go`
  - `kernuq/internal/admin/console_workspace_provider.go`
  - `kernuq/internal/provider/provider_http_test.go`

## 1. 现象复现

在 `LH-02` 完成 65 次工具调用（500K+ Tokens + 2K 生图）后，`LH-05` 启动 `harness://builtin/coding-harness` 绑定 `provider://llm/auto/coding`。此时 APIYI 账户剩余额度不足（`HTTP 403: insufficient_user_quota: quota [8936] preConsumedQuota [27361] is not enough`），尽管 `coding` 槽位已配置 DeepSeek 与 Gemini 后备链，轮次仍直接失败而未切换至 `qa-deepseek-chat`。

## 2. 根因与修复方案

- **根因**：`ResolveConsoleProviderURI` 在解析 `provider.IsAutoSlotURI(uri)` 时，仅遍历 `[PrimaryURI, ...FallbackURIs]` 找到第一个“配置记录存在”的适配器便立即 `return p, sum, nil`，在运行期完全丢弃了 `FallbackURIs`。
- **修复**：
  1. 在 `internal/provider/provider.go` 中新增 `FailoverChainProvider`（同时实现 `Provider`、`CapabilitiesProvider` 与 `ContextWindowProvider`）：当首选模型在流建立前报错（如 `402/403` 额度耗尽、`429` 限流、`5xx` 故障或网络中断）时，自动按目标候选模型的真实窗口重算 `FitContext` 并无缝切换至下一后备模型，同时将当前活跃指针粘性钉住在该健康后备源上，避免后续步骤重复撞击已欠费的主源；
  2. 在 `ResolveConsoleProviderURI` 中将语义槽位的 `[PrimaryURI, ...FallbackURIs]` 全部实例化并组装为 `NewFailoverChainProvider(chain)` 返回，使 `Cortex`、`Portal Coding Harness`、`UserAgent` 与全系 `L0-L3 MicroAgent` 统一获得跨厂商运行时容灾能力；
  3. 新增 `TestFailoverChainProviderRecoversFrom403QuotaExhaustion` 竞态单测验证 `HTTP 403` 欠费秒级切换与粘性钉住。
