# 共通 CRM（Supabase）— 2026-12-14〜

動画（video-agency）と Web（control-center・sales-agent）で **1店1行** の顧客データを共有する。
Supabase プロジェクト `ggonrzyuntrzrjthufwa`（Free・ai-company と同じ）。

## テーブル
| テーブル | 中身 |
|---|---|
| crm_shops | 1店1行。business_id（`jp:<dedup_key>` / `ca:<名前@緯度,経度>`）・連絡先・取得元・信頼度・Web/動画の適合度と理由・営業状況・配信停止・facts（確かめた事実）と guesses（推測）を分ける |
| crm_touches | 連絡の履歴。business（web / video）・channel・direction（out / in / note）・件名・本文・結果。`unique(source, source_ref)` で二重に入らない |
| ops_flags | `stop_all`（on で全部のしくみが送らない）、`register:<しくみ>`（最初のトークン登録の受け付け） |
| ops_runs | 毎晩の実行の記録 |
| ops_approvals | 承認（Discord のボタン用・idempotency_key で二重に実行しない）※まだ使っていない |
| ops_tokens | しくみごとのトークンの sha256（だれも直接読めない） |

## 書き方・読み方
- 書くのは関数だけ：`crm_sync`・`crm_check`・`ops_log_run`（SECURITY DEFINER）。しくみごとのトークン（20文字以上）で確かめる。
- 最初の1回でトークンを登録。登録できるのは `ops_flags` の `register:<しくみ>` が `on` のしくみだけで、登録したら自動で `off`
  （URL と公開キーは公開リポジトリにあるので、ほかの人が先に登録できないように）。
  今は全部 `off`（12/14 Sora「最初は読み書きのテストだけ・本番営業には接続しない」）。つなぐ時に Claude が `on` にする。
  12/14 夜から：video-agency は `CRM_MODE`（off / dry-run / live）で決まる。書かなければ off＝CRM を使わない（CRM_TOKEN だけ入れても使わない）。
  `CRM_MODE=live` なのに CRM_TOKEN がない・CRM につながらない・返事の形がおかしい夜は送らない。
- 読むのは Sora のログイン（RLS、uid 74961dcf-…）だけ。anon は表を読めない。
- `crm_check`：配信停止、または **別の事業** がこの30日に連絡したお店を返す。`stop_all` も返す。
- 配信停止は同期で戻らない（一度 true になったら true のまま）。

## video-agency（毎晩の jp）
1. 送る前に `crm.precheck`：止めるお店は送らない（理由「CRM：…」）。`stop_all=on` なら送らない。
   live なのに CRM につながらない夜は送らない（確かめずに送らない）。off なら今までどおり。
2. 送ったあと `crm.sync`：調べた・送った・返事のあったお店、送ったメール（件名・本文・結果）、返事を写す。
3. `ops_log_run` に結果。
- 本番につなぐ時：Secret `AGENCY_CONFIG` に `CRM_TOKEN=<英数字20文字以上>` と `CRM_MODE=dry-run`（1晩見る）→ `CRM_MODE=live`。

## SQL
**2026-12-14 v2 も本番に入れた**（`crm_v2_additive.sql`。前の状態は `backup-20261214-before-v2.sql`、取り消しは `rollback-v2.sql` → backup の順）。v1：`docs/project/sql/crm_shared_v1.sql`（テーブル・関数）・`crm_register_gate.sql`（登録の受け付け）・`crm_check_v2.sql`（ID が違ってもアドレスが同じお店を `blocked_emails` で返す）。
テスト（ロールバックで実行・何も残さない）：同期・別の事業で止まる・配信停止は戻らない・anon は読めない・
受け付けていないしくみは登録できない・違うトークンは通らない → 全部 OK（2026-12-14）。

## レビューで直したこと（2026-12-14、independent-critic）
- アドレスだけ同じお店（Web 側の別 ID）の配信停止が効かなかった → `blocked_emails` で照合
- 送り済みのお店への「興味ありへの返事」「7日後のもう一度」が CRM を見ていなかった → 送り済みも確かめて止める。ほかの事業で配信停止のお店はこっちでも配信停止に
- `stop_all` が `"on"` 以外の値だと止まらなかった → はっきり off 以外は止める
- 最初の登録をだれでもできた（TOFU）→ `register:<しくみ>` が on のしくみだけ
- 毎晩、連絡の記録を全部送り直していた → 前に写した続きだけ（`crm_state`）
- 12/14 夜：登録の受け付けは全部閉じた（register:* = off）。つなぐ日に開けて、すぐ本物のトークンで登録する
