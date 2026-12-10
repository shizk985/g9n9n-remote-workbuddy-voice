---
name: g9n9n-remote-voice
description: 从零配置十几元的 G9N9N / Chromecast / Google TV 兼容蓝牙遥控器，实现"按住遥控器语音键说话→文字自动进 WorkBuddy 或 Trae 输入框→松开自动发送"，并配好 Home/Power/方向键等按键映射。当用户要在 Windows 上配置此类遥控器做语音输入、排查遥控器按键无反应/语音不上屏/不自动发送、或更换电脑复刻这套方案时使用。包含完整安装流程、踩坑记录和故障排查。
agent_created: true
---

# G9N9N 遥控器语音输入配置

## Overview

用十几元的 G9N9N / Chromecast / Google TV 兼容蓝牙遥控器（VID 18D1 / PID 9450 / REV 0110）实现全键盘免操作的语音输入：按住遥控器语音键说话，文字直接进 WorkBuddy 或 Trae 对话框，松开自动发送。同时把其余按键（Home / Power / 方向键 / OK / 音量等）映射成实用功能。

这套方案经过一台机器从零到跑通的完整实测，所有坑都有记录。**目标机器必须能访问互联网下载 Remote Buddy 和 VB-CABLE。**

## 核心原理（先理解，避免走弯路）

整条语音链路：

```
遥控器语音键（蓝牙 ATVV 音频流）
   ↓
Remote Buddy（收音频→写入虚拟声卡 CABLE Input→发一个 LAlt 按键）
   ↓
CABLE Output（设为 Windows 系统默认麦克风）
   ↓
WorkBuddy 自带语音（长按 Alt 触发）识别 → 文字直接进对话框
   ↓
后台脚本 tail Remote Buddy 日志，检测到语音结束 → 自动补一个 Enter 发送
```

**声音走遥控器上的麦克风，不是电脑自带麦克风。**

关键结论（血泪换来的）：
- **不要用 Remote Buddy 内置的"应用集成 + 微信输入法"链路**。它的 UI Automation 只等 350ms，而 WorkBuddy 界面扫描要 7~25 秒，必然 `TimedOut`，文字被丢进剪贴板。这是代码写死的超时，配置改不了。
- **改用 WorkBuddy / Trae 自带的语音输入**。WorkBuddy 是长按 Alt 触发；Trae 是 Alt+V 点击切换式（脚本负责转换）。
- Remote Buddy 和 WorkBuddy 都没有"语音结束自动发送"开关，需用本 skill 的 `scripts/auto_send_voice.py` 外挂实现。

## Workflow Decision Tree

根据用户诉求选择：

- **"帮我配一个新遥控器 / 照着这套配置"** → 走【完整配置流程】，按顺序执行 Step 1~6
- **"按键没反应"** → 查 `references/troubleshooting.md` 的"按键无反应"
- **"语音不上屏 / 进了剪贴板"** → 查 troubleshooting 的"语音不上屏"
- **"松开不自动发送"** → 查 troubleshooting 的"自动发送失效"
- **"想用 Trae 语音"** → 走【Trae 模式配置】，并读 `references/pitfalls.md` 的 Trae 相关坑
- **"切 WorkBuddy 慢 / 想秒切"** → 走【Power 键秒切方案】，并读 pitfalls 坑 14、坑 15
- **"换电脑复刻 / 改按键功能"** → 用 `assets/config.example.json` 改设备 ID 和映射，走 Step 4+5

动手前**必读** `references/pitfalls.md`——每个坑都对应一次实际失败，能省大量返工时间。

## 完整配置流程

### Step 1：前置——打开 Windows ETW 蓝牙诊断日志

Windows 蓝牙需打开 ETW 日志，才能把 G9N9N 的 HID 报告翻译成按键。写入注册表（**三项都要写全**）并**完整重启一次 Windows**（不是注销）：

```reg
Windows Registry Editor Version 5.00
[HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\BthPort\Parameters]
"EtwLogSensitiveData"=dword:00000001
"MaxEtwBytes"=dword:00000400
"EtwDropLargeEvents"=dword:00000000
```

重启后 Remote Buddy 日志应出现：
```
hidRange=0x001F..0x002B
ETW bound ... protocol=GoogleG9N9N, hidVersion=0110
```
**这步不做，后续所有按键都解析不出来。**

### Step 2：安装软件

1. **Remote Buddy**（zfdang/remote-buddy-windows，v26-12-03.262+）：<https://github.com/zfdang/remote-buddy-windows>。需管理员权限运行。
2. **VB-CABLE**（VB-Audio Virtual Cable 免费版）：<https://vb-audio.com/Cable/>。装完有 `CABLE Input` / `CABLE Output` 两个虚拟设备。
3. **WorkBuddy 桌面端**：设置里"语音录制开关 = 长按 Alt"。

### Step 3：配对遥控器 + 设默认麦克风

- Windows 蓝牙设置里配对（设备名 `Chromecast Remote`），连上后**从 Remote Buddy 里再连一次**（若 Windows 占着 GATT，先删掉重配）。
- Windows 系统默认输入设备改成 **CABLE Output**：设置→系统→声音→输入。
- 麦克风权限开放给 Remote Buddy 和 WorkBuddy。

### Step 4：写 Remote Buddy 配置

配置文件：`%APPDATA%\RemoteBuddy\config.json`。改前先备份。

- 用 `assets/config.example.json` 作模板，把 `REPLACE_WITH_YOUR_DEVICE_ID` 换成实际设备 ID（从 Remote Buddy 日志或 Windows 蓝牙属性里找）。
- 关键项：`InputTool` = `Custom` / `HoldToTalk` / `Shortcut: LAlt` / `PreferredAudioInputDevice: CABLE Output`；`AppIntegrations: {}`。

**⚠️ 不要在 Remote Buddy 里跳过向导**——跳过会把 `Devices` 清空成 `[]`，遥控器失灵。万一清了，手工把 `assets/config.example.json` 里的设备对象写回去（见 pitfalls）。

### Step 5：重启 Remote Buddy

右下角托盘**退出后重新以管理员身份启动**（或双击 `assets/启动 Remote Buddy.cmd`）。改配置必须重启才生效。

### Step 6：部署自动发送脚本

- 把 `scripts/auto_send_voice.py` 复制到目标机器一个固定目录（如 `D:\WorkBuddyOutput\RemoteBuddy\`）。
- 按目标机器实际路径修改脚本顶部 4 个路径常量：`LOG_PATH` / `FLAG_PATH` / `STATE_PATH` / `LAST_SEND_PATH`。`LOG_PATH` 用户名要改。
- 用 `assets/启动自动发送.cmd` 作模板做桌面快捷启动脚本（指向本机 pythonw.exe 和脚本路径）。
- **必须由用户自己双击桌面脚本启动**——AI 工具会话启动的后台进程会随会话结束被清理。
- 验证：`auto_send.log` 每 10 秒有心跳，语音结束后 1.5s（WorkBuddy）/自适应等待后（Trae）出现"已发送 Enter"。

## Trae 模式配置

Trae 语音是**点击切换式**（Alt+V 点一下开始、再点一下停止），遥控器是按住式。`auto_send_voice.py` v8 已内置转换：

- 监听 `Voice session started`：前台进程名含 `trae` → 切回 Trae → 自动发 Alt+V 开始录音
- 监听 `Voice session ended`：切回 Trae → 发 Alt+V 停止 → **自适应等待转写** → 幂等补发 Enter
- 前台是 WorkBuddy 时走原逻辑（1.5s → Enter），两者自动切换

**v7 关键机制（解决"一阵好一阵坏"）**：
- **自适应等待**：`wait = clamp(2.5 + 按住秒数 × 0.5, 4, 45)`。固定 4s 覆盖不了长语音（实测 30% 会话按住 >30s，最长 190s），v7 起按语音长度动态等待；v8 把系数从 0.35 提到 0.5，首次等待更贴近 Trae 实际转写完成时间。
- **幂等补发**：Trae 模式连发 6 次 Enter（间隔 3.0s，v7 为 3 次/2.5s）。Trae 空输入框按 Enter 不发送，所以第一次成功后补发无害；第一次发早了则后续补发兜底。v8 把兜底窗口从"停止后 ~11s"拉长到"停止后 ~28s"——实测 Trae 卡顿时转写可超过 11s，3 次补发全落空、文字留在输入框需手动发送。
- **非阻塞状态机**：补发排队按时间触发，期间若有新会话开始则清空队列，避免乱发。
- **看门狗**：`scripts/watchdog.py` v3.1 每 120s 检查自动发送/切窗口热键脚本：掉线拉起，**假死强杀重启**（auto_send 日志超过 45s 无心跳即判假死），多实例自动清理到 1 个；配合开机自启任务实现免维护。看门狗自身必须由任务计划启动（`Start-ScheduledTask`），勿用普通 `pythonw` 直启。v3.1 已给所有 powershell 子进程加 `CREATE_NO_WINDOW`，**轮询时不再弹蓝色命令行窗口**（见坑 20）；路径由 `__file__` / `sys.executable` 推导，副本无需占位符。

注意：
- Trae 快捷键默认 Alt+V（设置→通用可改）；进程名 `Trae CN.exe`。
- Trae 麦克风也需指向 CABLE Output（系统默认已是即可）。
- 若仍偶发失败，看 `auto_send.log` 的「自适应等待 X.Xs」：不够就调大 `WAIT_FACTOR`（默认 0.5）或 `RETRY_TIMES`（默认 6）。

## Power 键秒切方案（推荐，替代 OpenWorkBuddy）

RB 内置的 `OpenWorkBuddy` 走进程启动，慢且可能弹 UAC。秒切正解是发热键切已有窗口，双机实测毫秒级：

1. 复制 `scripts/focus_workbuddy.py` 到固定目录，改顶部 `LOG_PATH` 为本机路径。它监听全局热键 `Ctrl+Alt+Q`，把已运行的 `workbuddy-app.exe` 主窗口切前台（纯 ctypes，无第三方依赖；严格按进程名匹配，避免误切；失败用 AttachThreadInput 兜底）。
2. 用 `assets/启动脚本/启动-切窗口热键.cmd` 做桌面启动（改 pythonw.exe 和脚本路径），或用计划任务 `AtLogOn` 开机自启。
3. config.json 的 Power/SingleClick 改成 `Action: CustomShortcut` + `Shortcut: Ctrl+Alt+Q`（`assets/config.example.json` 已是此版）。
4. **提权重启 RB**（`assets/启动脚本/restart-rb.ps1` + `重启Remote Buddy.cmd`），否则仍走旧动作。
5. 验证：按 Power → `focus_workbuddy.log` 出现 `已切到 WorkBuddy ... | 成功=是`。
6. 热键冲突处理：若 `Ctrl+Alt+Q` 被占用，改脚本 `VK_Q` 和 config 的 Shortcut（如 `Ctrl+Alt+W`）。

## 最终按键布局（实测版）

| 按键 | 单击 | 双击/长按 |
|---|---|---|
| 语音键 | 按住说话，松开自动发送 | — |
| Power | 秒切到 WorkBuddy（Ctrl+Alt+Q 发热键，语音入口） | — |
| Home | 显示桌面（Win+D） | 双击：任务视图 LWin+Tab |
| OK | Enter 发送 | 长按：Ctrl+Enter |
| 返回 | Esc | — |
| 上/下/左/右 | 方向键 | 长按连续 |
| 音量+/-、静音 | 音量/静音 | 长按连续 |
| YouTube | 应用切换器 AppSwitcher | — |
| Netflix | 退格删除 DeleteBackward | — |
| Input | 打开 VS Code | — |

## Resources

- `references/setup-guide.md`：从零配置的完整逐步指南（含软件下载、日志确认点、快捷键格式）
- `references/pitfalls.md`：踩坑记录——每个坑的现象、根因、解法（**动手前必读**）
- `references/troubleshooting.md`：故障排查速查表
- `scripts/auto_send_voice.py`：自动发送脚本 v8（自适应等待 0.5 系数 + 6 次幂等补发/3s + 非阻塞状态机；路径自 `__file__`/APPDATA 推导，副本免占位符）
- `scripts/watchdog.py`：健康看门狗 v3.1（每 120s 自愈自动发送/切窗口热键脚本，假死检测 + 多实例清理 + 无弹窗 + 路径自推导 + **运维指令文件** `watchdog.task`：普通权限写入 `restart auto_send` / `restart focus` / `restart all`，看门狗以最高权限强杀并重启目标脚本，免去 UAC）
- `scripts/focus_workbuddy.py`：Power 键秒切 WorkBuddy 的全局热键脚本（纯 ctypes）
- `assets/config.example.json`：Remote Buddy 配置模板（实测最终按键布局，Power=秒切）
- `assets/启动脚本/`：桌面启动/暂停/启用脚本模板（含秒切热键 + 提权重启 RB）
