param(
    [string]$OutputDir = "experiments/results",
    [ValidateSet("small", "medium", "large")]
    [string[]]$Profiles = @("small", "medium", "large")
)
$ErrorActionPreference = "Stop"
Push-Location (Split-Path $PSScriptRoot)
try {
    $python = ".\backend\.venv\Scripts\python.exe"
    $plans = @{
        small = @("--houses",8,"--products",100,"--clients",1,2,4,8,"--requests",80,"--warmup",10,"--repeat",3)
        medium = @("--houses",16,"--products",1000,"--clients",1,2,4,8,16,"--requests",400,"--warmup",20,"--repeat",3)
        large = @("--houses",32,"--products",10000,"--clients",1,2,4,8,16,32,"--requests",160,"--warmup",20,"--repeat",5)
    }
    New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
    foreach ($name in $Profiles) {
        if (Test-Path "$OutputDir/$name.csv") { throw "Choose a new OutputDir for $name" }
    }
    $failed = @()
    foreach ($name in $Profiles) {
        $plan = $plans[$name]
        $base = "$OutputDir/$name"
        "$(Get-Date -Format o) $plan" | Set-Content "$base.log" -Encoding utf8
        & $python -m experiments.load @plan --output "$base.csv" >> "$base.log" 2>&1
        $code = $LASTEXITCODE
        "$(Get-Date -Format o) exit=$code" | Add-Content "$base.log" -Encoding utf8
        if ($code) { $failed += $name }
        & $python -m experiments.compare "$base.csv" | Set-Content "$base.txt" -Encoding utf8
        if ($LASTEXITCODE) { $failed += $name }
    }
    if ($failed) { throw "Check logs: $failed" }
} finally {
    Pop-Location
}
