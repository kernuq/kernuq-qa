# 执行日志 — 4× DGX Spark + RTX 4090 本地多模态短剧全链路黑盒测试与边测边修闭环

- **测试批次**: `20261219-dgx-spark-4node-4090-drama-e2e`
- **基准分支**: `dev-film` (`f15f14dc3f`) → 修复分支 `fix/dev-film-drama-e2e` (`fc228c1968`)
- **最终结论**: **ALL PASS（发现并闭环修复 5 项缺陷 `BUG-056`–`BUG-060`，五节点全量在线，本地多模态短剧全流程跑通出片）**

---

## 阶段一：五节点部署与公网网关扩展

1. 在 Spark A（`192.168.10.24`，`linux/arm64`）与 4090 节点（`192.168.10.31`，`linux/amd64`）完成 `dev-film` 原生编译，备份旧版二进制并原子升级全部 6 个 `kernuq` 服务实例（Spark A `:21768` & `:21971`、Spark B `:21768`、新装 Spark C `:21768`、新装 Spark D `:21768`、4090 `:21973`）。
2. 扩展公网跳板机 `198.20.153.249` 的 SSH 反向隧道与 HAProxy `:443` 统一选择器（支持 Spark A/B/C/D 四节点切换及 `:20261`–`:20264` 独立端口映射）。

## 阶段二：本地 Qwen4 大脑与多模态模型栈配置 + 4090 独立生视频组网

1. 通过 200G RoCE 高速链路将 `Qwen4-35B-A3B-UD-Q4_K_XL`（1M 上下文，GB10 CUDA `llama-server`）及 ~130 GB 本地短剧多模态权重（`z-image-turbo-diffusers`、`wan2.2-ti2v-5b`、`wan2.2-s2v-14b`、`qwen3-vl-8b-instruct`、`qwen3-tts-12hz-1.7b-customvoice`、`qwen3-asr-0.6b`、`qwen3-forcedaligner-0.6b`、`BAAI/bge-small-zh-v1.5`）完整同步并部署至 Spark A–D 四台节点。
2. 将 RTX 4090（48 GB 显存，`192.168.10.31`）配置为独立生视频节点（`kernuq-video-gateway.service` `:17865` + ComfyUI `:18440`，承载 `minimax-h3-ref2va` 与 `minimax-h3-fl2va` 原声视频生成），并通过四台 Spark 本地多模态总网关（`kernuq-drama-hub.service` `:17860`）统一聚合文本大脑、本地生图/配音与 4090 远程生视频。
3. 冒烟阶段发现 **`BUG-056`**（GB10 统一内存下 77.7 GiB Linux Page Cache 导致 `MemFree`/`cudaMemGetInfo` 仅显示 `<1.3 GiB`，假性报 `insufficient_device_memory`）。

## 阶段三：第一轮全量浏览器黑盒测试（Spark A · 226 步）

- 覆盖控制台壳层、本地推理、模型池、Cortex 自然语言短剧编排、多模态短剧工坊 7 大页签、空间片场（空间画布 / 智能导管 / 3D 导演台 / RotorCut 时间轴）与短剧业务线。
- 检出 **`BUG-057`**（本地直连控制台自然语言短剧编排 `humanShortcut` 误拒且流式失败吞没错误文本）、**`BUG-058`**（业务线 `formation.run` 同步阻塞导致「新建任务」弹窗假死）、**`BUG-059`**（时间轴保存硬编码 `"Episode Master Cut"` 覆盖原中文标题、右边缘图钉气泡越界、`TakePlayer` 与属性栏叠压、3D 导演台时码与安全框角标重叠、部分宽视图横向溢出）。

## 阶段四：第一批 Subagent 修复（`3c37b13` + `e9ba920`）、五节点重发与多模态/组网实测

1. Subagent 在独立工作树修复 `BUG-056`–`BUG-059`，重打包 `web/console_bundle.bin`，通过 1,044 项 Python 单测、313 项前端单测、Go `-race` 全量并发单测及治理门禁。
2. 五节点重编译热更并重新导出 `film-kit`；离线补齐四台 Spark 的 `qwen-tts` / `qwen-asr` 轮子包。
3. 真机实测通过：
   - Spark A / D 可用统一内存恢复识别为 `79.45 GiB` / `116.71 GiB`；
   - Spark A / D GB10 GPU `Z-Image-Turbo` 实测出图（`809.5 KB` / `721.2 KB` PNG）；
   - Spark A GB10 GPU `Qwen3-TTS` 实测合成 `6.456s` 24kHz MP3（`127 KB`）；
   - 独立 4090 节点 `MiniMax-H3` 实测合成 `4.000s` H.264 + 48kHz AAC 有声 MP4（`1.13 MB`）；
   - 将 `spark-b`（`.26`）、`spark-c`（`.34`）、`render-4090`（`.31`）经 mTLS 正式纳管进 Spark A 控制面（`192.168.10.24:7443`，三节点全部 `online=True, schedulable=True`）。

## 阶段五：第二轮双主节点浏览器黑盒回归与全链路短剧出片（Spark A + Spark D · 292 步）

1. **Spark A（一主三辅 + 4090 生视频）**：
   - `BUG-056`、`BUG-057`、`BUG-058`、`BUG-059 #2/#3a/#3b` 全部回归通过；
   - `#/local-inference?tab=nodes` 完整展示 `spark-b`、`spark-c`、`render-4090` 三台在线可调度节点；
   - **Cortex 全链路本地多模态短剧出片通过**：任务 `org://task/drama/54fb92c8-6086-44ee-8be3-5d90caa1573c` 跑完全部 6 个阶段（连续性锁定 → 台词剧本 → 分镜审阅 → 首帧与设定图 `Z-Image-Turbo` → 4090 `MiniMax-H3-Ref2VA` 原声视频录制 → `FFmpeg` 成片合成），交付 13 项资产及 **`EP01 · 不灭的灯焰 · 成片`（`1080×1920` 竖屏 24fps H.264 + 48kHz 双声道 AAC，时长 `40.000s`，`37.23 MB`）**，浏览器 `<video>` 回放画面流畅推进；
   - 短剧工坊素材库成功上传并预览真实 GPU 生成的 PNG / MP3 / MP4；空间导演智能导管编排推进画布版本 `r9 → r11` 并新增镜头节点 `S32`。
2. **Spark D（独立并行节点）**：
   - 独立完成 GB10 硬件与模型池识别（`87.74 GiB` 可用）、自然语言创建 `Dialogue Drama Studio` 短剧团队（`77ms`）、并行启动业务线任务 `frun_5cdaa994c5c8`（Stage 1 `Completed` → Stage 2 `Running` `9.5k tok/min`）以及空间片场（画布 / 3D 导演台 / 粗剪时间轴）零报错校验。
3. 二轮检出 3 项前端交互收尾项登记为 **`BUG-060`**（RotorCut 工具栏缺少内联标题编辑按钮、`#/agents` `<table class="tm">` 缺 `.table-wrap` 包裹、冷加载历史空原因失败运行显示裸 `失败` 横幅）。

## 阶段六：第二批 Subagent 修复（`fc228c1`）、五节点热更与第三轮浏览器终验（ALL PASS）

1. Subagent 提交 `fc228c1` 并重打包 `web/console_bundle.bin`，62 秒内完成五节点增量编译与热更（`arm64` SHA256 `3d260340...`，`amd64` SHA256 `cd4f02ed...`）。
2. 第三轮浏览器专项回归（Step 322–337，最终截图 `round3_rotorcut_title_preserved_r10_step_337.png`）：
   - 冷加载 `Kernuq 对话` `.knq-run-notice` 数量为 `0`（**PASS**）；
   - `#/agents` `.table-wrap` 右边界 `1246 <= 1280`，宽列在容器内平滑横向滚动（**PASS**）；
   - RotorCut 时间轴内联重命名为 `雨夜祠堂第一集初剪`（`r8 → r9`），随后在 `00:04:05:12` 分割 `03-02` 片段再点「保存修订」（不改标题框），版本升至 `r10` 且中文标题完整保留为 **`雨夜祠堂第一集初剪`**（**PASS**）。
