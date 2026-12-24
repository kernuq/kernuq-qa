# BUG-091　Omnibar 提交 /borrow 后残留输入文本、/power borrow 菜单徽标折行且待连接卡片缺少撤销按钮

- **发现阶段**: DGX Spark B 电脑控制与浏览器借用实测 · `BORROW-01` / `BORROW-10`
- **所属模块**: `apps/console-prototype/src/components/Omnibar.tsx`、`apps/console-prototype/src/composer/composer.css`、`apps/console-prototype/src/components/PeerBorrowCard.tsx`
- **严重级别**: **Medium (P2)**
- **状态**: 已修复并经 DGX Spark B 控制台浏览器回归通过

## 1. 触发指令与原始异常现象

1. 在控制台 Omnibar 输入 `/power` 弹出斜杠补全菜单时，`<code>/power borrow</code>` 因窄列挤压拆成两行显示；输入 `/borrow` 回车签发借用卡片后，富文本输入框内仍残留 `/borrow` 文本未清空（见 [`borrow-01-awaiting-peer.png`](../runs/spark-1223-borrow/screenshots/borrow-01-awaiting-peer.png)）。
2. 签发出的 `Awaiting Peer` 待连接卡片在对方认领前未渲染 `× Revoke` 按钮，误发链接后无法直接在卡片上一键作废。

## 2. 根因代码定位

1. `Omnibar.tsx` 在 `/borrow`、`/relay`、`/code`、`/debug`、`/script` 分支仅调用了 `setComposerSeed('')`，漏调 `replaceComposer('')` 同步清空底层受控富文本编辑器状态；`composer.css` 中 `.knq-cmp-opt > code` 缺少 `white-space: nowrap; flex-shrink: 0`。
2. `PeerBorrowCard.tsx` 将 `× Revoke` 按钮渲染条件写成了 `lease.connected && mode === 'stream'`，排除了 `!lease.connected && !isEnded` 的待连接阶段。

## 3. 修复方案

1. 在 `Omnibar.tsx` 所有斜杠即时动作分支补齐 `replaceComposer('')`，并在 `composer.css` 为 `.knq-cmp-opt > code` 增加 `white-space: nowrap; flex-shrink: 0`。
2. 将 `PeerBorrowCard.tsx` 撤销按钮渲染条件放宽为 `!isEnded && mode === 'stream'`，支持在待连接与已连接阶段随时一键撤销租约。

## 4. 复测回归证据

在 Spark B 控制台实测验证：`/power borrow` 保持单行 `20.8px` 高度不折行（[`borrow-01-fixed-slash-dropdown-nowrap.png`](../runs/spark-1223-borrow/screenshots/borrow-01-fixed-slash-dropdown-nowrap.png)）；提交 `/borrow` 后输入框立即清空为 `""`（[`borrow-01-fixed-card-and-empty-composer.png`](../runs/spark-1223-borrow/screenshots/borrow-01-fixed-card-and-empty-composer.png)）；待连接卡片直接显示 `× Revoke` 按钮，点击后即时切换为 `Revoked` 终态（[`borrow-10-fixed-ui-revoked-final.png`](../runs/spark-1223-borrow/screenshots/borrow-10-fixed-ui-revoked-final.png)）。
