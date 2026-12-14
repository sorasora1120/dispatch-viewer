# 今の状態（2026-12-14 夜・承認のあと）— くわしくは night-shift-report.md

- 動画の営業：毎晩 GitHub で動く。**送信は止めている**（video-agency/PAUSED）。メールは v4（短い文）に直した。送るのは v4 だけ。見本10通は email-samples-v4.md。Sora が本物の文を見るまで再開しない
- 共通 CRM：**v2 も本番に入れた**（2026-12-14、0件のまま。バックアップ sql/backup-20261214-before-v2.sql・取り消し sql/rollback-v2.sql）。video-agency は **dry-run 固定**（ワークフローの CRM_MODE_LOCK。数えるだけ・CRM に書かない・CRM_TOKEN なし）
- sales-agent・control-center：家の PC の中だけ。クラウドからは見られない
- Discord：作ってあるが一度も送っていない（Webhook・Bot がない）
- 今夜の作業：Sora の OK のあと main に push 済み（force push なし）。dispatch-viewer は**公開リポジトリ**（秘密・個人情報が入っていないことは確かめた）
