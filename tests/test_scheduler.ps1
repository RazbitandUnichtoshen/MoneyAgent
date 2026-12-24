$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$helperPath = Join-Path $projectRoot "scripts\scheduler_helpers.ps1"
$installerPath = Join-Path $projectRoot "scripts\install_hourly_task.ps1"

# Parse both production scripts with the Windows PowerShell parser.
foreach ($path in @($helperPath, $installerPath)) {
    $tokens = $null
    $errors = $null
    [System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$errors) | Out-Null
    if ($errors.Count -gt 0) {
        throw "Синтаксическая ошибка в $path : $($errors[0].Message)"
    }
}

. $helperPath
$taskName = "MoneyAgent-Scheduler-Test-$PID"
$action = New-ScheduledTaskAction -Execute (Join-Path $env:SystemRoot "System32\cmd.exe") -Argument "/c exit 0"

try {
    $trigger = New-MoneyAgentHourlyTrigger
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Force | Out-Null

    if (-not (Test-MoneyAgentHourlyTask -TaskName $taskName)) {
        throw "Проверка почасового триггера завершилась неудачно."
    }

    $installer = Get-Content -Raw -Path $installerPath
    if ($installer -notmatch 'scheduler_helpers\.ps1' -or
        $installer -notmatch 'New-MoneyAgentHourlyTrigger' -or
        $installer -match 'New-ScheduledTaskTrigger\s+-Daily') {
        throw "Установщик не использует проверенный почасовой триггер."
    }

    Write-Host "[OK] PowerShell syntax"
    Write-Host "[OK] Task Scheduler stores PT1H repetition"
    Write-Host "[OK] Repetition is indefinite (Duration omitted)"
    Write-Host "[OK] Installer uses the tested helper"
}
finally {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
}
