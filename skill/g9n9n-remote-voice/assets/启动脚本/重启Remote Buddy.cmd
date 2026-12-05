@echo off
REM 改了 config.json 后双击此脚本，提权重启 Remote Buddy 加载新配置
REM 路径按目标机器实际修改（会弹 UAC，点是）
powershell.exe -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','D:\WorkBuddyOutput\RemoteBuddy\restart-rb.ps1'"
exit
