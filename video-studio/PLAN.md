# AI 動画制作チーム（video-studio）計画 v0 — 2026-12-13

営業（video-agency・sora-sales-agent）とは別のプロジェクト。DB も営業の情報も混ぜない。
まだ何も入れていない・既存のコードは変えていない（この文書だけ）。

## 1. 今の動画編集の作り
- `video-agency/editor/reel.py`（160行）：フォルダの動画 → 15秒の縦長 1080x1920。
  ffmpeg の scene スコアで動きのある所を選ぶ → 切り抜き → つなぐ → フェード → drawtext（タイトル・最後の文）→ BGM を小さく混ぜる。字幕・音声認識・検査はない
- `video-agency/agency/clips.py`：営業の返信に付いた動画を GitHub Actions で reel.py に通して Sora の Gmail へ（営業側の入口。動画側はここから呼ばれるだけにする）
- 家の PC（Windows・16GB・NVIDIA）は Claude アプリの「claudeの家」から使う。クラウドの会話からは not_available

## 2. Skills の調べた結果（ソースを読んだ。まだ入れていない）
skills.sh はこの環境のネットワークで開けなかったので、GitHub の元のリポジトリを読んだ。

| 候補 | 中身 | ライセンス | 外への通信・注意 | 判断 |
|---|---|---|---|---|
| obra/superpowers の subagent-driven-development / dispatching-parallel-agents / systematic-debugging / verification-before-completion | 手順の文章だけ（SKILL.md） | MIT | なし | 入れる（4つだけコピー。hooks は入れない） |
| anthropics/skills の frontend-design | 文章だけ | リポジトリ記載のとおり | なし | 入れる（テロップ・サムネのデザイン用） |
| vercel-labs/skills の find-skills | `npx skills` で探して入れる | MIT | 使用状況の送信あり（DISABLE_TELEMETRY=1 で止まる）。勝手に入れるのが危ない | 入れない（探すのは Claude が手で、読んでから） |
| microsoft/playwright-cli | ブラウザ操作の CLI＋スキル | Apache-2.0 | なし（開いたサイトへは通信） | 入れる（Browser Agent） |
| browser-use | LLM がブラウザを動かす | MIT | 使用状況の送信あり（ANONYMIZED_TELEMETRY=false で止まる）、LLM の API キーが要る＝有料 | 入れない（Playwright で足りる） |
| HyperFrames（heygen-com、npm hyperframes 0.10.41） | HTML を書いて MP4 にする。lint・check・snapshot・transcribe（whisper.cpp）・tts（Kokoro はローカル）・beats・normalize-audio・GPU エンコーダの検出 | Apache-2.0 | PostHog に使用状況を送る（HYPERFRAMES_NO_TELEMETRY=1 / DO_NOT_TRACK=1 で止める）。cloud・share・publish・ElevenLabs は使わない。依存に puppeteer-core（Chrome） | 試す（テロップ・モーション担当。最初は PC で、通信を止めて） |

ほかに要るもの（スキルではなく道具）：ffmpeg（あり）、faster-whisper 1.2.1（字幕の音声認識・MIT）、auto-editor 31.12（無音カット）、PySceneDetect（カット検出）。

## 3. 専門エージェント（Claude のサブエージェント＋Python の道具）
| エージェント | やること | 使うもの |
|---|---|---|
| Director | 目的・相手・尺・雰囲気を決めて brief.json に | Claude |
| Research | 参考・トレンド・作り方（公開ページだけ、ログインしない） | Playwright CLI |
| Script | 台本・字幕の文・構成 → script.json | Claude |
| Asset | 素材の一覧・長さ・解像度・音の有無・ライセンスのメモ → assets.json | ffprobe |
| Editor | 編集プラン（EDL）→ カット・つなぎ | ffmpeg、PySceneDetect、auto-editor |
| Motion Graphics | テロップ・トランジション（HTML） | HyperFrames（または ffmpeg drawtext） |
| Audio | BGM・効果音・音量（-14 LUFS）・ダッキング | ffmpeg loudnorm |
| Quality | 下の検査を全部。落ちたら直して作り直し（最大3回） | ffprobe・ffmpeg・HyperFrames check/snapshot・Claude が画像を見る |
| Publishing | 形式・解像度・ファイル名・保存場所・制作レポート | ffmpeg |
1本の動画 = `jobs/<日付-名前>/` に brief → script → assets → edl → render → qa.json → report.md。どの段階からでもやり直せる。

## 4. 品質検査（「できた」と言う前に必ず実物を測る）
- 再生できるか：ffprobe で読める・最後まで decode できる（`ffmpeg -v error -i out.mp4 -f null -`）
- 尺・解像度・fps・コーデック（H.264/AAC）
- 音量：loudnorm で -14±1 LUFS、ピーク -1dB 以下、無音の区間
- 映像と音のずれ：音声と映像の長さの差 < 0.1秒
- 字幕：whisper の単語の時刻と字幕の時刻の差 < 0.3秒
- 文字化け・はみ出し・フォント：決まったフォント（Noto Sans JP など無料）だけ、文字の箱が画面の安全域（上下 10%）の中、□（豆腐）が出ていないか → コマを画像にして Claude が見る
- 不自然なカット：0.5秒より短いカット・黒いコマ・止まったコマ（freezedetect / blackdetect）
- 画質：解像度が足りない素材を大きくしすぎていないか、ビットレート

## 5. 動画編集エンジンの比較
| | 向いている | 弱い | 費用 |
|---|---|---|---|
| ffmpeg（今） | カット・つなぎ・音・書き出し・検査。速い・確実 | アニメーションのテロップは書きにくい | 0円 |
| HyperFrames | テロップ・モーション・字幕・HTML のデザイン、AI が書いて検査する仕組みがある | 新しい（0.x）、Chrome が要る、通信を止める設定が要る | 0円（cloud は使わない） |
| Remotion | React でモーション | 会社で使うと有料のライセンス、React が要る | 個人は0円 |
| MoviePy | Python で簡単 | 遅い | 0円 |
→ 骨組みとカット・音・検査は ffmpeg、テロップとモーションは HyperFrames（だめなら ffmpeg の drawtext/ASS 字幕に戻す）。

## 6. GPU の使い分け（NVIDIA・16GB の PC）
- GPU：書き出し（h264_nvenc）、faster-whisper（CUDA、VRAM が少なければ small/medium）、背景の切り抜き（rembg＋onnxruntime-gpu）、HyperFrames の Chrome の描画
- CPU で十分：カット・つなぎ・音量・検査・ffprobe・台本
- クラウド（GitHub Actions、GPU なし）：短いリール（今の clips.py）と検査だけ。長い・重いものは PC

## 7. 無料でできる範囲
できる：カット・字幕（whisper）・テロップ・BGM（無料素材のライセンスを記録）・音量・検査・サムネ（HTML を撮る）・読み上げ（Kokoro）。
できない・お金がかかる：ElevenLabs などの高い声、ストック素材の有料のもの、HyperFrames cloud、LLM の API を使うブラウザ自動操作。

## 8. 営業 AI と共有するもの・しないもの
共有：Skills（.claude/skills）、サブエージェントの作り（役割ごとの文書＋JSON で受け渡し）、タスクの段階（jobs/ の状態）、検査→直す→やり直すの仕組み、エラーの記録、PC の実行環境、Playwright。
共有しない：DB、お店の情報、メール、営業のレポート。動画側は「フォルダの動画と brief」だけ受け取る。

## 9. 実装の順番
1. Skills を入れる（superpowers の4つ・frontend-design・playwright-cli。文章を読んでからコピー）← すぐ
2. `video-studio/` の骨組み：jobs/ の形、brief→script→edl→render→qa→report を Python で（reel.py を使う。消さない）
3. Quality：上の検査を全部コードに＋テスト
4. 字幕：faster-whisper（CPU で動作確認 → PC で GPU）
5. Motion：HyperFrames を PC で試す（通信オフ）。だめなら ASS 字幕
6. Audio：loudnorm・ダッキング
7. clips.py（営業の入口）から新しい流れを呼ぶ
8. PC 用のセットアップ（winget・CUDA の確認）を「claudeの家」で
