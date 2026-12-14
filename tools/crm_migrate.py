"""3つのしくみのデータを共通 CRM（Supabase）へ移す道具（2026-12-14〜）。設計は docs/project/CRM.md・MIGRATION.md。

元の DB は「読むだけ」で開く（mode=ro）。消さない・書き換えない。標準ライブラリだけ（Windows の PC でも動く）。

  python tools/crm_migrate.py inventory <db>          件数・重複・欠けている項目だけ出す（店名・アドレスは出さない）
  python tools/crm_migrate.py plan <db> <out.json>     CRM に入れる形にしてファイルへ（リポジトリの外に置くこと）
  python tools/crm_migrate.py write <db>              本当に入れる。環境変数 CRM_TOKEN と CRM_SOURCE、--yes が要る
  python tools/crm_migrate.py verify <db>             入れたあと、CRM 側の件数と照らし合わせる（CRM_TOKEN が要る）

しくみは DB の中身で見分ける：leads(dedup_key) → video-agency / contacts(key) → sales-agent / それ以外 → unknown
（unknown は表と列と件数だけ出す。control-center の hub.db はまずこれで見て、つなぎ方を決める）。
"""
import collections
import json
import os
import sqlite3
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "video-agency"))


def open_ro(path):
    if not os.path.exists(path):
        sys.exit(f"ない: {path}")
    con = sqlite3.connect("file:" + os.path.abspath(path).replace("\\", "/") + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def tables(con):
    return {r[0]: [c[1] for c in con.execute(f'PRAGMA table_info("{r[0]}")')]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}


def detect(con):
    t = tables(con)
    if "leads" in t and "dedup_key" in t["leads"]:
        return "video-agency"
    if "contacts" in t and "key" in t["contacts"]:
        return "sales-agent"
    return "unknown"


# ---------- sales-agent（Windsor の Facebook のお店・Web 制作の営業） ----------
def sales_payload(con):
    shops, touches = [], []
    for r in con.execute("SELECT * FROM contacts").fetchall():
        shops.append({
            "business_id": "ca:" + r["key"], "name": r["name"], "region": (r["country"] or "CA"),
            "address": r["address"] or None, "industry": r["category"] or None,
            "website": r["website"] or None, "instagram": r["instagram"] or None, "facebook": r["facebook"] or None,
            "email": r["email"] or None, "phone": r["phone"] or None,
            "source_date": (r["source_checked_at"] or "")[:10] or None, "confidence": "overture+yellowpages" if r["source"] else None,
            "sales_status": r["status"], "do_not_contact": bool(r["do_not_contact"]),
            "dnc_reason": "sales-agent で連絡しない" if r["do_not_contact"] else None,
            "web_fit": r["priority"] if r["priority"] else None,
            "facts": {k: r[k] for k in ("town", "group_name") if r[k]},
            "guesses": {},
        })
    ids = {r["id"]: "ca:" + r["key"] for r in con.execute("SELECT id, key FROM contacts")}
    for r in con.execute("SELECT * FROM interactions").fetchall():
        if r["contact_id"] not in ids:
            continue
        touches.append({"business_id": ids[r["contact_id"]], "business": "web", "channel": r["channel"],
                        "direction": r["direction"], "kind": "auto_reply" if r["is_auto"] else ("reply" if r["direction"] == "in" else "message"),
                        "at": r["occurred_at"], "summary": r["body"], "result": r["source"], "source_ref": f"int:{r['id']}"})
    return shops, touches


def video_payload(con):
    from agency import crm
    return crm.payload(con)


def payload(con, kind):
    return {"video-agency": video_payload, "sales-agent": sales_payload}[kind](con)


# ---------- 件数・重複・欠け ----------
def inventory(con):
    kind = detect(con)
    out = {"kind": kind, "tables": {n: {"rows": con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0], "columns": cols}
                                    for n, cols in tables(con).items()}}
    if kind == "unknown":
        return out
    if kind == "video-agency":
        out["source_rows"] = con.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        out["note"] = "移すのは調べた・送った・配信停止のお店だけ（取り込んだだけのお店は移さない）"
    else:
        out["source_rows"] = con.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
    shops, touches = payload(con, kind)
    ids = collections.Counter(s["business_id"] for s in shops)
    mails = collections.Counter((s["email"] or "").lower() for s in shops if s.get("email"))
    namereg = collections.Counter(((s["name"] or "").strip().lower(), s.get("region")) for s in shops)
    out["shops"] = len(shops)
    out["touches"] = len(touches)
    out["duplicates"] = {
        "business_id": sum(c - 1 for c in ids.values() if c > 1),
        "same_email": sum(c - 1 for c in mails.values() if c > 1),
        "same_name_region": sum(c - 1 for c in namereg.values() if c > 1),
    }
    out["missing"] = {f: sum(1 for s in shops if not s.get(f)) for f in ("name", "email", "phone", "website", "facebook", "instagram")}
    out["missing"]["any_contact"] = sum(1 for s in shops if not any(s.get(f) for f in ("email", "phone", "facebook", "instagram", "website")))
    out["do_not_contact"] = sum(1 for s in shops if s.get("do_not_contact"))
    out["touches_by"] = dict(collections.Counter(f"{t['business']}/{t['channel']}/{t['direction']}" for t in touches))
    known = set(ids)
    out["touches_without_shop"] = sum(1 for t in touches if t["business_id"] not in known)
    return out


# ---------- CRM とのやり取り ----------
URL = "https://ggonrzyuntrzrjthufwa.supabase.co"
KEY = "sb_publishable_MAYToIMjaBm4Sh2on5V-YQ_WHnKJU0A"   # 公開してよいキー（書けるのはトークンのある関数だけ）


def rpc(name, args, source, token):
    body = json.dumps(dict(args, p_source=source, p_token=token)).encode()
    req = urllib.request.Request(f"{URL}/rest/v1/rpc/{name}", data=body, method="POST",
                                 headers={"apikey": KEY, "Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or "null")


def creds():
    tok, src = os.environ.get("CRM_TOKEN", ""), os.environ.get("CRM_SOURCE", "")
    if len(tok) < 20 or src not in ("video-agency", "sales-agent", "control-center"):
        sys.exit("環境変数 CRM_TOKEN（20文字以上）と CRM_SOURCE（video-agency / sales-agent / control-center）が要る")
    return src, tok


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    cmd, db = argv[0], argv[1]
    con = open_ro(db)
    kind = detect(con)
    if cmd == "inventory":
        print(json.dumps(inventory(con), ensure_ascii=False, indent=1))
    elif cmd == "plan" and len(argv) > 2:
        if kind == "unknown":
            sys.exit("このしくみのつなぎ方がまだない（inventory の結果を Claude に渡す）")
        shops, touches = payload(con, kind)
        json.dump({"kind": kind, "shops": shops, "touches": touches}, open(argv[2], "w", encoding="utf-8"), ensure_ascii=False)
        print(f"{kind}: shops {len(shops)} / touches {len(touches)} → {argv[2]}")
    elif cmd == "write":
        if "--yes" not in argv:
            sys.exit("本当に入れる時だけ --yes を付ける（まず inventory と plan で確かめる）")
        src, tok = creds()
        if src != kind:
            sys.exit(f"CRM_SOURCE={src} だが DB は {kind}")
        shops, touches = payload(con, kind)
        out = {"shops": 0, "touches": 0}
        for i in range(0, len(shops), 500):
            out["shops"] += rpc("crm_sync", {"p_shops": shops[i:i + 500], "p_touches": []}, src, tok)["shops"]
        for i in range(0, len(touches), 500):
            out["touches"] += rpc("crm_sync", {"p_shops": [], "p_touches": touches[i:i + 500]}, src, tok)["touches"]
        print("written:", out)
    elif cmd == "verify":
        src, tok = creds()
        shops, touches = payload(con, kind)
        remote = rpc("crm_count", {}, src, tok)
        local = {"shops": len({s["business_id"] for s in shops}), "touches": len({t["source_ref"] for t in touches}),
                 "do_not_contact": sum(1 for s in shops if s.get("do_not_contact"))}
        print(json.dumps({"local": local, "crm": remote}, ensure_ascii=False))
        # CRM は前の同期の分も持つので「CRM >= 手元」なら OK。配信停止は CRM で戻らないので CRM >= 手元
        bad = [k for k in local if (remote or {}).get(k, 0) < local[k]]
        sys.exit(f"足りない: {bad}" if bad else 0)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
