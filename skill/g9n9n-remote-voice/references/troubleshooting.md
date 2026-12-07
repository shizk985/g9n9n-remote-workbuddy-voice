# 故障排查速查表

按顺序排查，每条都给出检查命令和判断依据。日志位置：`C:\Users\<用户名>\AppData\Roaming\RemoteBuddy\logs\app.log`。

---

## 遥控器全部按键没反应

1. **查进程**（八成是 Remote Buddy 退出了）：
   ```powershell
   tasklist /FI "IMAGENAME eq RemoteBuddy.App.exe"
   ```
   没有就以管理员身份重启，不用重新配对。
2. **查 ETW**：日志有无 `hidRange` / `protocol=GoogleG9N9N`。没有 → ETW 注册表没生效或没完整重启 Windows（见 pitfalls 坑 4）。
3. **查设备列表**：`config.json` 的 `Devices` 是不是 `[]`。是 → 向导被跳过，写回设备对象（坑 3）。
4. **查 GATT 占用**：Windows 蓝牙是否占着连接（坑 5）。

---

## 按键有反应但语音不上屏 / 文字进剪贴板

- 检查系统默认麦克风是不是 `CABLE Output`：设置→系统→声音→输入。
- 检查 WorkBuddy 是否在前台（按 Power 键切过去）。长按 Alt 语音只在 WorkBuddy 前台生效。
- 日志若见 `TimedOut` / `focus: result=TimedOut` / 文字进剪贴板 → 还在用"应用集成 + 微信输入法"老链路，按 setup-guide 把 `InputTool` 改成 `Custom` + `LAlt`、`AppIntegrations: {}`（坑 2）。
- 日志若见 `Voice session started: Tool=Custom, Shortcut='LAlt'` 但没上屏 → 检查 WorkBuddy 设置里"语音录制开关"是不是"长按 Alt"。

---

## 松开语音键后不自动发送

1. **查脚本进程**：
   ```powershell
   Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*auto_send_voice.py*' }
   ```
   没有 → 双击桌面「启动自动发送.cmd」重新启动（坑 6）。
2. **查心跳**：`auto_send.log` 每 10 秒应有"心跳"。没有 → 脚本没常驻。
3. **查开关**：`auto_send.enable` 文件是否存在（存在=开，删除/改名=暂停）。
4. **查多实例**：若有多个 pythonw.exe 跑着脚本，会重复发送或异常，结束多余的。
5. **查延迟**：Trae 下若文字上屏但不发送，`DELAY_TRAE` 可能被调太低（坑 10）。
6. **验证发送**：日志应有 `已发送 Enter | 前台窗口=... | SendInput返回=(1, 1)`。返回 (1,1) 表示发送成功。

---

## 语音键按住后要等 2~3 秒才开始说话

这是硬件固有延迟，软件改不了（坑 11）。接受即可。

---

## 改了配置但按键功能没变

Remote Buddy 改配置必须重启才生效。双击「重启 Remote Buddy.cmd」（会弹 UAC，点是）。

**注意**：RB 是管理员权限进程，普通权限结束不掉，必须用提权脚本。托盘正常退出会把内存配置写回文件，可能覆盖你的修改——所以改动配置后要用"强制结束 + 重启"的方式（坑 9）。

**验证重启真的成功**（点了 UAC 却没生效时看这个）：查 `restart-rb.log`，应看到 `admin=True`、`kill old RB ... taskkill rc=0`、`RB remaining after kill = 0`、`new RB pid=... start=...`。若日志乱码或脚本卡住 → 重启脚本编码问题（坑 14，脚本须纯英文 + CRLF）。若 RB 日志仍见 `Mapped open preset application ... app=WorkBuddy` → 旧进程没杀死，配置没加载。

---

## Power 键切 WorkBuddy 慢 / 不秒切

1. **查 focus 脚本进程**：
   ```powershell
   Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*focus_workbuddy.py*' }
   ```
   没有 → 双击「启动-切窗口热键.cmd」（或用计划任务开机自启）。
2. **查 RB 配置**：Power/SingleClick 应是 `CustomShortcut` + `Ctrl+Alt+Q`。若是 `OpenWorkBuddy` → 改配置并提权重启 RB（上面那节）。
3. **查日志**：按 Power 后 `focus_workbuddy.log` 应有 `已切到 WorkBuddy ... | 成功=是`；`app.log` 应是 `Mapped custom shortcut ... shortcut='Ctrl+Alt+Q'`，而非 `Mapped open preset application`。
4. **热键被占用**：Ctrl+Alt+Q 若被别的软件占用，focus 脚本启动时会记 `注册热键失败`，换 `Ctrl+Alt+W` 等（脚本 `VK_Q` + config `Shortcut` 同改）。

---

## Trae 语音不工作

- Trae 进程名 `Trae CN.exe`，脚本靠进程名含 `trae` 判断，确认 Trae 在前台。
- Trae 快捷键默认 Alt+V（设置→通用可改），确认没被改成别的。
- Trae 麦克风指向 CABLE Output（系统默认已是即可）。
- 日志应有 `Trae 模式：按下语音键，已发 Alt+V 开始录音 | 进程=trae cn.exe`。

---

## 想临时停掉自动发送 / 再启用

- 暂停：删除或改名 `D:\WorkBuddyOutput\RemoteBuddy\auto_send.enable`
- 启用：重新创建空的 `auto_send.enable` 文件
- 脚本每 10 秒心跳时会检查开关状态，无需重启脚本。

---

## 日志关键行对照

| 日志行 | 含义 |
|---|---|
| `ETW bound ... protocol=GoogleG9N9N` | ETW 生效，按键可解析 |
| `Voice session started: ... Shortcut='LAlt'` | 语音键触发成功，发了 LAlt |
| `WasapiAudioPlayer started playback to CABLE Input` | 音频流建立（之后 2~3 秒延迟的来源） |
| `focus: result=TimedOut` | 在用老的应用集成链路，走不通 |
| `Mapped custom shortcut: ... shortcut='LWin+Tab', sent=True` | Home 双击任务视图生效 |
| `已发送 Enter ... SendInput返回=(1, 1)` | 自动发送成功 |
