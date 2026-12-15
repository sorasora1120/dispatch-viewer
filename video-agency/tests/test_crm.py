"""共通 CRM（crm.py）のテスト。Supabase の関数の動きをまねた FakeCRM を使う（本物には送らない）。"""
import _approve; _approve.approve_all()  # noqa: E702
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agency import crm, research, sender  # noqa: E402
import test_jp as T  # noqa: E402
CFG, FakeSMTP, jp = T.CFG, T.FakeSMTP, T.jp
from agency import db  # noqa: E402


class FakeCRM:
    """crm_check / crm_sync / ops_log_run の決まり（配信停止は戻さない・別の事業の連絡・stop_all・二重に入れない）をまねる。"""
    def __init__(self, stop="off", fail=False):
        self.shops, self.touches, self.runs, self.stop, self.fail, self.tokens = {}, {}, [], stop, fail, {}

    def __call__(self, url, body):
        if self.fail:
            raise OSError("down")
        assert len(body["p_token"]) >= 20
        assert self.tokens.setdefault(body["p_source"], body["p_token"]) == body["p_token"]
        name = url.rsplit("/", 1)[1]
        if name == "crm_sync":
            for s in body["p_shops"]:
                old = self.shops.get(s["business_id"], {})
                s = {**old, **{k: v for k, v in s.items() if v is not None}}
                s["do_not_contact"] = bool(old.get("do_not_contact")) or bool(s.get("do_not_contact"))
                self.shops[s["business_id"]] = s
            for t in body["p_touches"]:
                assert t["business_id"] in self.shops
                self.touches[(body["p_source"], t["source_ref"])] = t
            return {"shops": len(body["p_shops"]), "touches": len(body["p_touches"])}
        if name == "crm_check":
            emails = {e.lower() for e in body["p_emails"]}
            out = {}
            for bid, s in self.shops.items():
                if bid not in body["p_ids"] and (s.get("email") or "").lower() not in emails:
                    continue
                if s.get("do_not_contact"):
                    out[bid] = "配信停止"
                elif any(t["business_id"] == bid and t["business"] != body["p_business"] and t["direction"] == "out"
                         for t in self.touches.values()):
                    out[bid] = "別の事業がこの30日に連絡した"
            mail = {}
            for bid, s in self.shops.items():
                em = (s.get("email") or "").lower()
                if em in emails and (s.get("do_not_contact") or any(t["business_id"] == bid and t["business"] != body["p_business"]
                                                                   and t["direction"] == "out" for t in self.touches.values())):
                    mail[em] = "配信停止" if s.get("do_not_contact") else "別の事業がこの30日に連絡した"
            return {"stop_all": self.stop, "blocked": {k: v for k, v in out.items() if k in body["p_ids"]}, "blocked_emails": mail}
        if name == "ops_log_run":
            self.runs.append(body["p_status"]); return len(self.runs)
        raise AssertionError(name)


TOKEN = "t" * 24
LIVE = {"CRM_TOKEN": TOKEN, "CRM_MODE": "live"}


class CRM(unittest.TestCase):
    setUp = T.JP.setUp
    load = T.JP.load

    def ready(self, n=3):
        self.load([jp(c, f"{c.lower()}@shop.example") for c in "ABCDE"[:n]])
        research.verify_emails(self.con, lambda u: "<p>" + " ".join(f"{c.lower()}@shop.example" for c in "ABCDE") + "</p>")

    def test_no_token_means_off(self):
        self.assertIsNone(crm.client({}))
        self.assertIsNone(crm.client({"CRM_TOKEN": "short"}))
        self.assertIsNone(crm.client({"CRM_TOKEN": TOKEN}))  # CRM_MODE を書かなければ off（本番につながない）
        self.assertEqual(crm.mode({"CRM_TOKEN": TOKEN}), "off")
        self.assertEqual(crm.mode({"CRM_MODE": "live"}), "off")  # live でもトークンがなければ off
        self.assertEqual(crm.mode({"CRM_MODE": "LIVE", "CRM_TOKEN": TOKEN}), "live")
        self.assertEqual(crm.mode({"CRM_MODE": "whatever", "CRM_TOKEN": TOKEN}), "off")

    def test_live_without_token_is_misconfigured(self):
        self.assertTrue(crm.misconfigured({"CRM_MODE": "live", "CRM_TOKEN": "short"}))
        self.assertFalse(crm.misconfigured({"CRM_MODE": "live", "CRM_TOKEN": TOKEN}))
        self.assertFalse(crm.misconfigured({}))

    def test_bad_reply_raises(self):  # 返事の形がおかしい → 例外（送らない）
        self.ready(1)
        for bad in (None, [], {"blocked": {}}, {"stop_all": "off", "blocked": []}):
            with self.assertRaises(ValueError):
                crm.precheck(self.con, crm.client(LIVE, post=lambda u, b, bad=bad: bad))

    def test_dry_run_no_network(self):
        self.ready(2)
        sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: FakeSMTP())
        r = crm.dry_run(self.con)
        self.assertEqual(r["mode"], "dry-run")
        self.assertEqual(r["touches"], 2)
        self.assertNotIn("@", str(r))

    def test_other_business_and_optout_block(self):
        self.ready(3)
        f = FakeCRM()
        # Web 事業（PC のしくみ）が A に最近連絡、B は向こうで配信停止
        bid = {r["company_name"]: crm.business_id(r) for r in self.con.execute("SELECT * FROM leads")}
        f.shops = {bid["A"]: {"business_id": bid["A"], "email": "a@shop.example"},
                   bid["B"]: {"business_id": bid["B"], "do_not_contact": True}}
        f.touches = {("control-center", "x1"): {"business_id": bid["A"], "business": "web", "direction": "out", "source_ref": "x1"}}
        cl = crm.client(LIVE, post=f)
        stop, blocked = crm.precheck(self.con, cl)
        self.assertEqual(stop, "")
        names = {self.con.execute("SELECT company_name FROM leads WHERE dedup_key=?", (k,)).fetchone()[0] for k in blocked}
        # A はこっちの文が web 提案なら「同じ事業」なので止めない。動画なら止める。B は必ず止める
        a = self.con.execute("SELECT * FROM leads WHERE company_name='A'").fetchone()
        self.assertIn("B", names)
        self.assertEqual("A" in names, crm.service(a) == "video")
        smtp = FakeSMTP()
        r = sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: smtp, crm_blocked=blocked)
        to = {str(m["To"]) for m in smtp.sent}
        self.assertNotIn("b@shop.example", to)
        self.assertTrue(any(k.startswith("CRM：") for k in r["blocked"]))

    def test_stop_all(self):
        self.ready(2)
        stop, _ = crm.precheck(self.con, crm.client(LIVE, post=FakeCRM(stop="on")))
        self.assertTrue(stop)

    def test_down_raises(self):  # __main__ はこれを受けて送らない
        self.ready(2)
        with self.assertRaises(OSError):
            crm.precheck(self.con, crm.client(LIVE, post=FakeCRM(fail=True)))

    def test_sync_idempotent_and_optout_kept(self):
        self.ready(3)
        smtp = FakeSMTP()
        sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: smtp)
        f = FakeCRM(); cl = crm.client(LIVE, post=f)
        r1 = crm.sync(self.con, cl)
        self.assertEqual(r1["touches"], len(smtp.sent))
        t = next(iter(f.touches.values()))
        self.assertEqual(t["channel"], "email"); self.assertEqual(t["direction"], "out")
        self.assertIn(t["business"], ("web", "video"))
        crm.sync(self.con, cl)
        self.assertEqual(len(f.touches), len(smtp.sent))  # 二重に入らない
        # 配信停止 → CRM に入る。こっちで戻しても CRM では戻らない
        self.con.execute("UPDATE leads SET opt_out_status=1 WHERE company_name='A'")
        crm.sync(self.con, cl)
        self.con.execute("UPDATE leads SET opt_out_status=0 WHERE company_name='A'")
        crm.sync(self.con, cl)
        a = self.con.execute("SELECT * FROM leads WHERE company_name='A'").fetchone()
        self.assertTrue(f.shops[crm.business_id(a)]["do_not_contact"])
        self.assertEqual(crm.log_run(cl, "ok", {}), 1)

    def test_email_match_other_id(self):  # Web 側が別の ID で同じアドレスを配信停止にしていても止まる
        self.ready(2)
        f = FakeCRM(); f.shops = {"web:other": {"business_id": "web:other", "email": "A@shop.example", "do_not_contact": True}}
        _, blocked = crm.precheck(self.con, crm.client(LIVE, post=f))
        a = self.con.execute("SELECT dedup_key FROM leads WHERE company_name='A'").fetchone()[0]
        self.assertIn(a, blocked)

    def test_stop_all_unclear_means_stop(self):
        self.ready(1)
        for v in ("ON", True, "yes"):
            self.assertTrue(crm.precheck(self.con, crm.client(LIVE, post=FakeCRM(stop=v)))[0])

    def test_followup_skipped_when_blocked(self):  # 送ったお店への7日後のもう一度も CRM で止まる
        from agency import followup
        self.ready(1)
        smtp = FakeSMTP()
        sender.run(self.con, dict(CFG, AGENCY_DAILY_CAP="9"), smtp_factory=lambda: smtp)
        self.con.execute("UPDATE leads SET last_contact_date='2026-01-01'")
        a = self.con.execute("SELECT dedup_key FROM leads WHERE company_name='A'").fetchone()[0]
        self.assertTrue(followup.plan(self.con))
        self.assertEqual(followup.plan(self.con, skip={a: "CRM：配信停止"}), [])
        f = FakeCRM(); f.shops = {"web:z": {"business_id": "web:z", "email": "a@shop.example", "do_not_contact": True}}
        _, blocked = crm.precheck(self.con, crm.client(LIVE, post=f))
        self.assertIn(a, blocked)  # 送り済みのお店も確かめる

    def test_shop_sends_address_and_no_empty_email(self):
        self.ready(1)
        self.con.execute("UPDATE leads SET contact_email='' , raw=json_set(raw, '$.a', '渋谷1-2-3')")
        sh, _ = crm.payload(self.con)
        self.assertEqual(sh[0]["address"], "渋谷1-2-3")
        self.assertIsNone(sh[0]["email"])

    def test_config_reads_token(self):
        cfg = sender.config({"AGENCY_CONFIG": "GMAIL_USER=a@b.c\nCRM_TOKEN=" + TOKEN})
        self.assertEqual(cfg["CRM_TOKEN"], TOKEN)


if __name__ == "__main__":
    unittest.main()


class ModeLock(unittest.TestCase):
    def test_lock_beats_agency_config(self):
        from agency import sender, crm
        cfg = sender.config({"AGENCY_CONFIG": "CRM_MODE=live\nCRM_TOKEN=" + "x" * 30, "CRM_MODE_LOCK": "dry-run"})
        self.assertEqual(crm.mode(cfg), "dry-run")
        self.assertIsNone(crm.client(cfg))  # 本物の CRM とは話さない

    def test_no_lock_keeps_old_behavior(self):
        from agency import sender
        self.assertEqual(sender.config({"AGENCY_CONFIG": "CRM_MODE=off"})["CRM_MODE"], "off")
