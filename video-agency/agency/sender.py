"""Sales Agent：許可された相手にだけメールを送る（Gmail の SMTP・アプリパスワード）。
設定は環境変数（GitHub の Secrets など。コードやリポジトリには書かない）：
  GMAIL_USER, GMAIL_APP_PASSWORD, SENDER_NAME, SENDER_ADDRESS, SENDER_EMAIL, AGENCY_SEND=1（これがない時は送らずに「送るつもりのもの」だけ数える）
  AGENCY_DAILY_CAP（1日の上限。最初は 10）"""
import json, os, smtplib, ssl, time
from email.mime.text import MIMEText
from email.utils import formataddr, make_msgid
from datetime import datetime, timezone

from . import compliance, db

MAX_ERRORS = 3


def config():
    keys = ("GMAIL_USER", "GMAIL_APP_PASSWORD", "SENDER_NAME", "SENDER_ADDRESS", "SENDER_EMAIL", "AGENCY_SEND", "AGENCY_DAILY_CAP")
    return {k: os.environ.get(k, "") for k in keys}


def build(lead, cfg):
    m = json.loads(lead["generated_message"])
    msg = MIMEText(m["email"] + compliance.footer(cfg), "plain", "utf-8")
    msg["Subject"] = m["subject"]
    msg["From"] = formataddr((cfg["SENDER_NAME"], cfg["GMAIL_USER"] or cfg["SENDER_EMAIL"]))
    msg["To"] = lead["contact_email"]
    msg["Reply-To"] = cfg["SENDER_EMAIL"]
    msg["Message-ID"] = make_msgid()
    return msg


def run(con, cfg=None, smtp_factory=None, now=None):
    cfg = cfg or config()
    live = cfg.get("AGENCY_SEND") == "1"
    cap = int(cfg.get("AGENCY_DAILY_CAP") or 10)
    day = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    sent_today = con.execute("SELECT COUNT(*) FROM events WHERE kind='sent' AND substr(at,1,10)=?", (day,)).fetchone()[0]
    rows = con.execute("""SELECT * FROM leads WHERE country='JP' AND generated_message IS NOT NULL AND sending_status='not_sent'
                          ORDER BY priority_score DESC""").fetchall()
    result = {"sent": 0, "would_send": 0, "blocked": {}, "errors": 0}
    smtp, errors = None, 0
    for r in rows:
        ok, why = compliance.can_send(con, r, cfg, sent_today + result["sent"] + result["would_send"], cap)
        if not ok:
            result["blocked"][why] = result["blocked"].get(why, 0) + 1
            continue
        if not live:
            result["would_send"] += 1
            continue
        try:
            if smtp is None:
                smtp = (smtp_factory or (lambda: smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context())))()
                smtp.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"])
            smtp.send_message(build(r, cfg))
            con.execute("UPDATE leads SET sending_status='sent', last_contact_date=? WHERE id=?", (day, r["id"]))
            db.log(con, r["id"], "sent", r["contact_email"])
            con.commit()
            result["sent"] += 1
            errors = 0
            time.sleep(0 if smtp_factory else 20)  # 一気に送らない
        except Exception as e:  # 認証切れ・送信エラー → 3回続いたら止める
            errors += 1
            result["errors"] += 1
            db.log(con, r["id"], "send_error", type(e).__name__)
            con.commit()
            if errors >= MAX_ERRORS or isinstance(e, smtplib.SMTPAuthenticationError):
                result["stopped"] = f"送信エラーが続いたので止めた（{type(e).__name__}）"
                break
    if smtp:
        try: smtp.quit()
        except Exception: pass
    return result


def report_to_self(cfg, text, smtp_factory=None):
    msg = MIMEText(text, "plain", "utf-8")
    msg["Subject"] = "【動画営業】" + text.splitlines()[0].lstrip("# ")
    msg["From"] = msg["To"] = cfg["GMAIL_USER"]
    s = (smtp_factory or (lambda: smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context())))()
    s.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"])
    s.send_message(msg)
    s.quit()
