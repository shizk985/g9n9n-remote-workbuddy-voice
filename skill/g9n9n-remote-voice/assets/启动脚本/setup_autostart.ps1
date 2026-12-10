$ErrorActionPreference = 'Stop'
$logFile = 'D:\WorkBuddyOutput\RemoteBuddy\setup_autostart.log'
Start-Transcript -Path $logFile -Force | Out-Null

try {
    $py = 'C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\pythonw.exe'
    $root = 'D:\WorkBuddyOutput\RemoteBuddy'
    $watchdog = $root + '\watchdog.py'
    $rb = $root + '\RemoteBuddy_app\RemoteBuddy.App.exe'

    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    Write-Output ("IsAdmin=" + $isAdmin)

    # --- Task 1: watchdog at logon, highest privilege (skip if already correct) ---
    $wd = Get-ScheduledTask -TaskName 'G9N9N_Watchdog' -ErrorAction SilentlyContinue
    $wdOk = $false
    if ($wd) {
        $trg = ($wd.Triggers | ForEach-Object { $_.CimClass.CimClassName }) -join ','
        if ($trg -like '*Logon*' -and $wd.Principal.RunLevel -eq 'Highest') { $wdOk = $true }
    }
    if ($wdOk) {
        Write-Output 'G9N9N_Watchdog already correct (LogonTrigger/HIGHEST), skip'
    } else {
        if ($wd) { Unregister-ScheduledTask -TaskName 'G9N9N_Watchdog' -Confirm:$false }
        $a1 = New-ScheduledTaskAction -Execute $py -Argument ('-u "' + $watchdog + '"')
        $t1 = New-ScheduledTaskTrigger -AtLogOn
        $s1 = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Days 3650) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
        Register-ScheduledTask -TaskName 'G9N9N_Watchdog' -Action $a1 -Trigger $t1 -Settings $s1 -RunLevel Highest -Description 'G9N9N remote voice chain watchdog v3' | Out-Null
        Write-Output 'Registered G9N9N_Watchdog (HIGHEST, AtLogOn)'
    }

    # --- Task 2: RB elevated launcher at logon (fix the wrong 2027 trigger) ---
    $rbTask = Get-ScheduledTask -TaskName 'G9N9N_RB_Boot' -ErrorAction SilentlyContinue
    $rbOk = $false
    if ($rbTask) {
        $trg2 = ($rbTask.Triggers | ForEach-Object { $_.CimClass.CimClassName }) -join ','
        if ($trg2 -like '*Logon*') { $rbOk = $true }
    }
    if ($rbOk) {
        Write-Output 'G9N9N_RB_Boot already correct (LogonTrigger), skip'
    } else {
        if ($rbTask) { Unregister-ScheduledTask -TaskName 'G9N9N_RB_Boot' -Confirm:$false }
        $a2 = New-ScheduledTaskAction -Execute $rb
        $t2 = New-ScheduledTaskTrigger -AtLogOn
        $s2 = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Days 3650)
        Register-ScheduledTask -TaskName 'G9N9N_RB_Boot' -Action $a2 -Trigger $t2 -Settings $s2 -RunLevel Highest -Description 'G9N9N Remote Buddy elevated launcher at logon' | Out-Null
        Write-Output 'Fixed G9N9N_RB_Boot -> HIGHEST, AtLogOn'
    }

    Write-Output '--- verify ---'
    Get-ScheduledTask -TaskName 'G9N9N_Watchdog','G9N9N_RB_Boot' | ForEach-Object {
        $info = $_ | Get-ScheduledTaskInfo
        $trg = ($_.Triggers | ForEach-Object { $_.CimClass.CimClassName }) -join ','
        Write-Output ("Task=" + $_.TaskName + " State=" + $_.State + " Trigger=" + $trg + " RunLevel=" + $_.Principal.RunLevel)
    }
    Write-Output 'RESULT=OK'
} catch {
    Write-Output ('RESULT=FAIL ' + $_.Exception.Message)
} finally {
    Stop-Transcript | Out-Null
}
