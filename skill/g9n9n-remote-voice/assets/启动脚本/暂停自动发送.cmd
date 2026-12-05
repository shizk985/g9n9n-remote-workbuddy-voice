@echo off
chcp 65001 >nul
REM 路径按目标机器实际修改
if exist "D:\WorkBuddyOutput\RemoteBuddy\auto_send.enable" (
    del "D:\WorkBuddyOutput\RemoteBuddy\auto_send.enable"
    echo 已关闭自动发送开关。松开语音键后不再自动发 Enter，需手动按 OK。
) else (
    echo 当前自动发送已经是关闭状态。
)
echo.
pause
