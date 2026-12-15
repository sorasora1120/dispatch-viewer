import _approve; _approve.approve_all()  # noqa: E702
import os, sys, unittest
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from test_jp import CFG, FakeSMTP, jp  # noqa: E402
from agency import db, followup, mailbox, research, sender, sources  # noqa: E402


class Follow(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")
        research.import_leads(self.con, [jp("A", "a@shop.example"), jp("B", "b@shop.example"), jp("C", "c@shop.example")], sources.jp_to_lead)
        research.run_daily(self.con, country="JP")
        research.make_messages(self.con, country="JP"); self.con.execute("""UPDATE leads SET generated_message=json_set(generated_message, '$.version', 11, '$.facts', json('{"phrase": "毎朝焼きたてのパンを届けます"}'), '$.qa', json('{"verdict": "pass"}')) WHERE generated_message IS NOT NULL""")
        research.verify_emails(self.con, lambda u: "a@shop.example b@shop.example c@shop.example")
        self.smtp = FakeSMTP()
        self.day0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
        sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: self.smtp, now=self.day0)

    def test_interested_reply_once_and_followup_once(self):
        self.assertEqual(len(self.smtp.sent), 3)
        self.con.execute("UPDATE leads SET reply_status='interested' WHERE company_name='A'")
        self.con.execute("UPDATE leads SET reply_status='opt_out', opt_out_status=1 WHERE company_name='B'")
        self.con.commit()
        r = sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: self.smtp, now=self.day0 + timedelta(days=2))
        self.assertEqual((r["auto_reply"], r["followup"]), (1, 0))  # C はまだ7日たっていない
        self.assertIn("動画", self.smtp.sent[-1].get_payload(decode=True).decode())
        r = sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: self.smtp, now=self.day0 + timedelta(days=8))
        self.assertEqual((r["auto_reply"], r["followup"]), (0, 1))  # A には2回返さない、B は不要なので送らない
        r = sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: self.smtp, now=self.day0 + timedelta(days=20))
        self.assertEqual((r["auto_reply"], r["followup"]), (0, 0))
        self.assertEqual(len(self.smtp.sent), 5)

    def test_cap_ramp(self):
        cfg = dict(CFG, AGENCY_DAILY_CAP="")
        self.con.execute("UPDATE events SET at='2026-12-01 00:00:00' WHERE kind='sent'")
        self.assertEqual(sender.daily_cap(self.con, cfg, self.day0), 10)
        self.assertEqual(sender.daily_cap(self.con, cfg, self.day0 + timedelta(days=15)), 20)
        self.assertEqual(sender.daily_cap(self.con, cfg, self.day0 + timedelta(days=200)), 30)

    def test_stop_words(self):
        for t in ["今後は送らないようお願いします", "必要ありません", "結構です"]:
            self.assertEqual(mailbox.classify(t), "opt_out")
        self.assertEqual(mailbox.classify("ぜひお願いします"), "interested")


if __name__ == "__main__":
    unittest.main()
