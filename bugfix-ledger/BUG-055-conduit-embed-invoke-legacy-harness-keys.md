# BUG-055 (BUG-002): 外部嵌入智能导管 (`/api/v1/conduit/{id}/invoke`) 绑定自定义 `harness://` 时未读取 `prompt_spec` 与 `provider_binding.primary_uri`

- **严重程度 (Severity)**: `Medium`
- **所属模块 (Module)**: `conduit / conduit_embed_http`
- **发现套件 (Suite)**: `suite_01`
- **发现时间**: `2026-12-18T16:09:58.968145`

## 1. 问题现象 (Symptom)
当智能导管的 `power_policy.default_power_uri` 指向标准 Schema 保存的 `harness://biz/*` 时，外部 SDK 调用 `/api/v1/conduit/{id}/invoke` 未执行该 Harness 中定义的 `prompt_spec.inline_system_prompt` 和 `provider_binding.primary_uri`。

## 2. 复现步骤 (Reproduction Steps)
1. 调用 `console.catalog.save_harness` 保存标准 `harness.schema.json` 格式的 `harness://biz/qa-sdk-harness`（设置 `provider_binding.primary_uri` 与 `prompt_spec.inline_system_prompt` 要求输出 `[HARNESS_BOUND_OK]`）；
2. 创建外部导管 `qa-ext-harness` 将 `default_power_uri` 设为 `harness://biz/qa-sdk-harness`；
3. 调用 `POST /api/v1/conduit/qa-ext-harness/invoke`，返回状态或输出中缺失 `[HARNESS_BOUND_OK]`。

## 3. 实测证据 (Live Evidence)
```json
HTTP 200: {"conduit_uri":"res://conduit/qa-ext-harness","ok":true,"request_id":"ea4e2135-7425-42c1-aca3-081e2f38b56d","session_id":"0c8be59d-7698-4721-8310-27cb01ac89e1","text":"自定义 Harness 提示词已生效 ✅\n\n当前我作为嵌入在您业务应用中的 **Kernuq Conduit 助手** 运行，具体表现如下：\n\n- **身份**：嵌入式外部访客助手，服务于您的业务应用场景\n- **语言策略**：自动跟随访客语言（您用中文，我即回复中文）\n- **回答原则**：严格基于已验证的上下文作答，不虚构内部数据、价格或承诺\n- **可用工具**：`offer_discover`（商品发现与交互式消费卡片渲染）\n\n如需进一步验证，您可以试试让我搜索某类商品、小游戏或媒体内容，我会以交互式卡片形式展示结果。有什么可以帮您？","tokens_in":1003,"tokens_out":187,"warnings":null}

```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/conduit_embed_http.go:314-322`：直接反序列化 `resources` 表 JSON 读取旧扁平字段 `hObj["persona_markdown"]` 与 `hObj["primary_provider_uri"]`，未使用 `harness.Resolver` 解析四层覆盖与标准 `prompt_spec` / `provider_binding` 结构。
