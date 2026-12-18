# BUG-057 (BUG-004): `api_service` 对外 API 收到 OpenAI `image_url` 多模态消息时将 Data URI 截断为 80 字符纯文本，未把真实图像字节传给视觉预处理器

- **严重程度 (Severity)**: `High`
- **所属模块 (Module)**: `tri_modal_orchestration / api_service (multimodal_router)`
- **发现套件 (Suite)**: `suite_02`
- **发现时间**: `2026-12-18T16:22:57.681385`

## 1. 问题现象 (Symptom)
在 Portal 智能导管中（`SC01-09`）异构视觉预处理可准确识别红白蓝图片；但同样的红白蓝 PNG 通过对外 `api_service` (`POST /v1/chat/completions`) 以标准 OpenAI `image_url` (`data:image/png;base64,...`) 传入时，模型完全看不到图像像素，无法识别红白蓝颜色。

## 2. 复现步骤 (Reproduction Steps)
1. 创建含 `multimodal_router` (`image -> dedicated_to_text -> gpt-6.2-sol`) + `Qwen4` 的 `api_service` (`knq-api-mm-vision`)；
2. 发送标准 OpenAI 多模态请求，包含红/白/蓝三色 PNG 的 `data:image/png;base64,...`；
3. 预处理器仅收到被截断的前 80 字符文本 `data:image/png;base64,iVBORw0KGgo...`，导致无法真正读取图像内容。

## 3. 实测证据 (Live Evidence)
```json
{
  "http_status": 200,
  "reply": "图片数据不完整，无法读取，因此无法判断从左到右的颜色。请重新上传完整图片。"
}
```

## 4. 代码根因定位与修复建议 (Root Cause & Fix)
根因位于 `internal/transport/orchestrations.go:484-501` 与 `797`：`extractPromptAndAttachmentsFromMessages` 将 `image_url.url` 截断为 `src[:80]+"..."` 并作为纯文本拼入 `InputPrompt` 调用 `GenerateWithFailover`，未解码 Data URI 构造 `kcf.AssetRef` 二进制图像块。
