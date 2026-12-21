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

## 日本（2026-12-13〜「カナダではなく日本で」）
`python3 -m agency jp shibuya` ＝ 取り込み → 50件調査 → 文（メール）→ お店のサイトで送信許可を確かめる → 送る → 返信を読む → レポート。毎晩 `.github/workflows/video-agency-jp.yml`（main に入ってから動く）
- お店：Overture Maps の渋谷駅まわり（`python3.13 -m agency.source_jp shibuya`、エリアは source_jp.AREAS）。動画が合う業種だけ、チェーン（支店名を落として3店以上・大手の名前）と病院・役所は外す。7,853件、メールあり約2,000。メールアドレスの一覧は git に入れない
- 特定電子メール法：送るのは「お店が営業のために自分で公表しているアドレス」（第3条の例外）だけ。Overture にあるだけでは送らず、**お店のサイトにそのアドレスがあって「広告メールお断り」がない時**だけ published_verified。サイトが SNS・予約サイトだけのお店は送らない
- メールの最後に送信者の名前・住所・連絡先と「不要なら返信を」（第4条）。返信に「不要」などがあればすぐ配信停止。同じアドレスには1回だけ（Gmail の送信済みも見る）
- 1日の上限（最初は10）、20秒あけて送る、エラーが3回続くか認証が切れたら止める。AGENCY_SEND=1 がないと送らずに数えるだけ
- レポートは自分のメールに届く（興味ありのお店＝商談候補は Sora が返事する。値段・契約は Sora）
- 設定：GitHub の Secret「AGENCY_CONFIG」1つに GMAIL_USER=・GMAIL_APP_PASSWORD=・SENDER_NAME=・SENDER_ADDRESS= を1行ずつ（SENDER_EMAIL は Gmail と同じ、上限は10。送り始める時に AGENCY_SEND=1 の行を足す）

## Windsor（カナダ）へのメール（2026-12-21〜 Sora「早く送って」）
- お店：shops.html のお店のうち、Overture で出どころが Meta（お店の Facebook ページの連絡先）か Uberall のメールが、電話番号で結びつくもの（`python3 -m agency.source_ca` → data/ca_windsor.json、git に入れない）。276店。別のお店にも同じアドレスがあれば使わない
- CASL：仕事用に公開されたアドレスに、その仕事に関係する内容（お店の動画の話）だけ＝みなし同意。名前・郵便の住所・メール・「unsubscribe と返信で止める」を必ず入れる。英語の断り（not interested・no thanks・unsubscribe・stop）は即停止
- 送る：最初の1通だけ（売り込まない質問）。日本語のもう一度・自動の返事は送らない。1日10通（CA_DAILY_CAP で変えられる）。`video-agency/CA_SEND` があるときだけ送る（消せば止まる）。日本の夜の実行（video-agency-jp）の中で一緒に動く
- 「Windsor にいる学生」とは書かない（12/24 に日本に帰るため）

## これから（仕様書の順）
- Phase 3：メール。カナダは CASL（日本の特定電子メール法ではない）。公開されたアドレス＋仕事に関係する内容などの例外か、同意の記録がある相手だけ
- Phase 4：Meta / X の公式 API。新規の営業 DM は送れない（相手から来た会話の返事だけ）。Meta のアプリ審査・ビジネス認証が必要
- Phase 5：毎日の自動実行（GitHub Actions）・管理画面
