# 测试套件 01：智能导管治理、配额引擎与全轨道多模态处理 (`suite_01_conduit_multimodal`)

本套件覆盖智能导管 (`res://conduit/*`)、五元组配额 (`res://quota/*`)、四级作用域级联、多模态附件上传与魔数核验、输入能力探测、三类多模态编排预处理轨道（`native` / `dedicated_to_text` / `hybrid_enriched`）、2GB 分片断点续传与秒传去重、外部网页 `<script>` SDK / SSE 接口与对话式电商挂载，并交替使用本地 `Qwen4-35B-A3B-UD-Q4_K_XL` 与云端 `gpt-6.2-sol` 进行真机推理。

| 用例编号 | 覆盖模块 | 运行模型 | 测试场景 | 预期结果与判定标准 |
| :--- | :--- | :--- | :--- | :--- |
| `SC01-01` | `conduit` | Kernel | 智能导管创建、自定义悬浮球 SVG 与 XSS 注入清洗 | 保存包含 `<script>`、`onload`、`javascript:` 的恶意 SVG 后，`conduit.get` 返回结果中恶意标签/事件属性全部被剥离，合法的 `<svg>`/`<circle>` 保留 |
| `SC01-02` | `conduit` | Kernel | 4 层作用域绑定级联（`human > org_unit > operating_default > builtin-default`） | 分别在运营全局、部门、员工个人三级绑定不同导管，`portal.conduit.resolve` 对不同层级员工精确返回最高优先级导管及 `binding_source` |
| `SC01-03` | `conduit` / `quota` | `Qwen4` ⇄ `gpt-6.2-sol` 交替 | 五元组配额硬熔断与计数器重置 | `max_requests=2` 策略下第 1 次 (`Qwen4`) 与第 2 次 (`gpt-6.2-sol`) 对话成功完成，第 3 次精确返回预算耗尽拦截；执行 `quota.reset_counters` 后恢复放行 |
| `SC01-04` | `conduit` / `quota` | `gpt-6.2-sol` → `Qwen4` 自动降级 | 配额超限自动降级算力 (`downgrade_power`) | 主算力 `gpt-6.2-sol` 设 `limit=1` 且 `on_exceed.action="downgrade_power"` 指向本地 `Qwen4`，第 2 次请求不报错中断而是自动无缝降级至 `Qwen4` 完成回复 |
| `SC01-05` | `conduit` / `orchestration` | `Qwen4` & `gpt-6.2-sol` | 多模态输入能力探测 (`/chat/input-capabilities`) 与 ROM 回退行为校验 | 对比纯文本 `Qwen4` 与多模态 `gpt-6.2-sol` 的原生支持格式；验证显式 `orchestration.assignments.set` 分配前后 `document`/`image` 预处理轨道激活差异 |
| `SC01-06` | `chat_media` / `parsers` | Kernel | 多模态文件上传魔数校验与伪造拦截 (`POST /chat/upload`) | 真实 PNG / WAV / PDF / DOCX / XLSX 均上传成功并提取 `preview_text`；伪造魔数（纯文本冒充 `.png`）或客户端注入 `inline_base64` 被服务端安全拦截 |
| `SC01-07` | `conduit` / `multimodal` | `gpt-6.2-sol` | 智能导管原生视觉理解（三色块 PNG 图像识别） | 通过绑定 `gpt-6.2-sol` 的导管上传红/白/蓝三色条纹 PNG 发起 `portal.turn.send`，模型准确识别出图像中的红、白、蓝颜色分布 |
| `SC01-08` | `conduit` / `doc_parse` | `Qwen4` (Local) | 纯文本本地 `Qwen4` 经 `work_conversation` 编排轨道解析 PDF + DOCX + XLSX 三种二进制文档 | 显式分配启用 `tool://builtin/doc_parse` (`dedicated_to_text`) 的工作会话编排后，单轮同时挂载 `.pdf`、`.docx`、`.xlsx`，纯文本 `Qwen4` 准确读出三份文档内的全部密文编号与金额 |
| `SC01-09` | `conduit` / `multimodal` | `gpt-6.2-sol` (预处理) + `Qwen4` (主推理) | 跨模型异构视觉桥接轨道（云端视觉提取 → 本地 `Qwen4` 推理汇总） | 编排配置 `image -> dedicated_to_text -> gpt-6.2-sol`，主对话导管锁定本地纯文本 `Qwen4`；上传 PNG 图片后，`Qwen4` 借助预处理注入的视觉描述成功回答图片颜色 |
| `SC01-10` | `vfs` / `transfers` | Kernel | 大文件分片断点续传与 SHA-256 秒传去重 (`/vfs/upload/sessions`) | 分多片 `PATCH` 上传并 `complete` 校验 SHA-256 成功；使用相同 SHA-256 再次创建会话时直接命中零字节秒传 (`instant_dedup` / 已完成引用) |
| `SC01-11` | `conduit` / `external_embed` | `Qwen4` ⇄ `gpt-6.2-sol` 交替 | 第三方网站 `<script>` SDK 嵌入、CORS 拦截、SSE 流式调用、密钥轮换吊销与 Harness 绑定验证 | `/embed/conduit.js` 加载成功；非法 `Origin` 返回 `403 ERR_ORIGIN_DENIED`；合法 `Origin` + `knq_pub_*` 同步与 SSE 调用双模型均成功；`rotate_key` 后旧公钥立即失效；额外测试导管直绑 `harness://` 时外部调用的字段解析兼容性 |
| `SC01-12` | `conduit` / `offer` / `telemetry` | Dual | 智能导管对话式电商商品挂载与多维遥测统计校验 | 发布商品 `res://offer/*` 并经 `/api/v1/conduit/{id}/offers` 查询可读；`telemetry.overview` 与 `telemetry.conduits` 准确聚合双模型请求数、Token 用量与配额拦截次数 |
