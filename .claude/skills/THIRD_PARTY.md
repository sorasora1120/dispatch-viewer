# よそから入れたスキル（2026-12-13、中身を読んでから入れた）
| スキル | 元 | ライセンス | 確かめたこと |
|---|---|---|---|
| subagent-driven-development・dispatching-parallel-agents・systematic-debugging・verification-before-completion | github.com/obra/superpowers @522986d | MIT（各フォルダの LICENSE） | 文章と git だけを使うシェルスクリプト。外への通信なし。hooks は入れていない |
| frontend-design | github.com/anthropics/skills @c82f95b | Apache-2.0（LICENSE.txt） | 文章だけ |
| playwright-cli | github.com/microsoft/playwright-cli @9d4d8e9 | Apache-2.0 | 文章だけ。CLI 本体（@playwright/cli）は入れていない。使うのは開いたサイトとの通信だけ |
入れなかった：find-skills（勝手に入れる・使用状況の送信）、browser-use（有料の LLM API）。
| hyperframes・hyperframes-cli・hyperframes-registry・media-use・reverse-any-video・style-sampling | github.com/heygen-com/hyperframes @929059f | Apache-2.0 | テストのファイルは消した。スクリプトの中に HeyGen・Gemini・Openverse・PostHog などへの通信あり → 各 SKILL.md の先頭に「使わない・送らない」のきまりを足した。CLI 本体（npm hyperframes）は使う時に npx で |
