param(
    [string]$TaskName = "MarketIndicatorDailySync",
    [string]$RunTime = "16:10"
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $PSScriptRoot
$SyncScript = Join-Path $ProjectDir "scripts\run_local_sync.ps1"

if (-not (Test-Path $SyncScript)) {
    throw "동기화 스크립트를 찾을 수 없습니다: $SyncScript"
}

$Action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$SyncScript`"" `
    -WorkingDirectory $ProjectDir

# 매주 월~금 지정 시각(기본 16:10, 한국 장 마감 + 수급 집계 완료 후) 실행
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $RunTime

# PC가 해당 시간에 꺼져 있었더라도 다음에 PC를 켜면 자동으로 놓친 작업 즉시 실행
$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15)

$Principal = New-ScheduledTaskPrincipal `
    -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Principal $Principal `
    -Description "평일 장 마감 후 집 PC(키움 등록 IP)에서 코스피 수급·시장지표를 자동 수집해 로컬 옵시디언 및 GitHub Pages 모바일 웹에 동기화합니다." `
    -Force | Out-Null

$registered = Get-ScheduledTask -TaskName $TaskName
$info = Get-ScheduledTaskInfo -TaskName $TaskName
Write-Host "✅ 윈도우 작업 스케줄러 등록 완료!"
Write-Host "   작업 이름: $($registered.TaskName)"
Write-Host "   상태: $($registered.State)"
Write-Host "   실행 주기: 매주 월~금 $RunTime (미실행 시 PC 켤 때 자동 보충 실행)"
Write-Host "   다음 예정 시각: $($info.NextRunTime)"
