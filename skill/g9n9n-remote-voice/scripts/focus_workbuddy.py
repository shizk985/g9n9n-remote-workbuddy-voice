# -*- coding: utf-8 -*-
"""
监听全局热键 Ctrl+Alt+Q，把已运行的 WorkBuddy 主窗口切到前台。
用于替代 Remote Buddy 的 OpenWorkBuddy 动作（该动作走进程启动/Explorer 代启动，
慢且在某些 UAC 配置下会失败弹窗）；发热键切已有窗口是毫秒级，体验丝滑。

改进版（相对台式机 focus_workbuddy.py）：
- 去掉 psutil 依赖，改用纯 ctypes QueryFullProcessImageNameW 读进程名。
- 严格按进程名 workbuddy-app.exe 匹配，禁用标题模糊匹配
  （否则标题含 "WorkBuddyShare" 的资源管理器窗口会被误切）。
- 优先选标题精确等于 WorkBuddy 的主窗口。
- SetForegroundWindow 失败时用 AttachThreadInput 兜底。

配合：RB 配置 Power/SingleClick = CustomShortcut / Shortcut=Ctrl+Alt+Q
启动：双击桌面「启动-切窗口热键.cmd」，或开机计划任务 G9N9N_FocusWorkBuddy_Autostart
"""
import ctypes
import ctypes.wintypes as w
import time
import os

user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

# 热键 Ctrl+Alt+Q
MOD_CONTROL = 0x0002
MOD_ALT = 0x0001
MOD_NOREPEAT = 0x4000
HOTKEY_ID = 1
VK_Q = 0x51

SW_RESTORE = 9
WM_HOTKEY = 0x0312
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

TARGET_PROC = 'workbuddy-app.exe'
# 修改为目标的机器实际路径
LOG_PATH = r'D:\WorkBuddyOutput\RemoteBuddy\focus_workbuddy.log'

MSG = w.MSG()
WNDENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
found = []


def log(msg):
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write('[%s] %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg))
    except Exception:
        pass


def proc_name_of_pid(pid):
    """纯 ctypes 读进程名，不依赖 psutil"""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ''
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = w.DWORD(512)
        ok = kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
        if ok:
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(h)
    return ''


def enum_windows_callback(hwnd, lparam):
    if not user32.IsWindowVisible(hwnd):
        return True
    length = user32.GetWindowTextLengthW(hwnd)
    if length == 0:
        return True
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    title = buf.value
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    proc = proc_name_of_pid(pid.value)
    # 严格按进程名匹配，禁止标题模糊匹配
    if proc == TARGET_PROC:
        found.append((hwnd, title, proc))
    return True


def bring_to_front(hwnd):
    """把窗口切到前台，失败时用 AttachThreadInput 兜底"""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    fg = user32.GetForegroundWindow()
    if fg == hwnd:
        return True
    # 兜底：附加到前台线程输入队列后再切
    fg_thread = user32.GetWindowThreadProcessId(fg, None)
    cur_thread = kernel32.GetCurrentThreadId()
    attached = False
    if fg_thread and fg_thread != cur_thread:
        attached = user32.AttachThreadInput(cur_thread, fg_thread, True)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    if attached:
        user32.AttachThreadInput(cur_thread, fg_thread, False)
    fg = user32.GetForegroundWindow()
    return fg == hwnd


def focus_workbuddy():
    global found
    found = []
    cb = WNDENUMPROC(enum_windows_callback)
    user32.EnumWindows(cb, 0)
    if not found:
        log('未找到 WorkBuddy 窗口（%s）' % TARGET_PROC)
        return False
    # 有标题的候选优先；标题精确为 WorkBuddy 的主窗口最优先
    candidates = [x for x in found if x[1]] or found
    hwnd, title, proc = candidates[0]
    for h, t, p in candidates:
        if t.strip().lower() == 'workbuddy':
            hwnd, title, proc = h, t, p
            break
    ok = bring_to_front(hwnd)
    fg = user32.GetForegroundWindow()
    fg_len = user32.GetWindowTextLengthW(fg)
    fg_buf = ctypes.create_unicode_buffer(fg_len + 1)
    user32.GetWindowTextW(fg, fg_buf, fg_len + 1)
    log('已切到 WorkBuddy: %s (proc=%s) | 前台=%s | 成功=%s' % (
        title, proc, fg_buf.value, '是' if ok else '否'))
    return ok


def main():
    log('focus_workbuddy 启动，热键 Ctrl+Alt+Q（纯 ctypes，无 psutil）')
    if not user32.RegisterHotKey(None, HOTKEY_ID,
                                 MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_Q):
        log('注册热键失败: %d（可能 Ctrl+Alt+Q 被占用）' % ctypes.get_last_error())
        return
    try:
        while True:
            r = user32.GetMessageW(ctypes.byref(MSG), None, 0, 0)
            if r == -1:
                break
            if MSG.message == WM_HOTKEY and MSG.wParam == HOTKEY_ID:
                focus_workbuddy()
            user32.TranslateMessage(ctypes.byref(MSG))
            user32.DispatchMessageW(ctypes.byref(MSG))
    finally:
        user32.UnregisterHotKey(None, HOTKEY_ID)


if __name__ == '__main__':
    main()
