# TASKS（2026-12-14）
## 終わった（証拠）
- [x] ブランド・大企業の除外（exclude.py、テスト test_exclude）
- [x] 送信記録を1通ずつ残す（sends テーブル、件名・本文・Message-ID・Gmail リンク）
- [x] 個別メール v3 とレビュー（テスト 41 個 OK、独立レビューの指摘 13 件を直した）
- [x] 戻ってきたメールの確認が日本語で止まる不具合（mailbox.BOUNCE_FROM を ASCII に）
- [x] Skills の追加（.claude/skills/THIRD_PARTY.md）と役割のエージェント 9 つ（.claude/agents/）

## 次（Claude）
- [ ] 次の夜の実行で作られた v3 の文を読む（Actions のログ「----- 個別の文」）→ 問題なければ PAUSED を消して再開を Sora に報告
- [ ] Supabase に CRM のテーブル（crm_shops・crm_touches・crm_sends・ops_approvals・ops_runs）
- [ ] Website Factory の最初の形（見本サイト1枚＋スマホの検査）
- [ ] Discord のボタン（Vercel の受け口＋承認の記録）

## Sora の確認待ち
- [ ] Discord の自分だけのチャンネルに Webhook を作って、AGENCY_CONFIG に `DISCORD_WEBHOOK=` を足す
- [ ] （あとでいい）前の Actions の実行を消す（まとめにお店の公開アドレスが残っている）・間違えて作ったリポジトリ AGENCY_CONFIG を消す

## 2026-12-14 CRM の続き
- [ ] （Sora の OK のあと）AGENCY_CONFIG に CRM_TOKEN= と CRM_MODE=dry-run → 1晩見て live。今は入れない
- [ ] Sora：PC の会話で control-center を非公開リポジトリ sorasora1120/sora-control-center に上げてもらう
- [ ] Claude：今夜の実行で v3 の文を読んで、よければ PAUSED を外す
- [ ] Claude：control-center・sales-agent を crm_sync につなぐ（register:<しくみ> を on にしてから）
- [ ] Discord：Webhook → レポート → ボタン（ops_approvals）
