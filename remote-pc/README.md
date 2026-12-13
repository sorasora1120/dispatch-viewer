# 日本の家の PC を、カナダの iPhone から使う（Chrome リモート デスクトップ）

**今の状態（2026-12-13）**：手順とスクリプトを作っただけ。PC ではまだ何もしていない・確かめていない。

## 全体の流れ
| | だれが | やること | 終わったら |
|---|---|---|---|
| A | Sora | Google の2段階認証を確かめる・iPhone にアプリを入れる | ☐ |
| B | お母さん | PC の写真を2枚送る（調べるだけ） | ☐ |
| C | お母さん | Chrome リモート デスクトップを入れる（**1ステップずつ**、下の文を LINE で送る） | ☐ |
| D | Sora | iPhone からつなぐ → PIN を自分だけの番号に変える | ☐ |
| E | Sora | `01-check.ps1` で PC を調べる（何も変えない）→ 結果を Claude に貼る | ☐ |
| F | Sora | 結果を見てから `02-setup.ps1`（スリープしない・画面ロック。元に戻せる） | ☐ |
| G | Sora | 再起動のテスト | ☐ |
| H | Sora | 動かしたい仕事を `04-startup-task.ps1` で登録 | ☐ |

お母さんがやるのは **B と C だけ**。C が終われば、残りは全部 Sora が iPhone から遠隔でできる。

---

## A. Sora が先にやること
1. iPhone の Google アプリ（または Gmail）→ 右上の自分のアイコン →「Google アカウントを管理」→「セキュリティ」→「2段階認証プロセス」が **オン** か見る。オフならオンにする
2. App Store で **「Chrome リモート デスクトップ」**（Google LLC）を入れて、同じ Google アカウントでログイン
3. お母さんに伝える**仮の PIN（6けたの数字）**を決める。LINE に書かず**電話で言う**。あとで D で変えるので、ふだん使っている番号にはしない
4. お母さんが手順 C2 でログインする時、Sora の iPhone に「ログインしようとしていますか？」が来るので「はい」を押す（日本とカナダの時差に注意。電話しながらやるのが楽）

> PC にお母さんの Google アカウントは使わない。Sora のアカウントで設定すると、つなげるのは Sora だけになる

---

## B・C. お母さんに LINE で送る文（1つ送って、終わったら次）

**B1**
> お願い！パソコンの電源を入れて、画面の写真を撮って送ってほしい。いつもの画面（デスクトップ）が出たら撮ってね

**B2**
> ありがとう！次は、画面の左下の「スタート」ボタン（Windows のマーク）を押して、「設定」（歯車のマーク）を押してね。
> 左の一番下の方にある「システム」を押して、右側を一番下までずらして「バージョン情報」を押してね。
> 出てきた画面の写真を送ってほしい

→ ここで Windows 10 か 11 か、「Windows の仕様」のエディションを見る。Chrome のアイコン（赤・黄・緑の丸）がデスクトップか下のバーにあるかも B1 の写真で見る。わからなければ C1 で確かめる

**C1（Chrome がない時だけ）**
> 次はインターネットの「Chrome」を入れてほしい。下のバーにある「Edge」（青と緑の波のマーク）を開いて、上の白い四角に
> google.com/chrome
> と入れて Enter。「Chrome をダウンロード」という青いボタンを押してね。
> 画面の右上に出てくるファイルを押すと「このアプリがデバイスに変更を加えることを許可しますか？」と出るので「はい」。
> 少し待つと Chrome が開くよ。開いたら教えて

**C2**
> Chrome を開いて、上の白い四角に
> remotedesktop.google.com/access
> と入れて Enter してね。Google のログイン画面が出たら、僕のメールアドレスを入れて「次へ」。パスワードは電話で言うね。
> そのあと僕のスマホに確認が来るので、少し待ってて

（パスワードは電話で。入れ終わったら Sora は iPhone の「はい」を押す。「同期を有効にしますか？」などが出たら「キャンセル」で OK と伝える）

**C3**
> 「リモート アクセスの設定」という画面が出たら、青い矢印（ダウンロード）のボタンを押してね。
> 「インストールの準備完了」みたいな画面が出たら「同意してインストール」を押す。
> 「このアプリがデバイスに変更を加えることを許可しますか？」が出たら「はい」。
> 出てこない時や、違う画面になった時は写真を送ってね

**C4**
> 「名前を選択」が出たら、名前はそのままで「次へ」を押してね

**C5**
> 「PIN を選択」が出たら、電話で言う6けたの数字を2回入れて「起動」を押してね。
> また「許可しますか？」が出たら「はい」。
> 最後に、パソコンの名前の下に「オンライン」と出ている画面の写真を送ってね。これで終わり、ありがとう！
> パソコンはつけたままにしておいてね（画面が消えても大丈夫）

C5 のあとは、お母さんに「Google からのお知らせ（Chrome の右上など）が出ても、ログアウトしないでそのままで大丈夫」と伝える。
C5 のあと Sora のアカウントのブラウザは PC に残る → D で Sora が自分でログアウトしてもいい（リモートの設定は消えない）。

---

## D. iPhone からつなぐ
1. iPhone の Chrome リモート デスクトップ → PC の名前 → 仮の PIN
2. つながったら、PC の Chrome で `remotedesktop.google.com/access` → PC の名前の横の鉛筆 →「PIN を変更」→ **Sora だけが知る新しい PIN**（6けた以上・誕生日などはさける）
3. PC の画面がロックされていたら、Windows のパスワード（または PIN）が要る。お母さんに電話で聞く（LINE に書かない）

使い終わる時は **Windows キー + L でロックしてから切る**（切っても家の画面はサインインしたまま見える。ロックしても裏の仕事は止まらない）。F の画面ロックを入れれば 10 分で自動でロックもされる。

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
