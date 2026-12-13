import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agency import db, messages, research, sources  # noqa: E402
from test_phase1 import shop  # noqa: E402


class Phase2(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")

    def test_no_ai_phrases_in_any_real_lead(self):
        for x in sources.load_shops():
            m = messages.generate(sources.shop_to_lead(x))
            self.assertEqual(m["flags"], [], x["n"])
            self.assertNotIn("{", m["open"] + m["offer"])
            self.assertLess(len(m["open"]), 400)
            self.assertNotIn("$", m["open"])  # 最初の文で値段や売り込みはしない

    def test_detector(self):
        self.assertEqual(messages.ai_flags("I hope this message finds you well! Let's elevate your brand"), ["i hope this message finds you well", "elevate"])

    def test_same_shop_same_text_and_variety(self):
        a = sources.shop_to_lead(shop("Joe's Barber", "+15195551234"))
        self.assertEqual(messages.generate(a), messages.generate(a))
        opens = {messages.generate(sources.shop_to_lead(x))["open"].split("!")[0] for x in sources.load_shops()[:80]}
        self.assertGreater(len(opens), 2)

    def test_short_name(self):
        self.assertEqual(messages.short_name("Joe's Barbershop & Spa Inc."), "Joe's Barbershop")
        self.assertEqual(messages.short_name("Ikram Kebab Turkish & Mediterranean Cuisine"), "Ikram Kebab Turkish")

    def test_make_messages_pipeline(self):
        research.import_leads(self.con, [shop("A Tattoo", "+15195551111", c="タトゥー"), shop("B Cafe", "+15195552222", c="カフェ")])
        research.run_daily(self.con)
        self.assertEqual(len(research.make_messages(self.con)), 2)
        self.assertEqual(research.make_messages(self.con), [])  # 2回目は作らない
        r = self.con.execute("SELECT generated_message, sending_status FROM leads WHERE company_name='A Tattoo'").fetchone()
        m = json.loads(r[0])
        self.assertIn("tattoo", m["open"].lower())
        self.assertTrue(m["sms"].endswith("STOP and I won't text again."))
        self.assertEqual(r[1], "not_sent")

    def test_japanese(self):
        lead = sources.shop_to_lead(shop("テスト", "+15195553333"))
        lead["language"] = "ja"
        self.assertIn("テスト さま", messages.generate(lead)["open"])


if __name__ == "__main__":
    unittest.main()
