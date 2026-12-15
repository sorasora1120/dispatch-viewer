import _approve; _approve.approve_all()  # noqa: E702
import email, os, sys, unittest
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from test_jp import CFG, FakeSMTP, jp  # noqa: E402
from agency import clips, db, research, sender, sources  # noqa: E402


def mail(mid, video=True, text="動画です"):
    m = MIMEMultipart(); m["Message-ID"] = mid; m["From"] = "a@shop.example"
    m.attach(MIMEText(text, "plain", "utf-8"))
    if video:
        a = MIMEApplication(b"FAKEVIDEO", Name="IMG_1.MOV", _subtype="quicktime"); a["Content-Disposition"] = 'attachment; filename="IMG_1.MOV"'; m.attach(a)
    return m.as_bytes()


class FakeIMAP:
    def __init__(self, msgs): self.msgs = msgs
    def select(self, *a, **k): return "OK", [b"1"]
    def search(self, *a): return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.msgs)))]
    def fetch(self, num, what): return "OK", [(b"x", self.msgs[int(num) - 1])]


class Box:
    def __init__(self, msgs): self.m = FakeIMAP(msgs)


class Clips(unittest.TestCase):
    def test_reel_made_once_and_links(self):
        con = db.connect(":memory:")
        research.import_leads(con, [jp("A", "a@shop.example")], sources.jp_to_lead)
        research.run_daily(con, country="JP"); research.make_messages(con, country="JP"); con.execute("""UPDATE leads SET generated_message=json_set(generated_message, '$.version', 10, '$.facts', json('{"phrase": "毎朝焼きたてのパンを届けます"}'), '$.qa', json('{"verdict": "pass"}')) WHERE generated_message IS NOT NULL""")
        research.verify_emails(con, lambda u: "a@shop.example")
        sender.run(con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=FakeSMTP)
        con.execute("UPDATE leads SET reply_status='interested'"); con.commit()
        smtp = FakeSMTP()
        box = Box([mail("<1>", video=False, text="ぜひ"), mail("<2>"), mail("<3>", video=False, text="https://drive.google.com/x よろしく")])
        r = clips.run(con, box, CFG, lambda: smtp, make=lambda files, title: (b"REEL", ""))
        self.assertEqual(r["made"], 1)
        self.assertEqual(r["links"], ["A"])
        self.assertIn("動画できた", smtp.sent[0]["Subject"])
        r = clips.run(con, box, CFG, lambda: smtp, make=lambda files, title: (b"REEL", ""))
        self.assertEqual((r["made"], r["links"]), (0, []))  # 同じメールは2回やらない


if __name__ == "__main__":
    unittest.main()
