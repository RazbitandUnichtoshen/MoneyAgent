$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

# Find a supported Python launcher.
$Launcher = Get-Command py -ErrorAction SilentlyContinue
if ($Launcher) {
    $PythonExe = $Launcher.Source
    $PythonArgs = @("-3")
} else {
    $Launcher = Get-Command python -ErrorAction SilentlyContinue
    if (-not $Launcher) {
        throw "Python 3.10+ не найден. Установи Python с https://www.python.org/downloads/windows/ и повтори запуск."
    }
    $PythonExe = $Launcher.Source
    $PythonArgs = @()
}

$VersionCode = "import sys; print('%d.%d' % sys.version_info[:2]); raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
& $PythonExe @PythonArgs -c $VersionCode
if ($LASTEXITCODE -ne 0) {
    throw "Нужен Python 3.10 или новее."
}

if (-not (Test-Path $VenvPython)) {
    Write-Host "Создаю виртуальное окружение..."
    & $PythonExe @PythonArgs -m venv (Join-Path $ProjectRoot ".venv")
    if ($LASTEXITCODE -ne 0) { throw "Не удалось создать виртуальное окружение." }
}

if (-not (Test-Path (Join-Path $ProjectRoot ".env"))) {
    Copy-Item (Join-Path $ProjectRoot ".env.example") (Join-Path $ProjectRoot ".env")
    Write-Host "Создан .env из шаблона."
}

Push-Location $ProjectRoot
try {
    Write-Host "Проверяю зависимости..."
    & $VenvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Не удалось проверить/установить зависимости." }

    Write-Host "Инициализирую локальную базу..."
    & $VenvPython main.py init
    if ($LASTEXITCODE -ne 0) { throw "Не удалось инициализировать базу." }

    Write-Host "Запускаю модульные тесты..."
    & $VenvPython -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw "Тесты завершились с ошибкой. Установка остановлена." }
}
finally {
    Pop-Location
}

Write-Host ""
Write-Host "Базовая установка завершена."
Write-Host "Следующий шаг: установи Ollama с https://ollama.com/download/windows"
Write-Host "Затем выполни: ollama pull qwen2.5:7b"
Write-Host "Проверка: .\.venv\Scripts\python.exe main.py doctor"
Write-Host "Первый запуск: .\.venv\Scripts\python.exe main.py run"
Write-Host "Почасовой запуск настраивается отдельно: .\scripts\install_hourly_task.ps1"
