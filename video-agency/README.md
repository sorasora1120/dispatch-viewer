# AI Video Agency — 営業の自動化

仕様書 v1.0 を段階的に作る。いまは **Phase 1（顧客リサーチ・DB・優先度）と Phase 2（営業文）**。

## 使い方
```
cd video-agency
python3 -m agency daily      # 取り込み → 最大50件を調査 → 営業文 → reports/日付.md と out/leads.csv
python3 -m agency messages   # 営業文だけ作る
python3 -m unittest discover -s tests
```
DB は `data/agency.db`（git に入れない。Phase 5 で Actions から動かす時に置き場所を決める）。

## Phase 1 でやっていること
- 候補：`../shops.html` のお店（Overture Maps のオープンデータ・Windsor の自分のサイトがない個人のお店）。電話番号か「名前＋町」で重複を外す。配信停止リストは取り込まない
- 優先度（100点）：投稿頻度20・改善余地25・活動状況20・継続需要20・連絡先15。**SNS の中身はまだ見ていない**ので、頻度・改善余地・継続需要は業種とリンクからの推定（score_detail に書く）
- 送信：しない。`contact_permission_status` は全件 `unknown`＝送らない。メールアドレスは集めない

## Phase 2 でやっていること（agency/messages.py）
- fb.html と同じ方針で、最初の文は売り込まない：あいさつ＋自己紹介（Windsor の学生・動画編集を練習中）＋その業種の短い動画の例を入れた答えやすい質問1つ
- 相手が乗ってきたら2通目 offer：手元の動画から1本だけ無料で編集（値段は出さない）。SMS 用は STOP の一文つき
- Claude API は使わない（お金がかかる）。言い回しをお店ごとに決まった組み合わせで変える（同じお店は何度作っても同じ文）。日本語のお店用の文もある
- AI っぽい・営業っぽい言い回し（elevate・leverage・I hope this message finds you well・ダッシュ など）が入ったら作らない。ほかのお店とまったく同じ文になったら作らない（同じ名前の Kims Nails & Spa が2件あって1件止まった）
- 送らない（sending_status は not_sent のまま）

## これから（仕様書の順）
- Phase 3：メール。カナダは CASL（日本の特定電子メール法ではない）。公開されたアドレス＋仕事に関係する内容などの例外か、同意の記録がある相手だけ
- Phase 4：Meta / X の公式 API。新規の営業 DM は送れない（相手から来た会話の返事だけ）。Meta のアプリ審査・ビジネス認証が必要
- Phase 5：毎日の自動実行（GitHub Actions）・管理画面
