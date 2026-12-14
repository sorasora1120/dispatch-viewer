"""Discord の司令塔：レポートとボタン。ローカルの Postgres（CRM_PG_TEST=1）がある時は本物の SQL で通しで確かめる。"""
import os, subprocess, sys, unittest

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "video-agency", "tests"))
sys.path.insert(0, os.path.join(ROOT, "video-agency"))
from company_ops import discord_ops as D  # noqa: E402


def click(cid, user="111", msg="m1", iid="i1"):
    return {"type": 3, "id": iid, "data": {"custom_id": cid}, "member": {"user": {"id": user}}, "message": {"id": msg}}


class Unit(unittest.TestCase):
    def test_unverified_rejected(self):
        called = []
        self.assertEqual(D.handle(click("stop"), False, lambda *a: called.append(a)), {"status": 401})
        self.assertEqual(called, [])  # 署名がないと何もよばない

    def test_report_no_data_is_honest(self):
        r = D.report()
        self.assertIn("データなし", r["content"])
        self.assertIn("CRM 未接続", r["content"])

    def test_report_hides_email(self):
        r = D.report(video={"funnel": {"sent": 1}, "today": {"stopped": "x a@b.example"}})
        self.assertIn("送った 1", r["content"])
        self.assertIn("データなし", D.report(video={"sent_total": 3})["content"])  # 数字の形が古い → 0 と書かない
        self.assertNotIn("a@b.example", r["content"])

    def test_buttons(self):
        o = {"stop_all": "on", "pending": [{"id": 7, "action": "resume_sending", "expires_at": "2026-12-15T00:00"}]}
        ids = [b["custom_id"] for row in D.report(overview=o)["components"] for b in row["components"]]
        self.assertIn("resume", ids); self.assertIn("approve:7", ids); self.assertNotIn("stop", ids)

    def test_idempotency_key_same_for_double_click(self):
        keys = []
        rpc = lambda n, a: keys.append(a.get("p_idem")) or {"ok": True, "status": "queued"}
        D.handle(click("retry:video-agency", iid="i1"), True, rpc)
        D.handle(click("retry:video-agency", iid="i2"), True, rpc)  # 二重クリック：interaction は別でもメッセージは同じ
        self.assertEqual(keys[0], keys[1])

    def test_unknown_button(self):
        self.assertIn("知らない", D.handle(click("rm -rf"), True, lambda *a: {})["data"]["content"])


@unittest.skipUnless(os.environ.get("CRM_PG_TEST") == "1", "ローカルの Postgres がない")
class WithSql(unittest.TestCase):
    def setUp(self):
        import test_crm_pg as P
        self.P = P
        subprocess.run(["sh", os.path.join(ROOT, "docs/project/sql/test/load.sh")], capture_output=True, check=True,
                       env=dict(os.environ, EXTRA_SQL="crm_v2_additive.sql"))
        P.psql("insert into ops_flags(key,value) values ('register:discord-bot','on'),('register:video-agency','on') on conflict (key) do update set value='on'")
        P.psql("update ops_flags set value='111' where key='approvers'")
        from agency import crm
        self.bot = crm.Client("d" * 24, P.pg_post, source="discord-bot")
        self.va = crm.Client("v" * 24, P.pg_post, source="video-agency")

    def test_flow(self):
        rpc = self.bot.rpc
        self.assertIn("承認できる人ではない", D.handle(click("stop", user="999"), True, rpc)["data"]["content"])
        self.assertEqual(self.P.psql("select value from ops_flags where key='stop_all'"), "off")
        self.assertIn("全部止まっている", D.handle(click("stop"), True, rpc)["data"]["content"])
        self.assertIn("もう押されていた", D.handle(click("stop", iid="i2"), True, rpc)["data"]["content"])
        self.assertIn("動いている", D.handle(click("resume", msg="m9"), True, rpc)["data"]["content"])
        self.assertIn("全部止まっている", D.handle(click("stop", iid="i3"), True, rpc)["data"]["content"])  # 再開のあとに古い停止を押しても本当に止まる
        self.assertEqual(self.P.psql("select value from ops_flags where key='stop_all'"), "on")
        self.assertIn("動いている", D.handle(click("resume", msg="m2"), True, rpc)["data"]["content"])
        self.assertEqual(self.P.psql("select value from ops_flags where key='stop_all'"), "off")
        a = self.va.rpc("ops_request_approval", {"p_business": "video", "p_action": "resume_sending", "p_target": "video-agency",
                                                 "p_detail": {}, "p_ttl_hours": 24, "p_idem": "r1"})
        self.assertIn("approved", D.handle(click(f"approve:{a['id']}"), True, rpc)["data"]["content"])
        self.assertIn("もう決まっていた", D.handle(click(f"reject:{a['id']}"), True, rpc)["data"]["content"])
        D.handle(click("retry:video-agency", msg="m3"), True, rpc); D.handle(click("retry:video-agency", msg="m3", iid="x"), True, rpc)
        self.assertEqual(len(self.va.rpc("ops_take_commands", {"p_target": "video-agency"})), 1)
        rep = D.report(overview=rpc("ops_overview", {}))
        self.assertIn("承認待ち 0", rep["content"])


if __name__ == "__main__":
    unittest.main()
