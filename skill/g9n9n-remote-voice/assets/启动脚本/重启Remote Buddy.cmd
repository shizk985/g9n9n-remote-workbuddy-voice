@echo off
chcp 65001 >nul
REM After editing config.json, double-click this to restart Remote Buddy with elevation.
REM Change the path below to the actual path on the target machine (UAC prompt -> Yes).
powershell.exe -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','D:\WorkBuddyOutput\RemoteBuddy\restart-rb.ps1'"
exit
