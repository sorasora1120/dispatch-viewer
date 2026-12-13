"""管理画面（dashboard.html）用の status.json を作る。公開リポジトリに入るので、数字と店名・業種・町だけ（メールアドレス・送信者の情報は入れない）。"""
import json, os
from datetime import datetime, timezone, timedelta

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
JST = timezone(timedelta(hours=9))


def build(con, send=None):
    q = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    days = []
    for i in range(13, -1, -1):
        d = (datetime.now(timezone.utc) - timedelta(days=i)).strftime("%Y-%m-%d")
        days.append({"d": d, "sent": q("SELECT COUNT(*) FROM events WHERE kind='sent' AND substr(at,1,10)=?", d),
                     "reply": q("SELECT COUNT(*) FROM events WHERE kind='reply' AND substr(at,1,10)=?", d)})
    hot = [dict(r) for r in con.execute("""SELECT company_name AS n, industry AS c, town AS t, last_contact_date AS d FROM leads
                                           WHERE reply_status='interested' ORDER BY last_contact_date DESC LIMIT 20""")]
    s = send or {}
    return {
        "updated": datetime.now(JST).strftime("%Y-%m-%d %H:%M"),
        "leads": q("SELECT COUNT(*) FROM leads WHERE country='JP'"),
        "researched": q("SELECT COUNT(*) FROM leads WHERE country='JP' AND researched_at IS NOT NULL"),
        "verified": q("SELECT COUNT(*) FROM leads WHERE contact_permission_status='published_verified'"),
        "sent_total": q("SELECT COUNT(*) FROM events WHERE kind='sent'"),
        "waiting": q("SELECT COUNT(*) FROM leads WHERE contact_permission_status='published_verified' AND sending_status='not_sent' AND opt_out_status=0"),
        "replies": q("SELECT COUNT(*) FROM leads WHERE reply_status!='none'"),
        "interested": q("SELECT COUNT(*) FROM leads WHERE reply_status='interested'"),
        "opt_out": q("SELECT COUNT(*) FROM opt_outs"),
        "auto_reply": q("SELECT COUNT(*) FROM events WHERE kind='auto_reply'"),
        "followup": q("SELECT COUNT(*) FROM events WHERE kind='followup'"),
        "reels": q("SELECT COUNT(*) FROM events WHERE kind='reel_made'"),
        "today": {"sent": s.get("sent", 0), "cap": s.get("cap"), "errors": s.get("errors", 0), "stopped": s.get("stopped", ""),
                  "blocked": s.get("blocked", {}), "clips": {k: (v if k == "made" else len(v)) for k, v in (s.get("clips") or {}).items()}},
        "days": days,
        "hot": hot,
        "todo": ([f"興味ありのお店 {len(hot)} 件：動画が届いたら Gmail に「動画できた」が来る → 見て転送"] if hot else [])
                + (["エラーで止まった：" + s["stopped"]] if s.get("stopped") else []),
    }


def write(con, send=None):
    p = os.path.join(HERE, "status.json")
    json.dump(build(con, send), open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return p
