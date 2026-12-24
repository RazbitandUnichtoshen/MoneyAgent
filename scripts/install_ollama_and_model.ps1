$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Model = "qwen2.5:7b"
$Installer = Join-Path $env:TEMP "OllamaSetup-MoneyAgent.exe"
$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\Ollama"
$OllamaExe = Join-Path $InstallDir "ollama.exe"

Write-Output "MoneyAgent: подготовка локальной модели $Model"

$OllamaCommand = Get-Command ollama -ErrorAction SilentlyContinue
if ($OllamaCommand) {
    $Ollama = $OllamaCommand.Source
} elseif (Test-Path $OllamaExe) {
    $Ollama = $OllamaExe
} else {
    $FreeGB = [math]::Floor((Get-PSDrive -Name ([System.IO.Path]::GetPathRoot($env:LOCALAPPDATA).TrimEnd(':\'))).Free / 1GB)
    if ($FreeGB -lt 8) {
        throw "На системном диске меньше 8 ГБ свободного места. Освободи место и повтори."
    }
    Write-Output "Скачиваю официальный установщик Ollama..."
    Invoke-WebRequest -Uri "https://ollama.com/download/OllamaSetup.exe" -OutFile $Installer
    $Signature = Get-AuthenticodeSignature -FilePath $Installer
    if ($Signature.Status -ne "Valid") {
        Remove-Item $Installer -Force -ErrorAction SilentlyContinue
        throw "Подпись установщика Ollama недействительна. Установка отменена."
    }
    Write-Output "Запускаю установщик Ollama..."
    $Process = Start-Process -FilePath $Installer -ArgumentList "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES" -PassThru -Wait
    Remove-Item $Installer -Force -ErrorAction SilentlyContinue
    if ($Process.ExitCode -ne 0) { throw "Установщик Ollama завершился с кодом $($Process.ExitCode)." }
    $OllamaCommand = Get-Command ollama -ErrorAction SilentlyContinue
    if ($OllamaCommand) {
        $Ollama = $OllamaCommand.Source
    } elseif (Test-Path $OllamaExe) {
        $Ollama = $OllamaExe
    } else {
        throw "Ollama установлена, но ollama.exe не найдена. Перезапусти приложение и повтори."
    }
}

$Server = Get-Process -Name "ollama" -ErrorAction SilentlyContinue
if (-not $Server) {
    $GuiExe = Join-Path $InstallDir "ollama app.exe"
    if (Test-Path $GuiExe) { Start-Process -FilePath $GuiExe }
    else { Start-Process -FilePath $Ollama -ArgumentList "serve" -WindowStyle Hidden }
}

Write-Output "Ожидаю запуск локального сервера Ollama..."
$Ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2 | Out-Null
        $Ready = $true
        break
    } catch { Start-Sleep -Seconds 2 }
}
if (-not $Ready) { throw "Сервер Ollama не запустился. Перезагрузи Windows и повтори." }

Write-Output "Загружаю модель $Model (это может занять время)..."
& $Ollama pull $Model
if ($LASTEXITCODE -ne 0) { throw "Не удалось загрузить модель $Model." }
Write-Output "Готово: Ollama установлена, модель $Model загружена."
