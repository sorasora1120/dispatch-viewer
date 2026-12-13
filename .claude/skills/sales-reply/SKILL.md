---
name: sales-reply
description: お店（Windsor の fb.html・call.html、日本の video-agency の send.html やメール）から来た返事を Sora が貼った時に、次に送る文を一緒に考える。「返事きた」「なんて返す？」「DM 来た」と言われた時に使う。
---

# お店の返事に返す

1. 貼られた文から、どのお店・どの段階か（あいさつ／話を聞いている／興味あり／断り）を読む
2. 断り・「不要」・STOP → お礼だけの短い文。もう売らない。video-agency なら `python3 -m agency optout <dedup_key>`、Windsor ならシートの状態を skip に
3. 話の途中 → 相手の言ったことに1つ触れて、答えやすい質問を1つ。売り込みは相手が Web・SNS・動画の話をした時だけ
4. 興味あり → 無料の見本（Web なら見本サイト、動画なら手元の動画から15秒1本）。値段は聞かれたら local.html／manual.html と同じ料金で
5. 文は2〜3案、相手の言語で（英語はフランクすぎない）。送るのは Sora
6. 記録：Windsor は Notion「お店とのやり取り」、進んだら progress.md

書かないこと：ウソの数字・期限・残り枠、レビューと引きかえの割引、Sora の学校・住所。
