# 今の状態（2026-12-14 夜・承認のあと）— くわしくは night-shift-report.md

- 動画の営業：毎晩 GitHub で動く。**送信は止めている**（video-agency/PAUSED）。メールは v8（短い文・引用の決まりを4回強めた）。送るのは最新の版だけ。本物のお店の文は va-preview（読むだけ）で見られる。見本10通は email-samples-v4.md。Sora が本物の文を見るまで再開しない
- 共通 CRM：**v2 も本番に入れた**（2026-12-14、0件のまま。バックアップ sql/backup-20261214-before-v2.sql・取り消し sql/rollback-v2.sql）。video-agency は **dry-run 固定**（ワークフローの CRM_MODE_LOCK。数えるだけ・CRM に書かない・CRM_TOKEN なし）
- sales-agent・control-center：家の PC の中だけ。クラウドからは見られない
- Discord：作ってあるが一度も送っていない（Webhook・Bot がない）
- 今夜の作業：Sora の OK のあと main に push 済み（force push なし）。dispatch-viewer は**公開リポジトリ**（秘密・個人情報が入っていないことは確かめた）

- 12/15 メール12通の検証：合格5・要確認2・不合格5。テスト77個 OK。送信は止めたまま（Sora の human_review.txt の ok 待ち）。video-agency-jp は手動で止められている（理由不明・戻していない）。

- 12/21 5通送った（Sora の ok）。返事・もう一度は FOLLOWUP_PAUSED で止めている。人の確認待ち40通。
