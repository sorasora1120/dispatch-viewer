"""使い方（video-agency/ で）:
  python3 -m agency daily        取り込み → 50件調査 → レポート（reports/日付.md）→ out/leads.csv
  python3 -m agency messages     調べたお店に営業文を作る（送らない）
  python3 -m agency import       候補の取り込みだけ
  python3 -m agency report       今日のレポートを表示
  python3 -m agency optout KEY   配信停止（KEY は tel:5195551234 など。DB の dedup_key）
"""
import csv, os, sys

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
    elif cmd == "report":
        print(report.daily(con))
    elif cmd == "optout" and len(argv) > 1:
        con.execute("INSERT OR IGNORE INTO opt_outs(key, reason) VALUES (?, ?)", (argv[1], " ".join(argv[2:])))
        con.execute("UPDATE leads SET opt_out_status=1, sending_status='blocked' WHERE dedup_key=?", (argv[1],))
        con.commit(); print("opted out", argv[1])
    else:
        print(__doc__)


main(sys.argv[1:])
