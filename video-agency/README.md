# AI Video Agency — 営業の自動化

仕様書 v1.0 を段階的に作る。いまは **Phase 1（顧客リサーチ・DB・優先度）**。

## 使い方
```
cd video-agency
python3 -m agency daily      # 取り込み → 最大50件を調査 → reports/日付.md と out/leads.csv
python3 -m unittest discover -s tests
```
DB は `data/agency.db`（git に入れない。Phase 5 で Actions から動かす時に置き場所を決める）。

## Phase 1 でやっていること
- 候補：`../shops.html` のお店（Overture Maps のオープンデータ・Windsor の自分のサイトがない個人のお店）。電話番号か「名前＋町」で重複を外す。配信停止リストは取り込まない
- 優先度（100点）：投稿頻度20・改善余地25・活動状況20・継続需要20・連絡先15。**SNS の中身はまだ見ていない**ので、頻度・改善余地・継続需要は業種とリンクからの推定（score_detail に書く）
- 送信：しない。`contact_permission_status` は全件 `unknown`＝送らない。メールアドレスは集めない

## これから（仕様書の順）
- Phase 2：営業文（英語。Windsor のお店なので）
- Phase 3：メール。カナダは CASL（日本の特定電子メール法ではない）。公開されたアドレス＋仕事に関係する内容などの例外か、同意の記録がある相手だけ
- Phase 4：Meta / X の公式 API。新規の営業 DM は送れない（相手から来た会話の返事だけ）。Meta のアプリ審査・ビジネス認証が必要
- Phase 5：毎日の自動実行（GitHub Actions）・管理画面
