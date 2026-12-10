@echo off
chcp 65001 >nul
cd /d "D:\WorkBuddyOutput\RemoteBuddy"

REM 1) Enable auto-send flag
type nul > "D:\WorkBuddyOutput\RemoteBuddy\auto_send.enable"

REM 2) Watchdog via Task Scheduler (managed, survives session exit)
powershell.exe -NoProfile -Command "Start-ScheduledTask -TaskName 'G9N9N_Watchdog'"

REM 3) Restart Remote Buddy with elevation (UAC -> Yes), starts focus hotkey too
powershell.exe -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','D:\WorkBuddyOutput\RemoteBuddy\restart-rb.ps1'"

echo Started. If UAC prompts, click YES. Wait ~5 seconds before using the remote.
echo Logs: D:\WorkBuddyOutput\RemoteBuddy\watchdog.log / auto_send.log
timeout /t 4 >nul
exit
