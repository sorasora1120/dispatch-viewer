# よそから入れたスキル（2026-12-13、中身を読んでから入れた）
| スキル | 元 | ライセンス | 確かめたこと |
|---|---|---|---|
| subagent-driven-development・dispatching-parallel-agents・systematic-debugging・verification-before-completion | github.com/obra/superpowers @522986d | MIT（各フォルダの LICENSE） | 文章と git だけを使うシェルスクリプト。外への通信なし。hooks は入れていない |
| frontend-design | github.com/anthropics/skills @c82f95b | Apache-2.0（LICENSE.txt） | 文章だけ |
| playwright-cli | github.com/microsoft/playwright-cli @9d4d8e9 | Apache-2.0 | 文章だけ。CLI 本体（@playwright/cli）は入れていない。使うのは開いたサイトとの通信だけ |
入れなかった：find-skills（勝手に入れる・使用状況の送信）、browser-use（有料の LLM API）。
| hyperframes・hyperframes-cli・hyperframes-registry・media-use・reverse-any-video・style-sampling | github.com/heygen-com/hyperframes @929059f | Apache-2.0 | テストのファイルは消した。スクリプトの中に HeyGen・Gemini・Openverse・PostHog などへの通信あり → 各 SKILL.md の先頭に「使わない・送らない」のきまりを足した。CLI 本体（npm hyperframes）は使う時に npx で |

## 2026-12-14 追加（中身をすべて読んでから入れた。どれも Markdown だけで、実行するスクリプトなし）
| Skill | 出どころ | ライセンス | 確かめたこと |
|---|---|---|---|
| dialectic, dispatch, orchestrate, principles | github.com/mehdiforoozandeh/skills @ 1b98ea6 | MIT | 外への通信・認証情報の読み取り・コマンドの実行なし。dispatch の「grok」（Cursor の別サービス）はここにないので使わない、と各 SKILL.md の先頭に書いた。dispatch の references/grok.md は消した |
| complex-work, secure-code | github.com/dnviti/agent-skills @ a97c426 | MIT | 外への通信・スクリプトなし。中身は手順と確認のリストだけ |
| test-driven-development | github.com/obra/superpowers @ 522986d | MIT | 外への通信・スクリプトなし |

入れなかった：
- longrun（同じリポジトリ）：Claude 全体の設定にフック（Stop・UserPromptSubmit など）を入れ、返事を語彙のチェックで止める・研究用クラスタ（Slurm）を前提・初回に外からデータを取る。代わりに docs/project/ の引き継ぎファイルで同じ目的を果たす
- webapp-testing（anthropics/skills）：Playwright で開く部分が、もう入っている playwright-cli と同じ。サーバーを起動するスクリプト付き
- full-review：指定のリポジトリになかった。Claude Code に最初からある /code-review と /security-review を使う
- systematic-debugging・verification-before-completion：もう入っている（重複させない）
