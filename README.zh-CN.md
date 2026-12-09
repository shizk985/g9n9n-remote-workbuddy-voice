# G9N9N 遥控器语音输入 · WorkBuddy / Trae 方案（v2.1）

十几元的 G9N9N / Chromecast / Google TV 兼容蓝牙遥控器（VID 18D1 / PID 9450 / REV 0110），在 Windows 上实现**全键盘免操作语音输入**：

| 操作 | 效果 |
|---|---|
| 按住遥控器**语音键**说话、松开 | 文字进 WorkBuddy / Trae 输入框，**自动发送** |
| Power | **秒切**到 WorkBuddy（Ctrl+Alt+Q 发热键，语音入口） |
| Home 单击 / 双击 | 显示桌面 / 任务视图 |
| OK / 返回 / 方向键 / 音量 | 回车 / Esc / 方向键 / 音量 |
| YouTube / Netflix / Input | 应用切换器 / 退格 / 打开 VS Code |

声音走**遥控器自带麦克风**（蓝牙 ATVV → 虚拟声卡 CABLE Output），不是电脑麦克风。

## 原理链路

```
遥控器语音键（按住）
   ↓ 蓝牙 ATVV 音频流
Remote Buddy（收音频 → 写入虚拟声卡 CABLE Input → 发一个 LAlt 按键）
   ↓
CABLE Output（设为 Windows 系统默认麦克风）
   ↓
WorkBuddy 自带语音（长按 Alt 触发）识别 → 文字直接进对话框
   ↓
auto_send_voice.py（tail RB 日志，检测语音结束）→ 自动补 Enter 发送
```

三个核心决策（血泪换来的）：
1. **放弃 Remote Buddy 的"应用集成 + 微信输入法"链路**——UI Automation 只等 350ms，WorkBuddy 界面扫描要 7~25 秒，必然超时。
2. **改用 WorkBuddy（长按 Alt）/ Trae（Alt+V）自带语音**。
3. **自动发送靠外挂脚本** `auto_send_voice.py`（两个软件都没有此开关）。

## 仓库结构

```
├── docs/遥控器语音方案-完整经验总结.md     ← 人读的完整经验复盘（先看这个）
├── skill/g9n9n-remote-voice/              ← WorkBuddy skill 包（可直接加载）
│   ├── SKILL.md                           ← skill 主入口
│   ├── references/setup-guide.md          ← 从零配置逐步指南
│   ├── references/pitfalls.md             ← 15 条踩坑记录（动手前必读）
│   ├── references/troubleshooting.md      ← 故障排查速查表
│   ├── scripts/auto_send_voice.py         ← 自动发送脚本 v5（WorkBuddy+Trae 双模式）
│   ├── scripts/focus_workbuddy.py         ← Power 键秒切 WorkBuddy 的全局热键脚本
│   └── assets/
│       ├── config.example.json            ← Remote Buddy 配置模板（Power=秒切）
│       └── 启动脚本/                      ← 桌面启动/重启脚本模板
└── README.md
```

## 快速开始

1. 通读 `docs/遥控器语音方案-完整经验总结.md`
2. 把 `skill/g9n9n-remote-voice/` 整个目录放进 `~/.workbuddy/skills/`（WorkBuddy 自动识别）
3. 对 WorkBuddy 说："帮我配 G9N9N 遥控器语音输入"
4. 或按 `skill/g9n9n-remote-voice/references/setup-guide.md` 手动走完 8 步

需要的软件：
- [Remote Buddy](https://github.com/zfdang/remote-buddy-windows)（接蓝牙、收语音、发按键，管理员权限运行）
- [VB-CABLE](https://vb-audio.com/Cable/)（虚拟声卡）
- Python 3.12（跑自动发送脚本，无第三方依赖）

## v2 更新内容（相比 v1）

v1（初版文档）只覆盖到"OK 键手动发送"。v2 新增：

- ✅ **自动发送**：`auto_send_voice.py` v5，tail RB 日志检测语音结束自动补 Enter（单实例锁、时间戳去重、开关文件控制、心跳日志）
- ✅ **Trae 双模式**：自动识别前台是 Trae 时转换为 Alt+V 点击切换式（延迟 2.5s，实测 1.8s 不够）
- ✅ **15 条踩坑记录**：MoteDeck 不兼容 REV 0110、ETW 必须完整重启、Windows 占 GATT、AI 工具启动的后台进程会被清理、提权脚本乱码解析中断、旧管理员进程杀不掉等
- ✅ **完整故障排查速查表** + Remote Buddy 日志关键行对照
- ✅ **实测最终按键布局** config.example.json（Power 秒切、Home 双击任务视图 `LWin+Tab`）
- ✅ **Power 键秒切方案**：`focus_workbuddy.py` 全局热键切已有窗口（纯 ctypes，毫秒级，替代慢的 OpenWorkBuddy），笔记本 + 台式机双机验证
- ✅ WorkBuddy skill 包化，另一台机器可直接加载复刻

## v2.1 更新内容（2026-12-07）

- ✅ **Power 键秒切**：`focus_workbuddy.py`（Ctrl+Alt+Q 发热键 + SetForegroundWindow，严格按进程名匹配，不误切），config 模板 Power 从 `OpenWorkBuddy` 改为 `CustomShortcut`
- ✅ **提权重启脚本加固**：`restart-rb.ps1` 改纯英文（修 PowerShell 5.1 中文乱码解析中断）+ 详细日志 `restart-rb.log`（可验证 UAC 后是否真的杀掉旧进程）
- ✅ 踩坑增至 15 条（新增坑 14 乱码、坑 15 秒切），排查表新增对应条目

## 实测环境

Windows 10 19045 + G9N9N 遥控器（VID 18D1 / PID 9450 / REV 0110，固件 A0 26.2，ATVV 1.0）
整理日期：2026-12-05，v2.1 更新：2026-12-07（笔记本 + 台式机双机验证）
