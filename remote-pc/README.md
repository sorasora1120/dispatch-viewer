# 日本の家の PC を、カナダの iPhone から使う（Chrome リモート デスクトップ）

**今の状態（2026-12-13）**：手順とスクリプトを作っただけ。PC ではまだ何もしていない・確かめていない。

## 全体の流れ
1. **guide.html**：お母さんと LINE のビデオ通話をして、カメラをパソコンの画面に向けてもらい、画面を見ながら1ステップずつ言う（Chrome リモート デスクトップを入れる → その場で iPhone からつなぐ → PIN を自分の番号に変える → 再起動のテスト）。お母さんへのお願いは mom-manual.md の3つだけ
2. つながったら、下の E から自分で遠隔でやる（PC を調べる → 承認してから設定 → 自動で動く仕事）

使い終わる時は **Windows キー + L でロックしてから切る**（切っても家の画面はサインインしたまま見える。ロックしても裏の仕事は止まらない）。

## E. PC を調べる（何も変えない）
PC の Chrome でこのページ（GitHub の remote-pc/README.md）を開いて、下をコピーして PowerShell に貼る。
PowerShell は：スタートボタンを右クリック →「ターミナル」（Windows 10 は「Windows PowerShell」）。

```powershell
$d = "$env:USERPROFILE\remote-pc"; New-Item -ItemType Directory -Force $d | Out-Null
foreach ($f in '01-check.ps1','02-setup.ps1','03-restore.ps1','04-startup-task.ps1') {
  Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/sorasora1120/dispatch-viewer/claude/intelligent-mendel-8ch2uw/remote-pc/$f" -OutFile "$d\$f" }
powershell -NoProfile -ExecutionPolicy Bypass -File "$d\01-check.ps1"
```
- ファイルを `C:\Users\<名前>\remote-pc` に保存して、`01-check.ps1` を動かす（見るだけ）。`-ExecutionPolicy Bypass` はこの1回だけの指定で、PC の設定は変えない
- 結果（`check-日時.txt`）を Claude に貼る。Windows のバージョン・管理者か・Chrome・ホスト・電源・開発環境・Defender・ファイアウォールがわかる

## F. 設定を変える（承認してから）
**管理者**の PowerShell（スタートボタンを右クリック →「ターミナル（管理者）」→「はい」）で：
```powershell
cd "$env:USERPROFILE\remote-pc"
powershell -NoProfile -ExecutionPolicy Bypass -File .\02-setup.ps1 -WhatIf   # 何が変わるか見るだけ
powershell -NoProfile -ExecutionPolicy Bypass -File .\02-setup.ps1           # y で変える
```
- 変えるもの：コンセントの時にスリープ・休止しない／画面は 15 分で消す／10 分でロック（サインインが必要）
- 変える前の設定は `remote-pc\backup\before-日時.json` と電源プランの `.pow` に保存。戻す時は `03-restore.ps1`
- 変えないもの：Defender・ファイアウォール・ポート開放・パスワード・自動サインイン。Windows の「リモートデスクトップ」（ポート 3389）もオンにしない

## G. 再起動のテスト
1. PC で スタート → 電源 →「再起動」（つながっていた画面は切れる）
2. 2〜3 分待って、iPhone からもう一度つなぐ → Windows のサインイン画面が出る → サインイン
3. つながったら ☑。つながらない時は 5 分待ってもう一度。それでもだめならお母さんに「パソコンがついているか」だけ見てもらう

## H. 自動で動かす仕事（接続が切れても続く）
- つないで起動したものは、**切断しても止まらない**（切断＝サインアウトではない）。ただし Windows Update の再起動では止まる
- 再起動のあとも自動で動かしたいものは `04-startup-task.ps1` でタスク スケジューラに登録：
  ```powershell
  .\04-startup-task.ps1 -Name sales -Script C:\work\sales\run.ps1 -WhatIf   # 見るだけ
  .\04-startup-task.ps1 -Name sales -Script C:\work\sales\run.ps1           # y で登録
  .\04-startup-task.ps1 -List
  ```
  サインインしていなくても起動から 1 分後に動く。止まったら 3 回までやり直す。パスワードは保存しない方式（ネットワークの共有フォルダは使えない・インターネットは使える）
- API キーなどはスクリプトに書かず、Windows の「資格情報マネージャー」か環境変数に入れる
- 開発環境（Git・Node・Python・Claude Code など）は E の結果を見てから、必要なものだけ `winget` で入れる（入れる前に確認する）

## つながらない時
| 起きていること | 見るところ |
|---|---|
| iPhone で PC が「オフライン」 | PC の電源・ネット。停電のあとは電源ボタンを押してもらう |
| つながるがすぐ切れる | 家のネットが不安定。できれば LAN ケーブルで |
| サインイン画面から進めない | Windows のパスワード／PIN（お母さんに電話で） |
| PIN を忘れた | PC の前で設定し直す（お母さんに C3 の画面で PIN を変えてもらう） |

## セキュリティのまとめ
- つなげるのは Sora の Google アカウント（2段階認証あり）＋ PIN を知っている人だけ
- PIN・パスワードはスクリプト・GitHub・LINE の文字に書かない（電話で）
- ポートは開けない（Chrome リモート デスクトップは外へつなぎに行く方式なので、ルーターの設定はいらない）
- Defender・ファイアウォールはそのまま。スクリプトはそこを変えない
- Google アカウントの「セキュリティ」→「お使いのデバイス」で、知らない端末がないかときどき見る
- やめる時：`remotedesktop.google.com/access` で PC の横のゴミ箱 → PC からも「Chrome Remote Desktop Host」をアンインストール
