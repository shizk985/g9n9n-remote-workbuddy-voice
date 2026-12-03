# 用十几元的 G9N9N / Chromecast 蓝牙遥控器，实现 WorkBuddy 语音键说话自动上屏

按住遥控器**语音键**说话 → 语音转文字**直接进 WorkBuddy 对话框** → 按 **OK 键**发送，全程不用碰键盘。

实测设备：淘宝/1688 十几元的 G9N9N / Google TV / Chromecast 兼容遥控器
硬件 ID：`VID 18D1 / PID 9450 / REV 0110`，固件 `A0 26.2`，协议 `ATVV 1.0`

---

## 效果（已实测通过）

| 操作 | 结果 |
|---|---|
| 按一下 **Home** 键 | 切到 WorkBuddy 窗口 |
| 按住 **语音键**说话、松开 | 文字直接进 WorkBuddy 输入框 |
| 按一下 **OK** 键 | 发送消息（Enter） |
| 方向键 / 返回 / 音量键 | 默认映射，见文末 |

---

## 为什么能成：避开了一个坑

Remote Buddy 内置了「WorkBuddy 应用集成」，本意是语音键按下时用 Windows UI Automation 自动聚焦输入框。但它**只等 350 毫秒**，而 WorkBuddy 界面扫描实际要 7～25 秒，每次都 `TimedOut`——光标定位不了，语音结果就被丢进剪贴板。这是代码里写死的超时，配置改不了，作者至今没修（见项目 PR #46）。

绕开办法：**不用 Remote Buddy 的聚焦、也不用微信输入法**，改用 **WorkBuddy 自带的语音输入**（设置里「语音录制开关 = 长按 Alt」）。WorkBuddy 自己的语音功能当然知道输入框在哪，文字直接进对话框。

于是整条链路简化成：

```
遥控器语音键
   ↓ 蓝牙 ATVV 音频流
Remote Buddy（收到音频，发一个 LAlt 按键）
   ↓ 音频写入虚拟声卡 CABLE Input
CABLE Output（设为 Windows 系统默认麦克风）
   ↓
WorkBuddy 自带语音（长按 Alt 触发）识别
   ↓
文字直接进对话框 → OK 键发送
```

**声音走的是遥控器上的麦克风，不是电脑自带麦克风。**

---

## 需要的软件

1. **Remote Buddy**（zfdang/remote-buddy-windows，v26-12-03.262 或更新）
   <https://github.com/zfdang/remote-buddy-windows>
   负责接蓝牙遥控器、收 ATVV 语音、发 LAlt 按键。需**管理员权限**运行。
2. **VB-CABLE**（VB-Audio Virtual Cable，免费版即可）
   <https://vb-audio.com/Cable/>
   装完会有 `CABLE Input` 和 `CABLE Output` 两个虚拟设备。
3. **WorkBuddy 桌面端**
   自带「语音录制开关 = 长按 Alt」，无需额外插件。

---

## 配置步骤

### 1. 前置：让 Windows 认得遥控器的按键

Windows 蓝牙需要打开 ETW 诊断日志，才能把 G9N9N 的 HID 报告翻译成按键。写入注册表并**完整重启一次 Windows**：

```reg
Windows Registry Editor Version 5.00

[HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\BthPort\Parameters]
"EtwLogSensitiveData"=dword:00000001
```

重启后 Remote Buddy 日志里应出现：

```
hidRange=0x001F..0x002B
ETW bound ... protocol=GoogleG9N9N, hidVersion=0110
HidDeviceReader started successfully
```

### 2. 配对遥控器

在 Windows 蓝牙设置里配对（设备名 `Chromecast Remote`），连上后**从 Remote Buddy 里再连一次**（如果 Windows 占着 GATT 连接，先删掉重配）。

### 3. 装 VB-CABLE，设置系统默认麦克风

把 Windows **系统默认输入设备**改成 **CABLE Output**：
设置 → 系统 → 声音 → 输入 → 选 `CABLE Output (VB-Audio Virtual Cable)`。

### 4. 改 Remote Buddy 配置

配置文件位置：`%APPDATA%\RemoteBuddy\config.json`（即 `C:\Users\<用户名>\AppData\Roaming\RemoteBuddy\config.json`）

改之前先备份。关键两处：

**a) 语音键改成发送 LAlt**（触发 WorkBuddy 自带语音）：

```json
"InputTool": {
  "Tool": "Custom",
  "TriggerMode": "HoldToTalk",
  "Shortcut": "LAlt",
  "PreferredAudioInputDevice": "CABLE Output"
}
```

**b) 关掉没用的应用集成，Home 键设为切到 WorkBuddy**：

```json
"AppIntegrations": {},
```

`Mappings` 里 Home 键：

```json
{
  "Button": "Home",
  "SingleClick": { "Action": "OpenWorkBuddy" },
  "DoubleClick": { "Action": "Disabled" },
  "LongPress": { "Action": "Disabled" }
}
```

同时确认 `Devices` 数组里有你的遥控器，`SelectedDeviceId` 指向它：

```json
"SelectedDeviceId": "4754514CA50A"
```

> ⚠️ **不要在 Remote Buddy 里跳过向导**——跳过会把 `Devices` 清空成 `[]`，遥控器就失灵了。万一清了，把设备对象手工写回去。

### 5. 重启 Remote Buddy（管理员权限）

右下角托盘退出，重新以管理员身份启动。日志确认：

```
Remote shortcut configuration: ... tool=Custom, trigger=HoldToTalk, voiceShortcut='LAlt'
Bluetooth remote connected and ready
```

---

## 使用方法

1. 按一下 **Home** 键 → 切到 WorkBuddy 窗口
   （长按 Alt 语音只在 WorkBuddy 前台生效）
2. 按住遥控器**语音键**说话 → 松开 → 文字直接进对话框
3. 按一下 **OK** 键 → 发送

日志里每次语音会看到：

```
ATVV packet AudioStart
WasapiAudioPlayer started playback to CABLE Input
Voice session started: Tool=Custom, Shortcut='LAlt'
USB/IP voice shortcut start ... Success=True
```

---

## 按键映射参考（完整配置）

| 按键 | 单击 | 长按 |
|---|---|---|
| 语音键 | LAlt（按住说话） | — |
| Home | 切到 WorkBuddy | — |
| OK | Enter（发送） | Ctrl+Enter |
| 返回 | Esc | — |
| 电源键 | Backspace | — |
| 上/下/左/右 | 方向键 | 连续方向键 |
| 音量 + / - | 音量 + / - | 连续 |
| 静音 | 静音 | — |
| YouTube / Netflix / Input | 上一曲 / 下一曲 / 播放暂停 | — |

完整 `config.json` 见本仓库 [`config.example.json`](config.example.json)。

---

## 故障排查

**遥控器全部没反应** → 八成是 Remote Buddy 进程退出了。查进程：

```powershell
tasklist /FI "IMAGENAME eq RemoteBuddy.App.exe"
```

没有就以管理员身份重启；不用重新配对。

**按键有反应但语音不上屏** → 检查系统默认麦克风是不是 `CABLE Output`；检查 WorkBuddy 是否在前台（Home 键切过去）。

**日志一直 `TimedOut` / 文字进剪贴板** → 说明还在用「应用集成 + 微信输入法」的老链路，按本文第 4 步改成 `Custom` + `LAlt`。

**按键完全解析不出来** → 第 1 步的 ETW 注册表没生效，确认已完整重启 Windows（不是注销）。

---

## 已知限制

- 长按 Alt 语音只在 **WorkBuddy 窗口在前台**时生效，所以必须先按 Home。
- 微信输入法那条链路（Ctrl+F5 + CABLE Output）也能用，但需要预先把光标点进输入框；本方案不需要。
- Home 键用的是 Remote Buddy 内置的 `OpenWorkBuddy` 预设，进程名必须是 `WorkBuddy`。

---

## 致谢

- Remote Buddy：<https://github.com/zfdang/remote-buddy-windows>
- VB-Audio Cable：<https://vb-audio.com/Cable/>
- 本文配置在 Windows 10 19045 + G9N9N（REV 0110）上实测通过，2026-12-03。
