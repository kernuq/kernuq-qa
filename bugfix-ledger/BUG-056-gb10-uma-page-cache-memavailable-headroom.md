# BUG-056 — GB10 统一内存（UMA）下 Linux Page Cache 导致 `MemFree` 与 `cudaMemGetInfo` 假性显存不足阻断多模态推理

- **发现批次**: `20261219-dgx-spark-4node-4090-drama-e2e`（分支 `dev-film` @ `f15f14dc3f`）
- **严重级别**: P0（阻塞 DGX Spark 128 GB 统一内存节点本地生图、语音合成与模型池部署）
- **当前状态**: **已修复并通过真机 + 浏览器黑盒回归验收**（提交 `3c37b133db6a7889feeb4f6e3dde435a862539d6`）

## 1. 复现路径与实机证据

- **环境**：NVIDIA DGX Spark A–D（Ubuntu 24.04 `linux/arm64`，NVIDIA GB10 128 GB LPDDR5x 统一内存架构 UMA）
- **触发步骤**：
  1. 在 Spark A 上启动本地大脑 `Qwen4-35B-A3B-UD-Q4_K_XL` 并同步多模态模型权重后，通过本地多模态网关调用 `z-image-turbo-diffusers`（`POST /v1/images/generations`）与 `qwen3-tts-12hz-1.7b-customvoice`（`POST /v1/audio/speech`），并在浏览器打开 `#/local-inference` 与 `#/ai-infra`。
  2. 生图与语音请求双双失败返回 HTTP `502 Bad Gateway`（`RuntimeError("insufficient_device_memory")`），浏览器本地推理页提示「设备可用显存不足或尚未测得」。
- **原始内存采样**：
  ```text
  MemTotal:       127590460 kB  (121.68 GiB)
  MemFree:         1339808 kB   (  1.28 GiB)
  MemAvailable:   82454372 kB   ( 78.63 GiB)
  Cached:         81463876 kB   ( 77.69 GiB — 可瞬时回收的 Linux Page Cache)
  torch.cuda.mem_get_info(0): free = 0.755 GiB, total = 121.68 GiB
  device: NVIDIA GB10 (major=12, minor=1)
  ```

## 2. 根因代码定位

1. **Go 内核硬件探测与模型池规划层（`internal/probe/probe.go`）**：`applyUnifiedLinuxMemFree` 使用 `/proc/meminfo` 的裸 `MemFree:` 覆盖统一内存 CUDA 加速器的 `VRAMFreeMB`（`1.28 GiB`），忽略了统一内存下 `cudaMalloc` 可自动回收的 `77.7 GiB` Page Cache。
2. **Python 本地多模态工作进程层（`scripts/drama-local/{native_backend,qwen_worker,s2v_guard,film_endpoints,film_story}.py`）**：在 GB10 统一内存设备上直接要求 `torch.cuda.mem_get_info()[0] >= budget`（其中 `z-image-turbo-diffusers` 未检查 `unified` 标志），导致 `78.6 GiB` 可用内存下被 `0.755 GiB` 的 `cudaMemGetInfo` 假性拒绝。

## 3. 修复方案（Commit `3c37b13`）

1. `internal/probe/probe.go`：统一内存 Linux CUDA 设备优先采用 `MemAvailable:`（`FreeSource = "host_available"`），仅在缺失 `MemAvailable:` 时回退 `MemFree:`，并保持 `modelmgr` 85% `usableRAM` 安全留存与独立显卡 `device` 读数上限不变。
2. `scripts/drama-local/{native_backend,qwen_worker,s2v_guard,film_endpoints,film_story}.py`：统一内存 Linux CUDA 设备采用 `_unified_device_free(cuda_free, cuda_total, host_free)`（结合 `MemAvailable` 与 15% 主机预留水位 `host >= ceil(budget / 0.85)`），独立显卡（如 RTX 4090）严格维持 `cuda.mem_get_info()` 不变。
3. 单元门禁：`python3 -B -m unittest discover -s scripts/drama-local`（1,044 项测试全过）及 `go test -race ./internal/probe/... ./internal/modelmgr/...` 全过。

## 4. 回归测试通过证据

1. **五节点重发真机实测**：
   - Spark A `inference.manage` 实测 `vram_free_mb=79452, free_source=host_available`；Spark D 实测 `vram_free_mb=116713, free_source=host_available`。
   - Spark A / Spark D GB10 GPU `Z-Image-Turbo` 文生图实测分别生成 `809,543 bytes` 与 `721,192 bytes` PNG；Spark A `Qwen3-TTS` 实测生成 `127 KB`（`6.456s` 24kHz）MP3。
2. **浏览器黑盒回归（Round-2 Step 8/14/263/267，截图 `step_10.png`、`step_16.png`、`step_263.png`）**：
   - Spark A `#/local-inference` 显示 `NVIDIA GB10 · 可用统一内存 87.53 GiB · 可以部署`；Spark D 显示 `Free unified memory 87.74 GiB · Ready to apply`。
   - `#/ai-infra` 本地模型池中 `Z-Image-Turbo`、`Wan2.2-TI2V-5B`、`Wan2.2-I2V-A14B`、`Wan2.2-S2V-14B`、`BAAI/bge-small-zh-v1.5` 全部恢复显示 `可一键准备`。
