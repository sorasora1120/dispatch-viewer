# MASTER_PLAN
目標：Sora が毎日1回、Discord（今は管理画面）でレポートを見て承認するだけで、日本の小さなお店向けの Web 制作・動画制作の営業から制作・品質検査までが回る。お金・契約・公開・最終納品は Sora。

順番（docs/company-os.md の Phase。各 Phase はテストに通るまで次へ進まない）
1. 現状調査とバックアップ ✓
2. 共通データの設計（1店1レコード、Web と動画の営業履歴は分けて持つ） ✓（設計のみ）
3. 共通 CRM（Supabase） ← 次
4. Discord のレポートと承認ボタン（レポートは作った・Webhook 待ち）
5. Website Factory と Video Studio をつなぐ
6. 営業先の質と送信記録 ✓（除外・個別メール・sends）
7. 毎日の自動実行（Actions） ✓（動いている・今は送信停止）
8. 全体テストとセキュリティ確認
