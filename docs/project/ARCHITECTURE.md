# ARCHITECTURE（今の形）
```
毎日 22:17 JST  GitHub Actions: video-agency-jp（PC はいらない）
  data/jp_*.json（Overture のオープンデータ）
   → research.import_leads（重複と配信停止を外す）
   → run_daily（exclude → 点数・Web/動画の適合度、1日120件）
   → verify_emails（お店のサイトでアドレス公開・お断りなしを確認。JS のサイトは agent-browser）
   → personalize（サイトの言葉を拾う profile → 文 messages_ja v3 → review、3回まで）
   → mailbox（返信・不要・戻ってきたメール） → followup（興味ありへの返事・7日後に1回）
   → sender（v3 だけ・上限・PAUSED なら送らない） → clips（届いた動画 → video-studio → qa に通ったものだけ）
   → report の文 → status.json（管理画面） → Discord（Webhook があれば） → Sora の Gmail へレポート（DB のバックアップ添付）
  その日に作った個別の文は5通までと、作らなかった理由が Actions のログに出る（宛先は出さない）
  DB: SQLite（Actions のキャッシュ va-data-*）
iPhone: send.html（SNS は Sora がタップで送る）・dashboard.html
家の PC（Windows・NVIDIA）: 重い動画（GPU の書き出し・字幕）用。いつも付けておく前提にしない
```
鍵：GitHub Secret `AGENCY_CONFIG`（Gmail・送信者の名前と住所・送信オン・Discord）。workflow は古い個別の Secret（GMAIL_USER など）も渡すが、AGENCY_CONFIG の値が上書きする（sender.config）。個別の Secret が今も登録されているかは未確認。
