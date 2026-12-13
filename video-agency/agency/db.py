"""顧客管理データベース（SQLite）。仕様書 4 の項目＋管理用の列。"""
import sqlite3

LEAD_FIELDS = [
    "company_name", "industry", "website", "social_media_url", "contact_email", "country", "language",
    "lead_source", "business_description", "video_quality_assessment", "estimated_need", "priority_score",
    "contact_permission_status", "permission_source", "permission_timestamp", "platform", "generated_message",
    "sending_status", "reply_status", "last_contact_date", "opt_out_status", "notes",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
  id INTEGER PRIMARY KEY,
  dedup_key TEXT UNIQUE NOT NULL,
  company_name TEXT NOT NULL,
  industry TEXT, website TEXT, social_media_url TEXT, contact_email TEXT,
  country TEXT, language TEXT, lead_source TEXT,
  business_description TEXT, video_quality_assessment TEXT, estimated_need TEXT,
  priority_score INTEGER, score_detail TEXT,
  contact_permission_status TEXT NOT NULL DEFAULT 'unknown',
  permission_source TEXT, permission_timestamp TEXT,
  platform TEXT, generated_message TEXT,
  sending_status TEXT NOT NULL DEFAULT 'not_sent',
  reply_status TEXT NOT NULL DEFAULT 'none',
  last_contact_date TEXT,
  opt_out_status INTEGER NOT NULL DEFAULT 0,
  notes TEXT,
  phone TEXT, town TEXT, raw TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  researched_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY,
  lead_id INTEGER REFERENCES leads(id),
  kind TEXT NOT NULL,
  detail TEXT,
  at TEXT NOT NULL DEFAULT (datetime('now'))
);
-- 送ったメール1通ずつの記録（2026-12-14〜）。smtp_status は「Gmail が受け取った」まで。
-- delivery は届いたかどうか：unknown（わからない）／bounced（戻ってきた）。Gmail の SMTP では「届いた」は確かめられない
CREATE TABLE IF NOT EXISTS sends (
  id INTEGER PRIMARY KEY,
  lead_id INTEGER REFERENCES leads(id),
  service TEXT NOT NULL DEFAULT 'video',
  kind TEXT NOT NULL,             -- first / auto_reply / followup
  company_name TEXT, to_addr TEXT, subject TEXT, body TEXT,
  message_id TEXT, gmail_link TEXT,
  smtp_status TEXT, smtp_detail TEXT,
  delivery TEXT NOT NULL DEFAULT 'unknown', delivery_detail TEXT,
  reply_status TEXT NOT NULL DEFAULT 'none',
  at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS opt_outs (
  key TEXT PRIMARY KEY,
  reason TEXT,
  at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def connect(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(leads)")}
    if "profile" not in cols:  # 2026-12-14 お店のサイトから拾ったこと（個別の文用）
        con.execute("ALTER TABLE leads ADD COLUMN profile TEXT")
    return con


def log(con, lead_id, kind, detail=""):
    con.execute("INSERT INTO events(lead_id, kind, detail) VALUES (?,?,?)", (lead_id, kind, detail))


def record_send(con, lead, kind, msg, refused=None, error=""):
    """送ったメールを1通ずつ残す（件名・本文・Message-ID・Gmail で開くリンク・SMTP の結果）。"""
    import re
    body = ""
    for part in msg.walk():
        if part.get_content_type() == "text/plain":
            body = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="ignore")
            break
    mid = (msg["Message-ID"] or "").strip()
    link = "https://mail.google.com/mail/u/0/#search/" + ("rfc822msgid%3A" + re.sub(r"[<>]", "", mid) if mid else "")
    status = "error" if error else ("refused" if refused else "accepted")
    con.execute("""INSERT INTO sends(lead_id, kind, company_name, to_addr, subject, body, message_id, gmail_link, smtp_status, smtp_detail)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (lead["id"], kind, lead["company_name"], str(msg["To"]), str(msg["Subject"]), body, mid, link, status,
                 error or (str(refused) if refused else "")))


def backfill_sends(con):
    """12/14 より前に送った分（sends がない）を、残っている件名・本文から入れる。Message-ID はわからないので空・Gmail は宛先で検索。"""
    import json
    n = 0
    for r in con.execute("""SELECT l.*, (SELECT MIN(at) FROM events e WHERE e.lead_id=l.id AND e.kind='sent') AS sent_at FROM leads l
                            WHERE l.sending_status='sent' AND NOT EXISTS (SELECT 1 FROM sends s WHERE s.lead_id=l.id)""").fetchall():
        try:
            m = json.loads(r["generated_message"] or "{}")
        except Exception:
            m = {}
        con.execute("""INSERT INTO sends(lead_id, kind, company_name, to_addr, subject, body, message_id, gmail_link, smtp_status, smtp_detail, at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (r["id"], "first", r["company_name"], r["contact_email"], m.get("subject", ""), m.get("email", ""), "",
                     "https://mail.google.com/mail/u/0/#search/in%3Asent+to%3A" + (r["contact_email"] or ""), "accepted",
                     "12/14 より前の送信。本文は下の送信者の表示を除いたもの・Message-ID は残っていない", r["sent_at"] or "2026-12-13"))
        n += 1
    con.commit()
    return n
