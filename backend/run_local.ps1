param(
    [ValidateSet("postgres", "sqlite")]
    [string]$Storage,

    [ValidateRange(1, 65535)]
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

# Корень репозитория: папка на уровень выше backend
$projectRoot = Split-Path -Parent $PSScriptRoot

# Добавляем корень проекта и backend в пути поиска Python
$env:PYTHONPATH = "$projectRoot;$PSScriptRoot"

# Переходим в папку backend
Set-Location $PSScriptRoot

if ($PSBoundParameters.ContainsKey("Storage")) {
    $env:PANTRY_STORAGE = $Storage
}

$selectedStorage = if ($null -eq $env:PANTRY_STORAGE) { "postgres" } else { $env:PANTRY_STORAGE }
Write-Host "Storage $selectedStorage | Swagger http://127.0.0.1:$Port/docs"

# Запускаем FastAPI
python -m uvicorn app.main:app --reload --port $Port
