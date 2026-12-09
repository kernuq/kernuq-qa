# BUG-030: 组件工坊（`#/sdui-studio`）图鉴微缩预览未建立 `fixed` 定位包含块，导致 `mobile/app-shell` 的 `position: fixed; inset: 0` 逃逸遮挡整页画布

- **发现阶段 / 战役**：战役 8 · `FC-05` / `S07` 与 `S15`（Playwright 真实 Chromium 浏览器截图巡检发现）
- **严重级别**：**High**（控制台 `#/sdui-studio` 主内容区被全屏深色遮罩完全覆盖并拦截鼠标点击）
- **涉及文件**：
  - `kernuq/apps/console-prototype/src/views/ComponentStudio.tsx`
  - `kernuq/apps/console-prototype/src/mobile/mobile.css`
  - `kernuq-qa/suites/foundation_components_e2e.py`

## 1. 现象复现

在真实浏览器中打开控制台组件工坊 `#/sdui-studio` 时，虽然 DOM 中已完整渲染 54 个内置与扩展组件卡片（`text_length > 11,000`），但右侧主视口在截图中呈现整块纯黑背景，且点击任意组件卡片均无法触发在线调试抽屉。

## 2. 根因与修复方案

- **根因**：组件工坊图鉴（Gallery）对每个注册节点调用 `<UrcAstRenderer />` 渲染实时微缩预览，其中包括 `mobile/app-shell`（`<div class="knq-m-shell">`）。`mobile.css` 为独立 PWA 安装态给 `.knq-m-shell` 设置了 `position: fixed; inset: 0; height: 100dvh; background: var(--ink-0)`。由于图鉴卡片的预览容器仅设置了 `overflow: hidden` 而未创建新的 `fixed` 定位包含块（Containing Block），`.knq-m-shell` 直接脱离卡片边界铺满整个浏览器视口，遮挡了整个组件工坊主画布。Node/JSDOM 单元测试不计算真实 CSS 叠层渲染，仅在真实 Chromium 视觉 E2E 测试中暴露。
- **修复**：
  1. 在 `ComponentStudio.tsx` 的三处实时预览沙盒容器（图鉴微缩卡、熔炉 IDE 实时预览框、右侧属性调试抽屉预览框）上统一补充 `position: 'relative', transform: 'translateZ(0)', contain: 'layout paint'`，强制将一切 `position: fixed` 子节点严格锁定在预览盒内部；
  2. 在 `mobile.css` 中为嵌入桌面主视图或 WebOS 窗口内的 `.main .knq-m-shell, .win-body .knq-m-shell` 增加嵌入式容器降级样式（`position: relative; min-height: 520px; contain: layout paint`），同时保留顶层独立移动端 PWA 壳层的 `position: fixed; inset: 0`；
  3. 在 `foundation_components_e2e.py` 的 `S07` 用例中新增 `document.elementFromPoint(520, 260)` 视口遮挡检测断言，杜绝此类固定定位逃逸回归。
