---
name: remote-pc
description: 日本の家の Windows PC（Chrome リモート デスクトップ・Claude アプリの「claudeの家」）につながらない・PC で何かしたい時の手順。「PC つながらない」「家のパソコン」「リモート」と言われた時に使う。
---

# 家の PC

- つなぎ方：iPhone の Safari で remotedesktop.google.com/access（日本の App Store にアプリはない）。PC の名前は「aaaaaaaaaa」
- オフラインの時：停電・Wi-Fi・Windows Update の再起動。お母さんには「本体の電源ボタンを1回」だけ頼む（mom-manual.md）
- PC の中の作業は Claude アプリ（PC）の「claudeの家」の会話でやる。クラウドの会話からは PC のフォルダは使えない（not_available）
- 設定のスクリプト：remote-pc/01-check.ps1（見るだけ）→ 02-setup.ps1（元に戻すのは 03-restore.ps1）→ 04-startup-task.ps1
- 動画の編集：video-agency/editor（reel.bat に動画のフォルダをドラッグ）
- 守ること：PIN・パスワードはどこにも書かない（電話で）。Defender・ファイアウォールは触らない。ポートは開けない。使い終わったら Ctrl+Alt+Del →「ロック」
