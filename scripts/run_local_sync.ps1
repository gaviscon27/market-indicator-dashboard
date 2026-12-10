param(
    [switch]$NoPush,
    [switch]$NoObsidian
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectDir

$LogDir = Join-Path $ProjectDir "logs"
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}
$LogFile = Join-Path $LogDir "local_sync.log"

function Write-Log {
    param([string]$Message)
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $line = "[$ts] $Message"
    Write-Host $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

Write-Log "=== 로컬 키움 수급·시장지표 자동 동기화 시작 ==="

try {
    # 1. 최신 GitHub 변경분 반영 (아침 GitHub Actions 커밋과 충돌 방지)
    Write-Log "1) git pull --rebase origin main 실행"
    $pullOut = git pull --rebase origin main 2>&1 | Out-String
    if ($pullOut.Trim()) { Write-Log $pullOut.Trim() }

    # 2. 파이썬 파이프라인 실행 (키움 API 실시간 수급 + 8개 지표 + 차트 + 로컬 옵시디언 볼트)
    $pyArgs = @("-m", "src.pipeline", "run")
    if (-not $NoObsidian) {
        $pyArgs += "--sync-obsidian"
    }
    Write-Log ("2) python " + ($pyArgs -join " ") + " 실행")
    $env:PYTHONIOENCODING = "utf-8"
    $pyOut = & python @pyArgs 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) {
        Write-Log "파이프라인 오류 발생:`n$pyOut"
        throw "Python pipeline exited with code $LASTEXITCODE"
    }
    if ($pyOut.Trim()) { Write-Log $pyOut.Trim() }

    # 3. Git 커밋 & 푸시 (data/, docs/data/, docs/charts/, vault/ 만 안전하게 스테이징 — .env 절대 제외)
    if (-not $NoPush) {
        Write-Log "3) 변경된 데이터·차트·노트 GitHub 푸시 확인"
        git add data/ docs/data/ docs/charts/ vault/
        git diff --cached --quiet
        if ($LASTEXITCODE -ne 0) {
            $nowKst = Get-Date -Format "yyyy-MM-dd HH:mm KST"
            git commit -m "chore(local-sync): update Kiwoom investor & market data ($nowKst)" 2>&1 | Out-Null
            git pull --rebase origin main 2>&1 | Out-Null
            $pushOut = git push origin main 2>&1 | Out-String
            if ($LASTEXITCODE -ne 0) {
                Write-Log "git push 실패:`n$pushOut"
                throw "git push failed"
            }
            Write-Log "✅ GitHub 푸시 완료! 1~2분 내 모바일 웹 대시보드에 자동 반영됩니다."
        } else {
            Write-Log "ℹ️ 새로 변경된 파일이 없어 커밋을 건너뜁니다."
        }
    }

    Write-Log "=== 동기화 정상 완료 ==="
}
catch {
    Write-Log "❌ 동기화 중 오류: $($_.Exception.Message)"
    exit 1
}
