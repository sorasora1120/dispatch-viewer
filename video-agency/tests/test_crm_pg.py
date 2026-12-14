"""共通 CRM のつなぎを、ローカルの Postgres に入れた本物の SQL で通しで確かめる（本番の Supabase は使わない）。
動かすには：docs/project/sql/test/run_tests.sh が使う Postgres（/var/tmp/crmpg・55432）を立てて CRM_PG_TEST=1。
ない時は飛ばす。"""
import json, os, subprocess, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from agency import crm, research, sender  # noqa: E402
import test_jp as T  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
PG = ["psql", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-h", os.environ.get("PGHOST", "/var/tmp/crmpg"),
      "-p", os.environ.get("PGPORT", "55432"), "-U", "postgres", "-d", "crmtest"]
ARRAYS = {"p_ids", "p_emails"}
INTS = {"p_days"}


def _lit(k, v):
    if k in ARRAYS:
        return f"array(select jsonb_array_elements_text($j${json.dumps(v)}$j$::jsonb))::text[]"
    if k in INTS:
        return str(int(v))
    if isinstance(v, (list, dict)):
        return f"$j${json.dumps(v, ensure_ascii=False)}$j$::jsonb"
    return f"$j${v}$j$"


def pg_post(url, body):
    """PostgREST の /rpc/<name> のかわりに、psql で同じ関数をよぶ（anon の権限で）。"""
    name = url.rsplit("/", 1)[1]
    args = ", ".join(f"{k} => {_lit(k, v)}" for k, v in body.items())
    sql = f"set role anon; select public.{name}({args})::text;"
    out = subprocess.run(PG + ["-c", sql], capture_output=True, text=True)
    if out.returncode:
        raise OSError(out.stderr.strip().splitlines()[-1] if out.stderr else "psql error")
    return json.loads(out.stdout.strip() or "null")


def psql(sql):
    return subprocess.run(PG + ["-c", sql], capture_output=True, text=True, check=True).stdout.strip()


@unittest.skipUnless(os.environ.get("CRM_PG_TEST") == "1", "ローカルの Postgres がない")
class CrmPg(unittest.TestCase):
    TOKEN = "v" * 24
    LIVE = {"CRM_TOKEN": TOKEN, "CRM_MODE": "live"}
    setUp_jp = T.JP.setUp
    load = T.JP.load

    def setUp(self):
        subprocess.run(["sh", os.path.join(ROOT, "docs/project/sql/test/load.sh")], capture_output=True, check=True,
                       env=dict(os.environ, EXTRA_SQL="crm_v2_additive.sql"))
        psql("update ops_flags set value='on' where key='register:video-agency'")
        self.setUp_jp()
        self.load([T.jp(c, f"{c.lower()}@shop.example") for c in "ABC"])
        research.verify_emails(self.con, lambda u: "<p>a@shop.example b@shop.example c@shop.example</p>")
        self.cl = crm.client(self.LIVE, post=pg_post)

    def test_end_to_end(self):
        stop, blocked = crm.precheck(self.con, self.cl)  # 最初の呼び出しでトークンを登録
        self.assertEqual((stop, blocked), ("", {}))
        smtp = T.FakeSMTP()
        sender.run(self.con, dict(T.CFG, AGENCY_DAILY_CAP="1"), smtp_factory=lambda: smtp)
        r1 = crm.sync(self.con, self.cl)
        r2 = crm.sync(self.con, self.cl)
        self.assertEqual(r1["touches"], 1)
        self.assertEqual(r2["touches"], 0)  # 2回目は続きだけ
        self.assertEqual(psql("select count(*) from crm_touches"), "1")
        # Web 側（sales-agent）が別の ID・同じアドレスで配信停止 → 動画は送らない（送り済みの店のもう一度も）
        psql("insert into ops_flags(key,value) values ('register:sales-agent','on') on conflict (key) do update set value='on'")
        web = crm.Client("s" * 24, pg_post, source="sales-agent")
        web.rpc("crm_sync", {"p_shops": [{"business_id": "ca:other", "name": "Other", "email": "B@shop.example",
                                          "do_not_contact": True, "dnc_reason": "不要"}], "p_touches": []})
        stop, blocked = crm.precheck(self.con, self.cl)
        b = self.con.execute("SELECT dedup_key FROM leads WHERE company_name='B'").fetchone()[0]
        self.assertIn(b, blocked)
        # 違うトークン → 例外（__main__ はこれで送らない）
        with self.assertRaises(OSError):
            crm.precheck(self.con, crm.client({"CRM_TOKEN": "x" * 24, "CRM_MODE": "live"}, post=pg_post))
        # STOP
        psql("update ops_flags set value='on' where key='stop_all'")
        self.assertTrue(crm.precheck(self.con, self.cl)[0])
        # 配信停止を手元で戻しても CRM では戻らない
        self.con.execute("UPDATE leads SET opt_out_status=1 WHERE company_name='A'"); crm.sync(self.con, self.cl)
        self.con.execute("UPDATE leads SET opt_out_status=0 WHERE company_name='A'"); crm.sync(self.con, self.cl)
        a = self.con.execute("SELECT dedup_key FROM leads WHERE company_name='A'").fetchone()[0]
        self.assertEqual(psql(f"select do_not_contact from crm_shops where business_id='jp:{a}'"), "t")
        self.assertEqual(crm.log_run(self.cl, "ok", {"sent": 1}) > 0, True)


if __name__ == "__main__":
    unittest.main()
