# PROJECT_STATE（2026-12-14 更新）
事実だけ。数字は video-agency/status.json（2026-12-14 06:28 JST）から。

## 動いているもの
- **動画営業メール（日本・video-agency）**：GitHub Actions `video-agency-jp`、毎日 22:17 JST。渋谷・新宿 13,401 店を取り込み、調べた 400、サイトで送ってよいと確かめた 58。送った 10 通（12/13）、返信 0。
  - **送信は一時停止中**（`video-agency/PAUSED`、12/14 Sora 承認）。理由：営業先の選び方（ブランド除外）と個別メール v3＋レビューを入れたので、本物のお店で作った文を確かめてから再開する
  - Burberry には送っていない（12/14 Sora が送信済みを確認）
- **SNS 用の送るページ**：video-agency/send.html（756 店、1日20店、タップでコピー→アプリ。送るのは Sora）
- **管理画面**：video-agency/dashboard.html（status.json を読むだけ）
- **案件ビューア・Windsor 営業ページ類**：index.html など（CLAUDE.md の一覧）

## 作ったが本番でまだ確かめていないもの
- 個別メール v3（profile → messages_ja → review）：テストのみ。本物のサイトでは次の夜の実行が初めて
- Discord の日次レポート：DISCORD_WEBHOOK が AGENCY_CONFIG にまだない
- video-studio（qa・finish・make・titlecard・explainer）：テストの素材だけ。お店の動画は 0 本
- Supabase の CRM：プロジェクトは起きている（ACTIVE_HEALTHY）。テーブルはまだ作っていない

## 別の場所にあるもの（2026-12-14 監査）
- 家の PC の sora-control-center（見本サイト・台本から動画・承認・AI 社員6人・Ollama）と sora-sales-agent（Windsor の Facebook 587店）。DB も管理画面も Video Agency と別。くわしくは AUDIT-2026-12-14-integration.md

## まだないもの
- Website Factory（お店ごとの見本サイトを自動で作るしくみ）のコード
- Discord のボタン・承認の記録
- 字幕の文字起こし（faster-whisper。家の PC が必要）

## 2026-12-14 共通 CRM
- 実装・テスト済み：Supabase の共通 CRM（docs/project/CRM.md）、video-agency の crm.py（送る前の確認・毎晩の同期）。テスト 51 OK、SQL はロールバックで確認。
- まだ動いていない：CRM_TOKEN が AGENCY_CONFIG にない → 本番では使っていない。control-center・sales-agent はまだつないでいない（PC のコードが GitHub にない）。
- 12/14 追記：移行の道具 tools/crm_migrate.py（読むだけ）・crm_count・本番 DB の下見（2,582店）。register は全部 off（本番につなぐまで）。PC の作業は docs/project/PC-control-center-migration.md。
