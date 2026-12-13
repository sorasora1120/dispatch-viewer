import os, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from test_jp import CFG, FakeSMTP, jp  # noqa: E402
from agency import db, exclude, research, sender, sources  # noqa: E402


class Exclude(unittest.TestCase):
    def test_reasons(self):
        c = {"bigco.jp": 5, "small.jp": 1}
        self.assertIn("ブランド", exclude.reason("Burberry Childrenswear", "", c))
        self.assertIn("ブランド", exclude.reason("GAP 渋谷", "", c))
        self.assertEqual(exclude.reason("2hands cafe", "", c), "")
        self.assertEqual(exclude.reason("Gappa", "", c), "")
        self.assertEqual(exclude.reason("idea株式会社", "", c), "")  # 小さい会社は外さない
        self.assertIn("お店紹介", exclude.reason("X", "https://stores.burberry.com/ja/jp/x", c))
        self.assertIn("5 店", exclude.reason("Y", "https://www.bigco.jp/shop1", c))
        self.assertEqual(exclude.reason("Z", "https://small.jp/", c), "")
        self.assertEqual(exclude.reason("Z", "https://beauty-park.jp/salon/1", {"beauty-park.jp": 400}), "")

    def test_never_sent_even_if_verified(self):
        con = db.connect(":memory:")
        research.import_leads(con, [jp("Burberry Childrenswear", "b@shop.example"), jp("小さなパン屋", "p@shop.example")], sources.jp_to_lead)
        research.run_daily(con, country="JP"); research.make_messages(con, country="JP")
        research.verify_emails(con, lambda u: "b@shop.example p@shop.example")
        # 前に調べてしまったお店（決まりができる前）も、送る直前で止まる
        con.execute("UPDATE leads SET researched_at='2026-12-13', generated_message=(SELECT generated_message FROM leads WHERE company_name='小さなパン屋'), contact_permission_status='published_verified', sending_status='not_sent' WHERE company_name LIKE 'Burberry%'")
        con.commit()
        smtp = FakeSMTP()
        r = sender.run(con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: smtp)
        self.assertEqual([m["To"] for m in smtp.sent], ["p@shop.example"])
        self.assertTrue(any(k.startswith("営業先にしない") for k in r["blocked"]))


if __name__ == "__main__":
    unittest.main()
