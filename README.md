# Remote Buddy Voice Input for WorkBuddy & Trae — G9N9N / Chromecast / Google TV Bluetooth Remote on Windows

> Push-to-talk voice dictation with a $2 remote: hold the **voice button**, speak, release — text lands in the **WorkBuddy** or **Trae** input box and is **sent automatically**. Built on **Remote Buddy** + a virtual audio cable. No keyboard or mouse required.

[中文版 README](README.zh-CN.md) · [Full experience notes](docs/%E9%81%A5%E6%8E%A7%E5%99%A8%E8%AF%AD%E9%9F%B3%E6%96%B9%E6%A1%88-%E5%AE%8C%E6%95%B4%E7%BB%8F%E9%AA%8C%E6%80%BB%E7%BB%93.md) · [WorkBuddy skill](skill/g9n9n-remote-voice/)

**Keywords / topics:** Remote Buddy, G9N9N, Chromecast remote, Google TV remote, Bluetooth voice remote, push-to-talk, voice input, voice dictation, speech to text, Windows voice typing, WorkBuddy, Trae, auto send, VB-CABLE, virtual microphone, ATVV, HID remote, AI coding assistant.

A cheap **G9N9N / Chromecast / Google TV compatible Bluetooth remote** (VID `18D1` / PID `9450` / REV `0110`, built-in mic, ATVV audio) is turned into a hands-free **voice keyboard** for Windows. It works with any app that has a push-to-talk hotkey — this repo ships ready-made profiles for **WorkBuddy** (hold Left Alt) and **Trae** (Alt+V).

| Remote action | Effect |
|---|---|
| Hold **voice button** → speak → release | Text is dictated into WorkBuddy / Trae and **auto-sent** with Enter |
| **Power** | Instantly switch/focus the WorkBuddy window (Ctrl+Alt+Q hotkey) |
| **Home** single / double tap | Show desktop / Task View |
| **OK / Back / D-pad / Vol** | Enter / Esc / arrows / volume |
| **YouTube / Netflix / Input** | App switcher / Backspace / open VS Code |

Audio comes from the **remote's own microphone** (Bluetooth ATVV → virtual sound card `CABLE Output` set as the Windows default mic) — not from the PC microphone.

## How it works

```
Voice button hold (remote)
   ↓ Bluetooth ATVV audio stream
Remote Buddy  (captures audio → writes to virtual cable "CABLE Input" → emits an LAlt keypress)
   ↓
CABLE Output  (set as Windows default microphone)
   ↓
App's own push-to-talk dictation
   (WorkBuddy: hold Left Alt  |  Trae: Alt+V toggle)
   ↓
auto_send_voice.py  (tails the Remote Buddy log, detects voice end, presses Enter)
```

Three hard-won design decisions:

1. **Abandoned Remote Buddy's "app integration + IME" route** — its UI Automation timeout is only 350 ms while the WorkBuddy UI scan takes 7–25 s, so it always times out.
2. **Use the app's built-in dictation instead** — WorkBuddy hold-Alt, Trae Alt+V toggle.
3. **Auto-send is done by an external script**, `auto_send_voice.py` (neither app exposes a send-on-stop switch).

## What's in the repo

```
├── README.md                                   ← you are here (English)
├── README.zh-CN.md                             ← 中文版
├── docs/遥控器语音方案-完整经验总结.md              ← full Chinese post-mortem (start here for deep details)
├── skill/g9n9n-remote-voice/                   ← WorkBuddy skill package (load directly)
│   ├── SKILL.md
│   ├── references/setup-guide.md               ← step-by-step from zero (8 steps)
│   ├── references/pitfalls.md                  ← 16 pitfalls (read before you start)
│   ├── references/troubleshooting.md           ← quick troubleshooting table
│   ├── scripts/auto_send_voice.py              ← auto-send script v6 (WorkBuddy + Trae dual mode)
│   ├── scripts/focus_workbuddy.py              ← global hotkey to instant-focus WorkBuddy
│   └── assets/
│       ├── config.example.json                 ← Remote Buddy config template (Power = instant focus)
│       └── 启动脚本/                            ← startup / restart script templates
```

## Quick start

1. Read `docs/遥控器语音方案-完整经验总结.md` (Chinese, full details).
2. Copy the whole `skill/g9n9n-remote-voice/` folder into `~/.workbuddy/skills/` (WorkBuddy picks it up automatically).
3. Tell WorkBuddy: "help me set up G9N9N remote voice input".
4. Or follow `skill/g9n9n-remote-voice/references/setup-guide.md` manually.

Required software:

- [Remote Buddy](https://github.com/zfdang/remote-buddy-windows) — BLE HID/GATT bridge, audio capture, keypress emission (run as admin)
- [VB-CABLE](https://vb-audio.com/Cable/) — virtual audio device (`CABLE Input` → `CABLE Output`)
- Python 3.12 — runs the auto-send script (standard library only, no third-party packages)

## Changelog

**v2.6 (2026-12-10)** — Longer retry window for laggy Trae transcription + remote service commands:
- **Symptom**: Enter was sent 3× successfully (logs confirmed), but Trae still didn't send — text stayed in the input box until the user pressed Enter manually. Happened with longer speech while Trae was laggy.
- **Root cause**: v7's retry window only covered ~11 s after recording stops; a 10.7 s utterance on a laggy Trae took longer than 11 s to transcribe, so all 3 Enter presses landed before the text appeared.
- **Fix (auto-send v8)**: `WAIT_FACTOR` 0.35→0.5 and retry 3×/2.5 s → **6×/3.0 s**, extending the safety window to ~28 s. Extra presses are harmless once the input box is empty.
- **Watchdog service commands**: a new `watchdog.task` file lets a non-elevated process request `restart auto_send` / `restart focus` / `restart all`; the elevated watchdog executes it (kill + restart) with no UAC prompt — parameter changes now take effect without manual elevation.
- Both scripts now derive paths from `__file__` / `APPDATA` — no `<username>` placeholders in any copy.
- New pitfall entry: **#21 — retry window vs. transcription time**.

**v2.5 (2026-12-10)** — No more flashing blue PowerShell windows during watchdog polling:
- **Root cause**: the watchdog runs under `pythonw.exe` (GUI subsystem, no console). Each 120 s health check spawned two `powershell.exe` (console subsystem) children, and Windows creates a **visible console window** for each — so a blue window flashed every 2 minutes. Functionality was never affected; both helper scripts stayed healthy.
- **Fix (watchdog v3.1)**: all PowerShell calls now use `CREATE_NO_WINDOW` + `STARTUPINFO(SW_HIDE)` + `-WindowStyle Hidden`; the two per-cycle queries are merged into one. Health check now completes within a single second.
- **Portability**: `PY` and `ROOT` are derived from `sys.executable` and `__file__` instead of hard-coded local paths, so the same file works unchanged on any machine — no `<username>` placeholders to edit.
- New pitfall entry: **#20 — flashing console windows from a pythonw parent**.

**v2.4 (2026-12-10)** — 10× stability hardening, no UX change:
- **Logon autostart for Remote Buddy**: fixed `G9N9N_RB_Boot` task trigger (was a 2027 dummy `Once` trigger → never started on reboot). Now `AtLogOn` + Highest. Reboot restores RB, watchdog, auto-send and hotkey automatically.
- **Health-check watchdog v3**: no longer just counts processes. Detects a frozen `auto_send` by heartbeat staleness (auto_send.log idle >45 s → kill + restart) and cleans up duplicate instances (fixes Ctrl+Alt+Q 1409 hotkey conflict).
- **No session-coupling**: all scripts must be launched via Task Scheduler (`Start-ScheduledTask`), never from a temporary shell — a shell exit kills the whole process group (root cause of "works for an hour then breaks"). The one-click desktop script and docs were updated accordingly.

**v2.3 (2026-12-10)** — Stability fix for Trae "works sometimes, fails sometimes":
- **Adaptive wait** replaces the fixed 4 s delay: `wait = clamp(2.5 + hold × 0.35, 4, 45) s`. Root cause: 30% of voice sessions last >30 s (max 190 s), so a fixed 4 s sends Enter before Trae finishes transcription.
- **Idempotent retry**: 3× Enter at 2.5 s intervals (Enter on an empty Trae input is a no-op, so extra presses are safe).
- **Non-blocking state machine**: retries are queued; a new voice session clears pending sends.
- **Watchdog + autostart**: `scripts/watchdog.py` self-heals the two helper scripts every 120 s; scheduled tasks restore them on logon.
- Full write-up: `docs/Trae自动发送稳定性方案_v7_20261210.md`.

**v2.2 (2026-12-10)** — English README + keyword-rich repo metadata; auto-send script upgraded to **v6**:
- Trae mode waits **4.0 s** for transcription (2.5 s sent too early when Trae was laggy).
- Before releasing Alt+V and before pressing Enter, the script now **re-focuses the Trae window** twice to prevent focus drift from sending keys to the wrong app.

**v2.1 (2026-12-07)**
- Instant Power-key focus via `focus_workbuddy.py` (Ctrl+Alt+Q + `SetForegroundWindow`, strict process-name match); config template Power action switched from `OpenWorkBuddy` to `CustomShortcut`.
- Hardened privileged restart script (`restart-rb.ps1` rewritten in plain ASCII to fix PowerShell 5.1 UTF-8 mojibake), with a `restart-rb.log` to verify the UAC step actually killed the old process.
- Pitfalls expanded to 15.

**v2 (vs v1)**
- **Auto-send** via `auto_send_voice.py` (single-instance lock, timestamp dedup, flag-file switch, heartbeat log).
- **Trae dual mode** (Alt+V toggle conversion).
- **15 pitfalls** documented (MoteDeck incompatible with REV 0110, ETW requires a full reboot, Windows grabbing GATT, agent-spawned background processes being reaped, mojibake breaking script parsing, un-killable old admin process, etc.).
- Full troubleshooting table + Remote Buddy log line reference.
- WorkBuddy skill packaging for one-command replication on another machine.

## Tested environment

Windows 10 19045 + G9N9N remote (VID `18D1` / PID `9450` / REV `0110`, firmware A0 26.2, ATVV 1.0). Verified on both a laptop and a desktop.

## License & notes

Personal setup notes shared for reference. Use at your own risk. Remote Buddy and VB-CABLE are third-party products — this repo is not affiliated with them.
