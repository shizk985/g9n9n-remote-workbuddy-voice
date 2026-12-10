@echo off
REM Register autostart tasks with elevation (UAC -> Yes)
powershell.exe -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','D:\WorkBuddyOutput\RemoteBuddy\setup_autostart.ps1'"
echo UAC prompt appeared - click YES. Check D:\WorkBuddyOutput\RemoteBuddy\setup_autostart.log if needed.
timeout /t 3 >nul
exit
