# 自動化の道具の比較と決めたこと（2026-12-13）
ソースを読んで、ここで試せるものは試した。値段は各社のサイトがこの環境のネットワークで開けないので、ソースと README で確かめた範囲だけ書く（数字は書かない）。

| 候補 | できること | 入れやすさ | 費用 | 安全 | 決めたこと |
|---|---|---|---|---|---|
| **Agent Browser**（vercel-labs、Apache-2.0、0.45.0） | 本物の Chrome を CLI で動かす。ページの要素（@e1…）・クリック・待つ・HTML/テキスト・スクショ・ログイン状態の保存（state save/load、プロファイル）・分かりやすいエラー（「要素が隠れている」など） | `npm i -g agent-browser`。`agent-browser install` は Chrome を落とすが、手元の Chrome を `AGENT_BROWSER_EXECUTABLE_PATH` で使えば不要 | 0円 | ここで試した：開く・要素の一覧・HTML・保存は OK、要素が隠れている時・つながらない時はエラーで止まる。postinstall は自分の GitHub のリリースから本体を落とすだけ | **入れた**。お店のサイトの確認で、JavaScript で中身を出すサイトだけブラウザでもう1回見る（1回の実行で15店まで、見るだけ・ログインしない）。スキルはリポジトリにあった |
| Browser Use（MIT） | LLM がブラウザを動かす | pip | LLM の API が要る＝有料 | 使い方の送信あり（オフにできる） | **入れない**（Agent Browser と同じ役で、お金がかかる） |
| Playwright | テスト・スクショ | もう入っている | 0円 | — | 画面のチェック（Claude が撮って見る）に使い続ける。スキル playwright-cli も入れた |
| Claude の Chrome 連携 | Sora の Chrome でログインしたまま操作 | 家の PC の Chrome＋拡張 | 0円 | Sora のアカウントで動くので、送信・投稿はしない | 必要な時だけ（Instagram などの中を見る時。送るのは Sora） |
| **n8n**（Sustainable Use License：自分の仕事に使うのは無料、売る・人に使わせるのは不可。.ee は有料） | 毎日の流れを画面でつなぐ | Windows でも `npx n8n` で動く（Docker なしでよい）。ただ PC がずっとついている必要 | 自分で動かせば0円、n8n Cloud は有料 | — | **今は入れない**。毎日の流れは GitHub Actions（0円・PC なし）でもう動いている。n8n にすると PC を一日中つける＝電気代と止まる心配が増えて、同じことを2か所でやることになる。PC で毎日やる仕事（重い動画など）が増えたら考え直す |
| **Firecrawl**（firecrawl/cli） | サイトを読む・まとめて読む・検索 | CLI＋スキル13個 | クラウドは API キー（無料の分を超えるとお金）。自分で動かすなら Docker＋Redis | キーはコードに書かない | **入れない**。今やりたい「お店のサイトでメールの公開と『お断り』を確かめる」は、urllib＋リンクをたどる＋Agent Browser で0円でできている。大量に読むのはサイトの迷惑にもなる |
| **oh-my-claudecode**（MIT）の autopilot / ralph | 止まらずに作り続ける | プラグイン。hooks が15個（止める操作を止める Stop、許可を自動で答える PermissionRequest など） | Claude の使用量が増える | 止まらない・勝手に許可するのは危ない | **入れない**。代わりに、入れたスキル（subagent-driven-development・verification-before-completion・systematic-debugging）＋「完了の条件・最大の回数・テストが通ったら終わり」をこちらで決めて回す（下のきまり） |
| **HyperFrames**（Apache-2.0、0.10.41） | HTML → MP4、lint・check・snapshot・文字起こし・読み上げ | npx、Chrome と ffmpeg | 0円（cloud・HeyGen・Gemini・ElevenLabs は使わない） | 使い方の送信（PostHog）→ `HYPERFRAMES_NO_TELEMETRY=1 DO_NOT_TRACK=1` | **入れた**。スキル6つ（使わない・送らないきまりを先頭に）、`video-studio/studio/titlecard.py` で日本語のテロップのカードを作って qa に通すところまで試した |

## 1つにまとめた形
- **スケジュール**：GitHub Actions（毎晩 22:17）＝ n8n の役
- **ブラウザ**：Agent Browser（確認）・Playwright（画面のチェック）
- **Web の情報**：urllib ＋ リンクをたどる ＋ Agent Browser ＝ Firecrawl の役
- **判断・企画・文**：Claude（チャット）と型の文（API なし）
- **動画**：video-studio（ffmpeg ＋ HyperFrames）→ qa（ffmpeg で実物を測る＋コマの画像を Claude が見る）
- **顧客と履歴**：SQLite（Actions のキャッシュ。メールアドレスは公開しない）
- **レポート**：毎晩 Gmail ＋ 管理画面 `video-agency/dashboard.html`（数字だけ、毎晩更新）

## 自動で作り続ける時のきまり（ralph の代わり）
1. 完了の条件を先に書く（テストの名前・検査の項目）
2. 最大 3 回まで作り直す。越えたら止めてレポート
3. 「できた」はテストと qa の結果を見てから（verification-before-completion）
4. 有料の API・契約・送信の範囲を広げることは、Sora に聞く
