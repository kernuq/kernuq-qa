# BUG-CODE-002: 本机 `kernuq helper code` 配对成功且进程存活，但 `list-devices` 与 Summary 面板仍显示 `online: false` / `Device offline`

- **严重程度 (Severity)**: `High`
- **所属模块 (Module)**: Kernuq Code 本地 Helper 设备配对与在线状态心跳
- **测试版本**: `kernuq 1.0.0-canary.20261226.44.g6271144 [canary] (KSP 1.0.0, linux/amd64, tier=std)`
- **发现时间**: 2026-12-26（UTC+8）

## 1. 问题概述
在本机启动 `kernuq helper code --origin http://127.0.0.1:20260` 并在 Kernuq Code 界面点击 **「Confirm connection」** 配对成功后（界面弹出绿色提示 `Connected to <host>`），设备状态并未保持在线：`kernuq code list-devices --json` 返回 `"online": false` 且 `"this_computer_label": false`，Web UI 右侧 Summary 面板显示 `Device offline · waiting for <host> to reconnect`，尽管本机 `kernuq helper code` 进程仍在正常运行。同时，配对成功后空白项目主界面按钮仍停留在 `Connect this computer`，未切换为绑定目录引导。

## 2. 复现步骤
1. 本机后台启动：
   ```bash
   kernuq helper code --origin http://127.0.0.1:20260
   ```
2. 打开 Kernuq Code，点击 **Connect this computer** → 选择 **This computer** → 点击 **Confirm connection**。
3. 观察页面出现绿色横幅 `Connected to <hostname>. Folder access requires separate permission.`，左下角变为 `1 devices · 0 agents`。
4. 在 `kernuq helper code` 进程未退出的情况下，打开右侧 **Toggle summary** 面板，并在终端执行：
   ```bash
   pgrep -af "kernuq helper"
   kernuq code list-devices --json
   ```

## 3. 预期结果
- `kernuq helper code` 正常运行期间，已配对本机设备应保持 `"online": true`，`last_seen_at_ms` 随心跳更新，`"this_computer_label": true`；
- Summary 面板应显示设备在线；
- 配对成功后项目主页引导 CTA 应切换为绑定本地文件夹（如 `Open project` / `Bind a folder`），而非继续显示 `Connect this computer`。

## 4. 实际结果
1. 进程仍在运行：
   ```text
   187063 kernuq helper code --origin http://127.0.0.1:20260
   ```
2. `kernuq code list-devices --json` 输出显示离线且未标记本机（`last_seen_at_ms` 与 `created_at_ms` 完全相同，从未更新）：
   ```json
   {
     "devices": [
       {
         "allow_changes": false,
         "binding_epoch": 1,
         "created_at_ms": 1798276663636,
         "device_alias": "<host>",
         "device_id": "cdev_1331b917-9483-462c-972b-4da999a21ad5",
         "last_seen_at_ms": 1798276663636,
         "online": false,
         "os_family": "linux",
         "owner_actor_uri": "human://group_hq/usr_founder",
         "revoked_at_ms": 0,
         "this_computer_label": false,
         "trust_mode": "loopback_session"
       }
     ]
   }
   ```
3. Summary 面板文本显示：
   ```text
   My devices & agents
   1
   <host>
   Device offline · waiting for <host> to reconnect
   ```

## 5. 修复建议
检查 `loopback_session` 配对后浏览器/Helper 到守护进程的在线心跳与 `this_computer_label` 写入逻辑，确保存活的本地 Helper 保持在线态并在 UI 主 CTA 正确联动状态。
