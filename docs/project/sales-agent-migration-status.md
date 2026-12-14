# sales-agent → 共通 CRM 移行の準備（2026-12-14）

状態：**実装済み・テスト済み（テストデータ）・本番未確認**。CRM にはまだ何も入れていない。

## できたこと
- `tools/crm_migrate.py export <db> <outdir>`：読むだけ（mode=ro）。outdir（リポジトリの外だけ）に shops.json・touches.json・payload.canonical.json・id_map.csv（contacts.id,key → business_id）・duplicates.csv（候補だけ、まとめない）・missing.csv・summary.json
- `tools/crm_migrate.py report <db> <out.md> --label TEST|PRODUCTION|UNVERIFIED`（なしなら UNVERIFIED）：件数・照合・重複候補・欠け・チェックサム。店名・連絡先は入れない
- 重複の候補：名前（NFKC・小文字・記号なし）が同じで300m以内／電話（数字だけ、先頭の1を外す）が同じ／Facebook URL（http・www・m・末尾 / を外す）が同じ。同じ名前で遠いお店（支店）は候補にしない
- DB の sha256（-wal があれば一緒に）を読む前と後で比べ、違えば止まる
- `write` は `--yes` と CRM_TOKEN・CRM_SOURCE がないと断る（今回は動かしていない）

## テスト
- `python3 -m unittest discover -s tools/tests` → 11 件 OK（架空の6店の DB）
- `cd video-agency && python3 -m unittest discover -s tests` → 51 件 OK

## テストデータでの結果（DATA LABEL: TEST。fb.html から作った DB。本番ではない）
| | 元 | CRM に入れる形 |
|---|---|---|
| お店 | 587 | 587 |
| やり取り | 1（作ったもの） | 1 |
| 連絡しない | 1（作ったもの） | 1 |

- 照合5つ全部 OK、DB の sha256 は前後で同じ
- 重複の候補 9 組（同じ電話 6・同じ Facebook 4。同じ名前で300m以内 0）。同じ建物の別のお店らしいものも入るので、人が見て決める
- 欠け：website 587・email 587・instagram 569・facebook 40・phone 26（name・address・industry・source_date は 0）
- payload sha256：`18e57f00992544e12f5ad91e67220a2aea93483c421b3028a059c5366c002efe`

## 本番（Sora の PC）でやること（読むだけ。PC の Claude が実行）
本物の sales.db の場所は未確認。下の場所は PC-control-center-migration.md の推測。先に sales-agent の画面（start.bat）を閉じる（動いていると sha256 が変わって止まる）。
```powershell
cd $HOME\dispatch-viewer        # tools\crm_migrate.py がある所
$db = "$HOME\claudeの家\sora-sales-agent\data\sales.db"
Test-Path $db
py tools\crm_migrate.py inventory $db
py tools\crm_migrate.py export $db "$HOME\crm-export"
py tools\crm_migrate.py report $db "$HOME\crm-export\report.md" --label PRODUCTION
Get-Content "$HOME\crm-export\report.md"
```
- Sora 経由で貼ってもらうのは report.md だけ（店名・連絡先は入っていない）。`$HOME\crm-export` の他のファイルは PC から出さない
- `write` はまだやらない（レポートを見て決めてから）

## まだ確かめていないこと
- 本物の sales.db の場所・件数・やり取りの数
- 本物の DB で重複の候補がどれだけ本当の重複か
- CRM 側（Supabase）の crm_sync がこの形をそのまま受けるか（ネットに書いていないので未確認）
