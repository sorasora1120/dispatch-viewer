"""tools/crm_migrate.py の sales-agent 移行準備のテスト（ネットへは出ない・本物のお店のデータは使わない）。

  python3 -m unittest discover -s tools/tests
"""
import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import crm_migrate as cm  # noqa: E402

# sales-agent の agent/db.py の SCHEMA の写し（2026-12-14 時点。テスト用）
SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS contacts (
  id INTEGER PRIMARY KEY,
  key TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT, group_name TEXT,
  address TEXT, town TEXT, country TEXT DEFAULT 'CA',
  lat REAL, lon REAL,
  phone TEXT, facebook TEXT, instagram TEXT, website TEXT, email TEXT,
  status TEXT NOT NULL DEFAULT 'new',
  priority INTEGER DEFAULT 0,
  do_not_contact INTEGER NOT NULL DEFAULT 0,
  flags TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  source TEXT, source_checked_at TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS interactions (
  id INTEGER PRIMARY KEY,
  contact_id INTEGER NOT NULL REFERENCES contacts(id),
  channel TEXT NOT NULL,
  direction TEXT NOT NULL CHECK (direction IN ('out','in','note')),
  body TEXT NOT NULL DEFAULT '',
  is_auto INTEGER NOT NULL DEFAULT 0,
  occurred_at TEXT NOT NULL,
  source TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (contact_id, channel, direction, occurred_at, body)
);
CREATE TABLE IF NOT EXISTS drafts (
  id INTEGER PRIMARY KEY, contact_id INTEGER NOT NULL REFERENCES contacts(id), kind TEXT NOT NULL,
  variant INTEGER NOT NULL, body TEXT NOT NULL, why TEXT DEFAULT '', model TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','copied','used','discarded')), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY, contact_id INTEGER REFERENCES contacts(id), title TEXT NOT NULL, due TEXT,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','done','cancelled')), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY, contact_id INTEGER REFERENCES contacts(id), url TEXT, note TEXT, checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity_log (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT DEFAULT ''
);
"""

T = "2026-12-14T00:00:00+00:00"
# 架空のお店（id, name, lat, lon, phone, facebook, email, dnc）
SHOPS = [
    (1, "Cafe Test", 42.3000, -83.0000, "519-555-0101", "https://www.facebook.com/cafetest/", None, 0),
    (2, "Cafe Test", 42.3004, -83.0000, None, None, None, 0),            # 同じ名前・約44m → 候補
    (3, "CAFE  test", 42.3500, -83.0000, None, None, None, 0),           # 同じ名前・約5.5km → 候補ではない（支店）
    (4, "Pizza Demo", 42.2000, -83.1000, "+1 (519) 555-0101", None, "a@example.invalid", 1),  # 1 と同じ電話 → 候補
    (5, "Salon Demo", 42.2500, -83.2000, None, "http://m.facebook.com/cafetest", None, 1),     # 1 と同じ FB → 候補
    (6, "Barber Demo", 42.1000, -83.3000, None, None, None, 0),
]


def make_db(path):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for i, n, la, lo, ph, fb, em, dnc in SHOPS:
        con.execute("INSERT INTO contacts(id,key,name,lat,lon,phone,facebook,email,do_not_contact,category,created_at,updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (i, f"{n}@{la:.4f},{lo:.4f}", n, la, lo, ph, fb, em, dnc, "cafe" if i < 4 else None, T, T))
    con.execute("INSERT INTO interactions(id,contact_id,channel,direction,body,occurred_at,source,created_at)"
                " VALUES (10,1,'facebook','out','hi',?,'manual',?)", (T, T))
    con.execute("INSERT INTO interactions(id,contact_id,channel,direction,body,is_auto,occurred_at,source,created_at)"
                " VALUES (11,1,'facebook','in','auto',1,?,'manual',?)", (T, T))
    con.commit()
    con.close()


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*a)


class SalesMigrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "sales.db")
        make_db(self.db)
        self.out = os.path.join(self.tmp.name, "out")

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_only_hash_unchanged(self):
        before = cm.file_sha256(self.db)
        mtime = os.path.getmtime(self.db)
        s = quiet(cm.export, self.db, self.out)
        self.assertEqual(before, cm.file_sha256(self.db))
        self.assertEqual(mtime, os.path.getmtime(self.db))
        self.assertTrue(s["db_unchanged"])
        self.assertEqual(s["db_sha256_before"], before)
        con = cm.open_ro(self.db)
        with self.assertRaises(sqlite3.OperationalError):
            con.execute("UPDATE contacts SET name='x'")
        con.close()

    def test_id_map(self):
        quiet(cm.export, self.db, self.out)
        import csv
        with open(os.path.join(self.out, "id_map.csv"), encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0]["contact_id"], "1")
        self.assertEqual(rows[0]["business_id"], "ca:" + rows[0]["key"])
        self.assertEqual(rows[0]["key"], "Cafe Test@42.3000,-83.0000")

    def test_duplicates(self):
        con = cm.open_ro(self.db)
        d = {(x["id_a"], x["id_b"]): x for x in cm.duplicate_candidates(con)}
        con.close()
        self.assertIn((1, 2), d)                       # 同じ名前・50m 以内
        self.assertIn("same_name_within_300m", d[(1, 2)]["reasons"])
        self.assertLess(d[(1, 2)]["meters"], 60)
        self.assertNotIn((1, 3), d)                    # 同じ名前でも遠い → 別のお店
        self.assertNotIn((2, 3), d)
        self.assertIn((1, 4), d)                       # 同じ電話（書き方が違う）
        self.assertEqual(d[(1, 4)]["reasons"], "same_phone")
        self.assertIn((1, 5), d)                       # 同じ Facebook（www / m の違い）
        self.assertEqual(d[(1, 5)]["reasons"], "same_facebook")
        self.assertEqual(len(d), 3)

    def test_duplicates_never_merged(self):
        s = quiet(cm.export, self.db, self.out)
        self.assertEqual(s["payload"]["shops"], 6)
        self.assertEqual(s["duplicate_candidates"], 3)

    def test_missing_counts(self):
        s = quiet(cm.export, self.db, self.out)
        m = s["missing"]
        self.assertEqual(m["name"], 0)
        self.assertEqual(m["phone"], 4)
        self.assertEqual(m["facebook"], 4)
        self.assertEqual(m["email"], 5)
        self.assertEqual(m["industry"], 3)
        self.assertEqual(m["website"], 6)

    def test_dnc_carried(self):
        s = quiet(cm.export, self.db, self.out)
        self.assertEqual(s["source"]["do_not_contact"], 2)
        self.assertEqual(s["payload"]["do_not_contact"], 2)
        self.assertTrue(s["checks"]["do_not_contact_carried"])
        with open(os.path.join(self.out, "shops.json"), encoding="utf-8") as f:
            shops = json.load(f)
        self.assertEqual(sum(1 for x in shops if x["do_not_contact"]), 2)

    def test_counts_and_touches(self):
        s = quiet(cm.export, self.db, self.out)
        self.assertTrue(s["all_ok"], s["checks"])
        self.assertEqual(s["payload"]["touches"], 2)
        with open(os.path.join(self.out, "touches.json"), encoding="utf-8") as f:
            t = json.load(f)
        self.assertEqual(sorted(x["source_ref"] for x in t), ["int:10", "int:11"])
        self.assertEqual({x["business"] for x in t}, {"web"})
        self.assertIn("auto_reply", {x["kind"] for x in t})

    def test_checksum_stable(self):
        a = quiet(cm.export, self.db, self.out)
        b = quiet(cm.export, self.db, self.out + "2")
        self.assertEqual(a["payload_sha256"], b["payload_sha256"])
        import hashlib
        with open(os.path.join(self.out, "payload.canonical.json"), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), a["payload_sha256"])
        con = sqlite3.connect(self.db)
        con.execute("UPDATE contacts SET phone='519-555-0199' WHERE id=6")
        con.commit()
        con.close()
        c = quiet(cm.export, self.db, self.out + "3")
        self.assertNotEqual(a["payload_sha256"], c["payload_sha256"])

    def test_report(self):
        md = os.path.join(self.tmp.name, "r.md")
        quiet(cm.main, ["report", self.db, md])
        text = read(md)
        self.assertIn("DATA LABEL: **UNVERIFIED**", text)
        self.assertIn("| お店 | 6 | 6 |", text)
        self.assertIn("| 連絡しない（do_not_contact） | 2 | 2 |", text)
        self.assertIn("重複の候補（まとめない・見るだけ）: 3 組", text)
        self.assertIn("書き換えなし", text)
        self.assertIn(cm.file_sha256(self.db), text)
        for secret in ("Cafe Test", "a@example.invalid", "555-0101"):   # 店名・連絡先は入れない
            self.assertNotIn(secret, text)
        quiet(cm.main, ["report", self.db, md, "--label", "TEST"])
        self.assertIn("DATA LABEL: **TEST**（テストデータ。本番ではない）", read(md))
        with self.assertRaises(SystemExit):
            quiet(cm.main, ["report", self.db, md, "--label", "PROD"])

    def test_export_refuses_repo_outdir(self):
        with self.assertRaises(SystemExit):
            quiet(cm.export, self.db, os.path.join(cm.HERE, "..", "tmp-export"))

    def test_write_refused(self):
        env = {k: os.environ.pop(k) for k in ("CRM_TOKEN", "CRM_SOURCE") if k in os.environ}
        called = []
        orig = cm.rpc
        cm.rpc = lambda *a, **k: called.append(a)
        try:
            with self.assertRaises(SystemExit) as e:
                quiet(cm.main, ["write", self.db])
            self.assertIn("--yes", str(e.exception.code))
            with self.assertRaises(SystemExit) as e:
                quiet(cm.main, ["write", self.db, "--yes"])
            self.assertIn("CRM_TOKEN", str(e.exception.code))
            os.environ["CRM_TOKEN"], os.environ["CRM_SOURCE"] = "short", "sales-agent"
            with self.assertRaises(SystemExit):
                quiet(cm.main, ["write", self.db, "--yes"])
        finally:
            os.environ.pop("CRM_TOKEN", None)
            os.environ.pop("CRM_SOURCE", None)
            os.environ.update(env)
            cm.rpc = orig
        self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()
