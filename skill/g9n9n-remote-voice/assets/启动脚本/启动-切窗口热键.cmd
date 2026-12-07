@echo off
chcp 65001 >nul
REM Start the global hotkey listener (Ctrl+Alt+Q) that instantly focuses WorkBuddy.
REM Change paths below to the actual pythonw.exe and focus_workbuddy.py locations.
cd /d "D:\WorkBuddyOutput\RemoteBuddy"
start "" "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\pythonw.exe" "D:\WorkBuddyOutput\RemoteBuddy\focus_workbuddy.py"
echo Started hotkey listener. Log: focus_workbuddy.log
timeout /t 2 >nul
