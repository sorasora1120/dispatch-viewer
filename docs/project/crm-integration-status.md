# 共通 CRM の進み具合（2026-12-14 夜）

| 部分 | 状態 | 根拠 |
|---|---|---|
| 表・関数 v1（crm_shops・crm_touches・ops_*、crm_sync・crm_check v2・crm_count） | **本番の Supabase に入っている**（データ 0 件・登録は全部閉じている） | 昼に適用・ロールバックの試験 |
| v2 の足し算（変更の履歴・同じお店の候補・移行の取り消し・Discord の承認/STOP/RETRY・監査ログ） | **実装済み・テスト済み（ローカルの Postgres）・本番には入れていない** | `sql/crm_v2_additive.sql`、`sql/test/run_tests.sh` → 全部 ok |
| video-agency のつなぎ（crm.py） | **実装済み・テスト済み・本番はオフ** | `CRM_MODE` を書かなければ off＝今までと同じ。dry-run は数えるだけ。live は CRM_TOKEN も要る |
| 本物の SQL での通しの試験 | テスト済み（ローカル） | `video-agency/tests/test_crm_pg.py`（CRM_PG_TEST=1）：登録→送る前の確認→同期（2回目は続きだけ）→別の ID・同じアドレスの配信停止で止まる→違うトークンで止まる→STOP→配信停止は戻らない |
| sales-agent | 道具は実装済み・テスト済み（**テストデータ**）。本番の DB は未確認 | `sales-agent-migration-status.md` |
| control-center | 未着手（PC の中・DB の形がわからない） | `PC-control-center-migration.md` |

## 決まり（テストで確かめたもの）
- 同じ business_id は1行、同じ連絡（source + source_ref）は1行。2回送っても増えない
- 空で来た項目は前の値を消さない。配信停止は一度入ったら、どのしくみからの同期でも戻らない（理由も上書きされない）
- 同じアドレス・同じ電話・同じ名前（同じ地域で住所が同じか片方が空）は「同じお店かも」の候補にするだけ。**まとめない**。住所が違う同じ名前（支店）は候補にもしない
- 別の事業が30日以内に連絡したお店は止める（同じ事業は止めない）。STOP 中はどのしくみも送らない
- 取り消し（crm_rollback_batch）は allow_rollback が on の時だけ。消すのは「その移行で作った・配信停止でない・ほかの連絡がない」お店だけ。終わると自動で off
- 店の情報が変わると crm_shop_history にどのしくみが何を変えたか残る
- anon は表を読めない。関数はトークンがある時だけ

## 本番に入れる時（Sora の OK のあと）
1. `crm_v2_additive.sql` を Supabase に適用（足すだけ）
2. `ops_flags` の `register:video-agency` を on → AGENCY_CONFIG に `CRM_TOKEN=` と `CRM_MODE=dry-run` → 1晩見る → `CRM_MODE=live`
