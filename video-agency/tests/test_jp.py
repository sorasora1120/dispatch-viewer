import _approve; _approve.approve_all()  # noqa: E702
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agency import compliance, db, mailbox, messages, research, sender, sources  # noqa: E402

CFG = {"SENDER_NAME": "ソラ", "SENDER_ADDRESS": "東京都テスト区1-1", "SENDER_EMAIL": "s@example.com",
       "GMAIL_USER": "s@example.com", "GMAIL_APP_PASSWORD": "x", "AGENCY_SEND": "1", "AGENCY_DAILY_CAP": "2"}


def jp(n, email="", web="https://shop.example", c="hair_salon"):
    return {"id": n, "n": n, "c": c, "web": web, "s": ["https://instagram.com/x"], "e": [email] if email else [], "p": "", "t": "渋谷区", "a": "", "k": 0.9}


class FakeSMTP:
    def __init__(self, fail=False): self.sent, self.fail = [], fail
    def login(self, u, p): pass
    def send_message(self, m):
        if self.fail: raise OSError("boom")
        self.sent.append(m)
    def quit(self): pass


class JP(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")

    def load(self, shops):
        research.import_leads(self.con, shops, sources.jp_to_lead)
        research.run_daily(self.con, country="JP")
        research.make_messages(self.con, country="JP"); self.con.execute("""UPDATE leads SET generated_message=json_set(generated_message, '$.version', 10, '$.facts', json('{"phrase": "毎朝焼きたてのパンを届けます"}'), '$.qa', json('{"verdict": "pass"}')) WHERE generated_message IS NOT NULL""")

    def test_message_ja_no_flags(self):
        for x in [jp("サロンA", "a@shop.example"), jp("カフェB", "b@shop.example", c="cafe")]:
            m = messages.generate(sources.jp_to_lead(x))
            self.assertEqual(m["flags"], [])
            self.assertIn(x["n"] + "様", m["email"])
            self.assertIn("不要", m["email"])

    def test_verify(self):
        lead = {"contact_email": "a@shop.example", "website": "https://shop.example"}
        ok = lambda url: "<p>お問い合わせ a@shop.example</p>" if url.endswith("contact") else "<p>top</p>"
        self.assertEqual(compliance.verify_published(lead, ok)[0], "published_verified")
        ng = lambda url: "<p>a@shop.example 営業メールはお断りします</p>"
        self.assertEqual(compliance.verify_published(lead, ng)[0], "refused")
        self.assertEqual(compliance.verify_published(lead, lambda u: None)[0], "unverified")
        self.assertEqual(compliance.verify_published({"contact_email": "a@x.jp", "website": ""}, ok)[0], "unverified")

    def test_send_only_verified_and_cap_and_once(self):
        self.load([jp("A", "a@shop.example"), jp("B", "b@shop.example"), jp("C", "c@shop.example"), jp("D", "d@shop.example"), jp("E")])
        fetch = lambda url: "<p>a@shop.example b@shop.example c@shop.example</p>"  # D は載っていない
        research.verify_emails(self.con, fetch)
        smtp = FakeSMTP()
        r = sender.run(self.con, CFG, smtp_factory=lambda: smtp)
        self.assertEqual(r["sent"], 2)  # 上限 2
        self.assertIn("今日の上限", r["blocked"])
        self.assertTrue(any("確かめられていない" in k for k in r["blocked"]))
        body = smtp.sent[0].get_payload(decode=True).decode()
        self.assertIn("住所：東京都テスト区1-1", body)
        r2 = sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: smtp)
        self.assertEqual(r2["sent"], 1)  # 残りは C だけ。送ったところには2回送らない
        self.assertEqual(len({m["To"] for m in smtp.sent}), 3)
        rows = self.con.execute("SELECT * FROM sends").fetchall()
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["subject"] and "住所：" in r["body"] and r["message_id"] and "rfc822msgid" in r["gmail_link"] and r["smtp_status"] == "accepted" for r in rows))

    def test_no_sender_info_no_send(self):
        self.load([jp("A", "a@shop.example")])
        research.verify_emails(self.con, lambda u: "a@shop.example")
        r = sender.run(self.con, dict(CFG, SENDER_ADDRESS=""), smtp_factory=FakeSMTP)
        self.assertEqual(r["sent"], 0)

    def test_config_one_secret(self):
        c = sender.config({"AGENCY_CONFIG": "GMAIL_USER=a@gmail.com\nGMAIL_APP_PASSWORD=abcd\u00a0efgh\u3000ijkl mnop\nSENDER_NAME=山田\nSENDER_ADDRESS=東京都1-1"})
        self.assertEqual((c["GMAIL_APP_PASSWORD"], c["SENDER_EMAIL"], c["AGENCY_DAILY_CAP"], c["AGENCY_SEND"]), ("abcdefghijklmnop", "a@gmail.com", "", ""))
        self.assertTrue(compliance.sender_ok(c))

    def test_csv_import(self):
        rows = [{"company_name": "カフェC", "email": "C@cafe.example", "website": "https://cafe.example", "instagram": "https://instagram.com/c",
                 "industry": "Café", "email_source_url": "https://cafe.example/contact"},
                {"company_name": "カフェC", "email": "c@cafe.example"}]
        r = research.import_leads(self.con, rows, sources.csv_to_lead)
        self.assertEqual((r["added"], r["duplicates"]), (1, 1))
        row = self.con.execute("SELECT contact_email, contact_permission_status, country FROM leads").fetchone()
        self.assertEqual(tuple(row), ("c@cafe.example", "published_address", "JP"))

    def test_dry_run(self):
        self.load([jp("A", "a@shop.example")])
        research.verify_emails(self.con, lambda u: "a@shop.example")
        smtp = FakeSMTP()
        r = sender.run(self.con, dict(CFG, AGENCY_SEND=""), smtp_factory=lambda: smtp)
        self.assertEqual((r["sent"], r["would_send"], smtp.sent), (0, 1, []))

    def test_errors_stop(self):
        self.load([jp(n, f"{n}@shop.example") for n in "ABCDE"])
        research.verify_emails(self.con, lambda u: " ".join(f"{n}@shop.example" for n in "abcde"))
        r = sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: FakeSMTP(fail=True))
        self.assertEqual(r["errors"], 3)
        self.assertIn("stopped", r)

    def test_reply_classify_and_optout(self):
        self.assertEqual(mailbox.classify("不要です"), "opt_out")
        self.assertEqual(mailbox.classify("ぜひお願いします！"), "interested")
        self.assertEqual(mailbox.classify("どちら様ですか"), "other")
        self.load([jp("A", "a@shop.example")])
        research.verify_emails(self.con, lambda u: "a@shop.example")
        sender.run(self.con, CFG, smtp_factory=FakeSMTP)

        class Box:
            def replies_from(self, addr): return [{"subject": "Re", "body": "今後は不要です"}]
        self.assertEqual(mailbox.check_replies(self.con, Box())["opt_out"], 1)
        self.assertEqual(self.con.execute("SELECT opt_out_status FROM leads").fetchone()[0], 1)
        research.import_leads(self.con, [jp("A2", "a@shop.example")], sources.jp_to_lead)  # 同じアドレスは入らない
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM leads").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
