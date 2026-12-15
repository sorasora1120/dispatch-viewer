import _approve; _approve.approve_all()  # noqa: E702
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
        self.assertEqual(m["version"], messages_ja.MSG_VERSION)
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


class Volume(unittest.TestCase):
    def test_jp_researches_more_than_100(self):
        from agency import sources
        con = db.connect(":memory:")
        shops = [{"id": f"p{i}", "n": f"お店{i}", "c": "hair_salon", "web": f"https://s{i}.example.jp", "a": "渋谷"} for i in range(150)]
        research.import_leads(con, shops, lambda x: sources.jp_to_lead(x, "shibuya"))
        self.assertGreaterEqual(len(research.run_daily(con, limit=research.JP_DAILY, country="JP")), 100)


class ReviewFixes(unittest.TestCase):
    def test_no_false_tech_claims(self):
        h = '<html><head><meta name=viewport content="width=device-width"><title>x | 毎朝焼きたての天然酵母パン</title></head>' \
            '<body><script>/* jQuery Copyright 2014 */</script><footer>© 2025</footer></body></html>'
        p = profile.extract(h, "https://x.jp/", "x")  # http で登録されていても、最後の URL が https
        self.assertTrue(p["mobile"])
        self.assertEqual(p["year"], 2025)
        self.assertEqual(profile.web_points(p), [])

    def test_web_followup_is_about_web(self):
        from agency import followup
        con = db.connect(":memory:")
        r = lead_row(con, sending_status="sent", reply_status="interested",
                     generated_message=json.dumps({"subject": "s", "service": "web", "version": 11, "facts": {"phrase": "毎朝焼きたてのパンを届けます"}}))
        plan = followup.plan(con)
        self.assertIn("見本", plan[0][3])
        self.assertNotIn("動画", plan[0][3])

    def test_phrase_with_banned_word_is_ok(self):
        h = '<title>x | 季節限定のいちごタルトが人気です</title> instagram.com/x'
        p = profile.extract(h, "https://x.jp", "x")
        lead = {"dedup_key": "k", "company_name": "株式会社エックス", "industry": "Desserts", "town": "Shibuya"}
        m = messages_ja.build(lead, p, profile.web_points(p), profile.video_points(p))
        ok, why = review.check(m, lead, p, [])
        self.assertTrue(ok, why)
        self.assertNotIn("株式会社", m["email"])
        self.assertNotIn("Shibuyaのお店", m["email"])

    def test_fetch_fail_gives_up_after_3(self):
        con = db.connect(":memory:")
        lead_row(con)
        for _ in range(4):
            research.personalize(con, lambda url: None)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM events WHERE kind='profile_failed'").fetchone()[0], 3)

    def test_bad_json_does_not_crash(self):
        con = db.connect(":memory:")
        r = lead_row(con, generated_message="not json")
        self.assertFalse(compliance.can_send(con, r, {"SENDER_NAME": "n", "SENDER_ADDRESS": "a", "SENDER_EMAIL": "s@x.jp", "GMAIL_USER": "s"}, 0, 9)[0])
        research.personalize(con, lambda url: HTML)



class PhraseSafety(unittest.TestCase):
    """12/14 の本物のログで見つかった：お店のアドレス・営業時間・片方だけのかっこを引用していた。"""
    def test_bad_phrases_rejected(self):
        from agency import profile
        for p in ["お問い合わせ info@shop.example まで", "営業時間11:00〜20:00 定休日水曜", "TEL 03-1234-5678 までどうぞ",
                  "（当院調べによる満足度の高さ", "髪を大切にするサロン（クー", "当院は痛みの少ない治療をしています",
                  "tokyo.com 渋谷区神宮前4", "東京都渋谷区神宮前4丁目のお店", "shop.jp で予約できます"]:
            self.assertFalse(profile.phrase_ok(p), p)
        for p in ["毎朝焼きたての天然酵母パンをお届けします", "髪にやさしい（オーガニック）カラー"]:
            self.assertTrue(profile.phrase_ok(p), p)

    def test_extract_skips_contact_lines(self):
        from agency import profile
        html = '<meta name="description" content="お問い合わせは info@shop.example まで。営業時間11:00〜20:00"><h1>手作りの指輪を一つずつ仕上げています</h1>'
        pr = profile.extract(html, "https://shop.example", "テスト")
        self.assertEqual(pr["phrase"], "手作りの指輪を一つずつ仕上げています")

    def test_review_blocks_bad_quote(self):
        from agency import review
        msg = {"email": "x", "facts": {"phrase": "営業時間11"}, "service": "video"}
        ok, why = review.check(msg, {}, {"phrase_src": "営業時間11"}, [])
        self.assertTrue(any("連絡先" in w for w in why))

    def test_weak_phrases_rejected(self):
        """12/14 本物の v4 で見つかった「理由にならない引用」（案内の文・地名だけ・宣伝の決まり文句）。"""
        from agency import profile
        for p in ["BLOG ブログ一覧", "館内写真やアクセス、初心者向け1日体験の空き日程をご確認いただけます", "表参道と神奈川",
                  "最寄りの店舗から体験トレーニングを予約できます", "「数字」より、「プロポーション」", "KAYAメソッド®の 世界へようこそ",
                  "渋谷でキックボクシングならキックボクシングジムリフィナス渋谷", "世界TOPクラスの高音質サウンドを誇る日本屈指のテクノ",
                  "私達は皆様からの信頼と実績を誇りに歩み続けます", "22 新宿コムロビルB1Fにあるボクシングジムです",
                  "表参道で早朝に伝統的なアシュタンガヨガクラスを開催…", "業界のイメージアップを掲げ、様々なメディアに出演",
                  "平日は22時まで、土曜", "という合言葉で日々営業しています", "表参道に3店舗、中国に1店舗を展開し、雑誌", "他の方法で問い合わせますか",
                  "新宿店のよくあるご質問", "ランキングや口コミも豊富なネット通販", "AIR GROUPが変えるエンターテインメントの未来"]:
            self.assertFalse(profile.phrase_ok(p), p)
        for p in ["東京南青山と表参道にあるセレクトショップ", "表参道ならではのちょっとクリエイティブな日本の食と文化があつまる処",
                  "紀州備長炭で一本ずつ焼き上げる焼鳥"]:
            self.assertTrue(profile.phrase_ok(p), p)

    def test_name_cuts_catchcopy(self):
        from agency import messages_ja as M
        self.assertEqual(M._name("がんばり禁止＆贅沢なストレッチ：表参道セラサイズ・スタジオ"), "表参道セラサイズ・スタジオ")
        self.assertEqual(M._name("DLAW tokyo (Doro Tokyo)| Omotesando Jingumae Nail Salon"), "DLAW tokyo")

    def test_old_message_with_bad_quote_not_sent(self):
        """前に作った v4 の文でも、引用に住所・ドメインがあれば送る直前に止める（12/14 本物のログ）。"""
        from agency import compliance
        con = db.connect(":memory:")
        cfg = {"SENDER_NAME": "n", "SENDER_ADDRESS": "a", "SENDER_EMAIL": "s@x.example", "GMAIL_USER": "s@x.example"}
        bad = lead_row(con, generated_message=json.dumps({"version": 11, "facts": {"phrase": "tokyo.com 渋谷区神宮前4"}}))
        ok, why = compliance.can_send(con, bad, cfg, 0, 10)
        self.assertFalse(ok); self.assertIn("引用", why)
        good = lead_row(con, dedup_key="jp:g", contact_email="g@x.example",
                        generated_message=json.dumps({"version": 11, "facts": {"phrase": "毎朝焼きたてのパンを届けます"}, "qa": {"verdict": "pass"}}))
        self.assertEqual(compliance.can_send(con, good, cfg, 0, 10), (True, ""))

    def test_jewelry_is_not_clothing(self):
        from agency import sources
        lead = sources.jp_to_lead({"id": "j", "n": "リング工房", "c": "jewelry_store", "web": "", "s": [], "e": [], "p": "", "t": "渋谷区", "a": "", "k": 0.9})
        self.assertEqual(lead["industry"], "Jewelry")


if __name__ == "__main__":
    unittest.main()
