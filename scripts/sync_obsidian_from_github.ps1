param(
    [int]$RecentDays = 7
)

$ErrorActionPreference = "Continue"

$ProjectDir = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectDir

$LogDir = Join-Path $ProjectDir "logs"
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}
$LogFile = Join-Path $LogDir "obsidian_sync.log"

function Write-Log {
    param([string]$Message)
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $line = "[$ts] $Message"
    Write-Host $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

function Invoke-Native {
    param([string]$Exe, [string[]]$ArgList)
    $output = & $Exe @ArgList 2>&1 | ForEach-Object { $_.ToString() }
    return [PSCustomObject]@{
        ExitCode = $LASTEXITCODE
        Output   = ($output -join "`n").Trim()
    }
}

Write-Log "=== GitHub -> 로컬 옵시디언 자동 동기화 시작 ==="

try {
    $pullRes = Invoke-Native -Exe "git" -ArgList @("pull", "--rebase", "--autostash", "origin", "main")
    if ($pullRes.Output) { Write-Log $pullRes.Output }
    if ($pullRes.ExitCode -ne 0) {
        throw "git pull 실패 (exit=$($pullRes.ExitCode))"
    }

    $env:PYTHONIOENCODING = "utf-8"
    $syncRes = Invoke-Native -Exe "python" -ArgList @("-m", "src.pipeline", "sync-obsidian", "--recent-days", "$RecentDays")
    if ($syncRes.Output) { Write-Log $syncRes.Output }
    if ($syncRes.ExitCode -ne 0) {
        throw "옵시디언 동기화 실패 (exit=$($syncRes.ExitCode))"
    }

    Write-Log "=== 로컬 옵시디언 동기화 완료 ==="
}
catch {
    Write-Log "❌ 오류: $($_.Exception.Message)"
    exit 1
}
