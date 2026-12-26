# Kernuq Code 全新安装实测缺陷报告（2026-12-26）

本目录记录了在全新的 Linux 环境下从 0 安装最新版 Kernuq Canary 后，针对内置应用 **Kernuq Code**（含 CLI、本地 Helper 配对、WebOS 控制台端到端审查/改代码/写回及移动端 PWA）执行实测所发现的缺陷。

> 说明：仓库 `bugs/` 根目录下已有历史编号 `BUG-001` ~ `BUG-013`，为避免编号冲突且不改动已有文件，本次 `kernuq code` 专项测试缺陷统一收录于 `bugs/kernuq-code-20261226/`，编号为 `BUG-CODE-001` ~ `BUG-CODE-006`。

## 测试环境

| 项目 | 详情 |
| :--- | :--- |
| **测试日期** | 2026-12-26（UTC+8） |
| **操作系统 / 架构** | Linux (`linux/amd64`) |
| **安装方式** | 全新从 0 安装：`curl -fsSL https://canary.kernuq.com/install.sh \| sh` |
| **Kernuq 版本** | `1.0.0-canary.20261226.44.g6271144 [canary] (KSP 1.0.0, linux/amd64, tier=std)` |
| **测试模型** | OpenAI 兼容接口（`https://api-a6api.asia/v1`），模型 ID `gpt-6.2-sol` |
| **浏览器环境** | Google Chrome Headless (CDP, 1440×900) |

## 缺陷汇总表

| 编号 | 严重程度 | 所属子模块 | 缺陷标题 | 详情 |
| :--- | :--- | :--- | :--- | :--- |
| `BUG-CODE-001` | **High** | 安装器 / Web UI 首次配对引导 | 官方安装脚本未安装 `kernuq-helper`，但 Kernuq Code「Connect this computer」弹窗引导执行 `kernuq-helper code` 导致报 `command not found` | [BUG-CODE-001](./BUG-CODE-001-missing-kernuq-helper-command.md) |
| `BUG-CODE-002` | **High** | 本地 Helper 配对 / 设备在线状态 | `kernuq helper code` 配对成功且进程持续存活，但 `list-devices` 与 Summary 面板仍显示 `online: false` / `Device offline` | [BUG-CODE-002](./BUG-CODE-002-paired-local-device-shows-offline.md) |
| `BUG-CODE-003` | **Medium** | 内置文档 (`kernuq manual code`) | `kernuq manual code` CLI Quickstart 中 4/6 条示例命令在当前版本不存在或参数名错误，执行直接报 `ERR_INVALID_ARGUMENT` | [BUG-CODE-003](./BUG-CODE-003-manual-code-quickstart-commands-broken.md) |
| `BUG-CODE-004` | **Medium** | 补丁写回 / Git 工作区卫生 | 应用候选补丁写回本地目录时在用户 Git 仓库内生成未忽略的 `.kernuq-local/` 目录，污染 `git status` 且易被 `git add .` 误提交 | [BUG-CODE-004](./BUG-CODE-004-apply-changes-pollutes-git-worktree.md) |
| `BUG-CODE-005` | **Medium** | `kernuq code` CLI (`--json`) | `kernuq code` 传入 `--json` 时，后台 RPC 错误返回纯文本而非结构化 JSON，与客户端参数错误输出格式不一致 | [BUG-CODE-005](./BUG-CODE-005-cli-json-error-output-inconsistent.md) |
| `BUG-CODE-006` | **Low** | Web UI Diff 抽屉 (`Draft commit & PR`) | 使用内置实例模型生成候选补丁后，`Draft commit & PR` 强制要求外部 CLI Agent，无法复用内置模型起草提交与 PR | [BUG-CODE-006](./BUG-CODE-006-draft-commit-pr-cannot-use-builtin-model.md) |

## 已通过的核心能力（正常项摘要）

- 官方一键脚本 2 秒完成下载、SHA-256 校验与初始化。
- OpenAI 兼容 Provider 配置、Vault 加密保存、健康探针（587 ms）与 Gearbox 路由槽绑定均正常。
- 绑定本地 Git 仓库后，`gpt-6.2-sol` 在 Review 模式准确识别除零缺陷并输出带精确行号的 `F-01`/`F-02` 发现；在 Change 模式生成完整补丁、Diff 预览、60 秒 Permit 二次确认写回且单元测试通过。
- `New blank project` 从空白目录创建文件、页面刷新会话持久化、`Project collaboration` 面板及 `/m/code` 移动端审批 PWA 均正常渲染。
