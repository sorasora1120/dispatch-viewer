import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agency import db, report, research, score, sources  # noqa: E402


def shop(n, p="", t="Windsor", c="床屋", s=("https://www.facebook.com/1",), pu="2026-11", pq="ok", k=0.9):
    return {"n": n, "g": "美容", "c": c, "a": "1 Main St", "t": t, "lat": 0, "lon": 0, "p": p, "pa": [], "pq": pq,
            "pu": pu, "s": list(s), "k": k}


class Phase1(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")

    def test_dedup_by_phone_and_name(self):
        shops = [shop("Joe's Barber", "+15195551234"), shop("Joes Barber Shop", "+1 (519) 555-1234"),
                 shop("Cut & Co", ""), shop("Cut and Co", "")]
        r = research.import_leads(self.con, shops)
        self.assertEqual(r, {"added": 2, "duplicates": 2, "opted_out": 0})
        self.assertEqual(research.import_leads(self.con, shops)["added"], 0)

    def test_optout_never_reimported(self):
        self.con.execute("INSERT INTO opt_outs(key) VALUES (?)", (sources.dedup_key("A", "+15195550000"),))
        r = research.import_leads(self.con, [shop("A", "+15195550000")])
        self.assertEqual(r["added"], 0)
        self.assertEqual(r["opted_out"], 1)

    def test_daily_limit_50_and_highest_first(self):
        shops = [shop(f"Shop {i}", f"+1519555{i:04d}", c="水道", s=()) for i in range(60)]
        shops.append(shop("Best Tattoo", "+15196660000", c="タトゥー", s=("https://youtube.com/@x",)))
        research.import_leads(self.con, shops)
        done = research.run_daily(self.con, limit=999)
        self.assertEqual(len(done), 50)
        self.assertEqual(done[0][0], "Best Tattoo")
        self.assertEqual(len(research.run_daily(self.con)), 11)
        self.assertEqual(research.run_daily(self.con), [])

    def test_score_range_and_parts(self):
        for c in ("タトゥー", "水道", "レストラン", "見たことない業種"):
            lead = sources.shop_to_lead(shop("X", "+15195551111", c=c))
            total, d = score.score(lead)
            self.assertTrue(0 <= total <= 100)
            self.assertLessEqual(d["frequency"], 20); self.assertLessEqual(d["improvement"], 25)
            self.assertLessEqual(d["activity"], 20); self.assertLessEqual(d["ongoing_need"], 20)
            self.assertLessEqual(d["contact"], 15)
            self.assertEqual(total, sum(d[k] for k in ("frequency", "improvement", "activity", "ongoing_need", "contact")))

    def test_nothing_is_sendable_in_phase1(self):
        research.import_leads(self.con, [shop("A", "+15195551111")])
        research.run_daily(self.con)
        r = self.con.execute("SELECT contact_permission_status, sending_status, contact_email FROM leads").fetchone()
        self.assertEqual(tuple(r), ("unknown", "not_sent", ""))

    def test_report(self):
        research.import_leads(self.con, [shop("A", "+15195551111", c="タトゥー")])
        research.run_daily(self.con, now="2026-12-13 01:00:00")
        text = report.daily(self.con, "2026-12-13")
        self.assertIn("新規調査件数：1", text)
        self.assertIn("| A |", text)

    def test_real_shops_file(self):
        shops = sources.load_shops()
        research.import_leads(self.con, shops)
        n = self.con.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        self.assertGreater(n, 500)
        self.assertEqual(len(research.run_daily(self.con)), 50)


if __name__ == "__main__":
    unittest.main()
