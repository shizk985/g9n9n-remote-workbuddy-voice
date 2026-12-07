# 从零配置完整指南

目标：在一台全新的 Windows 10/11 电脑上，用十几元的 G9N9N 兼容蓝牙遥控器实现语音输入 + 自动发送 + 全套按键映射。

## 硬件

- 淘宝/1688 十几元的 G9N9N / Google TV / Chromecast 兼容遥控器
- 硬件 ID：`VID 18D1 / PID 9450 / REV 0110`，固件 `A0 26.2`，协议 `ATVV 1.0`
- 需带麦克风（语音键靠它收音，声音经蓝牙 ATVV 传到电脑）

## 软件下载

| 软件 | 地址 | 说明 |
|---|---|---|
| Remote Buddy | https://github.com/zfdang/remote-buddy-windows | v26-12-03.262+，需管理员权限运行 |
| VB-CABLE | https://vb-audio.com/Cable/ | 免费版，虚拟声卡 |
| Python 3.12 | https://www.python.org/downloads/ | 跑自动发送脚本，无第三方依赖 |
| WorkBuddy 桌面端 | — | 自带"长按 Alt 语音" |

## 步骤

### 1. ETW 注册表 + 重启（必须先做）

管理员权限运行 `.reg` 文件，**三项都要写全**（12-02 实测完整版，缺项可能按键解析不出来）：
```reg
Windows Registry Editor Version 5.00
[HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\BthPort\Parameters]
"EtwLogSensitiveData"=dword:00000001
"MaxEtwBytes"=dword:00000400
"EtwDropLargeEvents"=dword:00000000
```
**完整重启 Windows**（不是注销）。

### 2. 装 VB-CABLE，设默认麦克风

安装后设置→系统→声音→输入→选 `CABLE Output (VB-Audio Virtual Cable)`。给 Remote Buddy 和 WorkBuddy 开放麦克风权限。

### 3. 配对遥控器

Windows 蓝牙设置配对（设备名 `Chromecast Remote`）。记下设备 ID（蓝牙 MAC，如 `4754514CA50A`），可在蓝牙属性或 RB 日志里找。若 RB 连不上，先删掉 Windows 配对再从 RB 里连。

### 4. 装 Remote Buddy 并配置

以管理员身份启动一次让它生成 `%APPDATA%\RemoteBuddy\config.json`，然后退出。

用 skill 的 `assets/config.example.json` 覆盖，改两处：
- 所有 `REPLACE_WITH_YOUR_DEVICE_ID` → 实际设备 ID（3 处：`Id` / `BluetoothAddress` / `SelectedDeviceId`）
- 确认 `InputTool.Shortcut = LAlt`、`PreferredAudioInputDevice = CABLE Output`

不要跳过向导（会把 Devices 清空）。

### 5. 配置 WorkBuddy 语音

WorkBuddy 设置里把"语音录制开关"设为**长按 Alt**。

### 6. 重启 Remote Buddy

管理员身份启动（或双击 `启动 Remote Buddy.cmd`）。日志确认：
```
hidRange=0x001F..0x002B
ETW bound ... protocol=GoogleG9N9N
Remote shortcut configuration: ... voiceShortcut='LAlt'
Bluetooth remote connected and ready
```

### 7. 部署自动发送脚本

- 复制 `scripts/auto_send_voice.py` 到固定目录（如 `D:\WorkBuddyOutput\RemoteBuddy\`）
- 改脚本顶部 4 个路径常量为本机实际路径（尤其 `LOG_PATH` 里的用户名）
- 用 `assets/启动脚本/启动自动发送.cmd` 模板做桌面启动脚本，指向本机 pythonw.exe 和脚本路径
- 用户双击桌面脚本启动，确认 `auto_send.log` 有心跳

### 8. 部署 Power 键秒切脚本（推荐，替代慢的 OpenWorkBuddy）

`OpenWorkBuddy` 走进程启动，慢且可能弹 UAC。秒切方案（双机实测毫秒级）：

1. 复制 `scripts/focus_workbuddy.py` 到固定目录，改顶部 `LOG_PATH` 为本机路径。
2. 用 `assets/启动脚本/启动-切窗口热键.cmd` 做桌面启动（改 pythonw.exe 和脚本路径），每次开机双击；或用计划任务 `AtLogOn` 开机自启（任务动作指向 pythonw.exe + focus_workbuddy.py）。
3. config.json 的 Power/SingleClick 已设为 `CustomShortcut` + `Ctrl+Alt+Q`（用本 skill 的 config 模板即是）。
4. 提权重启 RB（见步骤 6 / `restart-rb.ps1`），让新配置生效。
5. 测试：按 Power → `focus_workbuddy.log` 写 `已切到 WorkBuddy ... | 成功=是`。
6. 若 `Ctrl+Alt+Q` 被占用：改脚本 `VK_Q` 和 config 的 `Shortcut` 为其他组合（如 `Ctrl+Alt+W`）。

### 9. 测试

- 按 Power 键 → 秒切到 WorkBuddy（光标在输入框）
- 按住语音键说话 → 松开 → 文字进对话框 → 1.5s 后自动发送
- 按 Home → 显示桌面；双击 Home → 任务视图
- 确认 OK / 方向键 / 音量键 / 退格键（Netflix）正常

## 快捷键字符串格式（Remote Buddy CustomShortcut）

- Win 键写 `LWin`（不是 `Win`），如 `LWin+Tab`
- 组合键用 `+` 连接，如 `Alt+V`、`Ctrl+Shift+S`
- Alt+V 用 `Alt+V`（Trae 语音）；LAlt 单独按写 `LAlt`（WorkBuddy 语音）

## 可用 Action 名称速查

从源码和实测确认的 Remote Buddy 按钮动作：
`OpenWorkBuddy` / `ShowDesktop` / `AppSwitcher` / `CustomShortcut` / `OpenVSCode` / `OpenExplorer` / `OpenEdge` / `ReturnKey` / `CommandReturn` / `Escape` / `DeleteBackward`（退格）/ `ArrowUp` / `ArrowDown` / `ArrowLeft` / `ArrowRight` / `RepeatSingleClick` / `VolumeUp` / `VolumeDown` / `VolumeMute` / `Disabled`

## 验证清单

- [ ] ETW 日志出现 `protocol=GoogleG9N9N`
- [ ] 语音键触发日志 `Shortcut='LAlt'`
- [ ] 按住语音说话，文字进 WorkBuddy 对话框（不是剪贴板）
- [ ] 松开后 `auto_send.log` 出现"已发送 Enter"
- [ ] Home 单击显示桌面、双击任务视图
- [ ] Netflix 退格、Power 秒切 WorkBuddy（focus_workbuddy.log 有"成功=是"）、方向键/音量键正常
- [ ] （可选）Trae 语音按住说、松开自动发送
