param(
    [ValidateSet("postgres", "sqlite", "mongo", "mongodb", "neo4j")]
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

$arguments = @("-m", "app.storage.launch", "--port", $Port)
if ($PSBoundParameters.ContainsKey("Storage")) {
    $arguments += @("--storage", $Storage)
}

python @arguments
exit $LASTEXITCODE
