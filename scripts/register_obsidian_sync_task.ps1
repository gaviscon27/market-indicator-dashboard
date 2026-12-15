param(
    [string]$TaskName = "MarketIndicatorObsidianSync"
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $PSScriptRoot
$SyncScript = Join-Path $ProjectDir "scripts\sync_obsidian_from_github.ps1"

if (-not (Test-Path $SyncScript)) {
    throw "스크립트를 찾을 수 없습니다: $SyncScript"
}

$Action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$SyncScript`"" `
    -WorkingDirectory $ProjectDir

# PC 로그인 시 + 매일 07:45 / 16:45 / 23:00 (GitHub 자동 업데이트 직후) 백그라운드 동기화
$Triggers = @(
    (New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)),
    (New-ScheduledTaskTrigger -Daily -At "07:45"),
    (New-ScheduledTaskTrigger -Daily -At "16:45"),
    (New-ScheduledTaskTrigger -Daily -At "23:00")
)

$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

$Principal = New-ScheduledTaskPrincipal `
    -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Triggers `
    -Settings $Settings `
    -Principal $Principal `
    -Description "GitHub의 최신 시장지표·수급 노트와 차트를 로컬 옵시디언 볼트(지표노트)로 기존 메모를 보존하며 자동 동기화합니다." `
    -Force | Out-Null

$t = Get-ScheduledTask -TaskName $TaskName
$info = Get-ScheduledTaskInfo -TaskName $TaskName
Write-Host "✅ 윈도우 옵시디언 자동 동기화 스케줄러 등록 완료!"
Write-Host "   작업 이름: $($t.TaskName) ($($t.State))"
Write-Host "   실행 시점: PC 로그인 시 + 매일 07:45 / 16:45 / 23:00 (미실행 시 PC 켤 때 자동 보충)"
Write-Host "   다음 예정 시각: $($info.NextRunTime)"
