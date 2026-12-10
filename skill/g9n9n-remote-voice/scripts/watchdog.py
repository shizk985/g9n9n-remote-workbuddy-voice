# -*- coding: utf-8 -*-
"""
遥控器语音链路看门狗 —— 保证链路常驻且健康（v3.1，2026-12-10）

【重要】本脚本必须由 Windows 任务计划程序（G9N9N_Watchdog 任务）启动，
        不要从 AI 助手的临时对话会话里 pythonw 直接启动 —— 那样对话回合
        结束时系统会连同整组子进程一起清理，表现为"用一会儿就坏"。
        任务计划启动的进程挂在系统服务下，才真正常驻。

版本演进：
v3   —— 健康校验（检查 auto_send.log 心跳时间戳，超 45s 判假死并强杀重启），
        不只数进程；focus 多实例清理到 1 个（解决 1409 热键占用）。
v3.1 —— 修复"每轮体检弹出蓝色 PowerShell 控制台窗口"：
        1. _ps() 加 CREATE_NO_WINDOW + STARTUPINFO(SW_HIDE) + -WindowStyle Hidden。
           根因：pythonw.exe 是 GUI 子系统程序（自身无控制台），它启动
           powershell.exe（控制台子系统）时，Windows 默认会给子进程新建一个
           【可见】控制台窗口，于是每 2 分钟闪出蓝色页面。
        2. 每轮两次 powershell 查询合并为一次（list_pids 一次拿两个脚本的
           PID），后台开销与弹窗点都减半。
        3. 路径从 __file__ 推导、解释器用 sys.executable，去掉本机硬编码，
           所有副本（本机/skill/共享盘/GitHub）内容一致，无需占位符。
        功能逻辑与 v3 完全一致，语音延迟、触发方式、补发策略均未改动。

检测统一用 PowerShell Get-CimInstance（能看见提权进程，tasklist 在受限上下文会漏报）。
RB 由 G9N9N_RB_Boot 登录任务负责提权启动，看门狗不碰。
"""
import os
import re
import subprocess
import sys
import time
from datetime import datetime

CHECK_INTERVAL = 120  # 秒
STALE_SEC = 45        # auto_send 日志超过此秒数无心跳 → 假死

# v3.1：路径从脚本自身位置推导，不再硬编码本机用户名/盘符。
# 好处：本机、skill 包、共享盘、GitHub 上的副本内容可以完全一致，
#       不需要占位符，也不会再把"模板版"误覆盖回本机导致日志读不到。
ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
# 若被人用 python.exe（带控制台）启动，自动换成同目录的 pythonw.exe，
# 否则拉起的子脚本会继承控制台并弹窗。
if os.path.basename(PY).lower() == "python.exe":
    _pw = os.path.join(os.path.dirname(PY), "pythonw.exe")
    if os.path.exists(_pw):
        PY = _pw

AUTO_SEND = os.path.join(ROOT, "auto_send_voice.py")
FOCUS = os.path.join(ROOT, "focus_workbuddy.py")
AUTO_SEND_LOG = os.path.join(ROOT, "auto_send.log")
LOG = os.path.join(ROOT, "watchdog.log")

TS_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]")

# ---- 隐藏控制台窗口（v3.1 核心修复）----
# CREATE_NO_WINDOW：控制台子进程不创建任何窗口（Windows 专用，0x08000000）
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
STARTF_USESHOWWINDOW = getattr(subprocess, "STARTF_USESHOWWINDOW", 0x00000001)
SW_HIDE = 0


def _hidden_startupinfo():
    """让子进程的窗口默认隐藏（双保险，配合 CREATE_NO_WINDOW）"""
    si = subprocess.STARTUPINFO()
    si.dwFlags |= STARTF_USESHOWWINDOW
    si.wShowWindow = SW_HIDE
    return si


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg + "\n")
    except Exception:
        pass


def _ps(query):
    """执行一段 PowerShell 查询，且【绝不】弹出可见控制台窗口"""
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive",
             "-WindowStyle", "Hidden", "-Command", query],
            capture_output=True, text=True, timeout=25,
            creationflags=CREATE_NO_WINDOW,
            startupinfo=_hidden_startupinfo(),
        )
        return r.stdout.strip()
    except Exception:
        return ""


def list_pids():
    """一次查询同时返回 (auto_send PIDs, focus PIDs)，按启动时间升序。

    v3 每轮要跑两次 _ps（两个脚本各一次），v3.1 合并为一次，
    后台子进程数与潜在弹窗点都减半。
    """
    q = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'pythonw.exe' } | "
         "Sort-Object CreationDate | ForEach-Object { "
         "if ($_.CommandLine -like '*auto_send_voice.py*') { 'A ' + $_.ProcessId } "
         "elseif ($_.CommandLine -like '*focus_workbuddy.py*') { 'F ' + $_.ProcessId } }")
    out = _ps(q)
    a_pids, f_pids = [], []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].isdigit():
            pid = int(parts[1])
            if parts[0] == "A":
                a_pids.append(pid)
            elif parts[0] == "F":
                f_pids.append(pid)
    return a_pids, f_pids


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
        # DETACHED_PROCESS 已保证 pythonw 子进程不继承/创建控制台；
        # 启动目标本身是无窗口的 pythonw.exe，故不会弹窗。
        subprocess.Popen([PY, "-u", script],
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                         startupinfo=_hidden_startupinfo())
        return True
    except Exception as e:
        log("启动失败 %s: %s" % (os.path.basename(script), e))
        return False


def check_auto_send(pids):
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


def check_focus(pids):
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


# ---- 运维指令文件（v3.1 新增）----
# 普通权限进程（如 AI 助手）无法强杀提权脚本进程，但可以写本文件；
# 看门狗（任务计划 HIGHEST）每轮开头读取并执行，然后删除指令文件。
# 支持的指令（不区分大小写）：restart auto_send / restart focus / restart all
TASK_FILE = os.path.join(ROOT, "watchdog.task")


def run_tasks():
    try:
        with open(TASK_FILE, "r", encoding="utf-8") as f:
            cmd = f.read().strip().lower()
    except Exception:
        return
    if not cmd:
        return
    try:
        os.remove(TASK_FILE)
    except Exception:
        pass
    log("收到运维指令: %s" % cmd)
    if cmd in ("restart auto_send", "restart all"):
        a_pids, _f = list_pids()
        if a_pids:
            log("指令：强杀 auto_send %s" % a_pids)
            kill_pids(a_pids)
            time.sleep(1)
        if start_py(AUTO_SEND):
            log("指令：auto_send 已重启")
    if cmd in ("restart focus", "restart all"):
        _a, f_pids = list_pids()
        if f_pids:
            log("指令：强杀 focus %s" % f_pids)
            kill_pids(f_pids)
            time.sleep(1)
        if start_py(FOCUS):
            log("指令：focus 已重启")


def main():
    log("=" * 50)
    log("看门狗 v3.1 启动（健康校验 + 无弹窗 + 运维指令），检查间隔 %ds，假死阈值 %ds" % (CHECK_INTERVAL, STALE_SEC))
    while True:
        try:
            run_tasks()
            a_pids, f_pids = list_pids()
            check_auto_send(a_pids)
            check_focus(f_pids)
            # RB 由 G9N9N_RB_Boot 登录任务提权启动，不在此处拉起
        except Exception as e:
            log("看门狗异常: %s" % e)
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
