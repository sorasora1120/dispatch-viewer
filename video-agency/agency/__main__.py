"""使い方（video-agency/ で）:
  python3 -m agency daily        取り込み → 50件調査 → レポート（reports/日付.md）→ out/leads.csv
  python3 -m agency messages     調べたお店に営業文を作る（送らない）
  python3 -m agency import-csv F ほかで調べたリスト（CSV）を入れる
  python3 -m agency import       候補の取り込みだけ
  python3 -m agency report       今日のレポートを表示
  python3 -m agency optout KEY   配信停止（KEY は tel:5195551234 など。DB の dedup_key）
"""
import csv, json, os, re, sys

from . import db, report, research

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.environ.get("AGENCY_DB", os.path.join(HERE, "data", "agency.db"))


def export_csv(con, path):
    cols = ["priority_score", "estimated_need", *[c for c in db.LEAD_FIELDS if c not in ("priority_score", "estimated_need")]]
    rows = con.execute(f"SELECT {','.join(cols)} FROM leads WHERE researched_at IS NOT NULL ORDER BY priority_score DESC").fetchall()
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols); w.writerows(rows)


def main(argv):
    cmd = argv[0] if argv else "daily"
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = db.connect(DB_PATH)
    if cmd == "import":
        print(research.import_leads(con))
    elif cmd == "daily":
        print("import:", research.import_leads(con))
        print("researched:", len(research.run_daily(con)))
        print("messages:", len(research.make_messages(con)))
        text = report.daily(con)
        os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
        os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
        day = text.split()[2]
        open(os.path.join(HERE, "reports", f"{day}.md"), "w", encoding="utf-8").write(text)
        export_csv(con, os.path.join(HERE, "out", "leads.csv"))
        print(text)
    elif cmd == "messages":
        print("messages:", len(research.make_messages(con)))
        export_csv(con, os.path.join(HERE, "out", "leads.csv"))
    elif cmd == "jp":
        # 日本：取り込み → 調査 → 文 → サイトで送信許可を確かめる → 送る（AGENCY_SEND=1 の時だけ）→ 返信 → レポート
        from . import sender, sources, mailbox
        dups = 0
        for area in (argv[1:] or ["shibuya"]):  # エリアをいくつでも（データは data/jp_<エリア>.json）
            if os.path.exists(os.path.join(HERE, "data", f"jp_{area}.json")):
                shops = sources.load_jp(area)
                dups += len(shops) - len({sources.jp_to_lead(x, area)["dedup_key"] for x in shops})  # データの中の同じお店
                print("import", area, research.import_leads(con, shops, lambda x, a=area: sources.jp_to_lead(x, a)))
        ca_path = os.path.join(HERE, "data", "ca_windsor.json")
        if os.path.exists(ca_path):  # 2026-12-21〜 Windsor のお店（公開メールがあるものだけ）
            print("import CA", research.import_leads(con, sources.load_ca(), sources.ca_to_lead))
            for x in sources.load_ca():  # 前にメールなしで入っていたお店にもメールを付ける
                lead = sources.ca_to_lead(x)
                con.execute("""UPDATE leads SET contact_email=?, contact_permission_status='published_ca', permission_source=?
                               WHERE dedup_key=? AND country='CA' AND IFNULL(contact_email,'')=''""",
                            (lead["contact_email"], lead["permission_source"], lead["dedup_key"]))
            con.commit()
            print("researched CA:", len(research.run_daily(con, limit=50, country="CA")))
            print("messages CA:", len(research.make_messages(con, limit=50, country="CA")))
        print("researched:", len(research.run_daily(con, limit=research.JP_DAILY, country="JP")))
        print("messages:", len(research.make_messages(con, limit=research.JP_DAILY, country="JP")))
        print("verified:", research.verify_emails(con, research.http_fetch, limit=100, browser=research.browser_fetch))
        print("personalized:", research.personalize(con, research.http_fetch_final, browser=research.browser_fetch)); research.browser_close()
        # 今日作った個別の文を5通までログに出す（送る前に Claude が読んで確かめるため。宛先は出さない）
        for n, gm in con.execute("""SELECT l.company_name, l.generated_message FROM events e JOIN leads l ON l.id=e.lead_id
                                    WHERE e.kind='personalized' AND substr(e.at,1,10)=date('now') ORDER BY e.id DESC LIMIT 5""").fetchall():
            m = json.loads(gm)
            print(f"\n----- 個別の文（{m.get('service')}）{n}\n件名：{m.get('subject')}\n{m.get('email')}\n-----")
        for n, d in con.execute("""SELECT l.company_name, e.detail FROM events e JOIN leads l ON l.id=e.lead_id
                                   WHERE e.kind IN ('review_failed','no_facts') AND substr(e.at,1,10)=date('now') LIMIT 10""").fetchall():
            print("作らなかった：", n, "／", d[:120])
        print("sends backfilled:", db.backfill_sends(con))
        cfg = sender.config()
        login_error = ""
        if cfg["GMAIL_USER"] and cfg["GMAIL_APP_PASSWORD"]:
            try:
                box = mailbox.Box(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"])
            except Exception as e:  # パスワード違いなど → 送らない・止まらずにレポートだけ出す
                pw, user = cfg["GMAIL_APP_PASSWORD"], cfg["GMAIL_USER"]
                hint = f"パスワードは {len(pw)} 文字（アプリパスワードなら 16）・英小文字だけ: {pw.isalpha() and pw.islower()}・アドレスの終わり: {user.split('@')[-1] if '@' in user else '＠がない'}"
                box, login_error = None, f"Gmail にログインできない（{type(e).__name__}）。{hint}"
            if box:
                print("replies:", mailbox.check_replies(con, box))
                try:
                    print("bounced:", mailbox.check_bounces(con, box))
                except Exception as e:
                    print("bounce check skipped:", type(e).__name__)
                for r in con.execute("SELECT s.id, l.reply_status FROM sends s JOIN leads l ON l.id=s.lead_id").fetchall():
                    con.execute("UPDATE sends SET reply_status=? WHERE id=?", (r[1], r[0]))
                for r in con.execute("SELECT id, contact_email FROM leads WHERE sending_status='not_sent' AND contact_permission_status='published_verified'").fetchall():
                    if box.ever_sent_to(r[1]):  # DB が消えても2回送らない
                        con.execute("UPDATE leads SET sending_status='sent' WHERE id=?", (r[0],))
                con.commit()
        else:
            login_error = "Gmail の設定がない"
        paused = os.path.exists(os.path.join(HERE, "PAUSED"))  # このファイルがある間は送らない（調べる・確かめる・返信を読むは続ける）
        from . import crm
        cl, crm_stop, crm_blocked = crm.client(cfg), "", {}
        crm_note = {"off": "共通 CRM は使っていない（CRM_MODE=off）", "dry-run": "共通 CRM は dry-run（数えるだけ）",
                    "live": ""}[crm.mode(cfg)]
        if crm.mode(cfg) == "dry-run":
            try:
                print("crm dry-run:", crm.dry_run(con))
            except Exception as e:
                print("crm dry-run: failed", type(e).__name__)
        if crm.misconfigured(cfg):
            crm_stop = "CRM_MODE=live なのに CRM_TOKEN がない（20文字以上）"
        if cl:
            try:
                crm_stop, crm_blocked = crm.precheck(con, cl)
                crm_note = f"CRM で止めたお店 {len(crm_blocked)}"
                for k, why in crm_blocked.items():  # ほかの事業で「不要」と言われたお店は、こっちでも配信停止にする
                    if "配信停止" in why:
                        con.execute("INSERT OR IGNORE INTO opt_outs(key, reason) VALUES (?, ?)", (k, why[:100]))
                        con.execute("UPDATE leads SET opt_out_status=1 WHERE dedup_key=?", (k,))
                con.commit()
            except Exception as e:  # 確かめられない時は送らない
                crm_stop = f"共通 CRM につながらない（{type(e).__name__}）"
        if os.path.exists(os.path.join(HERE, "CA_SEND")):  # このファイルがある間は Windsor にも送る（12/21 Sora「早く送って」）
            cfg = dict(cfg, CA_SEND="1")
        if login_error or paused or crm_stop:
            cfg = dict(cfg, AGENCY_SEND="")
        res = sender.run(con, cfg, crm_blocked=crm_blocked)
        if not res.get("stopped"):
            res["ca"] = sender.run_ca(con, cfg, crm_blocked=crm_blocked)  # Windsor（CA_SEND=1 の時だけ送る）
        res["crm"] = crm_note
        res["duplicates"] = dups
        if paused:
            res["stopped"] = "一時停止中（video-agency/PAUSED）：" + open(os.path.join(HERE, "PAUSED"), encoding="utf-8").read().strip()[:120]
        if login_error:
            res["stopped"] = (res.get("stopped", "") + " / " if paused else "") + login_error
        if crm_stop:
            res["stopped"] = (res.get("stopped", "") + " / " if res.get("stopped") else "") + crm_stop
        if not login_error and box:  # 興味ありのお店から動画が届いていたら、自動で編集して Sora に送る
            from . import clips
            try:
                res["clips"] = clips.run(con, box, cfg, lambda: __import__("smtplib").SMTP_SSL("smtp.gmail.com", 465))
            except Exception as e:
                res["clips"] = {"made": 0, "links": [], "failed": [f"エラー {type(e).__name__}"]}
            print("clips:", {k: (v if k == "made" else len(v)) for k, v in res["clips"].items()})
        if cl:
            try:
                res["crm_sync"] = crm.sync(con, cl)
            except Exception as e:
                res["crm_sync"] = f"失敗（{type(e).__name__}）"
            try:
                crm.log_run(cl, "stopped" if res.get("stopped") else "ok",
                            {"sent": res.get("sent"), "would_send": res.get("would_send"), "errors": res.get("errors"),
                             "stopped": bool(res.get("stopped")), "crm_sync": res.get("crm_sync")})
            except Exception as e:
                print("crm log: failed", type(e).__name__)
        print("send:", res)
        text = report.daily(con, send=res)
        from . import status
        status.write(con, res)  # 管理画面（dashboard.html）の数字
        if cfg.get("DISCORD_WEBHOOK"):
            from . import discord
            try:
                print("discord:", discord.post(cfg["DISCORD_WEBHOOK"], discord.summary(status.build(con, res))))
            except Exception as e:  # Discord が落ちていても本体は止めない（URL は出さない）
                print("discord: failed", type(e).__name__)
        os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
        open(os.path.join(HERE, "reports", f"jp-{text.split()[2]}.md"), "w", encoding="utf-8").write(text)
        print(re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "（メール）", text))  # 公開のログにアドレスを出さない
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            # 公開リポジトリの Actions の画面に出るので、メールアドレスは消す（全部は自分宛てのメールで）
            open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "（メール）", text))
        if cfg["GMAIL_USER"] and cfg["GMAIL_APP_PASSWORD"] and not login_error:  # 日次レポートを自分に送る
            sender.report_to_self(cfg, text, backup=DB_PATH)  # 記録のバックアップも添付
        if login_error:
            sys.exit(login_error)
    elif cmd == "import-csv" and len(argv) > 1:
        # ほかで調べたリスト（列は sources.CSV_COLUMNS）。重複・配信停止は入れない
        from . import sources
        rows = list(csv.DictReader(open(argv[1], encoding="utf-8-sig")))
        print("import:", research.import_leads(con, rows, sources.csv_to_lead))
    elif cmd == "report":
        print(report.daily(con))
    elif cmd == "optout" and len(argv) > 1:
        con.execute("INSERT OR IGNORE INTO opt_outs(key, reason) VALUES (?, ?)", (argv[1], " ".join(argv[2:])))
        con.execute("UPDATE leads SET opt_out_status=1, sending_status='blocked' WHERE dedup_key=?", (argv[1],))
        con.commit(); print("opted out", argv[1])
    else:
        print(__doc__)


main(sys.argv[1:])
