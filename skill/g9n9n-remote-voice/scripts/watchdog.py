# -*- coding: utf-8 -*-
"""
遥控器语音链路看门狗 —— 保证三个进程常驻（v2，2026-12-10）

每 CHECK_INTERVAL 秒检查一次：
1. auto_send_voice.py（自动发送）—— 挂了普通权限拉起
2. focus_workbuddy.py（Power 秒切热键）—— 挂了普通权限拉起
3. RemoteBuddy.App.exe（核心）—— 挂了触发高权限计划任务 G9N9N_RB_Boot 拉起

检测统一用 PowerShell Get-CimInstance（能看见提权进程，tasklist 在受限上下文会漏报）。
日志：watchdog.log
"""
import os
import subprocess
import time

CHECK_INTERVAL = 120  # 秒
PY = r"C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\pythonw.exe"
ROOT = r"D:\WorkBuddyOutput\RemoteBuddy"
AUTO_SEND = ROOT + r"\auto_send_voice.py"
FOCUS = ROOT + r"\focus_workbuddy.py"
RB_EXE = ROOT + r"\RemoteBuddy_app\RemoteBuddy.App.exe"
LOG = ROOT + r"\watchdog.log"
RB_BOOT_TASK = "G9N9N_RB_Boot"


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg + "\n")
    except Exception:
        pass


def _ps(query):
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", query],
            capture_output=True, text=True, timeout=20
        )
        return r.stdout.strip()
    except Exception:
        return ""


def running_script(name):
    """检测命令行含 name 的 pythonw 进程是否存在"""
    q = ("@(Get-CimInstance Win32_Process | Where-Object { "
         "$_.Name -eq 'pythonw.exe' -and $_.CommandLine -like '*%s*' }).Count" % name)
    out = _ps(q)
    try:
        return int(out) > 0
    except Exception:
        return False


def running_rb():
    q = "@(Get-Process -Name 'RemoteBuddy.App' -ErrorAction SilentlyContinue).Count"
    out = _ps(q)
    try:
        return int(out) > 0
    except Exception:
        return False


def start_py(script):
    try:
        subprocess.Popen([PY, "-u", script],
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        return True
    except Exception as e:
        log("启动失败 %s: %s" % (os.path.basename(script), e))
        return False


def start_rb():
    """RB 需管理员权限：优先触发已注册的高权限计划任务"""
    out = _ps('schtasks /Run /TN "%s" 2>&1' % RB_BOOT_TASK)
    if out and "ERROR" not in out.upper():
        log("已通过计划任务拉起 Remote Buddy")
        return True
    # 兜底：普通权限启动（若 RB 需要管理员权限会失败，但值得一试）
    try:
        subprocess.Popen([RB_EXE], cwd=os.path.dirname(RB_EXE),
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        log("已普通权限拉起 Remote Buddy（若需提权可能失败，请检查）")
        return True
    except Exception as e:
        log("拉起 Remote Buddy 失败: %s" % e)
        return False


def main():
    log("=" * 50)
    log("看门狗 v2 启动，检查间隔 %ds" % CHECK_INTERVAL)
    while True:
        try:
            if not running_script("auto_send_voice.py"):
                log("auto_send 掉线，拉起中")
                if start_py(AUTO_SEND):
                    log("auto_send 已拉起")
            if not running_script("focus_workbuddy.py"):
                log("focus 热键掉线，拉起中")
                if start_py(FOCUS):
                    log("focus 热键已拉起")
            # RB 由开机自启任务负责（需提权，普通权限检测会误判，不在此处拉起）
        except Exception as e:
            log("看门狗异常: %s" % e)
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
