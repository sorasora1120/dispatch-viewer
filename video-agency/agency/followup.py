"""返事のあとと、返事がない時の自動のメール（2026-12-13「お金以外は全部自動」）。
- 興味ありの返信 → 1回だけ、動画の送り方を自動で返す（値段・契約の話は書かない。そこは Sora）
- 返事がないまま7日 → 1回だけ短くもう一度。それでもなければもう送らない
- 「不要」の相手・配信停止には送らない。どちらも1日の上限に入る"""
import json
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.utils import formataddr, make_msgid

from . import compliance, db

FOLLOW_DAYS = 7

INTERESTED = """{name}様

ご返信ありがとうございます！ソラです。

お手元の動画（スマホで撮ったもので大丈夫です）を、このメールに添付するか、
Google ドライブやギガファイル便などのリンクでお送りください。
1本10〜60秒くらいのものが2〜4本あると作りやすいです。

届いてから2〜3日で、15秒ほどの縦長の動画にしてお返しします。
費用はかかりません。使っていただいても、使わなくても大丈夫です。

どんな雰囲気にしたいか（明るく・落ち着いた感じ など）があれば、一言いただけるとうれしいです。"""

INTERESTED_WEB = """{name}様

ご返信ありがとうございます！ソラです。

今のサイトに書かれている内容をもとに、スマホで見やすい見本ページを1枚作ってみます。
写真や、載せたい・直したいことがあれば、このメールに添付か一言で教えてください（なくても大丈夫です）。

できたら、見本のリンクをこのメールでお送りします。費用はかかりません。
見ていただいて、いらなければそれで終わりで大丈夫です。"""

FOLLOW_WEB = """{name}様

先日、サイトの見本の件でご連絡したソラです。お忙しいところすみません。

見本ページを1枚無料で作るお話、もしご興味があれば、このメールにご返信ください。
ご連絡はこれで最後にします。"""

FOLLOW = """{name}様

先日ショート動画の件でご連絡したソラです。お忙しいところすみません。

お手元の動画から1本だけ無料で編集するお話、もしご興味があれば、このメールにご返信ください。
ご連絡はこれで最後にします。"""


def _msg(lead, cfg, subject, body):
    m = MIMEText(body + compliance.footer(cfg), "plain", "utf-8")
    m["Subject"] = subject
    m["From"] = formataddr((cfg["SENDER_NAME"], cfg["GMAIL_USER"] or cfg["SENDER_EMAIL"]))
    m["To"] = lead["contact_email"]
    m["Reply-To"] = cfg["SENDER_EMAIL"]
    m["Message-ID"] = make_msgid()
    return m


def _service(lead):
    try:
        return (json.loads(lead["generated_message"]) or {}).get("service") or "video"
    except Exception:
        return "video"


def _subject(lead):
    try:
        return json.loads(lead["generated_message"])["subject"]
    except Exception:
        return "ショート動画のご相談"


def _done(con, lead_id, kind):
    return con.execute("SELECT 1 FROM events WHERE lead_id=? AND kind=?", (lead_id, kind)).fetchone() is not None


def _blocked(con, lead):
    from . import exclude
    if exclude.reason(lead["company_name"], lead["website"]):  # ブランド・大企業には返事以外のもう一度も送らない
        return True
    return lead["opt_out_status"] or con.execute(
        "SELECT 1 FROM opt_outs WHERE key IN (?, ?)", (lead["dedup_key"], "email:" + (lead["contact_email"] or ""))).fetchone()


def plan(con, now=None, skip=()):
    """今日送るもの：[(lead, kind, subject, body)]。興味ありへの返事が先。"""
    now = now or datetime.now(timezone.utc)
    out = []
    for r in con.execute("SELECT * FROM leads WHERE country='JP' AND sending_status='sent' AND reply_status='interested'").fetchall():
        if r["dedup_key"] not in skip and not _blocked(con, r) and not _done(con, r["id"], "auto_reply"):
            out.append((r, "auto_reply", "Re: " + _subject(r), (INTERESTED_WEB if _service(r) == "web" else INTERESTED).format(name=r["company_name"])))
    limit = (now - timedelta(days=FOLLOW_DAYS)).strftime("%Y-%m-%d")
    for r in con.execute("""SELECT * FROM leads WHERE country='JP' AND sending_status='sent' AND reply_status='none'
                            AND last_contact_date IS NOT NULL AND last_contact_date <= ?""", (limit,)).fetchall():
        if r["dedup_key"] not in skip and not _blocked(con, r) and not _done(con, r["id"], "followup"):
            out.append((r, "followup", "Re: " + _subject(r), (FOLLOW_WEB if _service(r) == "web" else FOLLOW).format(name=r["company_name"])))
    return out


def run(con, cfg, smtp, live, room, now=None, skip=()):
    """room = 今日あと何通送れるか。live でなければ数えるだけ。skip = 共通 CRM で止めたお店の dedup_key。"""
    res = {"auto_reply": 0, "followup": 0}
    for lead, kind, subject, body in plan(con, now, skip)[:max(room, 0)]:
        if live:
            m = _msg(lead, cfg, subject, body)
            refused = smtp.send_message(m)
            db.record_send(con, lead, kind, m, refused)
            db.log(con, lead["id"], kind, lead["contact_email"])
            con.commit()
        res[kind] += 1
    return res
