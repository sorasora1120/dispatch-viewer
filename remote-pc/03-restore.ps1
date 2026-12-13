<#
  03-restore.ps1  02-setup.ps1 で変えた設定を元に戻す
  使い方: powershell -NoProfile -ExecutionPolicy Bypass -File .\03-restore.ps1            … いちばん古い保存（最初の状態）に戻す
          powershell -NoProfile -ExecutionPolicy Bypass -File .\03-restore.ps1 -File <json> … その保存に戻す
#>
param([string]$File)
$ErrorActionPreference = 'Stop'
$dir = Join-Path $env:USERPROFILE 'remote-pc\backup'
if (-not $File) { $File = Get-ChildItem $dir -Filter 'before-*.json' -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -First 1 -ExpandProperty FullName }
if (-not $File) { Write-Host '保存した設定が見つかりません。'; return }
$b = Get-Content $File -Raw -Encoding UTF8 | ConvertFrom-Json
Write-Host "戻す設定: $File（$($b.saved_at)）"
"  スリープ {0} 秒 / 休止 {1} 秒 / 画面 {2} 秒 / ロック {3}" -f $b.standby_ac_sec, $b.hibernate_ac_sec, $b.monitor_ac_sec, $b.ScreenSaverIsSecure
if ((Read-Host '戻しますか？ (y と入力して Enter)') -ne 'y') { 'やめました。'; return }

# powercfg /change は分で指定する
function ToMin($s) { if ($null -eq $s) { $null } else { [math]::Ceiling([double]$s / 60) } }
if ($null -ne $b.standby_ac_sec)   { powercfg /change standby-timeout-ac   (ToMin $b.standby_ac_sec) }
if ($null -ne $b.hibernate_ac_sec) { powercfg /change hibernate-timeout-ac (ToMin $b.hibernate_ac_sec) }
if ($null -ne $b.monitor_ac_sec)   { powercfg /change monitor-timeout-ac   (ToMin $b.monitor_ac_sec) }

$desk = 'HKCU:\Control Panel\Desktop'
foreach ($pair in @(@('ScreenSaveActive', $b.ScreenSaveActive), @('ScreenSaveTimeOut', $b.ScreenSaveTimeOut), @('ScreenSaverIsSecure', $b.ScreenSaverIsSecure), @('SCRNSAVE.EXE', $b.SCRNSAVE_EXE))) {
  if ($null -eq $pair[1]) { Remove-ItemProperty $desk -Name $pair[0] -ErrorAction SilentlyContinue }
  else { Set-ItemProperty $desk -Name $pair[0] -Value $pair[1] }
}
Write-Host '元に戻しました。' -ForegroundColor Green
