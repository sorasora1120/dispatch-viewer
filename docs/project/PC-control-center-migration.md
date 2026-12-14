# sora-control-center を守って非公開リポジトリへ（PC の Claude がやる手順）

クラウドの会話からは PC のフォルダが使えない（「claudeの家」は cannot_be_used）・非公開リポジトリも作れない（403）ので、
**家の PC の Claude アプリ（「claudeの家」の会話）がこの手順でやる**。Sora はこのファイルの場所を貼るだけ。

## 守ること
- 元のフォルダは絶対に消さない・動かさない・`git reset` / `git clean` / `git filter-*` をしない
- 秘密（.env・PIN・パスワード・API キー・トークン）と、お客さん・お店のデータ（*.db・data/・publish-ready/ の実在のお店）は GitHub に上げない
- 中身を外に送るのは、最後の push（非公開リポジトリ）だけ。push の前に Sora に一覧を見せて「いい」と言われてから

## 1. 今の状態を調べる（何も変えない）
```powershell
cd $HOME\sora-control-center
git status --short | Measure-Object | % Count          # 変更中のファイル数
git log --oneline | Measure-Object | % Count           # コミット数
(Get-ChildItem -Recurse -File -Force | Where-Object { $_.FullName -notmatch '\\.git\\' } | Measure-Object Length -Sum) | Select Count, Sum
git remote -v                                         # 何も出なければ GitHub につながっていない
```

## 2. バックアップ（PC の中・リポジトリの外）
```powershell
$d = "$HOME\backup\sora-control-center-$(Get-Date -Format yyyyMMdd-HHmm)"
robocopy $HOME\sora-control-center $d /E /COPY:DAT /R:1 /W:1 | Out-Null
# 数と大きさが元と同じか確かめる
(Get-ChildItem -Recurse -File -Force $d | Measure-Object Length -Sum) | Select Count, Sum
```

## 3. 秘密とデータを探す（中身は表示しない・ファイル名と行番号だけ）
```powershell
# ファイル名で
Get-ChildItem -Recurse -File -Force | Where-Object { $_.FullName -notmatch '\\.git\\' -and $_.Name -match '(\.env|\.db|\.sqlite|pin|secret|token|key|credential|\.pem|\.p12|backup)' } | % FullName
# 中身で（値は出さない：-List で1ファイル1回、行番号だけ）
Select-String -Path (git ls-files) -Pattern 'sk-ant-|sk-[A-Za-z0-9]{20}|ghp_|github_pat_|AKIA|xox[bp]-|password\s*=|api[_-]?key\s*=|BEGIN (RSA|OPENSSH) PRIVATE|@gmail\.com' -List | % { "$($_.Path):$($_.LineNumber)" }
# Git の履歴にも入っていないか（過去のコミット）
git log --all --name-only --format= | Sort-Object -Unique | Select-String '(\.env|\.db|pin\.txt|secret|token)'
git grep -I -l -E 'sk-ant-|ghp_|github_pat_|password *=' $(git rev-list --all) 2>$null | Select -First 20
```
見つかったら：
- 今のファイルだけにある → `.gitignore` に足す（下）。git に入っていたら `git rm --cached <ファイル>`（PC のファイルは残る）
- **過去のコミットに入っていた** → 今の履歴は上げない。新しい履歴で上げる（4b）

## 4. .gitignore（足すだけ・今ある行は消さない）
```
.env
*.env
*.db
*.db-*
*.sqlite*
data/
pin.txt
*pin*.txt
backup/
publish-ready/
logs/
*.log
__pycache__/
.venv/
node_modules/
```
`publish-ready/` に実在のお店のサイトがあれば上げない（見本は「架空のお店」と書いたものだけ）。

## 5. 上げるファイルの一覧を Sora に見せる
```powershell
git add -A --dry-run | Measure-Object | % Count
git ls-files --others --cached --exclude-standard | Out-File $HOME\backup\control-center-upload-list.txt
```
一覧と、3 で見つかったものをどう外したかを Sora に見せて「いい」と言われたら 6 へ。

## 6. 非公開リポジトリを作って push
- 4a 履歴に秘密がない：
  ```powershell
  gh repo create sorasora1120/sora-control-center --private --source . --remote origin
  git add -A; git commit -m "control-center: .gitignore（秘密・データを除外）"; git push -u origin HEAD:main
  ```
- 4b 履歴に秘密があった：元の `.git` は触らず、**別のフォルダ**に今のファイルだけを1コミットで作る
  ```powershell
  $n = "$HOME\sora-control-center-publish"; robocopy $HOME\sora-control-center $n /E /XD .git /R:1 /W:1 | Out-Null
  cd $n; git init -b main; git add -A; git status --short   # .gitignore が効いているか見る
  git commit -m "control-center（秘密・データを除外した最初の版）"
  gh repo create sorasora1120/sora-control-center --private --source . --remote origin --push
  ```
- `gh` がなければ：github.com/new で「Private」・名前 sora-control-center で作ってから `git remote add origin …; git push -u origin main`

## 7. 確かめる
```powershell
gh repo view sorasora1120/sora-control-center --json visibility   # PRIVATE
git ls-files | Select-String '(\.env|\.db|pin|data/)'               # 何も出ない
```
終わったら Sora に：リポジトリの URL・ファイル数・外したもの・バックアップの場所。

## 8. CRM への移行の下見（読むだけ）
dispatch-viewer の `tools/crm_migrate.py` を PC に持ってきて（`git clone` か raw を保存）：
```powershell
py tools\crm_migrate.py inventory $HOME\sora-control-center\<hub.db の場所>
py tools\crm_migrate.py inventory "$HOME\claudeの家\sora-sales-agent\data\sales.db"
```
出た JSON（件数・列名だけ。店名やアドレスは出ない）を Sora 経由でクラウドの会話に貼る。CRM にはまだ書かない。
