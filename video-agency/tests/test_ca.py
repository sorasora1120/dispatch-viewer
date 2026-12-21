import json, os, sqlite3, tempfile, unittest
from agency import compliance, db, followup, research, sender, source_ca, sources

SHOP = {"n": "Test Bakery", "g": "飲食", "c": "パン・お菓子", "a": "1 Main St", "t": "Windsor", "p": "+15195550100", "s": []}
CFG = dict(sender.config({}), SENDER_NAME="Sora", SENDER_ADDRESS="1-2-3 Tokyo", SENDER_EMAIL="me@example.com", GMAIL_USER="me@example.com")


class Fake:
    def __init__(s): s.sent = []
    def login(s, *a): pass
    def send_message(s, m): s.sent.append(m)
    def quit(s): pass


class CATest(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(os.path.join(tempfile.mkdtemp(), "t.db"))

    def test_attach_only_meta_and_unique(self):
        rows = [{"phones": ["+1 519-555-0100"], "emails": ["Shop@Gmail.com"], "sources": [{"dataset": "meta"}]},
                {"phones": ["+15195550199"], "emails": ["other@x.com"], "sources": [{"dataset": "Foursquare"}]}]
        out = source_ca.attach([SHOP, dict(SHOP, p="+15195550199")], rows)
        self.assertEqual([x["em"] for x in out], ["shop@gmail.com"])
        shared = rows + [{"phones": ["+15195550111"], "emails": ["shop@gmail.com"], "sources": [{"dataset": "meta"}]}]
        self.assertEqual(source_ca.attach([SHOP], shared), [])  # 別のお店にも同じアドレス → 使わない

    def _ready(self):
        research.import_leads(self.con, [dict(SHOP, em="shop@gmail.com")], sources.ca_to_lead)
        research.run_daily(self.con, country="CA"); research.make_messages(self.con, country="CA")

    def test_dry_run_by_default_and_casl_footer(self):
        self._ready()
        self.assertEqual(sender.run_ca(self.con, CFG)["would_send"], 1)
        r = self.con.execute("SELECT * FROM leads").fetchone()
        body = sender.build_ca(r, CFG).get_payload(decode=True).decode()
        for s in ("Mailing address: 1-2-3 Tokyo", "me@example.com", "unsubscribe", "Test Bakery"):
            self.assertIn(s, body)
        self.assertNotIn("lol", body)

    def test_send_once_and_optout(self):
        self._ready()
        f = Fake()
        live = dict(CFG, CA_SEND="1", AGENCY_SEND="1")
        self.assertEqual(sender.run_ca(self.con, live, smtp_factory=lambda: f)["sent"], 1)
        self.assertEqual(sender.run_ca(self.con, live, smtp_factory=lambda: f)["sent"], 0)
        self.assertEqual(followup.plan(self.con), [])  # カナダには日本語のもう一度・自動の返事を送らない

    def test_needs_sender_and_switch(self):
        self._ready()
        self.assertEqual(sender.run_ca(self.con, dict(CFG, CA_SEND="1", AGENCY_SEND="1", SENDER_ADDRESS=""), smtp_factory=Fake)["sent"], 0)
        self.assertEqual(sender.run_ca(self.con, dict(CFG, AGENCY_SEND="1"), smtp_factory=Fake)["sent"], 0)


if __name__ == "__main__":
    unittest.main()
