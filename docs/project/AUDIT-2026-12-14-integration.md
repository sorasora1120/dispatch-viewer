# 統合の監査（2026-12-14、調べただけ・コードは変えていない）

## どこに何があるか（確かめた）
| しくみ | 場所 | DB | 動く場所 | 対象 |
|---|---|---|---|---|
| Video Agency（メール営業） | GitHub `dispatch-viewer/video-agency` | SQLite `video-agency/data/agency.db`（Actions のキャッシュ va-data-*） | GitHub Actions `video-agency-jp`（毎日 22:17 JST） | 日本（渋谷・新宿）13,401 店 |
| Video Studio（動画の検査・仕上げ） | `dispatch-viewer/video-studio` | なし（ファイル） | Actions と、どこでも | — |
| **Website Factory 相当＝sora-control-center** | **家の PC `C:\Users\優空\sora-control-center`。ローカルの git だけ（GitHub のリポジトリ一覧になし）** | `data/hub.db`（tasks・承認・社員） | 家の PC（127.0.0.1:8780・PIN・Ollama） | 架空のお店の見本サイト・台本からの動画・承認（web.publish） |
| Sora Sales Agent | GitHub `sora-sales-agent`（1コミット）＋ PC の `claudeの家/sora-sales-agent` | `data/sales.db`（contacts・interactions・drafts） | 家の PC（127.0.0.1:8765） | Windsor の Facebook のお店 587 店（CA） |
| AI COMPANY OS（前に作った） | `dispatch-viewer/ai-company`（Next.js） | Supabase（users・agents・projects・tasks・approvals・activity_logs） | Vercel | タスク・承認 |
出どころ：sora-control-center は PC のセッション「sora-sales-agent セットアップ」の記録（12/14 01:12〜01:52 UTC）から。ファイルはこちらから読めない（PC はこのセッションに付いていない）。

## テスト（ここで実行）
- video-agency：Ran 42 tests / OK
- video-studio：Ran 5 tests / OK
- sora-sales-agent（GitHub の版）：Ran 8 tests / OK（fb.html の場所を合わせて）
- sora-control-center：ここでは実行できない。PC のセッションの記録では 71 tests OK（12/14 01:51 UTC、未確認）

## A. 統合済み
- なし。2つ（3つ）のしくみは、DB・管理画面・承認・停止が全部別

## B. 一部だけ
- 動画の検査：video-studio（qa.py）と sora-control-center（台本→動画の検査）がそれぞれ別に持っている。同じ基準ではない
- 承認：sora-control-center の hub.db に承認（web.publish）がある。Video Agency は「PAUSED ファイル」と AGENCY_SEND で止めるだけで、承認の記録はない
- バックアップ：両方ある（Video Agency＝毎日のレポートメールに DB を添付、sales-agent＝取り込みの前と毎日30個）。形はばらばら
- Discord：video-agency/agency/discord.py にレポートの送信だけある（Webhook 未設定なので一度も動いていない）。ボタン・承認・PC 側の Discord はない

## C. まだ別々
- 顧客 DB：Video Agency は leads（dedup_key＝メールか Overture の ID、日本）、sales-agent は contacts（key＝名前@緯度,経度、カナダ）。同じお店を1つにする鍵がない（今は地域が違うので重なりも 0 の可能性が高い・未確認）
- 営業の履歴：Video Agency の events・sends と、sales-agent の interactions は別
- 重複営業の防止：それぞれの中だけ（Video Agency は同じアドレスに1回、sales-agent は連絡停止）。2つの間ではできない
- 管理画面：dashboard.html（GitHub Pages・status.json）・sales-agent（PC:8765）・control-center（PC:8765/8780）・ai-company（Vercel）が別
- 停止：Video Agency＝PAUSED ファイル、control-center＝画面の緊急停止。片方を止めてももう片方は止まらない
- 動く場所：Video Agency は PC なし（Actions）、control-center と sales-agent は PC が付いている時だけ

## D. 統合に必要なこと
1. control-center を GitHub の非公開リポジトリに push（今はローカルの git だけ＝PC が壊れると消える）
2. 共通 CRM を1か所に（下の E）。1店1行の鍵を決める（Overture の place id → なければ ドメイン → なければ 名前＋緯度経度）。営業履歴は「事業（web/video）・送り方・日時・内容」の表1つ
3. 2つの営業から、連絡の前に共通 CRM の「連絡停止・最近連絡した」を見る
4. 承認・停止を共通の表（ops_approvals・ops_runs・停止フラグ）にして、Actions と PC の両方が実行前に読む
5. 毎日の報告を1本に（共通 CRM の数字）→ Discord
6. Discord のボタン（Sora の Discord ID だけ・二重押し防止）

## E. 無料の構成
- 共通 CRM と承認：Supabase（無料・もうある ggonrzyuntrzrjthufwa）。Actions からも PC からも読める。注意：無料は1週間使わないと止まる（12/14 にも止まっていた）→ 毎日の Actions が触るので止まりにくい
- 毎日の実行：GitHub Actions（公開リポジトリは無料）。PC の仕事（ローカル AI・重い動画）は PC が付いている時に共通の表から仕事を取る
- Discord：レポートは Webhook（無料）。ボタンは Discord のアプリ＋受け口（Vercel の無料・ai-company と同じ所）
- 費用 0 円のまま。有料にしないこと：Supabase Pro・Vercel Pro・Claude API

## F. 壊さない順番
1. バックアップ：Video Agency の DB（Gmail の添付）・sales.db・hub.db をそれぞれ保存したのを確かめる。control-center を非公開リポジトリへ（Sora の承認）
2. Supabase に共通の表を作る（読むだけの写しから）。今のしくみはそのまま
3. Video Agency から共通 CRM へ毎日写す（片方向）→ 数字が合うかテスト
4. sales-agent・control-center からも写す（PC のセッションで）
5. 連絡の前の確認を共通 CRM に（ここで初めて重複営業の防止が2つの間で効く）
6. 承認と停止を共通に → Discord のレポート → ボタン
7. 全体のテスト（重複・停止・再開・二重押し・復旧）

## Discord で1日1回の承認だけで回すまでに残っていること
- [ ] control-center のコードを GitHub に（今は PC の中だけ）
- [ ] 共通 CRM（Supabase）の表と、3つのしくみからの書き込み
- [ ] 2つの間の重複営業の防止
- [ ] 承認・停止の共通の表と、両方のしくみがそれを読むこと
- [ ] Discord：Webhook（Sora が作る）→ 1本の日次レポート → ボタン（受け口・Sora だけ・二重押し防止）
- [ ] PC が付いていない時の扱い（PC の仕事は待つ・Actions の仕事は進む）を報告に出す
- [ ] Video Agency の送信の再開（v3 の文を本物で確かめてから）
