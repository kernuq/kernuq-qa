# BUG-038: `scripthost` / `portreg` / `apphost` 资源 ID 校验器拦截下划线（`snake_case`）导致大模型调用 `save_script` 与 `provider.install_script` 频报 `ERR_INVALID_ARGUMENT`

- **发现阶段 / 战役**：多智能源长程架构实测（`long_horizon_claude_grade_e2e.py` · `LH-01` `custom_script` 协议适配脚本安装）
- **严重级别**：**Medium**（引发多模型长程脚本开发与协议适配时不必要的首步参数报错重试）
- **涉及文件**：
  - `kernuq/internal/scripthost/types.go`
  - `kernuq/internal/portreg/manager.go`
  - `kernuq/internal/apphost/manager.go`

## 1. 现象复现

调用 `provider.install_script`（或 `save_script`）传入 `{"script_id": "qa_deepseek_codec"}` 时，接口返回：

```json
{"code": -32000, "ksp_code": "ERR_INVALID_ARGUMENT", "message": "[ERR_INVALID_ARGUMENT] script_id 格式无效"}
```

## 2. 根因与修复方案

- **根因**：KSP URI 规范（`res://script/<id>`）、组织架构节点（`BUG-006`）以及 `scripthost.mountSegmentPattern` 均支持下划线 `_`，且 Cortex 全部工具名（`save_script`、`test_script`、`run_script`、`todo_write`）均采用 `snake_case`，诱导大模型在生成脚本/端口/应用 ID 时高频使用下划线命名（如 `qa_deepseek_codec`、`aurora_burn_calc`），但 `scripthost`、`portreg` 与 `apphost` 的 `idPattern` 仍仅允许连字符 `^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$`。
- **修复**：在保持首尾必须为 `[a-z0-9]`、总长度 `<= 64` 且严禁 `/`、`..` 路径穿越的前提下，将三处 `idPattern` 统一放宽为 `^[a-z0-9]([a-z0-9_-]{0,62}[a-z0-9])?$`，同时原生兼容 `kebab-case` 与 `snake_case`。
