# BUG-056 (BUG-003): `api_service` 编排中的 `embedding` 与 `image_gen` 节点未接入真实 EmbeddingManager / MediaGateway，仅返回 8 维假向量与内联占位 SVG

- **严重程度 (Severity)**: `High`
- **所属模块 (Module)**: `tri_modal_orchestration / api_service (/v1/embeddings & /v1/images/generations)`
- **发现套件 (Suite)**: `suite_02`
- **发现时间**: `2026-12-18T16:22:24.159993`

## 1. 问题现象 (Symptom)
通过 `api_service` 编排暴露 `/v1/embeddings`（如内置 `kernuq-embed-orchestrated`）时，`executeModelOrHarnessNode` 未调用内核 `EmbeddingManager`，而是按输入字符长度生成固定 8 维伪造浮点数组；同理 `/v1/images/generations` 返回硬编码 `<svg>` 占位符而非调用真实图像生成模型。

## 2. 复现步骤 (Reproduction Steps)
1. 使用有效 `sk-knq-*` 调用 `POST /v1/embeddings`，参数 `{"model":"kernuq-embed-orchestrated","input":"Kernuq 语义向量对外服务测试"}`；
2. 返回 HTTP 200，但 `data[0].embedding` 长度仅为 8（伪造确定性数值），无法用于真实 RAG 向量检索；
3. 部署 `modality_kind="image_gen"` 的 `api_service` 并调用 `POST /v1/images/generations`，返回固定 `data:image/svg+xml` 占位图。

## 3. 实测证据 (Live Evidence)
```json
{
  "embeddings_response": {
    "data": [
      {
        "embedding": [
          0.37,
          0.54,
          0.71,
          0.88,
          0.08,
          0.25,
          0.42,
          0.59
        ],
        "index": 0,
        "object": "embedding"
      }
    ],
    "model": "kernuq-embed-orchestrated",
    "object": "list",
    "usage": {
      "prompt_tokens": 9,
      "total_tokens": 9
    }
  }
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/orchestrations.go:894-905`：`modalityKind == "embedding"` 与 `"image_gen"` 分支仍为硬编码合成桩（synthetic stub），需改为调用 `g.deps.Admin.EmbeddingManager()` 与已注册图像生成 `provider://`。
