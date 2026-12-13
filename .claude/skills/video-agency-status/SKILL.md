---
name: video-agency-status
description: 動画編集代行の日本向けメール営業（video-agency、GitHub Actions の video-agency-jp）が動いたか・何通送ったか・返信・エラーを調べて、Sora に短い日本語で報告する。「営業どう？」「メール送れた？」「レポート見て」「動画の営業」と言われた時に使う。
---

# 動画営業の状況を見る

1. 最後の実行：`gh api "repos/sorasora1120/dispatch-viewer/actions/workflows/video-agency-jp.yml/runs?per_page=3" --jq '.workflow_runs[] | .id,.status,.conclusion,.created_at'`
2. ログ（アドレスは「（メール）」に消してある）：`gh api repos/sorasora1120/dispatch-viewer/actions/runs/<id>/jobs --jq '.jobs[0].id'` → `gh api repos/sorasora1120/dispatch-viewer/actions/jobs/<job>/logs | grep -o "send:.*\|replies:.*\|自動送信数：.*\|送れなかった理由：.*\|エラー：.*"`
3. 失敗していたら原因を見る。Gmail のログイン失敗はログに文字数などのヒント（パスワード自体は出ない）。直し方は video-agency/README.md
4. 報告：送った数・今日の上限・興味あり（商談候補）・配信停止・エラー。数字はログにあるものだけ。盛らない
5. 「興味あり」のお店には動画の送り方を自動で返している。動画が届いたら Sora が `video-agency/editor/reel.py` で編集（家の PC）。値段・契約は Sora

守ること：Instagram・Facebook・X の DM は自動で送らない（send.html でタップして Sora が送る）。メールアドレスの一覧を公開リポジトリやログに出さない。送信者の名前・住所は Secret（AGENCY_CONFIG）にだけ。
