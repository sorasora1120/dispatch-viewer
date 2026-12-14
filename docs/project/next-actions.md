# 次にやること（2026-12-14 夜の時点）

## Sora に決めてほしいこと（承認）
1. 営業メール：`email-quality-review.md` の直し方（短く・お店にとっての良いところ・言い回し）を入れていいか → 入れてから、送信の再開をもう一度聞く
2. CRM v2（`sql/crm_v2_additive.sql`）を本番の Supabase に入れていいか（足すだけ）
3. video-agency を CRM に dry-run でつないでいいか（AGENCY_CONFIG に `CRM_TOKEN=` と `CRM_MODE=dry-run`）
4. 今夜の作業を GitHub に push していいか（今はこのコンテナの中にだけコミットしてある）

## PC でやること（Sora が PC の Claude に頼む）
- `PC-control-center-migration.md` の順で、control-center のバックアップ → 秘密の確認 → 非公開リポジトリ
- `sales-agent-migration-status.md` の PowerShell で、本物の sales.db を読むだけで調べる → 数字を貼ってもらう

## 次の6時間（優先順）
1. メールの直し（承認のあと）→ ローカルで 100 店ぶん作ってチェック → 送信の再開を聞く
2. CRM v2 の適用と video-agency の dry-run（承認のあと）
3. Discord：Bot を作る手順（Sora）と、署名を確かめる受け口（Vercel、ai-company と同じところ）
4. video-agency が START / RETRY を受け取る所
5. PC から届いた数字で sales-agent・control-center をつなぐ
