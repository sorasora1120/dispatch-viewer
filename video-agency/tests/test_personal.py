import json, os, sys, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from agency import db, research, profile, messages_ja, review, compliance, status, discord

HTML = '''<html><head><title>ベーカリー こむぎ | 富ヶ谷のパン屋</title>
<meta name="description" content="富ヶ谷で毎朝7時から焼きたての天然酵母パンをお届けしています。"></head>
<body><a href="https://instagram.com/komugi">Instagram</a> © 2024</body></html>'''


def lead_row(con, **kw):
    base = dict(company_name="ベーカリー こむぎ", industry="Bakery", website="https://komugi.example.jp", country="JP",
                contact_email="info@komugi.example.jp", dedup_key="jp:komugi", lead_source="test", town="渋谷区",
                researched_at="2026-12-14 00:00:00", contact_permission_status="published_verified", priority_score=80,
                generated_message=json.dumps({"open": "hi", "subject": "old", "email": "old"}))
    base.update(kw)
    cols = list(base)
    con.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?'*len(cols))})", [base[c] for c in cols])
    return con.execute("SELECT * FROM leads WHERE dedup_key=?", (base["dedup_key"],)).fetchone()


class Personal(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")

    def test_profile_uses_real_words(self):
        p = profile.extract(HTML, "https://komugi.example.jp", "ベーカリー こむぎ")
        self.assertIn("天然酵母", p["phrase"])
        self.assertTrue(p["instagram"])
        self.assertFalse(p["mobile"])

    def test_message_passes_review_and_is_honest(self):
        p = profile.extract(HTML, "https://komugi.example.jp", "ベーカリー こむぎ")
        lead = {"dedup_key": "jp:komugi", "company_name": "ベーカリー こむぎ", "industry": "Bakery", "town": "渋谷区"}
        m = messages_ja.build(lead, p, profile.web_points(p), profile.video_points(p))
        ok, why = review.check(m, lead, p, [])
        self.assertTrue(ok, why)
        for w in ("高校生", "実績", "不要", p["phrase"]):
            self.assertIn(w, m["email"])

    def test_no_phrase_no_message(self):
        p = profile.extract("<html><title>トップ</title></html>", "https://x.jp", "x")
        self.assertIsNone(messages_ja.build({"dedup_key": "k", "company_name": "x"}, p, ["a"], []))

    def test_review_rejects_ai_words_and_claims(self):
        p = profile.extract(HTML, "https://komugi.example.jp", "ベーカリー こむぎ")
        lead = {"dedup_key": "jp:komugi", "company_name": "ベーカリー こむぎ", "industry": "Bakery"}
        m = messages_ja.build(lead, p, [], profile.video_points(p))
        bad = dict(m, email=m["email"] + "\n素晴らしいお店です。100件の実績があります。")
        ok, why = review.check(bad, lead, p, [])
        self.assertFalse(ok)
        self.assertTrue(any("AI" in w for w in why) and any("実績" in w for w in why))

    def test_review_rejects_copy_of_previous(self):
        p = profile.extract(HTML, "https://komugi.example.jp", "ベーカリー こむぎ")
        lead = {"dedup_key": "jp:komugi", "company_name": "ベーカリー こむぎ", "industry": "Bakery"}
        m = messages_ja.build(lead, p, [], profile.video_points(p))
        ok, why = review.check(m, lead, p, [m["email"]])
        self.assertFalse(ok)

    def test_personalize_then_only_v3_can_send(self):
        r = lead_row(self.con)
        cfg = {"SENDER_NAME": "n", "SENDER_ADDRESS": "a", "SENDER_EMAIL": "s@x.jp", "GMAIL_USER": "s@x.jp"}
        ok, why = compliance.can_send(self.con, r, cfg, 0, 10)
        self.assertFalse(ok)
        self.assertIn("個別の文", why)
        out = research.personalize(self.con, lambda url: HTML)
        self.assertEqual(out["made"], 1)
        r = self.con.execute("SELECT * FROM leads").fetchone()
        m = json.loads(r["generated_message"])
        self.assertEqual(m["version"], 3)
        self.assertEqual(m["open"], "hi")  # SNS 用の文は残す
        self.assertTrue(compliance.can_send(self.con, r, cfg, 0, 10)[0])

    def test_personalize_no_facts_not_sendable(self):
        lead_row(self.con)
        out = research.personalize(self.con, lambda url: "<html><title>トップ</title><meta name=viewport></html>")
        self.assertEqual(out["made"], 0)
        r = self.con.execute("SELECT * FROM leads").fetchone()
        self.assertNotIn("version", json.loads(r["generated_message"]))
        self.assertIn("[個別文NG]", r["notes"])
        self.assertEqual(research.personalize(self.con, lambda url: HTML)["made"], 0)  # 同じお店はもう見ない

    def test_status_separates_researched_and_sent(self):
        r = lead_row(self.con)
        db.log(self.con, r["id"], "researched", "score=80")
        st = status.build(self.con, {"duplicates": 3})
        self.assertEqual(st["funnel"]["researched"], 1)
        self.assertEqual(st["funnel"]["sent"], 0)
        self.assertEqual(st["funnel"]["duplicates"], 3)
        txt = discord.summary(st)
        self.assertIn("調べた 1", txt)
        self.assertIn("実際に送った 0", txt)


if __name__ == "__main__":
    unittest.main()
