"""Reporting Agent：日次レポート（仕様書 8）。Phase 1 で数えられるものだけ。まだない機能は 0 ではなく「未実装」と書く。"""
from datetime import datetime, timezone


def daily(con, day=None):
    day = day or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    q = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    researched = q("SELECT COUNT(*) FROM leads WHERE substr(researched_at,1,10)=?", day)
    promising = q("SELECT COUNT(*) FROM leads WHERE substr(researched_at,1,10)=? AND priority_score>=70", day)
    msgs = q("SELECT COUNT(*) FROM events WHERE kind='message_generated' AND substr(at,1,10)=?", day)
    rejected = q("SELECT COUNT(*) FROM events WHERE kind='message_rejected' AND substr(at,1,10)=?", day)
    left = q("SELECT COUNT(*) FROM leads WHERE researched_at IS NULL AND opt_out_status=0")
    total = q("SELECT COUNT(*) FROM leads")
    top = con.execute("""SELECT company_name, industry, town, priority_score, social_media_url FROM leads
                         WHERE substr(researched_at,1,10)=? ORDER BY priority_score DESC LIMIT 10""", (day,)).fetchall()
    lines = [
        f"# 日次レポート {day}", "",
        f"- 新規調査件数：{researched}",
        f"- 有望顧客数（70点以上）：{promising}",
        f"- 営業文作成数：{msgs}（AIっぽい・重複で作らなかった：{rejected}）",
        "- 自動送信数：0（送信は Phase 3 以降。いまは全件「許可が不明＝送らない」）",
        "- 返信数・興味あり・商談候補：未実装（Phase 3〜4）",
        f"- 候補の合計：{total}（まだ調べていない：{left}）", "",
        "## 優先度の高い10件", "",
        "| 点 | お店 | 業種 | 町 | SNS |", "|---|---|---|---|---|",
    ]
    lines += [f"| {r['priority_score']} | {r['company_name']} | {r['industry']} | {r['town']} | {(r['social_media_url'] or '').split(' ')[0]} |" for r in top]
    lines += ["", f"翌日の予定：残り {left} 件から最大50件を調査。" if left else "翌日の予定：新しい候補の取り込みが必要。"]
    return "\n".join(lines) + "\n"
