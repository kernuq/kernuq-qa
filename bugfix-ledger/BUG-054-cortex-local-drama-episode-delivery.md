# BUG-054 本地短剧的按集交付和原对话恢复

## 复现与证据

2026-12-13 在隔离工作区通过 `cortex.interact` 发送「为我搭建一个短剧创作团队，编排编剧、分镜生图、配音、视频生成和剪辑交付的业务流水线。」建队轨迹为 `trc_1a26b0a693b_0202dc03be5a`。独立十秒试片轨迹为 `trc_1a26b0b02d7_1a9af82f3f41`。

正片轨迹 `trc_1a26b139d19_5dd271263500` 对应原话「给我创作一部未来少年科努克从 2098 年穿越回 2026 年拯救 AI 发展困局的短剧故事，用 5 集短剧，每集 1 分钟来创作」。初版仅能验证云端组合且一次处理四秒。实机调试中十秒音频截断到 9.84 秒，前端自动展开展示编剧模型的过程信息与分镜 JSON，挤掉成片卡片。原始过程文本不入库。

## 原因和修复

- `scripts/drama-local/render.py` 按 48 kHz 的精确采样点截断旁白，按 24 帧每秒裁剪各段。保留真实音轨和视频。内核短剧工作进程对交付前后的时间进行校验。
- `internal/transport/console_cortex_drama.go` 仅允许授权发起人提交本地直连模型组合，首集、原会话和后续各集逐一关联。短事务入队后等待提交结果，防止取消导致重复入队。视频先检查最终资产再交接下一集。
- `apps/console-prototype/src/store/live.ts` 在刷新和重连时按回复序号更新资产和进度，换账号时清空旧会话。`Omnibar.tsx` 省略分集底层执行轨迹，保留普通任务跟踪。通过 [窄屏复测](../runs/20261213-cortex-drama-local-gb10/screenshots/phone-omni.png) 与 [逐集回卡](../runs/20261213-cortex-drama-local-gb10/screenshots/ep3-received.png) 确认。

## 回归

[实机报告](../runs/20261213-cortex-drama-local-gb10/report.html) 与 [成片摘要](../runs/20261213-cortex-drama-local-gb10/traces/acceptance.json) 记录全部五集，重启后从原对话再次下载通过逐字节比较。五集总长 300 秒，7,200 帧。重试、中断、跨组织和会话隔离分支由 Go 竞态测试及前端单测覆盖，未在真实生产实例注入故障。
