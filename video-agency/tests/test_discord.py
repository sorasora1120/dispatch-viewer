import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agency import discord  # noqa: E402


class R:
    status = 204
    def __enter__(self): return self
    def __exit__(self, *a): pass


class Discord(unittest.TestCase):
    def test_summary_hides_email_and_posts(self):
        st = {"updated": "x", "today": {"sent": 3, "cap": 10, "blocked": {"a@b.jp に送れない": 1}}, "hot": [{"n": "パン屋", "c": "Bakery"}],
              "todo": ["x@y.co.jp に返事"], "sent_total": 13}
        t = discord.summary(st)
        self.assertNotIn("@", t)
        self.assertIn("パン屋", t)
        sent = []
        ok = discord.post("https://discord.com/api/webhooks/1/abc", t, opener=lambda req, timeout: (sent.append(json.loads(req.data)), R())[1])
        self.assertTrue(ok)
        self.assertEqual(sent[0]["allowed_mentions"], {"parse": []})
        self.assertFalse(discord.post("https://evil.example/x", t))


if __name__ == "__main__":
    unittest.main()
