"""3つのしくみのデータを共通 CRM（Supabase）へ移す道具（2026-12-14〜）。設計は docs/project/CRM.md・MIGRATION.md。

元の DB は「読むだけ」で開く（mode=ro）。消さない・書き換えない。標準ライブラリだけ（Windows の PC でも動く）。

  python tools/crm_migrate.py inventory <db>          件数・重複・欠けている項目だけ出す（店名・アドレスは出さない）
  python tools/crm_migrate.py plan <db> <out.json>     CRM に入れる形にしてファイルへ（リポジトリの外に置くこと）
  python tools/crm_migrate.py write <db>              本当に入れる。環境変数 CRM_TOKEN と CRM_SOURCE、--yes が要る
  python tools/crm_migrate.py verify <db>             入れたあと、CRM 側の件数と照らし合わせる（CRM_TOKEN が要る）
  python tools/crm_migrate.py export <db> <outdir>     sales-agent だけ。読むだけで JSON/CSV を outdir へ（リポジトリの外）
      shops.json・touches.json・id_map.csv・duplicates.csv・missing.csv・summary.json
  python tools/crm_migrate.py report <db> <out.md> [--label TEST|PRODUCTION|UNVERIFIED]
      件数・重複候補・欠け・チェックサムの移行レポート（店名・連絡先は入れない）。--label がなければ UNVERIFIED

しくみは DB の中身で見分ける：leads(dedup_key) → video-agency / contacts(key) → sales-agent / それ以外 → unknown
（unknown は表と列と件数だけ出す。control-center の hub.db はまずこれで見て、つなぎ方を決める）。
"""
import collections
import csv
import hashlib
import json
import math
import re
import unicodedata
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


# ---------- sales-agent の移行の準備（export / report。ネットへは出ない） ----------
LABELS = ("TEST", "PRODUCTION", "UNVERIFIED")
DUP_METERS = 300
MISSING_FIELDS = ("name", "address", "industry", "website", "instagram", "facebook", "email", "phone", "source_date")


def file_sha256(path):
    """DB 本体（と -wal があればそれも）の sha256。読む前と読んだあとで同じなら書き換えていない。"""
    h = hashlib.sha256()
    for p in (path, path + "-wal"):
        if os.path.exists(p):
            h.update(os.path.basename(p).encode())
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
    return h.hexdigest()


def canonical_json(shops, touches):
    data = {"shops": sorted(shops, key=lambda s: s["business_id"]),
            "touches": sorted(touches, key=lambda t: t["source_ref"])}
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def norm_name(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    return re.sub(r"[\W_]+", "", s)


def norm_phone(s):
    d = re.sub(r"\D", "", s or "")
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) >= 7 else ""


def norm_fb(s):
    s = (s or "").strip().lower()
    if not s:
        return ""
    s = re.sub(r"^https?://", "", s)
    s = re.sub(r"^(www\.|m\.|web\.)", "", s)
    s = s.split("?")[0].split("#")[0].rstrip("/")
    return s


def meters(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(min(1.0, h)))


def latlon(r):
    if r["lat"] is not None and r["lon"] is not None:
        return float(r["lat"]), float(r["lon"])
    m = re.search(r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)$", r["key"] or "")
    return (float(m.group(1)), float(m.group(2))) if m else None


def duplicate_candidates(con, max_m=DUP_METERS):
    """重複の「候補」だけ。まとめない（支店・同じ名前の別のお店は別のまま）。"""
    rows = con.execute("SELECT id, key, name, lat, lon, phone, facebook FROM contacts ORDER BY id").fetchall()
    info = [(r, norm_name(r["name"]), norm_phone(r["phone"]), norm_fb(r["facebook"]), latlon(r)) for r in rows]
    pairs = {}
    def add(a, b, why, dist):
        k = (a["id"], b["id"]) if a["id"] < b["id"] else (b["id"], a["id"])
        e = pairs.setdefault(k, {"id_a": k[0], "id_b": k[1], "reasons": set(), "meters": dist})
        e["reasons"].add(why)
        if dist is not None:
            e["meters"] = dist
    for field, idx in (("same_phone", 2), ("same_facebook", 3)):
        groups = collections.defaultdict(list)
        for x in info:
            if x[idx]:
                groups[x[idx]].append(x)
        for g in groups.values():
            for i in range(len(g)):
                for j in range(i + 1, len(g)):
                    d = meters(g[i][4], g[j][4]) if g[i][4] and g[j][4] else None
                    add(g[i][0], g[j][0], field, d)
    byname = collections.defaultdict(list)
    for x in info:
        if x[1]:
            byname[x[1]].append(x)
    for g in byname.values():
        for i in range(len(g)):
            for j in range(i + 1, len(g)):
                if g[i][4] and g[j][4]:
                    d = meters(g[i][4], g[j][4])
                    if d <= max_m:
                        add(g[i][0], g[j][0], f"same_name_within_{max_m}m", d)
    out = []
    keys = {r["id"]: r["key"] for r in rows}
    for k in sorted(pairs):
        e = pairs[k]
        out.append({"id_a": e["id_a"], "id_b": e["id_b"],
                    "business_id_a": "ca:" + keys[e["id_a"]], "business_id_b": "ca:" + keys[e["id_b"]],
                    "reasons": "+".join(sorted(e["reasons"])),
                    "meters": None if e["meters"] is None else round(e["meters"])})
    return out


def missing_counts(shops):
    return {f: sum(1 for s in shops if not s.get(f)) for f in MISSING_FIELDS}


def analyze(con, db_path):
    if detect(con) != "sales-agent":
        sys.exit("export / report は sales-agent の DB（contacts.key がある）だけ")
    shops, touches = sales_payload(con)
    src_contacts = con.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
    src_inter = con.execute("SELECT COUNT(*) FROM interactions").fetchone()[0]
    src_dnc = con.execute("SELECT COUNT(*) FROM contacts WHERE do_not_contact").fetchone()[0]
    orphan = con.execute("SELECT COUNT(*) FROM interactions WHERE contact_id NOT IN (SELECT id FROM contacts)").fetchone()[0]
    idmap = [{"contact_id": r["id"], "key": r["key"], "business_id": "ca:" + r["key"]}
             for r in con.execute("SELECT id, key FROM contacts ORDER BY id")]
    dups = duplicate_candidates(con)
    canon = canonical_json(shops, touches)
    pay_dnc = sum(1 for s in shops if s["do_not_contact"])
    checks = {
        "shops_eq_contacts": len(shops) == src_contacts,
        "business_id_unique": len({s["business_id"] for s in shops}) == len(shops),
        "touches_plus_orphans_eq_interactions": len(touches) + orphan == src_inter,
        "source_ref_unique": len({t["source_ref"] for t in touches}) == len(touches),
        "do_not_contact_carried": pay_dnc == src_dnc,
    }
    reasons = collections.Counter()
    for d in dups:
        for x in d["reasons"].split("+"):
            reasons[x] += 1
    summary = {
        "source": {"contacts": src_contacts, "interactions": src_inter, "do_not_contact": src_dnc, "orphan_interactions": orphan},
        "payload": {"shops": len(shops), "touches": len(touches), "do_not_contact": pay_dnc},
        "checks": checks, "all_ok": all(checks.values()),
        "duplicate_candidates": len(dups), "duplicate_reasons": dict(sorted(reasons.items())),
        "missing": missing_counts(shops),
        "touches_by": dict(sorted(collections.Counter(f"{t['channel']}/{t['direction']}" for t in touches).items())),
        "payload_sha256": hashlib.sha256(canon.encode("utf-8")).hexdigest(),
        "db_file": os.path.basename(db_path),
    }
    return {"summary": summary, "shops": shops, "touches": touches, "idmap": idmap, "dups": dups, "canon": canon}


def _inside_repo(path):
    repo = os.path.realpath(os.path.join(HERE, ".."))
    p = os.path.realpath(path)
    return os.path.commonpath([repo, p]) == repo


def _write_csv(path, rows, fields):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in fields})


def run_with_hash(db_path, fn):
    before = file_sha256(db_path)
    con = open_ro(db_path)
    try:
        res = fn(con)
    finally:
        con.close()
    after = file_sha256(db_path)
    if before != after:
        sys.exit("元の DB が変わった（読むだけのはず）。止める")
    return res, before, after


def export(db_path, outdir):
    if _inside_repo(outdir):
        sys.exit("outdir はリポジトリの外にする（店名・連絡先が入る）")
    a, before, after = run_with_hash(db_path, lambda con: analyze(con, db_path))
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "shops.json"), "w", encoding="utf-8") as f:
        json.dump(a["shops"], f, ensure_ascii=False, indent=1)
    with open(os.path.join(outdir, "touches.json"), "w", encoding="utf-8") as f:
        json.dump(a["touches"], f, ensure_ascii=False, indent=1)
    with open(os.path.join(outdir, "payload.canonical.json"), "w", encoding="utf-8", newline="") as f:
        f.write(a["canon"])
    _write_csv(os.path.join(outdir, "id_map.csv"), a["idmap"], ["contact_id", "key", "business_id"])
    _write_csv(os.path.join(outdir, "duplicates.csv"), a["dups"], ["id_a", "id_b", "business_id_a", "business_id_b", "reasons", "meters"])
    miss = [{"business_id": s["business_id"], "missing": " ".join(f for f in MISSING_FIELDS if not s.get(f))} for s in a["shops"]]
    _write_csv(os.path.join(outdir, "missing.csv"), miss, ["business_id", "missing"])
    summary = dict(a["summary"], db_sha256_before=before, db_sha256_after=after, db_unchanged=before == after)
    with open(os.path.join(outdir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    return summary


def report_md(summary, label):
    s = summary
    ok = lambda b: "OK" if b else "NG"
    lines = [
        "# sales-agent → 共通 CRM 移行レポート（まだ入れていない）",
        "",
        f"- DATA LABEL: **{label}**" + ("（テストデータ。本番ではない）" if label == "TEST" else "（本番かどうか未確認）" if label == "UNVERIFIED" else ""),
        f"- DB: `{s['db_file']}`",
        f"- DB sha256 読む前: `{s['db_sha256_before']}`",
        f"- DB sha256 読んだあと: `{s['db_sha256_after']}` → {'同じ（書き換えなし）' if s['db_unchanged'] else '違う（要確認）'}",
        f"- payload sha256（並べ替えた JSON）: `{s['payload_sha256']}`",
        "",
        "## 件数",
        "| | 元の DB | CRM に入れる形 |",
        "|---|---|---|",
        f"| お店 | {s['source']['contacts']} | {s['payload']['shops']} |",
        f"| やり取り | {s['source']['interactions']} | {s['payload']['touches']}（お店がないもの {s['source']['orphan_interactions']}） |",
        f"| 連絡しない（do_not_contact） | {s['source']['do_not_contact']} | {s['payload']['do_not_contact']} |",
        "",
        "## 照合",
    ] + [f"- {k}: {ok(v)}" for k, v in s["checks"].items()] + [
        "",
        f"## 重複の候補（まとめない・見るだけ）: {s['duplicate_candidates']} 組",
    ] + [f"- {k}: {v}" for k, v in s["duplicate_reasons"].items()] + [
        "",
        "## 欠けている項目（お店の数）",
    ] + [f"- {k}: {v}" for k, v in s["missing"].items()] + [
        "",
        "## やり取りの内訳",
    ] + ([f"- {k}: {v}" for k, v in s["touches_by"].items()] or ["- なし"]) + [""]
    return "\n".join(lines)


def report(db_path, out_md, label):
    if label not in LABELS:
        sys.exit(f"--label は {'/'.join(LABELS)}")
    a, before, after = run_with_hash(db_path, lambda con: analyze(con, db_path))
    summary = dict(a["summary"], db_sha256_before=before, db_sha256_after=after, db_unchanged=before == after)
    text = report_md(summary, label)
    with open(out_md, "w", encoding="utf-8") as f:
        f.write(text)
    return summary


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
    # --label は順番に関係なく取り出す（--label X / --label=X）。知らない --オプションは断る
    label, rest, i = "UNVERIFIED", [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--label":
            if i + 1 >= len(argv):
                sys.exit("--label のあとに TEST / PRODUCTION / UNVERIFIED")
            label, i = argv[i + 1], i + 2
            continue
        if a.startswith("--label="):
            label, i = a.split("=", 1)[1], i + 1
            continue
        if a.startswith("--") and a != "--yes":
            sys.exit(f"知らないオプション: {a}")
        rest.append(a); i += 1
    if label not in LABELS:
        sys.exit(f"--label は {'/'.join(LABELS)}")
    argv = rest
    if len(argv) < 2:
        sys.exit(__doc__)
    cmd, db = argv[0], argv[1]
    if cmd == "export":
        if len(argv) < 3:
            sys.exit(__doc__)
        out = export(db, argv[2])
        out["label"] = label  # 本番かどうか（自分で書く。確かめるのは PC で本物の DB を見た時だけ）
        try:
            p = os.path.join(argv[2], "summary.json")
            d = json.load(open(p, encoding="utf-8")); d["label"] = label
            json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except Exception:
            pass
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    if cmd == "report":
        if len(argv) < 3:
            sys.exit(__doc__)
        sm = report(db, argv[2], label)
        print(f"report → {argv[2]}  label={label} all_ok={sm['all_ok']} db_unchanged={sm['db_unchanged']}")
        return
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
