$ErrorActionPreference = 'Stop'
# 路径按目标机器实际修改
$procs = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'RemoteBuddy.App*' }
foreach ($p in $procs) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 2
Start-Process -FilePath 'D:\WorkBuddyOutput\RemoteBuddy\RemoteBuddy_app\RemoteBuddy.App.exe'
