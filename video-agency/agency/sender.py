"""Sales Agent：許可された相手にだけメールを送る（Gmail の SMTP・アプリパスワード）。
設定は環境変数（GitHub の Secrets など。コードやリポジトリには書かない）：
  GMAIL_USER, GMAIL_APP_PASSWORD, SENDER_NAME, SENDER_ADDRESS, SENDER_EMAIL, AGENCY_SEND=1（これがない時は送らずに「送るつもりのもの」だけ数える）
  AGENCY_DAILY_CAP（1日の上限。最初は 10）"""
import json, os, re, smtplib, ssl, time
from email.mime.text import MIMEText
from email.utils import formataddr, make_msgid
from datetime import datetime, timezone

from . import compliance, db

MAX_ERRORS = 3


def config(env=None):
    """設定。GitHub の Secret「AGENCY_CONFIG」1つに「名前=値」を1行ずつ書けば全部入る（12/13「めんどい」→ 1つにまとめた）。
    SENDER_EMAIL は書かなければ GMAIL_USER、1日の上限は書かなければ 10。"""
    env = os.environ if env is None else env
    keys = ("GMAIL_USER", "GMAIL_APP_PASSWORD", "SENDER_NAME", "SENDER_ADDRESS", "SENDER_EMAIL", "AGENCY_SEND", "AGENCY_DAILY_CAP", "DISCORD_WEBHOOK", "CRM_TOKEN", "CRM_MODE", "CA_SEND", "CA_DAILY_CAP")
    cfg = {k: env.get(k, "") for k in keys}
    for line in (env.get("AGENCY_CONFIG") or "").splitlines():
        line = line.replace("＝", "=")
        if "=" in line:
            k, v = line.split("=", 1)
            k = re.sub(r"[\s\u200b-\u200d\ufeff]", "", k).upper()
            if k in cfg and v.strip():
                cfg[k] = v.strip()
    # iPhone でコピーすると見えない空白（全角・ノーブレーク・ゼロ幅）が入ることがあるので全部消す
    cfg["GMAIL_APP_PASSWORD"] = re.sub(r"[\s\u200b-\u200d\ufeff]", "", cfg["GMAIL_APP_PASSWORD"])
    cfg["GMAIL_USER"] = re.sub(r"[\s\u200b-\u200d\ufeff]", "", cfg["GMAIL_USER"]).lower()
    cfg["SENDER_EMAIL"] = cfg["SENDER_EMAIL"] or cfg["GMAIL_USER"]
    # 2026-12-14 Sora「数えるだけモードのみ」：ワークフローの CRM_MODE_LOCK が AGENCY_CONFIG より優先（live にできない）
    if (env.get("CRM_MODE_LOCK") or "").strip():
        cfg["CRM_MODE"] = env["CRM_MODE_LOCK"].strip()
    return cfg


def daily_cap(con, cfg, now=None):
    """1日の上限。AGENCY_DAILY_CAP を書けばそれ。なければ最初は10通、1週間ごとに +5、30通まで
    （新しい Gmail からいきなりたくさん送ると迷惑メール扱いになるので少しずつ）。"""
    if (cfg.get("AGENCY_DAILY_CAP") or "").isdigit():
        return int(cfg["AGENCY_DAILY_CAP"])
    first = con.execute("SELECT MIN(at) FROM events WHERE kind='sent'").fetchone()[0]
    if not first:
        return 10
    now = now or datetime.now(timezone.utc)
    weeks = max(0, (now.date() - datetime.fromisoformat(first[:10]).date()).days // 7)
    return min(30, 10 + 5 * weeks)


def build(lead, cfg):
    m = json.loads(lead["generated_message"])
    msg = MIMEText(m["email"] + compliance.footer(cfg), "plain", "utf-8")
    msg["Subject"] = m["subject"]
    msg["From"] = formataddr((cfg["SENDER_NAME"], cfg["GMAIL_USER"] or cfg["SENDER_EMAIL"]))
    msg["To"] = lead["contact_email"]
    msg["Reply-To"] = cfg["SENDER_EMAIL"]
    msg["Message-ID"] = make_msgid()
    return msg


FOLLOWUP_PAUSED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "FOLLOWUP_PAUSED")


def run(con, cfg=None, smtp_factory=None, now=None, crm_blocked=None):
    cfg = cfg or config()
    live = cfg.get("AGENCY_SEND") == "1"
    cap = daily_cap(con, cfg, now)
    day = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    sent_today = con.execute("SELECT COUNT(*) FROM events WHERE kind IN ('sent','auto_reply','followup') AND substr(at,1,10)=?", (day,)).fetchone()[0]
    rows = con.execute("""SELECT * FROM leads WHERE country='JP' AND generated_message IS NOT NULL AND sending_status='not_sent'
                          ORDER BY priority_score DESC""").fetchall()
    result = {"sent": 0, "would_send": 0, "blocked": {}, "errors": 0, "cap": cap}
    smtp, errors = None, 0
    # 興味ありへの返事と、7日たった1回だけのもう一度（新しいお店より先）
    from . import followup
    # 12/21 返事・もう一度の文は Sora がまだ読んでいない → このファイルがある間は送らない（新しいお店の ok 済みの文だけ送る）
    fu_paused = os.path.exists(FOLLOWUP_PAUSED)
    result.update({"auto_reply": 0, "followup": 0})
    try:
        if fu_paused:
            result["followup_paused"] = len(followup.plan(con, now, crm_blocked or {}))
        elif live and compliance.sender_ok(cfg) and followup.plan(con, now, crm_blocked or {}):
            smtp = (smtp_factory or (lambda: smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context())))()
            smtp.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"])
        if compliance.sender_ok(cfg) and not fu_paused:
            fu = followup.run(con, cfg, smtp, live, cap - sent_today, now, crm_blocked or {})
            result.update(fu)
            sent_today += fu["auto_reply"] + fu["followup"]
    except Exception as e:
        result["errors"] += 1
        result["stopped"] = f"返事・もう一度のメールでエラー（{type(e).__name__}）"
        return result
    crm_blocked = crm_blocked or {}
    for r in rows:
        if r["dedup_key"] in crm_blocked:  # 共通 CRM：配信停止・別の事業が最近連絡した
            why = crm_blocked[r["dedup_key"]]
            result["blocked"][why] = result["blocked"].get(why, 0) + 1
            continue
        ok, why = compliance.can_send(con, r, cfg, sent_today + result["sent"] + result["would_send"], cap)
        if not ok and why.startswith("営業先にしない"):
            con.execute("UPDATE leads SET sending_status='excluded' WHERE id=?", (r["id"],))
            db.log(con, r["id"], "excluded", why)
            con.commit()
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
            m = build(r, cfg)
            refused = smtp.send_message(m)
            db.record_send(con, r, "first", m, refused)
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


def build_ca(lead, cfg):
    m = json.loads(lead["generated_message"])
    msg = MIMEText(m["email"] + compliance.footer_en(cfg), "plain", "utf-8")
    msg["Subject"] = m["subject"]
    msg["From"] = formataddr(("Sora", cfg["GMAIL_USER"] or cfg["SENDER_EMAIL"]))
    msg["To"] = lead["contact_email"]
    msg["Reply-To"] = cfg["SENDER_EMAIL"]
    msg["Message-ID"] = make_msgid()
    return msg


def run_ca(con, cfg=None, smtp_factory=None, now=None, crm_blocked=None):
    """カナダ（Windsor）のお店に最初の1通だけ。CA_SEND=1 の時だけ送る（ない時は数えるだけ）。もう一度・自動の返事はしない。
    1日の上限は CA_DAILY_CAP（なければ10）。日本の上限とは別に数える。"""
    cfg = cfg or config()
    live = cfg.get("CA_SEND") == "1" and cfg.get("AGENCY_SEND") != ""
    cap = int(cfg["CA_DAILY_CAP"]) if (cfg.get("CA_DAILY_CAP") or "").isdigit() else 10
    day = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    sent_today = con.execute("""SELECT COUNT(*) FROM events e JOIN leads l ON l.id=e.lead_id
                                WHERE l.country='CA' AND e.kind='sent' AND substr(e.at,1,10)=?""", (day,)).fetchone()[0]
    rows = con.execute("""SELECT * FROM leads WHERE country='CA' AND contact_email != '' AND generated_message IS NOT NULL
                          AND sending_status='not_sent' ORDER BY priority_score DESC""").fetchall()
    result = {"sent": 0, "would_send": 0, "blocked": {}, "errors": 0, "cap": cap, "live": live}
    smtp, errors, crm_blocked = None, 0, crm_blocked or {}
    for r in rows:
        if r["dedup_key"] in crm_blocked:
            why = crm_blocked[r["dedup_key"]]
            result["blocked"][why] = result["blocked"].get(why, 0) + 1
            continue
        ok, why = compliance.can_send_ca(con, r, cfg, sent_today + result["sent"] + result["would_send"], cap)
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
            m = build_ca(r, cfg)
            refused = smtp.send_message(m)
            db.record_send(con, r, "first", m, refused)
            con.execute("UPDATE leads SET sending_status='sent', last_contact_date=? WHERE id=?", (day, r["id"]))
            db.log(con, r["id"], "sent", r["contact_email"])
            con.commit()
            result["sent"] += 1
            errors = 0
            time.sleep(0 if smtp_factory else 20)
        except Exception as e:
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


def report_to_self(cfg, text, smtp_factory=None, backup=None):
    """日次レポートを自分に送る。backup に DB のパスを渡すと、圧縮して添付する（記録のバックアップ。自分の Gmail にだけ）。"""
    from email.mime.multipart import MIMEMultipart
    from email.mime.application import MIMEApplication
    msg = MIMEMultipart()
    msg.attach(MIMEText(text, "plain", "utf-8"))
    if backup and os.path.exists(backup):
        import gzip, sqlite3, tempfile
        with tempfile.TemporaryDirectory() as d:
            snap = os.path.join(d, "agency.db")
            src = sqlite3.connect(backup); dst = sqlite3.connect(snap)
            src.backup(dst); dst.close(); src.close()  # 書き込み中でも壊れない写し方
            data = gzip.compress(open(snap, "rb").read())
        if len(data) < 20 * 1024 * 1024:
            a = MIMEApplication(data, Name="agency-db.sqlite.gz")
            a["Content-Disposition"] = 'attachment; filename="agency-db.sqlite.gz"'
            msg.attach(a)
    msg["Subject"] = "【動画営業】" + text.splitlines()[0].lstrip("# ")
    msg["From"] = msg["To"] = cfg["GMAIL_USER"]
    s = (smtp_factory or (lambda: smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context())))()
    s.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"])
    s.send_message(msg)
    s.quit()
