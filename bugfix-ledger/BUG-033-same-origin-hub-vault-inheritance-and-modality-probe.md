# BUG-033: Cortex 自建同源 `custom_script` 协议适配器无法盲继承已启用聚合站 Vault 密钥致 `has_key=false`，且 `probe` 仅调 `/v1/models` 掩盖真实推理与生图 4xx 根因

- **发现阶段 / 战役**：本机 `7701` 实例聚合智能源实测 · Turn 3（`span_probe_06` 假阳性）与 Turn 4（`trc_1a254334713_951257d37187` 自写脚本落盘无密钥）
- **严重级别**：**High**（阻碍零改源码 `custom_script` 在已有聚合站环境下的闭环自愈，且 `probe` 产生误导性绿灯）
- **涉及文件**：
  - `kernuq/internal/admin/console_workspace_provider.go`
  - `kernuq/internal/transport/cortex_stability_aigc_test.go`

## 1. 现象复现

1. Turn 3 中 Cortex 调用 `manage_llm_providers(action="probe", uri="provider://aigc/custom-gateway-apiyi/doubao-seedream-5-5-261028")` 返回 `{"latency_ms": 434}` 假性成功，随后实际调用立即报 `HTTP 400`；
2. Turn 4 中 Cortex 成功编写并通过 `test_script` 验证了 `res://script/seedream-image-adapter`，随后调用 `manage_llm_providers(action="save", uri="provider://llm/custom/seedream-image-adapter", protocol="custom_script", base_url="https://api.apiyi.com/v1", ...)`，因 Ring 0 Vault 严禁向大模型暴露明文 `api_key`，保存后 `vault_uri` 为空（`has_key: false`），第 9 步 `probe` 直接报 `[ERR_INTERNAL] 模型供给源连通性探测失败` 且无具体失败原因。

## 2. 根因与修复方案

- **根因**：
  1. `saveConsoleProvider` 在 `api_key == ""` 时未检查同组织单元（`storedOwner`）下是否已存在完全同源（`scheme://host` 一致）的已启用聚合供给站凭据；
  2. `probeConsoleProvider` 忽略了 schema 中已声明的 `prompt` 参数，对所有 HTTP 供给源一律仅执行 `GET /v1/models`（`HealthCheck`），且出错时直接吞掉底层原因只返回通用报错文案。
- **修复**：
  1. 在 `saveConsoleProvider` 权威事务内新增**同组织同源盲继承机制**：当具备供给源管理权限的调用方保存 `api_key == ""` 的新供给源且其 `base_url` 与同 `owner_unit_uri` 下已启用聚合站拥有完全一致的 `scheme://host` 时，Ring 0 在事务内读取聚合站密钥并为该供给源独立密封专属 `vault://console/provider/*` 信封（零明文出境、跨域绝不继承以防提示词注入窃密，且后续删除该独立供给源不影响原聚合站密钥）；
  2. 升级 `probeConsoleProvider` 为模态感知探针：传入 `prompt` 时对 `provider://aigc/*` 执行真实生图探针、对认知/`custom_script` 供给源执行有界推理探针；失败时附加经 `SanitizeUpstreamErrorDetail` 脱敏的上游具体诊断信息。
