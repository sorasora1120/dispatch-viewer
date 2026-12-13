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
    return con


def log(con, lead_id, kind, detail=""):
    con.execute("INSERT INTO events(lead_id, kind, detail) VALUES (?,?,?)", (lead_id, kind, detail))
