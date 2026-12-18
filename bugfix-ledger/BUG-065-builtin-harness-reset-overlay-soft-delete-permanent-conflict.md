# BUG-065 (BUG-012): 内置 Harness 调用 `harness.reset_overlay` 重置回出厂 ROM 后，再次调用 `harness.save_overlay` 永久报错 `ERR_CONFLICT` 无法再定制

- **严重程度 (Severity)**: `High`
- **所属模块 (Module)**: `harness_studio / reset_then_save_overlay`
- **发现套件 (Suite)**: `suite_05`
- **发现时间**: `2026-12-18T17:19:25.924825`

## 1. 问题现象 (Symptom)
对任意内置转子（如 `harness://builtin/user-harness` 或 `harness://builtin/work-default`）首次保存覆盖层并调用 `harness.reset_overlay` 重置回 ROM 后，后续无论是否传入 `rev`，再次调用 `harness.save_overlay` 均永久返回 `[ERR_CONFLICT] 资源版本已更改，请刷新后重试`。

## 2. 复现步骤 (Reproduction Steps)
1. 调用 `harness.save_overlay` 为 `harness://builtin/work-default` 保存 `overlay_policy`（成功）；
2. 调用 `harness.reset_overlay` 重置回出厂 ROM（成功）；
3. 再次调用 `harness.save_overlay` 保存新覆盖层，必现 `ERR_CONFLICT`。

## 3. 实测证据 (Live Evidence)
```json
{
  "first_save_ok": true,
  "reset_result": {
    "archived_host_dirs": null,
    "harness": {
      "allow_customer_append": false,
      "base_rom_sha": "",
      "builtin": true,
      "category": "harness",
      "current_rev": 1,
      "desc_i18n_key": "harness.builtin.user_harness.desc",
      "description": "员工门户高频对话工作台主智能体，内置文件读写、Office 套件、联网搜索、浏览器操控、沙箱编程与动态舞台工具集。",
      "doc": {
        "capabilities": [
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/employee_file_read"
          },
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/employee_skill_read"
          },
          {
            "tool_uri": "tool://builtin/office_generate"
          },
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/web_search"
          },
          {
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/doc_parse"
          },
          {
            "tool_uri": "tool://builtin/browser_act"
          },
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/fs_read"
          },
          {
            "tool_uri": "tool://builtin/fs_write"
          },
          {
            "tool_uri": "tool://builtin/fs_edit"
          },
          {
            "tool_uri": "tool://builtin/bash"
          },
          {
            "tool_uri": "tool://builtin/emit_stage_view"
          },
          {
            "tool_uri": "tool://builtin/schedule_create"
          },
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/memory_recall"
          }
        ],
        "compute_binding": {
          "auto_persist_on_sleep": true,
          "compute_uri": "compute://builtin/local-host",
          "lifecycle": "session_scoped",
          "mode": "managed_substrate"
        },
        "description": "Conversational employee portal workspace agent equipped with file, office suite, web search, browser, sandbox coding, and dynamic stage tools.",
        "io_contract": {
          "output_mode": "text_stream"
        },
        "loop_spec": {
          "executor_mode": "native_tool_calls",
          "level": "L2_STEERED",
          "max_steps": 32,
          "max_tokens_budget": 128000,
          "step_timeout_ms": 120000
        },
        "mutable": true,
        "prompt_sections": [
          {
            "id": "base_persona",
            "vfs_ref": "vfs://builtin/prompts/portal.user_agent.prompt.md"
          },
          {
            "id": "dynamic_persona_frame",
            "vfs_ref": "vfs://builtin/prompts/loop.dynamic_persona_frame.prompt.md"
          }
        ],
        "provider_binding": {
          "model_policy": {
            "cost_preference": "balanced",
            "requires_tools": true,
            "tier": "balanced-workhorse"
          },
          "primary_uri": "provider://llm/auto/balanced-workhorse"
        },
        "title": "Portal UserAgent",
        "uri": "harness://builtin/user-harness"
      },
      "group": "workhorse",
      "host_rel_dir": "",
      "host_sync_error": "",
      "host_synced": false,
      "mutable": true,
      "overridden": false,
      "override_mode": "none",
      "owner_unit_uri": "org://unit/group_hq",
      "payload_json": "{\"capabilities\":[{\"concurrency_safe\":true,\"idempotency_mode\":\"pure_read\",\"tool_uri\":\"tool://builtin/employee_file_read\"},{\"concurrency_safe\":true,\"idempotency_mode\":\"pure_read\",\"tool_uri\":\"tool://builtin/employee_skill_read\"},{\"tool_uri\":\"tool://builtin/office_generate\"},{\"concurrency_safe\":true,\"idempotency_mode\":\"pure_read\",\"tool_uri\":\"tool://builtin/web_search\"},{\"idempotency_mode\":\"pure_read\",\"tool_uri\":\"tool://builtin/doc_parse\"},{\"tool_uri\":\"tool://builtin/browser_act\"},{\"concurrency_safe\":true,\"idempotency_mode\":\"pure_read\",\"tool_uri\":\"tool://builtin/fs_read\"},{\"tool_uri\":\"tool://builtin/fs_write\"},{\"tool_uri\":\"tool://builtin/fs_edit\"},{\"tool_uri\":\"tool://builtin/bash\"},{\"tool_uri\":\"tool://builtin/emit_stage_view\"},{\"tool_uri\":\"tool://builtin/schedule_create\"},{\"concurrency_safe\":true,\"idempotency_mode\":\"pure_read\",\"tool_uri\":\"tool://builtin/memory_recall\"}],\"compute_binding\":{\"auto_persist_on_sleep\":true,\"compute_uri\":\"compute://builtin/local-host\",\"lifecycle\":\"session_scoped\",\"mode\":\"managed_substrate\"},\"description\":\"Conversational employee portal workspace agent equipped with file, office suite, web search, browser, sandbox coding, and dynamic stage tools.\",\"io_contract\":{\"output_mode\":\"text_stream\"},\"loop_spec\":{\"executor_mode\":\"native_tool_calls\",\"level\":\"L2_STEERED\",\"max_steps\":32,\"max_tokens_budget\":128000,\"step_timeout_ms\":120000},\"mutable\":true,\"prompt_sections\":[{\"id\":\"base_persona\",\"vfs_ref\":\"vfs://builtin/prompts/portal.user_agent.prompt.md\"},{\"id\":\"dynamic_persona_frame\",\"vfs_ref\":\"vfs://builtin/prompts/loop.dynamic_persona_frame.prompt.md\"}],\"provider_binding\":{\"model_policy\":{\"cost_preference\":\"balanced\",\"requires_tools\":true,\"tier\":\"balanced-workhorse\"},\"primary_uri\":\"provider://llm/auto/balanced-workhorse\"},\"title\":\"Portal UserAgent\",\"uri\":\"harness://builtin/user-harness\"}",
      "require_official_tls": false,
      "rev": 1,
      "rom_doc": {
        "capabilities": [
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/employee_file_read"
          },
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/employee_skill_read"
          },
          {
            "tool_uri": "tool://builtin/office_generate"
          },
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/web_search"
          },
          {
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/doc_parse"
          },
          {
            "tool_uri": "tool://builtin/browser_act"
          },
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/fs_read"
          },
          {
            "tool_uri": "tool://builtin/fs_write"
          },
          {
            "tool_uri": "tool://builtin/fs_edit"
          },
          {
            "tool_uri": "tool://builtin/bash"
          },
          {
            "tool_uri": "tool://builtin/emit_stage_view"
          },
          {
            "tool_uri": "tool://builtin/schedule_create"
          },
          {
            "concurrency_safe": true,
            "idempotency_mode": "pure_read",
            "tool_uri": "tool://builtin/memory_recall"
          }
        ],
        "compute_binding": {
          "auto_persist_on_sleep": true,
          "compute_uri": "compute://builtin/local-host",
          "lifecycle": "session_scoped",
          "mode": "managed_substrate"
        },
        "description": "Conversational employee portal workspace agent equipped with file, office suite, web search, browser, sandbox coding, and dynamic stage tools.",
        "io_contract": {
          "output_mode": "text_stream"
        },
        "loop_spec": {
          "executor_mode": "native_tool_calls",
          "level": "L2_STEERED",
          "max_steps": 32,
          "max_tokens_budget": 128000,
          "step_timeout_ms": 120000
        },
        "mutable": true,
        "prompt_sections": [
          {
            "id": "base_persona",
            "vfs_ref": "vfs://builtin/prompts/portal.user_agent.prompt.md"
          },
          {
            "id": "dynamic_persona_frame",
            "vfs_ref": "vfs://builtin/prompts/loop.dynamic_persona_frame.prompt.md"
          }
        ],
        "provider_binding": {
          "model_policy": {
            "cost_preference": "balanced",
            "requires_tools": true,
            "tier": "balanced-workhorse"
          },
          "primary_uri": "provider://llm/auto/balanced-workhorse"
        },
        "title": "Portal UserAgent",
        "uri": "harness://builtin/user-harness"
      },
      "rom_sha256": "63e30cf60e512d310d20cca68b1c42724d24d2c45f6dcdcc13e23673ff1763f2",
      "rom_upgraded": false,
      "scheme": "harness",
      "sealed": false,
      "sealed_cartridge_id": "",
      "sha256_hash": "63e30cf60e512d310d20cca68b1c42724d24d2c45f6dcdcc13e23673ff1763f2",
      "sort_order": 10,
      "source_tier": "rom",
      "title": "门户工作台智能体",
      "title_i18n_key": "harness.builtin.user_harness.title",
      "updated_at_ms": 0,
      "uri": "harness://builtin/user-harness"
    },
    "ok": true,
    "reset_uris": [
      "harness://builtin/user-harness"
    ]
  },
  "second_save_after_reset_error": {
    "code": -32000,
    "ksp_code": "ERR_CONFLICT",
    "message": "[ERR_CONFLICT] 资源版本已更改，请刷新后重试"
  }
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/harness/resolver.go:854-859` 与 `1012`（及 `DeleteHarnessScopedOverlay`）：`ResetOverlay` 仅将 `resources` 表记录软删除（`UPDATE resources SET status = 'deleted'`，保留原 `current_rev >= 1`），而 `SaveOverlay` 第 854 行查询 `SELECT current_rev FROM resources WHERE uri = ? AND status = 'active'` 因查不到 `active` 行将 `existingRev` 置为 `0` 并强制令 `expectedRev = 0`；随后 `SaveConsoleRevision` 检查整表（含 `status = 'deleted'` 行）发现该 URI 已存在且 `current_rev != 0`，从而永久抛出 `ERR_CONFLICT`。修复方式：第 854 行查询 `SELECT current_rev FROM resources WHERE uri = ?`（不限 `status = 'active'`），并在 `SaveConsoleRevision` 更新时重新激活 `status = 'active'`。
