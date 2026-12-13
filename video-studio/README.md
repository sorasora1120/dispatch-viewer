# video-studio（AI 動画制作。営業とは別）
計画と調査：PLAN.md。

```
python3 -m studio.make <素材フォルダ> --title "店名" --seconds 15 [--music 曲.mp3]   # 1本作る → jobs/<日付-名前>/
python3 -m studio.qa 動画.mp4 --seconds 15 --width 1080 --height 1920               # 検査だけ（落ちたら exit 1）
python3 -m unittest discover -s tests                                               # テスト（ffmpeg が要る）
```
- 編集の本体は video-agency/editor/reel.py（変えずに呼ぶ）
- finish：音量 -14 LUFS・ピーク -1.5 dB・音の長さを映像に合わせる・尺・H.264/yuv420p・faststart。NVIDIA があれば h264_nvenc（家の PC）
- qa：読める・最後まで再生できる・尺・大きさ・形式・音と映像のずれ・音量・ピーク・黒い画面・止まった画面。コマを4枚 PNG にして Claude が目で見る（文字化け・はみ出し）
- 直せる問題（音量・ずれ・尺・形式）は自動で直して最大3回。直せない問題（素材が止まっている等）はレポートに書いて「できた」にしない
- まだ：字幕（faster-whisper、モデルのダウンロードがここのネットワークでできないので家の PC で）、HyperFrames のテロップ（PC で通信を止めて試す）

## 解説ショート（studio/explainer.py、2026-12-14）
Sora が見せた TikTok（画面録画の解説）の「作り方」だけを参考にした型。上にずっとタイトルの帯・映像の下に1カット1行の大きな字幕（*ことば* で黄色の強調）・最後の3.5秒に行動をうながす帯。中身・色・ロゴはオリジナル。
`python3 -m studio.explainer 録画.mp4 台本.txt out.mp4 --title "…" --cta "…"` → finish（音量）→ qa。台本は1行「開始秒 終了秒 文」。字幕は2行まで（カタカナ・英数字の途中では切らない）。
同じ動画の「X の API でリストの人に DM を自動で送る」部分は使わない（X の DM の API は有料のプランが必要・知らない相手への自動 DM は営業のきまりで禁止）。
