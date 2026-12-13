<#
  04-startup-task.ps1  PC が起動したら自動で動く仕事を登録する（Windows の「タスク スケジューラ」を使う）
    - サインインしていなくても動く（再起動のあと、だれもサインインしなくても動く）
    - 遠隔操作の接続が切れても止まらない。止まったら 1 分後に 3 回までやり直す
    - パスワードは保存しない（S4U という方式。そのかわり、共有フォルダなどネットワークのドライブには入れない。インターネットは使える）
    - 画面は出ない（裏で動く）。記録は スクリプトの中で Start-Transcript などで残す
  使い方（管理者の PowerShell で）:
    .\04-startup-task.ps1 -Name sales -Script C:\work\sales\run.ps1      … 登録（確認してから）
    .\04-startup-task.ps1 -Name sales -Remove                             … 消す
    .\04-startup-task.ps1 -List                                           … 一覧
#>
param([string]$Name, [string]$Script, [switch]$Remove, [switch]$List, [switch]$WhatIf)
$ErrorActionPreference = 'Stop'
if ($List) { Get-ScheduledTask -TaskName 'RemotePC-*' -ErrorAction SilentlyContinue | Select-Object TaskName, State; return }
if (-not $Name -or $Name -notmatch '^[A-Za-z0-9_-]+$') { throw '-Name は英数字と - _ だけで書いてください（例: -Name sales）' }
$task = "RemotePC-$Name"

if ($Remove) {
  if ((Read-Host "$task を消しますか？ (y)") -eq 'y') { Unregister-ScheduledTask -TaskName $task -Confirm:$false; "消しました: $task" }
  return
}

if (-not $Script) { throw '-Script に動かすファイル（.ps1 / .cmd / .bat / .exe）を書いてください' }
$Script = (Resolve-Path $Script).Path
$ext = [IO.Path]::GetExtension($Script).ToLower()
switch ($ext) {
  '.ps1' { $exe = 'powershell.exe'; $arg = "-NoProfile -ExecutionPolicy Bypass -File `"$Script`"" }
  { $_ -in '.cmd', '.bat' } { $exe = 'cmd.exe'; $arg = "/c `"$Script`"" }
  '.exe' { $exe = $Script; $arg = $null }
  default { throw "この種類は登録できません: $ext" }
}
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
"登録する内容"
"  名前       $task"
"  動かすもの $exe $arg"
"  いつ       PC が起動した時（サインイン前でも）"
"  だれとして $user（パスワードは保存しない）"
"  止まったら 1 分後に 3 回までやり直す・時間の制限なし"
if ($WhatIf) { "`n-WhatIf なので登録していません。"; return }
if ((Read-Host "`n登録しますか？ (y)") -ne 'y') { 'やめました。'; return }

$action = if ($arg) { New-ScheduledTaskAction -Execute $exe -Argument $arg -WorkingDirectory (Split-Path $Script) } else { New-ScheduledTaskAction -Execute $exe -WorkingDirectory (Split-Path $Script) }
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT1M'   # ネットがつながるのを 1 分待つ
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'remote-pc で登録' | Out-Null
"登録しました: $task（今すぐ動かす時は  Start-ScheduledTask -TaskName $task ）"
