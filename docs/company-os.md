# SORA AI COMPANY OS — 統合の設計（2026-12-14、Sora 承認ずみの順番で進める）

## 今の形
```
[GitHub Actions 毎晩 22:17 JST]──▶ video-agency（日本・メール）
      │  Overture のお店 → 外す決まり(exclude.py) → 点数 → 文 → サイトで公開を確認 → Gmail で送る → 返信・戻りメール → レポート(Gmail)＋DB の添付
      │  データ：SQLite（Actions のキャッシュ）  画面：dashboard.html（数字だけ）・send.html（SNS はタップで Sora が送る）
      └──▶ video-studio（届いた動画 → 編集 → 仕上げ → qa → Sora の Gmail）
[家の PC]  sora-sales-agent（Windsor・Facebook の管理画面と返信の下書き）
[未]       Website Factory（コードなし。sora-sales-agent の段階8に予定だけ／previews/ に手で作った見本）
```

## まとめたあとの形
```
                 ┌──────── Discord（Sora 専用の非公開サーバー）────────┐
                 │  毎朝のレポート＋ボタン（開始・詳細・停止・やり直し・質問） │
                 └───────────────┬──────────────────────────────────┘
                                 │ ボタン（Discord の署名を確かめる・Sora の ID だけ）
                         Vercel の受け口（ai-company と同じ Vercel・無料）
                                 │ 承認を記録（同じボタンは1回だけ）→ GitHub の API で Actions を動かす
                                 ▼
   GitHub Actions（司令塔：今日の計画 → 承認された工程だけ実行 → 結果を Discord へ）
      ├─ 調査（Overture＋外す決まり＋Web と動画の別々の適合度・理由つき）
      ├─ Video Agency（メール営業・返信・動画の受け取り）→ video-studio（qa に通ったものだけ）
      └─ Website Factory（お店の本当の情報だけで見本 → スマホ・リンク・文の検査 → 公開・送るのは承認後）
                                 │
                 Supabase（共通 CRM：1店1件、Web と動画の営業記録は別、送信記録・承認記録）
```

## 共通のデータ（Supabase、Sora しか読めない・公開リポジトリには入れない）
- `crm_shops`：1店1件（店名・住所・業種・公式サイト・SNS・公開連絡先と根拠・外した理由・Web の適合度と理由・動画の適合度と理由・配信停止・商談・契約・制作・売上）
- `crm_touches`：接触の記録（service = web / video、送った内容・返信・日時）
- `crm_sends`：メール1通ずつ（件名・本文・Message-ID・Gmail のリンク・SMTP の結果・戻ってきたか・返信）
- `ops_approvals`：Discord の承認（誰が・いつ・何を・結果。同じボタンは1回）
- `ops_runs`：毎日の実行（工程・回数・時間・結果）。上限：1日に Actions 3回まで・再試行3回・1回60分

## 上限（AI が勝手に続けないように）
- 1日の実行：承認1回につき1回。やり直しは工程ごとに3回まで
- メール：1日の上限（10→30通）・配信停止と営業お断りは必ず守る
- 有料の API・契約・料金の確約・公開・最終納品・営業ルールの変更は Sora の承認が要る

## 進み具合
- [x] 外す決まり（ブランド・大企業・チェーン・本社のお店ページ）と、決まりを確かめるまでの一時停止（PAUSED）
- [x] 記録のバックアップ（毎晩のレポートに DB を添付）
- [x] 送ったメールを1通ずつ記録・戻りメール・レポートに一覧
- [ ] Supabase の CRM（止まっていたので再開中）
- [ ] Discord（レポートのみ → ボタン → 承認の記録）
- [ ] Web と動画の別々の適合度
- [ ] Website Factory
- [ ] 全体のテスト・セキュリティの確認
