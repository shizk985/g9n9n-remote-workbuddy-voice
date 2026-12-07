$ErrorActionPreference = 'Continue'
$log = 'D:\WorkBuddyOutput\RemoteBuddy\restart-rb.log'
function L($m) {
    $line = '[' + (Get-Date -Format 'HH:mm:ss') + '] ' + $m
    Add-Content -Path $log -Value $line -Encoding UTF8
}
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
L "=== restart begin | admin=$isAdmin ==="

# 1. kill old Remote Buddy (admin process, needs elevation)
$old = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'RemoteBuddy.App*' }
foreach ($p in $old) {
    L "kill old RB pid=$($p.ProcessId)"
    $r = taskkill /F /PID $p.ProcessId 2>&1
    L "  taskkill rc=$LASTEXITCODE out=$r"
}
Start-Sleep -Seconds 2
$still = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'RemoteBuddy.App*' })
L "RB remaining after kill = $($still.Count)"
if ($still.Count -gt 0) {
    foreach ($p in $still) {
        L "  still alive pid=$($p.ProcessId), retry taskkill"
        taskkill /F /PID $p.ProcessId 2>&1 | ForEach-Object { L "  retry: $_" }
    }
    Start-Sleep -Seconds 2
}
$still2 = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'RemoteBuddy.App*' })
L "RB remaining after retry = $($still2.Count)"

# 2. start focus hotkey script if not running
$py = 'C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\pythonw.exe'
$script = 'D:\WorkBuddyOutput\RemoteBuddy\focus_workbuddy.py'
$fr = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*focus_workbuddy.py*' -and $_.Name -eq 'pythonw.exe' })
if ($fr.Count -eq 0) {
    Start-Process -FilePath $py -ArgumentList $script
    L "focus hotkey script started"
} else {
    L "focus hotkey script already running pid=$($fr[0].ProcessId)"
}

# 3. start new Remote Buddy
Start-Process -FilePath 'D:\WorkBuddyOutput\RemoteBuddy\RemoteBuddy_app\RemoteBuddy.App.exe'
Start-Sleep -Seconds 4
$new = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'RemoteBuddy.App*' })
foreach ($p in $new) {
    L "new RB pid=$($p.ProcessId) start=$($p.CreationDate)"
}
L "=== restart done ==="
