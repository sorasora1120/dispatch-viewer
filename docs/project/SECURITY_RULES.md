# SECURITY_RULES
- 鍵（Gmail のアプリパスワード・Discord の Webhook・トークン）は GitHub Secrets `AGENCY_CONFIG` か各サービスの画面にだけ。コード・チャット・ログ・コミットに書かない
- お店のメールアドレスの一覧は公開リポジトリ・公開のログ・status.json・dashboard に出さない（Actions の出力は（メール）に置き換え済み）
- 送信者の名前・住所（保護者）は Secret の中だけ
- メール：特定電子メール法。お店が自分のサイトで公開していて、お断りの表示がないアドレスにだけ。送信者の表示と「不要」で止める。配信停止はすぐ。1日の上限。テストでお店に送らない
- DM（Instagram・Facebook・X）は自動で送らない
- 外の Skill・npm・スクリプトは中身を読んでから。入れた記録は .claude/skills/THIRD_PARTY.md。HyperFrames は telemetry を切る
- Windows の Defender・ファイアウォールは触らない・ポートを開けない（remote-pc）
- お金のかかるサービスの登録・API の利用は Sora の承認のあと
