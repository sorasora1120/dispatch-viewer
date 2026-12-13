<#
  02-setup.ps1  遠隔で使うための設定（先に今の設定を保存してから変える）
    - コンセントにつないでいる時：スリープしない・休止状態にしない・画面は 15 分で消す（画面が消えても遠隔操作はできる）
    - 画面のロック：10 分さわらないとスクリーンセーバー → 戻る時に Windows のサインインが必要（家の人が勝手に触れないように）
  変えないもの：Windows Defender・ファイアウォール・ポート・パスワード・自動サインイン
  使い方（管理者の PowerShell で）:
    powershell -NoProfile -ExecutionPolicy Bypass -File .\02-setup.ps1 -WhatIf   … 何が変わるか見るだけ
    powershell -NoProfile -ExecutionPolicy Bypass -File .\02-setup.ps1           … 確認してから変える
    -NoLock を付けると画面のロックは変えない
  元に戻す: 03-restore.ps1
#>
param([switch]$WhatIf, [switch]$NoLock, [int]$MonitorMinutes = 15, [int]$LockMinutes = 10)
$ErrorActionPreference = 'Stop'

function Get-PowerAC($sub, $setting) {
  $txt = powercfg /query SCHEME_CURRENT $sub $setting 2>$null
  $m = $txt | Select-String -Pattern 'AC.*:\s*0x([0-9a-fA-F]+)' | Select-Object -First 1
  if ($m) { [Convert]::ToInt32($m.Matches[0].Groups[1].Value, 16) } else { $null }
}
$desk = 'HKCU:\Control Panel\Desktop'
function Get-Reg($name) { $p = Get-ItemProperty $desk -Name $name -ErrorAction SilentlyContinue; if ($p) { [string]$p.$name } else { $null } }

$before = [ordered]@{
  saved_at        = (Get-Date).ToString('s')
  computer        = $env:COMPUTERNAME
  user            = $env:USERNAME
  scheme          = ((powercfg /getactivescheme) -join ' ')
  standby_ac_sec  = Get-PowerAC SUB_SLEEP STANDBYIDLE
  hibernate_ac_sec = Get-PowerAC SUB_SLEEP HIBERNATEIDLE
  monitor_ac_sec  = Get-PowerAC SUB_VIDEO VIDEOIDLE
  ScreenSaveActive    = Get-Reg 'ScreenSaveActive'
  ScreenSaveTimeOut   = Get-Reg 'ScreenSaveTimeOut'
  ScreenSaverIsSecure = Get-Reg 'ScreenSaverIsSecure'
  SCRNSAVE_EXE        = Get-Reg 'SCRNSAVE.EXE'
}

Write-Host '今の設定 → 変えたあと' -ForegroundColor Cyan
"  スリープ（コンセント）     {0} 秒 → しない" -f $before.standby_ac_sec
"  休止状態（コンセント）     {0} 秒 → しない" -f $before.hibernate_ac_sec
"  画面を消す（コンセント）   {0} 秒 → {1} 分" -f $before.monitor_ac_sec, $MonitorMinutes
if (-not $NoLock) { "  画面のロック               {0} / {1} 秒 → {2} 分でロック（サインインが必要）" -f $before.ScreenSaverIsSecure, $before.ScreenSaveTimeOut, $LockMinutes }
'  バッテリーの時の設定・セキュリティ・ネットの設定は変えない'

if ($WhatIf) { Write-Host "`n-WhatIf なので何も変えていません。" -ForegroundColor Yellow; return }

$ans = Read-Host "`nこの内容で変えますか？ (y と入力して Enter。やめる時はそのまま Enter)"
if ($ans -ne 'y') { Write-Host 'やめました。何も変えていません。'; return }

$dir = Join-Path $env:USERPROFILE 'remote-pc\backup'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$json = Join-Path $dir "before-$stamp.json"
$before | ConvertTo-Json | Set-Content -Path $json -Encoding UTF8
$guid = [regex]::Match($before.scheme, '[0-9a-fA-F-]{36}').Value
if ($guid) { powercfg /export (Join-Path $dir "power-$stamp.pow") $guid | Out-Null }
Write-Host "今の設定を保存しました: $json" -ForegroundColor Green

powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac $MonitorMinutes
if (-not $NoLock) {
  Set-ItemProperty $desk -Name ScreenSaveActive -Value '1'
  Set-ItemProperty $desk -Name ScreenSaveTimeOut -Value ([string]($LockMinutes * 60))
  Set-ItemProperty $desk -Name ScreenSaverIsSecure -Value '1'
  if (-not $before.SCRNSAVE_EXE) { Set-ItemProperty $desk -Name 'SCRNSAVE.EXE' -Value "$env:SystemRoot\system32\scrnsave.scr" }
}

$after = [ordered]@{ standby = Get-PowerAC SUB_SLEEP STANDBYIDLE; hibernate = Get-PowerAC SUB_SLEEP HIBERNATEIDLE; monitor = Get-PowerAC SUB_VIDEO VIDEOIDLE }
Write-Host "`n変えたあと（読み直した値）: スリープ $($after.standby) 秒 / 休止 $($after.hibernate) 秒 / 画面 $($after.monitor) 秒" -ForegroundColor Green
if ($after.standby -ne 0 -or $after.hibernate -ne 0) { Write-Host '※ スリープの設定が 0 になっていません。管理者の PowerShell で実行したか確かめてください。' -ForegroundColor Red }
'画面のロックはサインインし直したあとから効きます。'
