# 共通 CRM への移行計画（2026-12-14）

元のデータは消さない・上書きしない。移行の道具 `tools/crm_migrate.py` は DB を読むだけ（mode=ro）で開く
（手元の DB で、実行前後の md5 が同じことを確かめた）。

| しくみ | 元データ | business_id | 事業 | 件数（確かめたもの） |
|---|---|---|---|---|
| video-agency | Actions cache の agency.db | `jp:<dedup_key>` | video（v3 で web の提案もある → 文の service で分ける） | **本番 DB（12/14、crm-inventory）**：取り込み 13,401・移すお店 2,582・連絡 10（送ったメール） |
| sales-agent | PC の `sora-sales-agent\data\sales.db` | `ca:<名前@緯度,経度>`（fb.html と同じ） | web | PC の DB はまだ見ていない。fb.html から作った試しの DB では 587店 |
| control-center | PC の hub.db | 未定 | web / video | **まだ見ていない**（中身の形がわからない → PC で inventory） |

## video-agency の本番 DB（読むだけで調べた）
- 移すお店 2,582（調べた・送った・止めたお店。取り込んだだけの約1万件は移さない）
- 重複：business_id 0・同じアドレス 0・**同じ名前（地域内）108**（支店か同じお店の別の記録。移してから見る・自動ではまとめない）
- 欠け：メール 1,993・電話 82・サイト 76・連絡先が何もない 0
- 配信停止 0、連絡 10（全部 動画/メール/送った）・お店のない連絡 0

## 照合のしかた
1. 移す前に `inventory`（件数・重複・欠け）
2. `write --yes`（500件ずつ・同じものは二重に入らない）
3. `verify`：CRM の `crm_count`（そのしくみが入れた数）が手元以上か。配信停止の数も
4. しくみの間の重複（同じお店が JP と CA の両方にはない想定）はアドレスで `crm_check` の `blocked_emails` が拾う

## 順番
1. ✅ CRM の表・関数（ロールバックの試験で OK、既存の ai-company の表はそのまま）
2. ✅ 移行の道具・video-agency の本番 DB の下見
3. ⏳ PC：control-center のバックアップと非公開リポジトリ（`PC-control-center-migration.md`）、sales-agent と hub.db の下見
4. ⏳ Sora の OK で書き込み開始：`register:<しくみ>` を on → トークン登録 → write → verify
5. ⏳ video-agency の毎晩の同期・送る前の確認をオン（AGENCY_CONFIG に CRM_TOKEN）
