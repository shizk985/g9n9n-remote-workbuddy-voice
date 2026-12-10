# 踩坑记录（实测血泪史）

每个坑都对应一次实际失败。配置前通读一遍，能省数小时返工。

---

## 坑 1：MoteDeck 完全不兼容 REV 0110，别用

**现象**：最早用 MoteDeck 0.4.2（GitHub `HZDavy/MoteDeck`，GPL-3.0，未签名安装包）配 G9N9N，普通按键和语音键全都不动。状态文件显示 `state=connected`、`hid_tap_state=ready`，但按键事件 0 次。

**根因**：MoteDeck issue #95（2026-12-01 报告，open / Backlog）——`chromecast_device_windows.py` 里 `_VERIFIED_INPUT_HANDLES = {(0x18D1, 0x9450, 0x0110): 0x29}` 硬编码按键句柄。**实际固件（Renesas DA14531 第三方固件）的 HID 服务从 `0x3B` 才开始，`0x29` 落在语音服务区间**，所以普通按键收不到，语音控制通道也报 `unavailable`。注意：issue 作者自己报告语音键可用（layout/002b/002e），说明这套固件的字节布局不止一种变体，issue 作者那台能通不代表你的能通。

**结论**：**直接放弃 MoteDeck，用 Remote Buddy**。MoteDeck 及其配套的 WinUHid 虚拟驱动已删除，别再装回来。替代选项：换小米遥控器 2（RC001-MS，官方固件句柄 0x29 匹配，约 30 元）可以救活 MoteDeck，但既然 Remote Buddy 方案已跑通，没必要。

---

## 坑 2：Remote Buddy"应用集成 + 微信输入法"链路走不通

**现象**：同时按着 Ctrl+Win 再按遥控器语音键，能触发微信输入法语音；但单按语音键不行，而且在 WorkBuddy 对话框里没反应，语义全丢进剪贴板。

**根因**：Remote Buddy 内置的 WorkBuddy 应用集成用 Windows UI Automation 自动聚焦输入框，但**只等 350ms**，而 WorkBuddy 界面扫描实际要 7~25 秒，每次都 `TimedOut`。这是代码写死的超时，配置无法调整，作者至今未修（项目 PR #46）。

**结论**：**放弃应用集成和微信输入法**。改用目标软件自带语音：
- WorkBuddy：长按 Alt 触发，它自己知道输入框在哪，文字直接进对话框。
- Trae：Alt+V 触发。

配置上把 `InputTool` 设为 `Custom` + `LAlt`，`AppIntegrations` 设空对象 `{}`。日志若仍见 `TimedOut` / 文字进剪贴板，说明还在用老链路。

---

## 坑 3：跳过 Remote Buddy 向导会清空设备列表

**现象**：遥控器突然全部失灵，配置里 `Devices: []`。

**根因**：在 Remote Buddy 里点了"跳过向导"，把设备数组清空了。

**结论**：不要在 RB 里跳过向导。万一清了，把设备对象手工写回 `config.json` 的 `Devices` 数组（用 `config.example.json` 模板），并把 `SelectedDeviceId` 指向它。

---

## 坑 4：ETW 注册表没重启 = 按键全解析不出来

**现象**：按键完全无反应，日志看不到 `hidRange` / `protocol=GoogleG9N9N`。

**根因**：`EtwLogSensitiveData=1` 注册表写完后只注销或没重启。

**结论**：必须**完整重启 Windows**（不是注销、不是重启软件）。重启后日志应有：
```
hidRange=0x001F..0x002B
ETW bound ... protocol=GoogleG9N9N, hidVersion=0110
HidDeviceReader started successfully
```

---

## 坑 5：Windows 蓝牙占着 GATT 连接

**现象**：Windows 里配对成功，但 Remote Buddy 连不上或收不到按键/音频。

**结论**：Windows 蓝牙会占用 GATT 连接。先在 Windows 蓝牙设置里删掉设备，配对面，再从 Remote Buddy 里主动连一次。

---

## 坑 6：自动发送脚本"启动即死"（最折腾的一个）

**现象**：脚本反复启动后立刻退出，`auto_send.log` 没有心跳，语音结束后不发送。

**三个独立根因，都要注意**：

1. **AI 工具会话启动的后台进程会被清理**：用 `Start-Process -Verb RunAs` 或工具会话拉起的进程，会随会话结束被系统回收，脚本"启动即死"。**必须由用户自己双击桌面脚本启动**，进程才能常驻。
2. **UAC 提权弹窗**：启动脚本里若有 `-Verb RunAs`，双击会弹 UAC，提权后进程往往没留住。去掉提权，用普通权限启动即可（SendInput 普通权限就能进 WorkBuddy，UIPI 不拦截）。
3. **单实例互斥量写法错误**：初版用 `ctypes.windll.kernel32` + `ctypes.get_last_error()`（未开 `use_last_error=True`），`GetLastError` 读不到真实值，单实例锁误判，导致新实例误以为已有实例而退出。修正为 `kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)`，互斥量名用 `Local\...` 命名空间（避免普通/提权进程间权限冲突）。

**附带发现**：某些 Agent shell 环境同时注入 `HTTPS_PROXY` 和 `https_proxy`（大小写不同），PowerShell 5.1 的 `Start-Process` 克隆环境时会抛"已添加项。字典中的关键字"错误，连 `Get-ChildItem Env:` 都失败。这是工具侧问题，用户自己双击 cmd 不受影响。wmi `Win32_Process.Create` 也可能被安全策略拦。绕开办法：用 Python `subprocess.Popen` 启动。

---

## 坑 7：脚本启动瞬间误发多次 Enter

**现象**：脚本一启动就连发 3 个空 Enter。

**根因**：初版从日志文件开头读取历史行，把之前的语音结束事件重放了一遍。

**结论**：启动时 `f.seek(0, os.SEEK_END)` 定位到文件末尾，只认新行。另外加时间戳去重（3 秒内只发一次）。

---

## 坑 8：多个脚本实例重复发送

**现象**：一次语音发出多次 Enter（空回车无害但不干净）。

**结论**：加系统级命名互斥量 `Local\WorkBuddyAutoSendVoice_v5` 单实例锁。双击启动时若已有实例，新实例自动退出（日志会写"已有 v5 实例在运行"）。

---

## 坑 9：回滚配置后旧进程内存锁状态

**现象**：回滚 config.json 到旧版本后，语音仍发旧快捷键（如 Alt+V 而不是 LAlt），新进程启动报"already running"自动退出。

**根因**：旧 Remote Buddy 是管理员权限进程，内存里锁着旧配置状态，托盘正常退出时还会把内存配置写回文件覆盖回滚。

**结论**：回滚配置必须**强制结束旧进程**（任务管理器结束任务，不能托盘正常退出），再启动新的。强制结束后日志确认 `Shortcut='LAlt'` 才算回滚成功。

---

## 坑 10：Trae 固定延迟治标不治本——必须按语音长度自适应（v7）

**现象**：把 Trae 停止录音后的等待从 2.5s 改到 4.0s，仍然"一阵好一阵坏"：有时上屏并发送，有时不发送。

**根因**：v6 固定等 4s，但 Trae 转写耗时和**语音长度正相关**。统计 56 次会话，30% 按住超过 30 秒（最长 190 秒），这些长语音 4s 根本转不完，Enter 发早了。日志铁证：所有会话「松开→Enter」间隔恒定 4s，无论按住 3s 还是 190s。

**结论**：v7 改为**自适应等待** `wait = clamp(2.5 + 按住秒数 × 0.35, 4, 45)`，短语音 4s、长语音最多 45s；再加**幂等补发**（连发 3 次 Enter，间隔 2.5s，空输入框按 Enter 无害）兜底。WorkBuddy 自带语音上屏快，仍固定 1.5s。

---

## 坑 11：语音键响应慢 2~3 秒（软件层面改不了）

**现象**：按住语音键后要等 2~3 秒，语音框/标识才出现才能开始说话。

**根因**：日志时间线 `ATVV packet AudioStart` → `WasapiAudioPlayer started playback to CABLE Input` 固定耗时 2.2~3.2 秒，之后才发 LAlt。延迟全在 Remote Buddy 内部蓝牙 ATVV 音频链路建立 + WASAPI 播放器初始化。

**结论**：config.json 和源码里都没有可调参数，属于硬件蓝牙 + 虚拟声卡固有延迟，只能接受。别再花时间找开关了。

---

## 坑 12：快捷任务视图用 LWin+Tab 而非 Win+Tab

**现象**：想用 Home 双击打开 Windows 任务视图（所有窗口平铺）。

**结论**：Remote Buddy 的 `CustomShortcut` 动作，快捷键字符串格式是 `LWin+Tab`（不是 `Win+Tab`）。配置：
```json
"DoubleClick": { "Action": "CustomShortcut", "Shortcut": "LWin+Tab" }
```
实测生效，日志 `Mapped custom shortcut: button=Home, shortcut='LWin+Tab', sent=True`。注意 Win 键是系统级热键，个别系统可能拦截，若无效再换方案。

---

## 坑 13：假成功——遥控器语音"通了"可能是键盘触发的

**现象**：12-02 配 MoteDeck 时用户确认"语音可以了"，12-03 澄清其实是按键盘 `Ctrl+Win` 调出了微信输入法自带语音，与遥控器无关。日志佐证：`Chromecast voice control availability=unavailable` 全程未变、`voice_active` 始终 false、30 秒实时监控 0 次语音/按键信号。

**教训**：验证遥控器语音是否真生效，**必须看 Remote Buddy 日志**（`availability=available`、`voice_active=true`、按键事件计数增长），不能凭"输入法弹窗出来了"想当然。

**附赠备用方案**：遥控器链路彻底不通时，键盘 `Ctrl+Win` 唤起微信输入法语音输入（按住说话）是已验证可用的退路，麦克风选 CABLE Output 或系统默认均可，完全绕开遥控器和虚拟声卡链路。

---

## 坑 14：重启脚本中文乱码导致解析中断（PowerShell 5.1 编码）

**现象**：双击"重启 Remote Buddy.cmd"，弹 UAC 点了是，但旧 RB 没被杀、新配置没加载，Power 键仍走旧动作；用户看到脚本窗口里中文全是乱码。

**根因**：`restart-rb.ps1` 存成 UTF-8 无 BOM，Windows PowerShell 5.1 按系统 ANSI（GBK）解读，中文注释/字符串乱码，脚本解析到一半就中断，杀进程那步根本没执行。

**结论**：
- 提权脚本 `restart-rb.ps1` 一律写成**纯 ASCII 英文**（注释、输出全英文），cmd 里加 `chcp 65001`。
- `.cmd` 文件用 **CRLF 换行**（LF 换行会让 cmd 解析异常）。
- 脚本写详细日志（本项目 `restart-rb.log`），记录：是否提权成功、taskkill 返回码、剩余进程数、新进程 PID/启动时间。这样"点了 UAC 但没生效"能一眼看出卡在哪步。

---

## 坑 15：Power 键切 WorkBuddy 慢——OpenWorkBuddy 要换成发热键切窗口

**现象**：按 Power 切 WorkBuddy 要等好几秒，甚至弹窗；台式机上同样遥控器却"秒切、丝滑"。

**根因**：Remote Buddy 的 `OpenWorkBuddy` 动作走"进程启动 / 借 Explorer 代启动"，慢且某些 UAC 配置下会失败弹窗。台式机的正解是**发热键切已有窗口**——全局热键 + `SetForegroundWindow` 直接把已运行的 WorkBuddy 窗口切到前台，毫秒级。

**结论**（秒切方案，已在笔记本+台式机双机验证）：
1. 用 `scripts/focus_workbuddy.py` 常驻监听全局热键 `Ctrl+Alt+Q`，收到就把 `workbuddy-app.exe` 主窗口切前台。纯 ctypes 读进程名（**不依赖 psutil**），严格按进程名匹配（避免误切标题含 "WorkBuddyShare" 的资源管理器窗口），`SetForegroundWindow` 失败用 `AttachThreadInput` 兜底。
2. config.json 的 Power/SingleClick 改成 `CustomShortcut` + `Ctrl+Alt+Q`（**不是** `OpenWorkBuddy`）。
3. 用 `assets/启动脚本/启动-切窗口热键.cmd` 启动常驻，可用计划任务 `AtLogOn` 做开机自启。
4. 验证：按 Power 后 `focus_workbuddy.log` 写 `已切到 WorkBuddy ... | 前台=WorkBuddy | 成功=是`。
5. 注意：热键别和系统/其他软件冲突（台式机 `Ctrl+Alt+W` 被占用才改用 Q；笔记本 Q 可用）。改 Power 配置后**必须提权重启 RB**（见坑 9、坑 14），否则仍走旧动作——日志里 `Mapped open preset application ... app=WorkBuddy` 就是没生效的证据。

---

## 坑 16：Trae 转写等待期间焦点跑偏，Enter 发错窗口（v6 修复）

**现象**：Trae 语音松开后有时能上屏、有时不能；日志显示 Alt+V 停止成功、文字也转写出来了，但 Enter 没让 Trae 发送，焦点跑到了别的窗口。

**根因**：Trae 转写那几秒里焦点被系统或其他程序抢走，`Alt+V` 停止录音和 4s 后的 `Enter` 有可能发到错误的窗口，导致该停的没停、该发的没发。

**结论**：`auto_send_voice.py` v6 加 `bring_trae_to_front()`——枚举窗口按进程名匹配 `Trae` 主窗口，`SetForegroundWindow` 切回前台。两个时机各切一次：①发 Alt+V 停止录音之前；②等待转写完、发 Enter 之前（二次确认）。日志里看 `切回Trae=True` 和 `已发送 Enter`。

---

## 坑 17：没有开机自启——重启后漏开程序，表现为"忽然坏了"

**现象**：用得好好的，电脑重启后再按遥控器没反应；或某天突然不自动发送，重开程序又好了。

**根因**：Remote Buddy、自动发送脚本、切窗口热键三个程序都是手动启动，系统没有任何自启配置。重启后漏开任何一个都会导致链路断裂。此外脚本进程被意外结束（崩溃、清理工具）后也不会自动恢复。

**结论**：
1. 用 `setup_autostart.ps1`（提权运行）注册两个计划任务：
   - `G9N9N_Watchdog`：登录时启动看门狗（最高权限）。
   - `G9N9N_RB_Boot`：Remote Buddy 提权启动器。
2. `scripts/watchdog.py` 每 120s 检查自动发送和切窗口热键脚本，掉线自动拉起。
3. 桌面「一键启动遥控器语音.cmd」整合：开开关文件 → 启看门狗 → 提权重启 RB。
4. 看门狗不负责拉起 RB（普通权限检测提权进程会误判），RB 交给开机自启任务。
5. **RB 自启任务触发器必须是 AtLogOn**：`setup_autostart.ps1` 里 `G9N9N_RB_Boot` 若设成 `-Once -At (Get-Date).AddDays(365)`（假触发器）等于永不开机启动。曾因这个 bug 导致每次重启都要手动双击。2026-12-10 已修为 `-AtLogOn`。`setup_autostart.ps1` 会跳过已正确的任务，只修错的那个，不会中断正在跑的看门狗。

---

## 坑 18：脚本从临时会话启动 → 对话结束就被整组清理（"一阵好一阵坏"真凶）

**现象**：助手帮你把脚本启动好后当下能用，过几十分钟/一小时再看，Trae 语音对话框又打不开了；但 WorkBuddy 语音一直正常。重启脚本又好，过会儿又坏。

**根因**：如果脚本由 AI 助手的临时 shell（如工具会话父进程）用 `pythonw` 启动，父进程退出时系统会连同其整组子进程一起清理。助手每轮对话的临时 shell 结束后，auto_send / focus / watchdog 全被杀。而 Remote Buddy 是用户从桌面（explorer）启动的，父进程不同，能常驻——所以 WorkBuddy 语音（靠 RB 直接发 LAlt）始终正常，只有 Trae（靠 auto_send 脚本发 Alt+V）反复失效。

**铁证**：
- auto_send.log 心跳、watchdog.log 同时停在同一时刻（如 15:37），正好是对话回合结束点。
- 检查进程父进程：`Get-CimInstance Win32_Process` 看 pythonw 的 ParentProcessId，若父进程是已退出的临时 shell（状态 gone），即中招。

**结论 / 正确做法**：
1. 看门狗必须由 **Windows 任务计划程序**的 `G9N9N_Watchdog` 任务启动（AtLogOn 触发、HIGHEST 权限），进程挂在系统服务下，不受对话会话影响。
2. 需要立即恢复时：用 `Start-ScheduledTask -TaskName G9N9N_Watchdog`（而非 `Start-Process pythonw`）。看门狗会每 120s 自动拉起 auto_send 和 focus。
3. 不要信任"我在日志里看到心跳"就以为稳了——要看父进程是不是系统级进程。
4. 验证常驻：连续几次 `Get-CimInstance Win32_Process | Where Name=pythonw` 看 PID 是否稳定；或隔一个对话回合再查日志是否还在写。

---

## 坑 19：只数进程不看死活 —— 假活导致"脚本在跑但不工作"

**现象**：进程还在（任务管理器能看到 pythonw），但 Trae 语音对话框打不开 / 不自动发送。

**根因**：只看"进程在不在"不够。脚本可能因日志句柄失效、死锁等原因卡住，进程活着但不写心跳、不处理事件。v2 看门狗只数进程，无法发现这类假活。

**结论**：
1. `watchdog.py` v3 改为检查 `auto_send.log` 最后一条心跳时间戳：超过 45s（心跳间隔 10s 的 4 倍余量）无更新即判假死，强杀全部实例后重启。
2. focus 日志是事件驱动（非周期心跳），改用多实例检测：实例数 >1 时清理到 1 个（顺带解决 Ctrl+Alt+Q 的 1409 热键占用）。
3. 开机自启必须覆盖两个任务：`G9N9N_Watchdog`（看门狗，AtLogOn/HIGHEST）和 `G9N9N_RB_Boot`（Remote Buddy，AtLogOn/HIGHEST）。

---

## 坑 20：看门狗每轮体检弹出蓝色 PowerShell 窗口

**现象**：桌面每隔约 2 分钟闪出一个蓝色命令行（PowerShell）窗口，一闪而过；但功能完全正常，语音输入、自动发送、按键都没问题，日志里两个脚本也都健康。用户容易误以为"还有没弄完的进程 / 一直在轮询装东西"。

**根因**：看门狗由 `pythonw.exe` 运行（GUI 子系统，自身无控制台）。它用 `subprocess.run(["powershell.exe", ...])` 查进程时，powershell 是**控制台子系统**程序，Windows 默认会为这个子进程新建一个【可见】控制台窗口。v3 每轮检查调用 2 次 powershell（auto_send、focus 各一次），于是每 2 分钟弹 2 个蓝窗口。`watchdog.log` 每轮两行时间戳间隔 1~2 秒，正是两个 powershell 的耗时，可据此确认是轮询体检而非残留任务。

**结论 / v3.1 修复**：
1. 所有 powershell 调用加 `creationflags=CREATE_NO_WINDOW`（`0x08000000`），并叠加 `STARTUPINFO.dwFlags |= STARTF_USESHOWWINDOW` + `wShowWindow=SW_HIDE` + `-WindowStyle Hidden` 三重保险。
2. 每轮两次查询合并为一次 `list_pids()`（一次拿两个脚本 PID），后台子进程数与弹窗点减半；日志里两行检查从"间隔 1~2 秒"变成"同一秒完成"，可用来验证生效。
3. `start_py()` 启动 pythonw 用 `DETACHED_PROCESS`，并同样传隐藏 startupinfo；若看门狗被人用 `python.exe` 启动，自动换成同目录 `pythonw.exe`，避免子脚本继承控制台。
4. 排查口诀：**pythonw 拉起任何 cmd / powershell / wmic / tasklist 都要显式隐藏窗口**，否则必然弹控制台。
5. v3.1 顺带把 `PY`/`ROOT` 改为 `sys.executable` + `__file__` 推导，去掉本机硬编码路径，本机/skill/共享盘/GitHub 所有副本内容一致，不需要占位符。

---

## 坑 21：补发窗口不够长 —— Trae 卡顿时转写超过兜底窗口，文字留框需手动发送

**现象**：脚本日志显示 3 次 Enter 全部发出、`SendInput=(1,1)`、前台正确，但 Trae 里文字上屏后没发送，用户手动按 OK 才发出去。多发生在 Trae 刚重启 / 卡顿、语音较长时。

**根因**：v7 补发 3 次 × 2.5s，从自适应等待起算，兜底窗口只覆盖"停止录音后 ~11 秒"。Trae 转写耗时与卡顿程度相关，实测 10.7s 语音在卡顿时转写超过 11s —— 3 次 Enter 全部落空，转写完成后再无补发。

**结论 / v8 修复**：
1. `WAIT_FACTOR` 0.35 → 0.5：首次等待更贴近转写完成（10.7s 语音 6.2s → 7.8s）。
2. `RETRY_TIMES` 3 → 6、`RETRY_GAP` 2.5 → 3.0：兜底窗口拉长到"停止后 ~28s"。发送成功后输入框已清空，后续补发落空无害，所以加大补发是安全的。
3. 参数调整必须**重启脚本进程**才生效；而脚本进程常是提权（HIGHEST）的，普通权限杀不掉（"拒绝访问"）。解决方案：**看门狗运维指令文件** `watchdog.task`（与脚本同目录）——普通权限写入 `restart auto_send` / `restart focus` / `restart all`，看门狗（任务计划 HIGHEST）每轮开头读取执行后删除，强杀+重启无需 UAC。
4. 排查口诀：看到"Enter 全发出但不发送"，先对比「按住时长 + 自适应等待 + 补发截止时间」与实际转写耗时——补发窗口盖不住转写时长就调大 `RETRY_TIMES`/`RETRY_GAP`。
5. `auto_send_voice.py` v8 起路径同样自 `__file__`/`APPDATA` 推导，副本免占位符。
