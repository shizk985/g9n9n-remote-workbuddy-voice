# -*- coding: utf-8 -*-
"""
遥控器语音链路看门狗 —— 保证链路常驻且健康（v3，2026-12-10）

【重要】本脚本必须由 Windows 任务计划程序（G9N9N_Watchdog 任务）启动，
        不要从 AI 助手的临时对话会话里 pythonw 直接启动 —— 那样对话回合
        结束时系统会连同整组子进程一起清理，表现为"用一会儿就坏"。
        任务计划启动的进程挂在系统服务下，才真正常驻。

v3 相比 v2.1 的改进（健康校验，不只数进程）：
1. auto_send：检查 auto_send.log 最后心跳时间，超过 STALE_SEC 没更新即判定
   假死，强杀所有实例后重启（进程在但不干活也能自愈）。
2. focus：日志非周期心跳，改为检测实例数 >1 时清理多余的（解决 1409
   热键占用），并保留最早的实例。
3. 心跳日志写入 watchdog.log，便于外部确认看门狗本身活着。

检测统一用 PowerShell Get-CimInstance（能看见提权进程，tasklist 在受限上下文会漏报）。
RB 由 G9N9N_RB_Boot 登录任务负责提权启动，看门狗不碰。
"""
import os
import re
import subprocess
import time
from datetime import datetime

CHECK_INTERVAL = 120  # 秒
STALE_SEC = 45        # auto_send 日志超过此秒数无心跳 → 假死
PY = r"C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\pythonw.exe"
ROOT = r"D:\WorkBuddyOutput\RemoteBuddy"
AUTO_SEND = ROOT + r"\auto_send_voice.py"
FOCUS = ROOT + r"\focus_workbuddy.py"
AUTO_SEND_LOG = ROOT + r"\auto_send.log"
LOG = ROOT + r"\watchdog.log"

TS_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]")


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
            capture_output=True, text=True, timeout=25
        )
        return r.stdout.strip()
    except Exception:
        return ""


def list_py_pids(script_name):
    """返回命令行含 script_name 的 pythonw 进程 PID 列表（按启动时间升序）"""
    q = ("Get-CimInstance Win32_Process | Where-Object { "
         "$_.Name -eq 'pythonw.exe' -and $_.CommandLine -like '*%s*' } | "
         "Sort-Object CreationDate | ForEach-Object { $_.ProcessId }" % script_name)
    out = _ps(q)
    pids = []
    for line in out.splitlines():
        line = line.strip()
        if line.isdigit():
            pids.append(int(line))
    return pids


def log_age_sec(path):
    """日志文件最后一条时间戳距现在的秒数；读不到返回 None"""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            last_ts = None
            for line in f:
                m = TS_RE.match(line)
                if m:
                    last_ts = m.group(1)
        if not last_ts:
            return None
        t = datetime.strptime(last_ts, "%Y-%m-%d %H:%M:%S")
        return (datetime.now() - t).total_seconds()
    except Exception:
        return None


def kill_pids(pids):
    if not pids:
        return
    idlist = ",".join(str(p) for p in pids)
    _ps("Stop-Process -Id %s -Force -ErrorAction SilentlyContinue" % idlist)


def start_py(script):
    try:
        subprocess.Popen([PY, "-u", script],
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        return True
    except Exception as e:
        log("启动失败 %s: %s" % (os.path.basename(script), e))
        return False


def check_auto_send():
    pids = list_py_pids("auto_send_voice.py")
    if not pids:
        log("auto_send 掉线，拉起中")
        if start_py(AUTO_SEND):
            log("auto_send 已拉起")
        return
    # 多实例：保留最早一个，杀其余
    if len(pids) > 1:
        log("auto_send 多实例(%d)，清理到 1 个" % len(pids))
        kill_pids(pids[1:])
    # 健康校验：日志心跳是否新鲜
    age = log_age_sec(AUTO_SEND_LOG)
    if age is None:
        log("auto_send 日志无法读取时间戳，跳过健康校验（进程数=%d）" % len(pids))
        return
    if age > STALE_SEC:
        log("auto_send 假死！日志已 %.0fs 无心跳（阈值%ds），强杀重启" % (age, STALE_SEC))
        kill_pids(pids)
        time.sleep(1)
        if start_py(AUTO_SEND):
            log("auto_send 重启完成")
    else:
        log("auto_send 健康（心跳 %.0fs 前，进程 %d）" % (age, len(pids)))


def check_focus():
    pids = list_py_pids("focus_workbuddy.py")
    if not pids:
        log("focus 热键掉线，拉起中")
        if start_py(FOCUS):
            log("focus 热键已拉起")
        return
    if len(pids) > 1:
        log("focus 多实例(%d) → 清理到 1 个（解决 1409 热键占用）" % len(pids))
        kill_pids(pids[1:])
    else:
        log("focus 健康（进程 1）")


def main():
    log("=" * 50)
    log("看门狗 v3 启动（健康校验版），检查间隔 %ds，假死阈值 %ds" % (CHECK_INTERVAL, STALE_SEC))
    while True:
        try:
            check_auto_send()
            check_focus()
            # RB 由 G9N9N_RB_Boot 登录任务提权启动，不在此处拉起
        except Exception as e:
            log("看门狗异常: %s" % e)
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
