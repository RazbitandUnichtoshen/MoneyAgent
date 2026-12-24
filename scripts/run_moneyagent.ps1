$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$MainScript = Join-Path $ProjectRoot "main.py"
$Executable = Join-Path $ProjectRoot "MoneyAgent.exe"
$LogDir = Join-Path $ProjectRoot "logs"
$LogPath = Join-Path $LogDir "moneyagent.log"
if (-not (Test-Path $MainScript) -and -not (Test-Path $Executable)) {
    throw "Не найден main.py или MoneyAgent.exe в $ProjectRoot"
}
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

if (Test-Path $LogPath) {
    $existing = Get-Item $LogPath
    if ($existing.Length -ge 5MB) {
        $archive = Join-Path $LogDir ("moneyagent-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")
        Move-Item -Path $LogPath -Destination $archive
    }
}

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (Test-Path $Executable) {
    $PythonExe = $Executable
    $PythonArgs = @("--cli", "run")
} elseif (Test-Path $VenvPython) {
    $PythonExe = $VenvPython
    $PythonArgs = @($MainScript, "run")
} else {
    $PythonCommand = Get-Command py -ErrorAction SilentlyContinue
    if ($PythonCommand) {
        $PythonExe = $PythonCommand.Source
        $PythonArgs = @("-3", $MainScript, "run")
    } else {
        $PythonCommand = Get-Command python -ErrorAction Stop
        $PythonExe = $PythonCommand.Source
        $PythonArgs = @($MainScript, "run")
    }
}

Add-Content -Path $LogPath -Value ("===== START " + (Get-Date -Format o) + " =====")
try {
    & $PythonExe @PythonArgs *>> $LogPath
    $ExitCode = $LASTEXITCODE
    if ($null -eq $ExitCode) { $ExitCode = 0 }
    Add-Content -Path $LogPath -Value ("===== END " + (Get-Date -Format o) + " | exit=" + $ExitCode + " =====")
    exit $ExitCode
} catch {
    Add-Content -Path $LogPath -Value ("===== ERROR " + (Get-Date -Format o) + " | " + $_.Exception.Message + " =====")
    exit 1
}
