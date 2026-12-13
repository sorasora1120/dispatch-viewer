# ほかのセッションへ（営業システムを1つにまとめるため）

video-agency（このフォルダ）にもうあるもの。作り直さずに使ってください。
- `agency/source_jp.py`：日本のお店を Overture Maps から（渋谷 7,853件・メールあり約2,000）
- `agency/compliance.py`：特定電子メール法。お店のサイトにそのアドレスが載っていて「営業メールお断り」がない時だけ送る（第3条の例外）。送信者表示（第4条）
- `agency/sender.py`：Gmail（アプリパスワード）で送る。1日上限・20秒あけ・エラー3回で停止・AGENCY_SEND=1 がないと送らない
- `agency/mailbox.py`：返信を読む。「不要」→ 即配信停止、興味あり → 商談候補。Gmail の送信済みを見て同じアドレスに2回送らない
- `agency/messages.py`：最初の文（日本語メール・英語 DM・SMS）。AI っぽい言い回しを止める
- `.github/workflows/video-agency-jp.yml`：毎晩 22:17（日本時間）に全部を自動で。設定は GitHub Secret「AGENCY_CONFIG」
- `editor/reel.py`：お店の動画 → 縦長15秒のリール（家の PC 用）

## 調べたリストを渡す方法
CSV（UTF-8、1行目は列名）にして  `python3 -m agency import-csv リスト.csv`
列：company_name, industry, country, language, website, email, email_source_url, instagram, facebook, x, tiktok, youtube, line, contact_form, phone, town, source
- email_source_url：そのアドレスが載っていたページ（お店の公式サイト）。なくても入るが、送る前に必ずサイトで確かめる
- メールアドレスの一覧は公開リポジトリに入れない（dispatch-viewer も sora-sales-agent も今は public）

## 自動で送るのはメールだけ
Instagram・Facebook・X の DM は公式 API で最初の1通を送れない（相手から来た会話の返事だけ）。非公式の自動化はアカウントが止まる。
問い合わせフォームの自動送信は、多くのサイトが禁止していて迷惑なのでしない。これらは「タップで文をコピーしてアプリを開く」まで。
