# -*- coding: utf-8 -*-
"""
语音键松开后自动发送 Enter —— v8 稳定版（2026-12-10）

v6 的问题：无论语音按住多久，都固定等 4 秒就发 Enter。
实测 56 次会话中 30% 按住超过 30 秒（最长 190 秒），Trae 转写根本来不及，
Enter 发早了 -> 文字留在输入框没发出去，表现为"一阵好一阵坏"。

v7 引入自适应等待 + 3 次幂等补发，但当晚 Trae 卡顿时仍有漏发：
实测 10.7s 语音，v7 补发窗口只覆盖停止后约 11.2 秒，
而 Trae（刚重启、卡顿）转写耗时超过 11 秒 —— 3 次 Enter 全部落空，
文字留在输入框，用户仍需手动按 OK 发送。

v8 两项调整（机制不变，只拉长兜底窗口）：
1. WAIT_FACTOR 0.35 -> 0.5：首次等待更贴近转写完成时间
   （10.7s 语音 6.2s -> 7.9s；15.2s 语音 7.8s -> 10.1s）。
2. RETRY_TIMES 3 -> 6、RETRY_GAP 2.5s -> 3.0s：
   补发窗口从"停止后 ~11s"拉长到"停止后 ~28s"，兜住 Trae 卡顿。
   发送成功后输入框已清空，后续补发落空无害；新会话开始仍会清空队列。

其他保持不变：Local 互斥量单实例、开关文件、心跳日志、窗口切回前台。
"""
import ctypes
import os
import time
import traceback
from ctypes import wintypes

# v8：路径从脚本自身位置推导，副本（skill/共享盘/GitHub）无需占位符即可运行
ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(os.environ.get("APPDATA", ""), "RemoteBuddy", "logs", "app.log")
FLAG_PATH = os.path.join(ROOT, "auto_send.enable")
STATE_PATH = os.path.join(ROOT, "auto_send.log")
LAST_SEND_PATH = os.path.join(ROOT, "last_send.time")

# WorkBuddy：松开后固定等待（自带语音，上屏快，已长期验证稳定）
DELAY_WB = 1.5

# Trae：自适应等待参数（按按住时长动态计算）
WAIT_BASE = 2.5       # 基础秒数
WAIT_FACTOR = 0.5     # 每 1 秒语音增加的等待秒数（v8：0.35 -> 0.5）
WAIT_MIN = 4.0        # 最短等待
WAIT_MAX = 45.0       # 最长等待（190 秒语音封顶）
RETRY_TIMES = 6       # Trae 模式总共发几次 Enter（v8：3 -> 6，兜住卡顿转写）
RETRY_GAP = 3.0       # 补发间隔秒数（v8：2.5 -> 3.0）

HEARTBEAT = 10
DEDUP_WINDOW = 2.0

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_RETURN = 0x0D
VK_MENU = 0x12       # Alt
VK_V = 0x56          # V

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_void_p)]

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]

class INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", INPUTUNION)]

user32 = ctypes.windll.user32
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

def log_state(msg):
    try:
        with open(STATE_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg + "\n")
    except Exception:
        pass

def foreground_title():
    try:
        hwnd = user32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        return buf.value
    except Exception:
        return "?"

def foreground_process():
    """返回前台窗口的进程完整路径（小写）"""
    try:
        hwnd = user32.GetForegroundWindow()
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = kernel32.OpenProcess(0x1000, False, pid.value)
        if not h:
            return ""
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        ok = kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
        kernel32.CloseHandle(h)
        return buf.value.lower() if ok else ""
    except Exception:
        return ""

def is_trae():
    proc = foreground_process()
    return ("trae" in proc), os.path.basename(proc)

def find_trae_windows():
    """枚举所有 Trae 顶层窗口，返回 [(hwnd, 标题)]"""
    found = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = kernel32.OpenProcess(0x1000, False, pid.value)
        if h:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                if "trae" in os.path.basename(buf.value).lower():
                    tbuf = ctypes.create_unicode_buffer(256)
                    user32.GetWindowTextW(hwnd, tbuf, 256)
                    found.append((hwnd, tbuf.value))
            kernel32.CloseHandle(h)
        return True
    try:
        user32.EnumWindows(WNDENUMPROC(cb), 0)
    except Exception:
        pass
    return found

def bring_hwnd_to_front(hwnd):
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False

def bring_trae_to_front():
    """优先切回会话锁定的窗口；否则取当前前台的 Trae 窗口；再否则枚举第一个"""
    windows = find_trae_windows()
    if not windows:
        return False, "no-trae-window"
    fg = user32.GetForegroundWindow()
    # 前台已经是 Trae 窗口：保持不动
    for hwnd, _ in windows:
        if hwnd == fg:
            return True, "already-front"
    # 否则切到第一个可见 Trae 窗口
    ok = bring_hwnd_to_front(windows[0][0])
    return ok, ("switched" if ok else "switch-failed")

def send_key(vk, up=False):
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki.wVk = vk
    inp.union.ki.dwFlags = KEYEVENTF_KEYUP if up else 0
    return user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

def send_enter():
    return (send_key(VK_RETURN, False), send_key(VK_RETURN, True))

def send_alt_v():
    """点击 Alt+V（Trae 语音转录开关，toggle）"""
    r1 = send_key(VK_MENU, False)
    time.sleep(0.04)
    r2 = send_key(VK_V, False)
    time.sleep(0.04)
    r3 = send_key(VK_V, True)
    time.sleep(0.04)
    r4 = send_key(VK_MENU, True)
    return (r1, r2, r3, r4)

def open_at_end():
    f = open(LOG_PATH, "r", encoding="utf-8", errors="replace")
    f.seek(0, os.SEEK_END)
    return f

def main():
    kernel32.CreateMutexW(None, False, "Local\\WorkBuddyAutoSendVoice_v5")
    err = ctypes.get_last_error()
    if err == 183:
        log_state("已有实例在运行，本实例退出")
        return

    log_state("=" * 60)
    log_state("auto-send 启动 v8 | WorkBuddy 固定 %.1fs | Trae 自适应 %.1f+%.2f*hold (%.1f~%.1fs) | 补发 %d 次/%0.1fs"
              % (DELAY_WB, WAIT_BASE, WAIT_FACTOR, WAIT_MIN, WAIT_MAX, RETRY_TIMES, RETRY_GAP))
    try:
        f = open_at_end()
    except Exception as e:
        log_state("无法打开日志: %s" % e)
        return

    last_beat = time.time()
    session_active = False       # 是否处于一次语音会话中
    session_trae = False         # 本次会话是否为 Trae 模式
    session_start = 0.0
    pending_sends = []           # [{"due": 时间戳, "tag": 描述}]
    last_ended_key = ""          # 会话去重

    while True:
        try:
            now = time.time()

            if now - last_beat >= HEARTBEAT:
                log_state("心跳：运行中，开关=%s，待发送队列=%d"
                          % ("开" if os.path.exists(FLAG_PATH) else "关", len(pending_sends)))
                last_beat = now

            line = f.readline()
            if not line:
                try:
                    if not os.path.exists(LOG_PATH) or os.path.getsize(LOG_PATH) < f.tell():
                        f.close()
                        f = open_at_end()
                except Exception:
                    pass

            if line:
                if "Voice session started" in line and "LAlt" in line:
                    # 新会话开始：清空未发的补发队列，避免把上一句发到这一句里
                    if pending_sends:
                        log_state("检测到新会话，清空 %d 个待发 Enter" % len(pending_sends))
                        pending_sends = []
                    session_active = True
                    session_start = now
                    session_trae, proc = is_trae()
                    if session_trae:
                        time.sleep(0.3)
                        brought, how = bring_trae_to_front()
                        r = send_alt_v()
                        log_state("Trae 会话开始 | 进程=%s | 切前台=%s(%s) | Alt+V 返回=%s"
                                  % (proc, brought, how, r))
                    else:
                        log_state("WorkBuddy 会话开始 | 前台=%s" % proc)

                elif "Voice session ended" in line and "LAlt" in line:
                    key = line.strip()
                    if key == last_ended_key:
                        continue
                    last_ended_key = key
                    if not session_active:
                        # 脚本启动时RB日志正好有结束行，忽略孤立结束事件
                        log_state("忽略孤立会话结束事件")
                        continue
                    session_active = False
                    hold = now - session_start

                    if not os.path.exists(FLAG_PATH):
                        log_state("开关关闭，跳过发送 | 按住%.1fs" % hold)
                        continue

                    if session_trae:
                        brought, how = bring_trae_to_front()
                        r = send_alt_v()   # 停止录音
                        wait = min(max(WAIT_BASE + hold * WAIT_FACTOR, WAIT_MIN), WAIT_MAX)
                        log_state("Trae 会话结束 | 按住%.1fs | 自适应等待%.1fs | 切前台=%s(%s) | 停止Alt+V=%s"
                                  % (hold, wait, brought, how, r))
                        # 排入幂等补发队列：wait, wait+gap, wait+2*gap
                        for i in range(RETRY_TIMES):
                            pending_sends.append({
                                "due": now + wait + i * RETRY_GAP,
                                "tag": "Trae 第%d/%d次" % (i + 1, RETRY_TIMES),
                            })
                    else:
                        log_state("WorkBuddy 会话结束 | 按住%.1fs | %.1fs 后发送" % (hold, DELAY_WB))
                        pending_sends.append({"due": now + DELAY_WB, "tag": "WorkBuddy"})

            # 处理到点的发送（非阻塞）
            if pending_sends:
                due_now = [p for p in pending_sends if now >= p["due"]]
                for p in due_now:
                    if not os.path.exists(FLAG_PATH):
                        log_state("待发期间开关被关闭，清空队列")
                        pending_sends = []
                        break
                    if "Trae" in p["tag"]:
                        brought, how = bring_trae_to_front()
                        log_state("补发 %s | 切前台=%s(%s) | 前台窗口=%s"
                                  % (p["tag"], brought, how, foreground_title()))
                    sent = send_enter()
                    log_state("已发送 Enter [%s] | 前台窗口=%s | SendInput返回=%s"
                              % (p["tag"], foreground_title(), sent))
                    pending_sends.remove(p)

            time.sleep(0.1)

        except Exception as e:
            log_state("异常（已忽略继续）: %s" % e)
            try:
                log_state(traceback.format_exc()[-400:])
            except Exception:
                pass
            time.sleep(0.5)

if __name__ == "__main__":
    main()
