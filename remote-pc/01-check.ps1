<#
  01-check.ps1  PC の状態を調べるだけ（何も変えない・何もインストールしない）
  使い方: powershell -NoProfile -ExecutionPolicy Bypass -File .\01-check.ps1
  結果は画面と  %USERPROFILE%\remote-pc\check-日時.txt  に出る。パスワードや PIN は読まない。
#>
$ErrorActionPreference = 'Continue'
$out = New-Object System.Collections.Generic.List[string]
function Say($k, $v) { $line = "{0,-28} {1}" -f $k, $v; $out.Add($line); Write-Host $line }
function Head($t) { $out.Add(''); $out.Add("== $t =="); Write-Host ''; Write-Host "== $t ==" -ForegroundColor Cyan }

function Get-PowerAC($sub, $setting) {
  # powercfg の表示は日本語でも「AC」と「0x…」は同じなので、そこだけ読む
  $txt = powercfg /query SCHEME_CURRENT $sub $setting 2>$null
  $m = $txt | Select-String -Pattern 'AC.*:\s*0x([0-9a-fA-F]+)' | Select-Object -First 1
  if ($m) { [Convert]::ToInt32($m.Matches[0].Groups[1].Value, 16) } else { $null }
}
function Min($sec) { if ($null -eq $sec) { '不明' } elseif ($sec -eq 0) { 'しない' } else { "{0} 分" -f [math]::Round($sec / 60) } }

Head 'Windows'
$os = Get-CimInstance Win32_OperatingSystem
$cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
Say 'エディション' $os.Caption
Say 'バージョン' ("{0} (build {1}.{2})" -f $cv.DisplayVersion, $os.BuildNumber, $cv.UBR)
Say 'ビット' $os.OSArchitecture
Say 'PC の名前' $env:COMPUTERNAME
Say '最後に起動した時刻' $os.LastBootUpTime
$cs = Get-CimInstance Win32_ComputerSystem
Say 'メモリ' ("{0:N1} GB" -f ($cs.TotalPhysicalMemory / 1GB))
Say 'CPU' ((Get-CimInstance Win32_Processor | Select-Object -First 1).Name.Trim())
$c = Get-PSDrive C
Say 'C ドライブの空き' ("{0:N0} GB / {1:N0} GB" -f ($c.Free / 1GB), (($c.Free + $c.Used) / 1GB))

Head 'ユーザー'
Say 'ユーザー名' $env:USERNAME
$isAdminGroup = [bool](whoami /groups | Select-String 'S-1-5-32-544')
$isElevated = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '管理者グループ' $(if ($isAdminGroup) { 'はい' } else { 'いいえ（設定変更には管理者のパスワードが必要）' })
Say '管理者として実行中' $(if ($isElevated) { 'はい' } else { 'いいえ' })
$msa = Get-ItemProperty 'HKCU:\Software\Microsoft\IdentityCRL\UserExtendedProperties\*' -ErrorAction SilentlyContinue
Say 'Microsoft アカウント' $(if ($msa) { 'たぶん使っている（Windows のサインインは Microsoft アカウント）' } else { 'たぶん使っていない（ローカルアカウント）' })

Head 'Chrome / Chrome リモート デスクトップ'
$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
Say 'Chrome' $(if ($chrome) { "あり  " + (Get-Item $chrome).VersionInfo.ProductVersion + "  ($chrome)" } else { 'なし' })
$svc = Get-Service -Name chromoting -ErrorAction SilentlyContinue
Say 'リモート デスクトップのホスト' $(if ($svc) { "あり  状態: $($svc.Status)  起動: $($svc.StartType)" } else { 'まだ入っていない' })

Head '電源（コンセントにつないでいる時）'
Say 'スリープまで' (Min (Get-PowerAC SUB_SLEEP STANDBYIDLE))
Say '休止状態まで' (Min (Get-PowerAC SUB_SLEEP HIBERNATEIDLE))
Say '画面を消すまで' (Min (Get-PowerAC SUB_VIDEO VIDEOIDLE))
Say '電源プラン' ((powercfg /getactivescheme) -join ' ')

Head '画面のロック'
$d = Get-ItemProperty 'HKCU:\Control Panel\Desktop' -ErrorAction SilentlyContinue
Say 'スクリーンセーバー' $(if ($d.ScreenSaveActive -eq '1') { "オン  $($d.ScreenSaveTimeOut) 秒" } else { 'オフ' })
Say '戻る時にサインインが必要' $(if ($d.ScreenSaverIsSecure -eq '1') { 'はい' } else { 'いいえ' })

Head '開発環境'
foreach ($t in 'git', 'node', 'npm', 'python', 'py', 'ffmpeg', 'claude', 'code', 'winget') {
  $cmd = Get-Command $t -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $cmd) { Say $t 'なし'; continue }
  $v = ''
  if ($t -notin 'code', 'winget') { try { $v = (& $t --version 2>&1 | Select-Object -First 1) } catch {} }
  if ($t -eq 'winget') { try { $v = (& winget --version 2>&1 | Select-Object -First 1) } catch {} }
  if ($t -eq 'python' -and $cmd.Source -like '*WindowsApps*') { $v = '（Microsoft Store の入口だけ。本物は入っていない）' }
  Say $t "$v  ($($cmd.Source))"
}

Head 'セキュリティ（見るだけ）'
try { $mp = Get-MpComputerStatus -ErrorAction Stop; Say 'Defender ウイルス対策' $mp.AntivirusEnabled; Say 'リアルタイム保護' $mp.RealTimeProtectionEnabled }
catch { Say 'Defender' '読めない（ほかのウイルス対策ソフトかも）' }
try { Get-NetFirewallProfile -ErrorAction Stop | ForEach-Object { Say ("ファイアウォール " + $_.Name) $_.Enabled } } catch { Say 'ファイアウォール' '読めない' }
$rdp = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server' -ErrorAction SilentlyContinue).fDenyTSConnections
Say 'Windows のリモートデスクトップ' $(if ($rdp -eq 0) { 'オン（使わないならオフのままがよい）' } else { 'オフ' })

Head 'ネット'
try { $ok = Test-NetConnection remotedesktop.google.com -Port 443 -InformationLevel Quiet -WarningAction SilentlyContinue } catch { $ok = $false }
Say 'Google につながる' $(if ($ok) { 'はい' } else { 'いいえ' })
$net = Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object Status -eq 'Up' | Select-Object -First 1
Say 'つないでいる方法' $(if ($net) { "$($net.Name)  ($($net.InterfaceDescription))" } else { '不明' })

Head '自動で動く仕事（RemotePC-）'
$tasks = Get-ScheduledTask -TaskName 'RemotePC-*' -ErrorAction SilentlyContinue
if ($tasks) { $tasks | ForEach-Object { Say $_.TaskName $_.State } } else { Say '登録' 'なし' }

$dir = Join-Path $env:USERPROFILE 'remote-pc'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$file = Join-Path $dir ("check-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + ".txt")
$out | Set-Content -Path $file -Encoding UTF8
Write-Host ''
Write-Host "保存しました: $file" -ForegroundColor Green
