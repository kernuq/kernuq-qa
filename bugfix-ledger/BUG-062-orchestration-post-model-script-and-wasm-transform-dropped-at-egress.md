# BUG-062 (BUG-009): 编排 DAG 中位于 `direct_model` / `harness_agent` / `sub_orchestration` 之后的 `script_transform` 与 `wasm_transform` 节点改写结果被 `egress` 静默丢弃

- **严重程度 (Severity)**: `High`
- **所属模块 (Module)**: `tri_modal_orchestration / post_model_transform`
- **发现套件 (Suite)**: `suite_02`
- **发现时间**: `2026-12-18T16:21:57.757095`

## 1. 问题现象 (Symptom)
在 `api_service` 或任意三态编排 DAG 中，若在模型推理节点（`direct_model`）之后串联后置 `script_transform`（或 `wasm_transform`）做输出脱敏、签名或结构化包装，Trace 显示后置脚本节点已成功执行（`executed inline Goja script`），但最终 Egress 输出仍返回模型原始文本，后置转换结果完全丢失。

## 2. 复现步骤 (Reproduction Steps)
1. 构建 `ingress -> n_pre(script_transform) -> n_llm(direct_model) -> n_post(script_transform, inline_code 追加 [ORCH_QWEN4_SIGNED]) -> egress`；
2. 调用 `POST /v1/chat/completions` 或 `orchestration.simulate`；
3. `n_pre` 的手机号脱敏与内联脚本均生效，Trace 中 `n_post` 状态亦为 `completed` (`executed inline Goja script`)，但响应正文不含 `[ORCH_QWEN4_SIGNED]`。

## 3. 实测证据 (Live Evidence)
```json
{
  "chat_completion_content": "我看到的标记是 [REDACTED_PHONE]，并按要求附上 [PRE_SCRIPT_INJECTED_OK]。",
  "simulate_trace": null
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/orchestrations.go:662, 672, 693, 727`：`direct_model` 在第 693 行提前写入 `res.OutputText = outText`，后续 `script_transform`（第 662 行）和 `wasm_transform`（第 672 行）仅更新局部变量 `workingText` 而未同步更新 `res.OutputText`，且 `egress`（第 727 行）判断 `if res.OutputText == ""` 才取 `workingText`，导致一切模型后置转换被覆盖丢弃。修复方式：在 `script_transform` / `wasm_transform` 更新 `workingText` 时同步覆盖 `res.OutputText = workingText`（或在 `egress` 无条件令 `res.OutputText = workingText`）。
