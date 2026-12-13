"""Reporting Agent：日次レポート（仕様書 8）。"""
from datetime import datetime, timezone


def daily(con, day=None, send=None):
    day = day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    send = send or {}
    q = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    ev = lambda kind: q("SELECT COUNT(*) FROM events WHERE kind=? AND substr(at,1,10)=?", kind, day)
    researched = q("SELECT COUNT(*) FROM leads WHERE substr(researched_at,1,10)=?", day)
    promising = q("SELECT COUNT(*) FROM leads WHERE substr(researched_at,1,10)=? AND priority_score>=70", day)
    left = q("SELECT COUNT(*) FROM leads WHERE researched_at IS NULL AND opt_out_status=0")
    total = q("SELECT COUNT(*) FROM leads")
    sent = ev("sent")
    off = f"（送る設定がオフ。オンなら {send['would_send']} 件）" if send.get("would_send") and not send.get("sent") else ""
    blocked = "、".join(f"{k} {v}" for k, v in send.get("blocked", {}).items()) or "なし"
    interested = q("SELECT COUNT(*) FROM leads WHERE reply_status='interested'")
    top = con.execute("""SELECT company_name, industry, town, priority_score, social_media_url, contact_email FROM leads
                         WHERE substr(researched_at,1,10)=? ORDER BY priority_score DESC LIMIT 10""", (day,)).fetchall()
    hot = con.execute("SELECT company_name, contact_email FROM leads WHERE reply_status='interested' ORDER BY last_contact_date DESC LIMIT 10").fetchall()
    lines = [
        f"# 日次レポート {day}", "",
        f"- 新規調査件数：{researched}",
        f"- 有望顧客数（70点以上）：{promising}",
        f"- 営業文作成数：{ev('message_generated')}（AIっぽい・重複で作らなかった：{ev('message_rejected')}）",
        f"- 送信許可を確かめた：{ev('verified')}",
        f"- 自動送信数：{sent}{off}（今日の上限 {send.get('cap', '-')}）",
        f"- 興味ありへの自動の返事：{ev('auto_reply')}・7日後のもう一度：{ev('followup')}",
        f"- 送れなかった理由：{blocked}",
        f"- 返信：{ev('reply')}（興味あり 合計 {interested}・配信停止 合計 {q('SELECT COUNT(*) FROM opt_outs')}）",
        "- エラー：" + (send.get("stopped") or f"{send.get('errors', 0)} 件"),
        *([f"- 届いた動画で作ったリール：{send['clips']['made']}（Sora の Gmail に送った）"
           + (f"・リンクで届いた（開いて PC か Claude で）：{'、'.join(send['clips']['links'])}" if send['clips']['links'] else "")
           + (f"・作れなかった：{'、'.join(send['clips']['failed'])}" if send['clips']['failed'] else "")] if send.get("clips") else []),
        f"- 候補の合計：{total}（まだ調べていない：{left}）", "",
    ]
    if hot:
        lines += ["## 商談候補（興味あり → 動画の送り方は自動で返した。動画が届いたら Sora が編集、値段の話も Sora）", ""] + [f"- {r['company_name']}（{r['contact_email']}）" for r in hot] + [""]
    sends = con.execute("SELECT * FROM sends ORDER BY at DESC LIMIT 30").fetchall()
    if sends:
        lines += ["## 送ったメール（新しい順・30件まで）", "", "| 日時(UTC) | お店 | 種類 | 件名 | 宛先 | Gmail が受け取った | 届いた？ | 返信 | Gmail で開く |", "|---|---|---|---|---|---|---|---|---|"]
        lines += [f"| {r['at'][:16]} | {r['company_name']} | {r['kind']} | {r['subject']} | {r['to_addr']} | {r['smtp_status']} | "
                  f"{ {'unknown': 'わからない（戻ってきてはいない）', 'bounced': '戻ってきた'}.get(r['delivery'], r['delivery'])} | {r['reply_status']} | {r['gmail_link']} |" for r in sends]
        lines += [""]
    lines += ["## 優先度の高い10件", "", "| 点 | お店 | 業種 | 町 | SNS・メール |", "|---|---|---|---|---|"]
    lines += [f"| {r['priority_score']} | {r['company_name']} | {r['industry']} | {r['town']} | "
              f"{(r['social_media_url'] or '').split(' ')[0] or ('メールあり' if r['contact_email'] else '')} |" for r in top]
    lines += ["", f"翌日の予定：残り {left} 件から最大50件を調査。" if left else "翌日の予定：新しい候補の取り込みが必要。"]
    return "\n".join(lines) + "\n"
