# -*- coding: utf-8 -*-
"""
语音键松开后自动发送 Enter（v6：Trae 4s 延迟 + 发送前后两次切回前台，避免焦点跑偏）。
原理：tail Remote Buddy 日志的 "Voice session started/ended" 行。

- WorkBuddy 模式（默认）：松开语音键延迟 DELAY 秒后发一次 Enter。
- Trae 模式（前台进程名含 Trae 时自动启用）：
    按下语音键 -> 发 Alt+V 开始录音
    松开语音键 -> 切回 Trae -> 发 Alt+V 停止录音
    -> 等 4s 转写 -> 再切回 Trae -> 发 Enter 发送
- 全局互斥量（Local 命名空间）：保证只有一个实例。
- 时间戳去重：3 秒内只发一次。
- 开关文件 FLAG_PATH 存在才发送。
- 心跳日志每 10 秒一次。
"""
import ctypes
import os
import time
import traceback
from ctypes import wintypes

# ===== 部署到新机器时，按实际情况修改下面 4 个路径 =====
# LOG_PATH: 换成目标机器的用户名；其余 3 个换成脚本所在目录
LOG_PATH = r"C:\Users\<用户名>\AppData\Roaming\RemoteBuddy\logs\app.log"
FLAG_PATH = r"D:\WorkBuddyOutput\RemoteBuddy\auto_send.enable"
STATE_PATH = r"D:\WorkBuddyOutput\RemoteBuddy\auto_send.log"
LAST_SEND_PATH = r"D:\WorkBuddyOutput\RemoteBuddy\last_send.time"
DELAY = 1.5          # WorkBuddy：松开后等待文字上屏
DELAY_TRAE = 4.0     # Trae：停止录音后等待转写文字上屏（Trae卡时需4s，2.5s实测发早了）
HEARTBEAT = 10
DEDUP_WINDOW = 3.0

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
        h = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFO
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

def bring_trae_to_front():
    """枚举窗口找到 Trae 主窗口并切到前台，返回是否成功"""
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
                    found.append(hwnd)
            kernel32.CloseHandle(h)
        return True
    try:
        user32.EnumWindows(WNDENUMPROC(cb), 0)
    except Exception:
        return False
    if not found:
        return False
    hwnd = found[0]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    return user32.GetForegroundWindow() == hwnd

def send_key(vk, up=False):
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki.wVk = vk
    inp.union.ki.dwFlags = KEYEVENTF_KEYUP if up else 0
    return user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

def send_enter():
    return (send_key(VK_RETURN, False), send_key(VK_RETURN, True))

def send_alt_v():
    """点击 Alt+V（Trae 语音转录开关）"""
    r1 = send_key(VK_MENU, False)
    time.sleep(0.04)
    r2 = send_key(VK_V, False)
    time.sleep(0.04)
    r3 = send_key(VK_V, True)
    time.sleep(0.04)
    r4 = send_key(VK_MENU, True)
    return (r1, r2, r3, r4)

def log_state(msg):
    try:
        with open(STATE_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg + "\n")
    except Exception:
        pass

def can_send_now():
    try:
        now = time.time()
        try:
            last = float(open(LAST_SEND_PATH, encoding="utf-8").read().strip())
        except Exception:
            last = 0.0
        if now - last < DEDUP_WINDOW:
            return False
        with open(LAST_SEND_PATH, "w", encoding="utf-8") as f:
            f.write(str(now))
        return True
    except Exception:
        return True

def open_at_end():
    f = open(LOG_PATH, "r", encoding="utf-8", errors="replace")
    f.seek(0, os.SEEK_END)
    return f

def main():
    kernel32.CreateMutexW(None, False, "Local\\WorkBuddyAutoSendVoice_v5")
    err = ctypes.get_last_error()
    if err == 183:
        log_state("已有 v5 实例在运行，本实例退出")
        return

    log_state("auto-send 启动 v6（WorkBuddy+Trae 双模式，发送前切回前台），延迟 %.1fs/%.1fs" % (DELAY, DELAY_TRAE))
    try:
        f = open_at_end()
    except Exception as e:
        log_state("无法打开日志: %s" % e)
        return

    last_beat = time.time()
    trae_active = False   # 本次语音会话是否处于 Trae 模式
    while True:
        try:
            if time.time() - last_beat >= HEARTBEAT:
                log_state("心跳：运行中，开关=%s" % ("开" if os.path.exists(FLAG_PATH) else "关"))
                last_beat = time.time()

            line = f.readline()
            if not line:
                try:
                    if not os.path.exists(LOG_PATH) or os.path.getsize(LOG_PATH) < f.tell():
                        f.close()
                        f = open_at_end()
                except Exception:
                    pass
                time.sleep(0.2)
                continue

            if "Voice session started" in line and "LAlt" in line:
                trae_active, proc = is_trae()
                if trae_active:
                    time.sleep(0.3)
                    r = send_alt_v()
                    log_state("Trae 模式：按下语音键，已发 Alt+V 开始录音 | 进程=%s | 返回=%s" % (proc, r))
                else:
                    log_state("WorkBuddy 模式：前台=%s" % proc)

            if "Voice session ended" in line and "LAlt" in line:
                if not os.path.exists(FLAG_PATH):
                    log_state("开关关闭，跳过发送")
                    trae_active = False
                    continue
                if trae_active:
                    time.sleep(0.3)
                    # 发送前把 Trae 切回前台，避免焦点跑偏导致 Alt+V/Enter 发错窗口
                    brought = bring_trae_to_front()
                    r = send_alt_v()
                    log_state("Trae 模式：松开语音键，已发 Alt+V 停止录音 | 切回Trae=%s | 返回=%s" % (brought, r))
                    trae_active = False
                    time.sleep(DELAY_TRAE)
                    # 等待转写期间焦点可能又跑偏，发 Enter 前再切一次
                    brought2 = bring_trae_to_front()
                    log_state("Trae 模式：发 Enter 前二次确认前台 | 切回Trae=%s | 前台=%s" % (brought2, foreground_title()))
                else:
                    time.sleep(DELAY)
                if not os.path.exists(FLAG_PATH):
                    log_state("延迟内开关被关闭，跳过发送")
                    continue
                if not can_send_now():
                    log_state("去重：3秒内已发过，跳过")
                    continue
                title = foreground_title()
                sent = send_enter()
                log_state("已发送 Enter | 前台窗口=%s | SendInput返回=%s" % (title, sent))
        except Exception as e:
            log_state("异常（已忽略继续）: %s" % e)
            try:
                log_state(traceback.format_exc()[-400:])
            except Exception:
                pass
            time.sleep(0.5)

if __name__ == "__main__":
    main()
