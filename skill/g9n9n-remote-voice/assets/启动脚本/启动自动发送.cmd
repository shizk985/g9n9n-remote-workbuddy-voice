@echo off
chcp 65001 >nul
REM 部署到新机器时，替换下面 3 个路径：
REM   1) auto_send.enable 开关文件路径
REM   2) pythonw.exe 路径（按目标机器 Python 安装位置）
REM   3) auto_send_voice.py 脚本路径
type nul > "D:\WorkBuddyOutput\RemoteBuddy\auto_send.enable"
start "" "C:\Users\<用户名>\AppData\Local\Programs\Python\Python312\pythonw.exe" -u "D:\WorkBuddyOutput\RemoteBuddy\auto_send_voice.py"
exit
