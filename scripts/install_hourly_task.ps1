$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$RunnerScript = Join-Path $PSScriptRoot "run_moneyagent.ps1"
if (-not (Test-Path $RunnerScript)) { throw "run_moneyagent.ps1 не найден: $RunnerScript" }

$PowerShellExe = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$RunnerArgument = '-NoProfile -ExecutionPolicy Bypass -File "' + $RunnerScript + '"'
$Action = New-ScheduledTaskAction -Execute $PowerShellExe -Argument $RunnerArgument -WorkingDirectory $ProjectRoot

# Use the cmdlet's -Once parameter set, which explicitly supports repetition.
# The helper omits duration so Task Scheduler repeats indefinitely.
. (Join-Path $PSScriptRoot "scheduler_helpers.ps1")
$Trigger = New-MoneyAgentHourlyTrigger

$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 20) -MultipleInstances IgnoreNew -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$Principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName "MoneyAgent Hourly" -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal -Description "Runs local MoneyAgent hourly; output is written to logs/moneyagent.log." -Force | Out-Null

if (-not (Test-MoneyAgentHourlyTask -TaskName "MoneyAgent Hourly")) {
    throw "Задача зарегистрирована, но проверка почасового расписания не пройдена."
}
Write-Host "Задача MoneyAgent Hourly создана и проверена: запуск каждый час."
Write-Host "Проверить: Get-ScheduledTask -TaskName 'MoneyAgent Hourly'"
Write-Host "Журнал: $ProjectRoot\logs\moneyagent.log"
