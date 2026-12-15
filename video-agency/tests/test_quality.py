"""品質判定・業種チェック・人の最終確認（2026-12-15）。"""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agency import compliance, db, quality, research  # noqa: E402
from test_personal import HTML, lead_row  # noqa: E402
import _approve  # noqa: E402

CFG = {"SENDER_NAME": "n", "SENDER_ADDRESS": "a", "SENDER_EMAIL": "s@x.example", "GMAIL_USER": "s@x.example"}


class Fit(unittest.TestCase):
    def test_ng_check_ok(self):
        self.assertEqual(quality.industry_fit({"company_name": "エアー", "industry": "Dance"}, {"title": "ホストクラブ エアー"})[0], "ng")
        self.assertEqual(quality.industry_fit({"company_name": "白い歯", "industry": "Beauty & spa"}, {"title": "ホワイトニング 歯科"})[0], "ng")
        self.assertEqual(quality.industry_fit({"company_name": "VENT", "industry": "Dance"}, {"title": "テクノの音が鳴る場所"})[0], "check")
        self.assertEqual(quality.industry_fit({"company_name": "AIR GROUP", "industry": "Dance"}, {"title": "ダンスレッスン AIR GROUP"})[0], "check")
        self.assertEqual(quality.industry_fit({"company_name": "こむぎ", "industry": "Bakery"}, {"title": "天然酵母のパン"})[0], "ok")

    def test_grade(self):
        lead = {"company_name": "こむぎ", "industry": "Bakery"}
        prof = {"title": "天然酵母のパン", "phrase_src": "毎朝焼きたての天然酵母パンをお届けします"}
        msg = {"service": "video", "facts": {"phrase": "毎朝焼きたての天然酵母パンをお届けします"},
               "email": "「毎朝焼きたての天然酵母パンをお届けします」実績はほとんどありません。1本、無料で作ります。合わなければ使わなくて大丈夫です。"}
        self.assertEqual(quality.grade(msg, lead, prof)["verdict"], "pass")
        self.assertEqual(quality.grade(msg, lead, prof, page_text="ほかの文")["verdict"], "fail")  # ページに引用がない
        no_scope = dict(msg, email=msg["email"].replace("1本、", ""))
        self.assertIn("無料で作る範囲", "".join(quality.grade(no_scope, lead, prof)["reasons"]))
        brag = dict(msg, email=msg["email"] + "これまで100件の実績があります")
        self.assertEqual(quality.grade(brag, lead, prof)["verdict"], "fail")


class Flow(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")
        self.real = _approve.ORIG
        self.saved = quality.human_decisions

    def tearDown(self):
        quality.human_decisions = self.saved

    def test_saved_fields_and_human_gate(self):
        lead_row(self.con, generated_message=json.dumps({"open": "hi", "subject": "old", "email": "前の長い文", "version": 3}))
        self.assertEqual(research.personalize(self.con, lambda url: HTML)["made"], 1)
        r = self.con.execute("SELECT * FROM leads").fetchone()
        m = json.loads(r["generated_message"])
        self.assertEqual(m["qa"]["verdict"], "pass")
        self.assertEqual(m["human"]["status"], "pending")
        self.assertEqual(m["previous"]["email"], "前の長い文")  # 直す前の文
        self.assertTrue(m["facts"]["source_url"].startswith("https://"))
        self.assertIn(m["facts"]["phrase"], m["facts"]["source_text"])  # 引用した原文
        # 人の確認ファイル：まだ → 送らない、ng → 送らない、ok → 送れる
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            path = f.name
        try:
            quality.human_decisions = lambda p=None: self.real(path)
            self.assertIn("人の最終確認", compliance.can_send(self.con, r, CFG, 0, 10)[1])
            open(path, "w", encoding="utf-8").write(f"{m['review_id']} ng 業種が違う\n")
            self.assertIn("NG", compliance.can_send(self.con, r, CFG, 0, 10)[1])
            open(path, "w", encoding="utf-8").write(f"# メモ\n{m['review_id']} ok\n")
            self.assertEqual(compliance.can_send(self.con, r, CFG, 0, 10), (True, ""))
        finally:
            os.unlink(path)

    def test_check_verdict_not_sent(self):
        r = lead_row(self.con, generated_message=json.dumps({"version": 11, "facts": {"phrase": "毎朝焼きたてのパンを届けます"},
                                                             "qa": {"verdict": "check"}}))
        quality.human_decisions = lambda p=None: {quality.review_id(dict(r)): ("ok", "")}
        self.assertIn("品質判定", compliance.can_send(self.con, r, CFG, 0, 10)[1])

    def test_ng_industry_is_sent_back(self):
        lead_row(self.con, company_name="クラブ エアー", industry="Dance")
        html = HTML.replace("<title>", "<title>ホストクラブ ")
        out = research.personalize(self.con, lambda url: html)
        self.assertEqual(out["made"], 0)
        self.assertIn("業種が合わない", self.con.execute("SELECT notes FROM leads").fetchone()[0])


class PageText(unittest.TestCase):
    def test_meta_description_is_kept(self):
        # 12/15 引用を説明文から取ったのに、照合でタグごと消して8通が誤って不合格になった
        h = ('<html><head><meta name="description" content="毎朝焼きたての&amp;パンを届けます">'
             '<title>x</title></head><body><p>本文</p><script>var a=1</script></body></html>')
        t = quality.page_text(h)
        self.assertIn("毎朝焼きたての&パンを届けます", t)
        self.assertIn("本文", t)
        self.assertNotIn("<p>", t)
        self.assertNotIn("var a", t)


class HumanFound(unittest.TestCase):
    """12/15 人が12通を読んで見つけた問題を、決まりで止める。"""

    def test_hook_follows_page(self):
        from agency import messages_ja
        self.assertEqual(messages_ja.pick_hook("Clothing", "牛革キーケースなどの小物も全て国産"), "商品を手元で見せるところ")
        self.assertEqual(messages_ja.pick_hook("Gym", "アルゼンチンタンゴ入門をレッスン"), "レッスンの雰囲気")
        self.assertEqual(messages_ja.pick_hook("Gym", "パーソナルトレーニングジム"), "トレーニングの様子")

    def test_chinese_name_fails(self):
        self.assertFalse(quality.name_ok("宝石广场 手表维修中心 涩谷"))
        self.assertTrue(quality.name_ok("宝石広場 渋谷店"))

    def test_wrong_hook_fails(self):
        msg = {"email": "服のコーディネートを動画にしたら。実績はほとんどありません。1本、無料で。合わなければそれで終わりで大丈夫です。",
               "facts": {"phrase": "牛革キーケースなどの小物も全て国産にこだわって販売しています"}}
        lead = {"company_name": "T-BOARD", "industry": "Clothing"}
        prof = {"phrase_src": "牛革キーケースなどの小物も全て国産にこだわって販売しています"}
        g = quality.grade(msg, lead, prof)
        self.assertEqual(g["verdict"], "fail")
        self.assertFalse(g["checks"]["hook"])

    def test_call_to_action_quote_is_weak(self):
        from agency import profile
        self.assertFalse(profile.phrase_ok("美容室を渋谷でお探しでしたらL.DORADOへお越しください"))
        self.assertFalse(profile.phrase_ok("インストラクターを目指す方へ"))


    def test_quote_cut_midway_fails(self):
        msg = {"email": "実績はほとんどありません。1本、無料で。合わなければそれで終わりで大丈夫です。", "facts": {"phrase": "モデルが通う人気のトップネイルサロン"}}
        lead = {"company_name": "DLAW", "industry": "Nails"}
        g = quality.grade(msg, lead, {"phrase_src": "原宿にある、有名タレント・モデルが通う人気のトップネイルサロン"})
        self.assertFalse(g["checks"]["quote_whole"])
        self.assertEqual(g["verdict"], "fail")

    def test_pudding_cafe_hook(self):
        from agency import messages_ja
        self.assertEqual(messages_ja.pick_hook("Café", "オープンなカフェレストラン。渋谷はちみつを使ったプリン。"), "スイーツを仕上げる手元")
