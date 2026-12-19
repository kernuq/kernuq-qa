# 4× NVIDIA DGX Spark + RTX 4090（48GB）本地多模态短剧全链路部署与黑盒验收总结报告

- **归档批次**: [`runs/20261219-dgx-spark-4node-4090-drama-e2e/`](runs/20261219-dgx-spark-4node-4090-drama-e2e/)
- **基准与修复分支**: `dev-film` (`f15f14dc3f`) → `fix/dev-film-drama-e2e` (`3c37b13` → `e9ba920` → `fc228c1`)
- **部署线上二进制**:
  - `linux/arm64`（4× DGX Spark）SHA256: `3d260340b1fafeac93b1289cae9ed3955273da2b3dc02f63381edbdd432d949b`
  - `linux/amd64`（RTX 4090 48GB）SHA256: `cd4f02edea5c48686135f79d59a938861db47058ea9d6d041fb214f2d6c0f597`
- **综合验收结论**: **ALL PASS（三轮共 563 步浏览器黑盒实测，发现并闭环修复 5 项缺陷 `BUG-056`–`BUG-060`，本地多模态短剧创作全套业务跑通出片）**

---

## 1. 五节点集群与公网映射拓扑

| 节点 | 主机名 / 内网 IP | 硬件架构 | 角色与运行服务 | 公网 / 集群访问入口 |
| :--- | :--- | :--- | :--- | :--- |
| **DGX Spark A** | `aitopatom-db04` (`192.168.10.24`) | `linux/arm64` · GB10 128GB UMA | **主控节点（Fleet `:7443`）** + `kernuq-film (:21768)` + `dispatch-w30 (:21971)` + 本地 `Qwen4-35B` 大脑 + 本地多模态总网关 (`:17860`) | `https://198.20.153.249/` (`spark=a`) / `:20261` |
| **DGX Spark B** | `aitopatom-88b2` (`192.168.10.26`) | `linux/arm64` · GB10 128GB UMA | **Spark A 在线辅助节点（mTLS Worker）** + 独立 `kernuq-film (:21768)` + 本地 `Qwen4-35B` & 全套多模态模型 | `https://198.20.153.249/` (`spark=b`) / `:20262` |
| **DGX Spark C** | `aitopatom-8b3a` (`192.168.10.34`) | `linux/arm64` · GB10 128GB UMA | **Spark A 在线辅助节点（mTLS Worker）** + 独立 `kernuq-film (:21768)` + 本地 `Qwen4-35B` & 全套多模态模型 | `https://198.20.153.249/` (`spark=c`) / `:20263` |
| **DGX Spark D** | `aitopatom-8abc` (`192.168.10.27`) | `linux/arm64` · GB10 128GB UMA | **独立并行主节点** + `kernuq-film (:21768)` + 本地 `Qwen4-35B` & 全套多模态模型（双主并行短剧测试验证） | `https://198.20.153.249/` (`spark=d`) / `:20264` |
| **RTX 4090 Server** | `hxm-AHX59` (`192.168.10.31`) | `linux/amd64` · RTX 4090 48GB | **独立专职生视频节点**（`MiniMax-H3` `minimax-h3-ref2va` / `minimax-h3-fl2va` `:17865` + ComfyUI `:18440`）+ `render-w30 (:21973)` + **Spark A 在线辅助节点** | 内网隧道直送四台 Spark `:17865` & Fleet `render-4090` |

> **安全说明**：公网与系统管理员凭据均严格脱敏，不包含在任何入库文档或测试日志中（已通过 `node scripts/verify-qa-redaction.mjs` 扫描）。

---

## 2. 本地大脑与短剧全栈多模态模型验收清单

1. **本地大脑（Cortex & 业务线推理）**：`Qwen4-35B-A3B-UD-Q4_K_XL`（1M 上下文，GB10 CUDA `llama-server`，四台 Spark 独立就绪，平均探测延迟 ~480ms）。
2. **本地文生图 / 分镜定妆照**：`z-image-turbo-diffusers`（四台 Spark GB10 本地 GPU 渲染，实测产出 `576×1024` 与 `1024×576` PNG）。
3. **独立 4090 原声视频生成**：`minimax-h3-ref2va` & `minimax-h3-fl2va`（48GB 4090 ComfyUI `int8_convrot`，支持多角色参考图连续性锁定与中文口型同步原声对白生成）。
4. **本地扩散视频池**：`wan2.2-ti2v-5b` & `wan2.2-s2v-14b`（四台 Spark 模型池识别 `可一键准备`）。
5. **本地语音与对齐**：`qwen3-tts-12hz-1.7b-customvoice`（实测 GB10 GPU 合成 24kHz MP3/WAV）、`qwen3-asr-0.6b`、`qwen3-forcedaligner-0.6b`（四台 Spark 离线就绪）。
6. **本地视觉审片与向量检索**：`qwen3-vl-8b-instruct`、`BAAI/bge-small-zh-v1.5`。

---

## 3. 全链路浏览器黑盒验收结果汇总

- **Cortex 自然语言短剧团队编排与整集出片（Spark A + 4090）**：
  - 自然语言创建 `原声短剧创作团队`（`113ms` 就绪），随后自然语言触发短剧任务 `org://task/drama/54fb92c8-6086-44ee-8be3-5d90caa1573c`。
  - 6 个阶段（连续性总纲 → 可演台词 → 分镜连续性审校 → `Z-Image-Turbo` 首帧与设定图 → 4090 `MiniMax-H3-Ref2VA` 原声画面录制 → `FFmpeg` 成片合成）100% 自动跑通，产出 13 份剧组资产与最终成片 **`EP01 · 不灭的灯焰 · 成片`**（`vfs://asset/drama/54fb92c8-6086-44ee-8be3-5d90caa1573c/film.mp4`，**`1080×1920` 竖屏 24fps H.264 + 48kHz 双声道 AAC，时长 `40.000s`，大小 `37.23 MB`**），浏览器 `<video>` 播放器实测回放正常。
- **多模态短剧工坊与沉浸式空间片场（Spatial Studio）**：
  - 剧组资产库成功导入并预览真实 GPU 生成的 PNG、MP3、MP4；
  - 空间画布（评论图钉右边缘防越界夹紧、`空间导演智能导管` 推进画布修订 `r9 → r11` 新增镜头 `S32`、`版本播放器` 浮层叠放）、`3D 导演台`（摄影机视口时码与安全框角标无重叠）、`RotorCut 时间轴`（内联重命名 `雨夜祠堂第一集初剪` 及后续片段分割保存 `r9 → r10` 完整保留标题）全部通过。
- **一主多辅与双节点并行任务（Spark A vs Spark D）**：
  - Spark A `#/local-inference?tab=nodes` 在线调度 `spark-b`、`spark-c`、`render-4090`；
  - Spark A（`frun_344325bbf223`）与 Spark D（`frun_5cdaa994c5c8`）分别非阻塞异步启动短剧业务线任务，模态框即时关闭、后台多智能体阶段自动流转。

---

## 4. 边测边修闭环台账索引

1. [`BUG-056`](bugfix-ledger/BUG-056-gb10-uma-page-cache-memavailable-headroom.md) — GB10 统一内存 Linux Page Cache 可用显存识别（`3c37b13` · **已回归通过**）
2. [`BUG-057`](bugfix-ledger/BUG-057-cortex-drama-shortcut-and-stream-error-display.md) — 本地回环直连控制台 Cortex 自然语言短剧编排 `humanShortcut` 与流式错误呈现（`e9ba920` · **已回归通过**）
3. [`BUG-058`](bugfix-ledger/BUG-058-bizline-async-run-launch-modal-freeze.md) — 业务线 `formation.run` 异步后台推进与「新建任务」弹窗即时关闭（`e9ba920` · **已回归通过**）
4. [`BUG-059`](bugfix-ledger/BUG-059-cinema-studio-timeline-title-i18n-and-overlay-bounds.md) — 影视工作台时间轴标题保留/i18n、图钉边界夹紧与浮层避让（`e9ba920` / `fc228c1` · **已回归通过**）
5. [`BUG-060`](bugfix-ledger/BUG-060-rotorcut-timeline-rename-ui-and-agents-table-wrap.md) — RotorCut 内联标题重命名、`#/agents` 表格滚动包裹与冷启动历史裸失败横幅过滤（`fc228c1` · **已回归通过**）
