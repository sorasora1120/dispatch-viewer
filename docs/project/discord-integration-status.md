# Discord の進み具合（2026-12-14 夜）

| 部分 | 状態 |
|---|---|
| 動画の日次レポート（Webhook） | 実装済み（video-agency/agency/discord.py）。**Webhook がないので一度も送っていない** |
| 2事業のまとめレポート＋ボタン（company_ops/discord_ops.py） | 実装済み・テスト済み（ローカル）。データがない事業は「データなし」と書く |
| ボタンの処理（承認・却下・停止・再開・開始・やり直し・詳細・AIに質問） | 実装済み・テスト済み（ローカルの本物の SQL で）。承認できる人だけ・期限・二重押しは1回・操作の記録は消せない |
| Bot の受け口（Discord の署名を確かめる所） | **未着手**。Discord の Bot を作る（Sora）＋ Vercel に置く。署名の確かめなしでは動かさない |
| しくみが START / RETRY を受け取る | SQL は実装済み（ops_take_commands）。video-agency からよぶ所は未実装 |

二重押し：同じメッセージの同じボタンは idempotency key が同じ → 2回目は何もしない（テスト済み）。
「AIに質問」は自動では答えない（有料の API を使わない）→ Claude の会話に貼ってもらう。
