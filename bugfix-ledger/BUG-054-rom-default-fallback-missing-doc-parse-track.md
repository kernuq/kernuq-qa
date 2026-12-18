# BUG-054 (BUG-001): Portal 默认 ROM 回退编排 (builtin-work-default) 未激活多模态文档/OCR预处理轨道，必须手动写入分配表后才生效

- **严重程度 (Severity)**: `Medium`
- **所属模块 (Module)**: `tri_modal_orchestration_and_workunits / chat_inputs`
- **发现套件 (Suite)**: `suite_01`
- **发现时间**: `2026-12-18T16:08:20.767927`

## 1. 问题现象 (Symptom)
新安装的实例在未手动调用 `orchestration.assignments.set` 前，`ResolveEffectiveOrchestration` 命中第 5 层 `rom_fallback` (`builtin-work-default`)，但 `chatTracks()` 在 `tier == 'rom_fallback'` 或 `orchestration_assignments` 表为空时直接返回 `nil`，导致纯文本本地模型（如 Qwen4）在 Portal 中无法上传解析 PDF/DOCX/XLSX 文档，与 `builtin-work-default` 声明的 `doc_parse` 能力不一致。

## 2. 复现步骤 (Reproduction Steps)
1. 全新运营模式实例绑定纯文本模型 `provider://llm/local/qwen4-35b-a3b`；
2. 请求 `GET /chat/input-capabilities?surface=portal&power_uri=provider://llm/local/qwen4-35b-a3b`，返回附件列表中无 `application/pdf` 与 `.docx/.xlsx`；
3. 调用 `orchestration.assignments.set` 显式写入 `operating_default -> work_conversation` 后再次请求同一接口，`application/pdf`、`.docx/.xlsx`、`image/*` 立即解锁。

## 3. 实测证据 (Live Evidence)
```json
{
  "before_explicit_assign": {
    "attachments": [],
    "voice_mode": "off",
    "max_attachments": 8,
    "model_capabilities": {
      "context_source": "manual",
      "output_source": "catalog",
      "model_id": "Qwen4-35B-A3B-UD-Q4_K_XL",
      "context_window_tokens": 1048576,
      "max_output_tokens": 12288,
      "input_modalities": [
        "text"
      ],
      "output_modalities": [
        "text"
      ],
      "supports_tools": true,
      "supports_json_schema": true,
      "supports_reasoning": true,
      "reasoning_mode": "effort",
      "reasoning_levels": [
        "off",
        "low",
        "high"
      ],
      "reasoning_none_value": "none",
      "matched_rule": "qwen4-35b-a3b-ud-"
    }
  },
  "after_explicit_assign": {
    "attachments": [
      {
        "modality": "image",
        "mode": "dedicated_to_text",
        "mime_types": [
          "image/jpeg",
          "image/png",
          "image/webp"
        ],
        "extensions": [
          ".jpg",
          ".jpeg",
          ".png",
          ".webp"
        ],
        "max_bytes": 20971520
      },
      {
        "modality": "document",
        "mode": "dedicated_to_text",
        "mime_types": [
          "application/pdf",
          "application/vnd.openxmlformats-officedocument.presentationml.presentation",
          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ],
        "extensions": [
          ".pdf",
          ".pptx",
          ".xlsx",
          ".docx"
        ],
        "max_bytes": 52428800
      }
    ],
    "voice_mode": "off",
    "max_attachments": 8,
    "model_capabilities": {
      "context_source": "manual",
      "output_source": "catalog",
      "model_id": "Qwen4-35B-A3B-UD-Q4_K_XL",
      "context_window_tokens": 1048576,
      "max_output_tokens": 12288,
      "input_modalities": [
        "text"
      ],
      "output_modalities": [
        "text"
      ],
      "supports_tools": true,
      "supports_json_schema": true,
      "supports_reasoning": true,
      "reasoning_mode": "effort",
      "reasoning_levels": [
        "off",
        "low",
        "high"
      ],
      "reasoning_none_value": "none",
      "matched_rule": "qwen4-35b-a3b-ud-"
    }
  }
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/chat_inputs.go:209-221`：`chatTracks` 检查 `orchestration_assignments` 无记录或 `resolved.Tier == "rom_fallback"` 时提前返回 `nil`。建议允许 `rom_fallback` 的 `tool://builtin/doc_parse` 零成本本地文档轨道默认生效，或在初始化时自动写入默认分配记录。
