"""共通 CRM（Supabase）とのつなぎ（2026-12-14〜）。設計はリポジトリの docs/project/CRM.md。
- 送る前：crm_check で「配信停止」「別の事業（Web）がこの30日に連絡した」「全部止める(stop_all)」を確かめる
- 毎晩：調べたお店・送ったメール・返事を crm_sync で写す（同じものは二重に入らない）
- CRM_TOKEN（AGENCY_CONFIG の1行、20文字以上）がなければ何もしない（今までどおり動く）。
  ある時に CRM につながらなければ、その夜は送らない（確かめずに送らない）。
URL と publishable key は公開してよい値（中身はトークンのある関数からしか書けない・読めるのは Sora のログインだけ）。"""
import collections
import json
import urllib.request

URL = "https://ggonrzyuntrzrjthufwa.supabase.co"
KEY = "sb_publishable_MAYToIMjaBm4Sh2on5V-YQ_WHnKJU0A"
SOURCE = "video-agency"
BATCH = 500


class Client:
    def __init__(self, token, post=None, source=SOURCE):
        self.token, self.source = token, source
        self._post = post or _http_post

    def rpc(self, name, args):
        return self._post(f"{URL}/rest/v1/rpc/{name}", dict(args, p_source=self.source, p_token=self.token))


def _http_post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
        "apikey": KEY, "Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or "null")


def misconfigured(cfg):
    """live にしたのにトークンがない（短い）→ その日は送らない（黙って確認なしで送らない）。"""
    return (cfg.get("CRM_MODE") or "").strip().lower() == "live" and len((cfg.get("CRM_TOKEN") or "").strip()) < 20


def mode(cfg):
    """CRM_MODE：off（ふつう・何もしない）/ dry-run（ネットに出さず、送る予定の件数だけ数える）/ live（本番）。
    live でも CRM_TOKEN（20文字以上）がなければ off。書かなければ off（2026-12-14 Sora「本番につながない」）。"""
    m = (cfg.get("CRM_MODE") or "off").strip().lower()
    if m == "live" and len((cfg.get("CRM_TOKEN") or "").strip()) < 20:
        return "off"
    return m if m in ("off", "dry-run", "live") else "off"


def client(cfg, post=None):
    """live の時だけ本物の CRM と話す Client。それ以外は None（送る前の確認もしない＝今までどおり）。"""
    tok = (cfg.get("CRM_TOKEN") or "").strip()
    return Client(tok, post) if mode(cfg) == "live" else None


def dry_run(con):
    """ネットに出さずに、CRM に送る予定のものを数える（中身は出さない）。"""
    shops, touches = payload(con)
    return {"mode": "dry-run", "shops": len(shops), "touches": len(touches),
            "do_not_contact": sum(1 for s in shops if s.get("do_not_contact")),
            "touches_by": dict(collections.Counter(f"{t['business']}/{t['direction']}" for t in touches))}


def business_id(lead):
    return "jp:" + lead["dedup_key"]


def service(lead):
    try:
        return "web" if json.loads(lead["generated_message"] or "{}").get("service") == "web" else "video"
    except Exception:
        return "video"


def precheck(con, cl):
    """送る候補を CRM で確かめる。返り値 (止める理由 or "", {dedup_key: 理由})。"""
    # まだ送っていないお店（最初のメール）と、送ったお店（興味ありへの返事・7日後のもう一度）の両方
    rows = con.execute("""SELECT * FROM leads WHERE country='JP' AND generated_message IS NOT NULL
                          AND sending_status IN ('not_sent','sent') AND opt_out_status=0""").fetchall()
    blocked, stop = {}, ""
    for biz in ("video", "web"):
        group = [r for r in rows if service(r) == biz]
        for i in range(0, max(len(group), 1), BATCH):
            part = group[i:i + BATCH]
            res = cl.rpc("crm_check", {"p_business": biz, "p_ids": [business_id(r) for r in part],
                                       "p_emails": [r["contact_email"] for r in part if r["contact_email"]], "p_days": 30})
            if not isinstance(res, dict) or "stop_all" not in res or not isinstance(res.get("blocked", {}), dict):
                raise ValueError("CRM の返事の形がおかしい")  # わからない時は送らない側に
            if str((res or {}).get("stop_all", "off")).strip().lower() not in ("off", "false", "0"):  # はっきり off 以外は止める
                stop = "CRM で「全部止める」になっている"
            by_id = (res or {}).get("blocked") or {}
            by_mail = {k.lower(): v for k, v in ((res or {}).get("blocked_emails") or {}).items()}
            for r in part:  # ID が同じお店と、ID は違うがアドレスが同じお店（Web 側の記録）
                why = by_id.get(business_id(r)) or by_mail.get((r["contact_email"] or "").lower())
                if why:
                    blocked[r["dedup_key"]] = "CRM：" + why
            if not group:
                break
    return stop, blocked


def _shop(r):
    r = {k: r[k] for k in r.keys()}  # 古い DB（列が少ない）でも読めるように
    r = collections.defaultdict(lambda: None, r)
    soc = r["social_media_url"] or ""
    try:
        prof = json.loads(r["profile"] or "{}")
    except Exception:
        prof = {}
    svc = service(r) if r["generated_message"] else None
    try:
        addr = (json.loads(r["raw"] or "{}").get("a") or "").strip() or None  # 住所（支店を別のお店として見分けるため）
    except Exception:
        addr = None
    return {
        "business_id": business_id(r), "name": r["company_name"], "region": "JP", "address": addr,
        "industry": r["industry"], "website": r["website"], "email": (r["contact_email"] or "").strip() or None, "phone": (r["phone"] or "").strip() or None,
        "instagram": soc if "instagram.com" in soc else None, "facebook": soc if "facebook.com" in soc else None,
        "source_date": (r["created_at"] or "")[:10] or None, "confidence": r["contact_permission_status"],
        "video_fit": r["priority_score"] if svc != "web" else None,
        "video_why": (r["score_detail"] or "")[:500] if svc != "web" else None,
        "web_fit": r["priority_score"] if svc == "web" else None,
        "web_why": (r["score_detail"] or "")[:500] if svc == "web" else None,
        "sales_status": r["sending_status"], "interest": r["reply_status"],
        "do_not_contact": bool(r["opt_out_status"]), "dnc_reason": "video-agency で配信停止" if r["opt_out_status"] else None,
        "owner_agent": "sales-strategist",
        "facts": {k: prof[k] for k in ("phrase", "instagram", "video_on_site", "reserve") if prof.get(k)},
        "guesses": {"score_detail": r["score_detail"]} if r["score_detail"] else {},
    }


def payload(con, since_send=0, since_event=0):
    """CRM に写すもの（お店・連絡）を作る。since_* より後の連絡だけ。元の DB は読むだけ。"""
    shops = [_shop(r) for r in con.execute("""SELECT * FROM leads WHERE country='JP' AND (researched_at IS NOT NULL
                OR sending_status <> 'not_sent' OR opt_out_status=1)""").fetchall()]
    lead_biz = {r["id"]: (business_id(r), service(r)) for r in con.execute(
        "SELECT id, dedup_key, generated_message FROM leads WHERE country='JP'").fetchall()}
    touches = []
    have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    has_sends = {r[0] for r in con.execute("SELECT DISTINCT lead_id FROM sends").fetchall()} if "sends" in have else set()
    for s in (con.execute("SELECT * FROM sends WHERE id > ?", (since_send,)).fetchall() if "sends" in have else []):
        if s["lead_id"] not in lead_biz:
            continue
        bid, biz = lead_biz[s["lead_id"]]
        touches.append({"business_id": bid, "business": biz, "channel": "email", "direction": "out", "kind": s["kind"],
                        "at": s["at"], "subject": s["subject"], "summary": s["body"], "result": s["delivery"] or s["smtp_status"],
                        "source_ref": f"send:{s['id']}"})
    for e in con.execute("SELECT * FROM events WHERE kind IN ('reply','sent') AND id > ?", (since_event,)).fetchall():
        if e["lead_id"] not in lead_biz:
            continue
        bid, biz = lead_biz[e["lead_id"]]
        if e["kind"] == "sent":  # sends ができる前（12/13）に送った分も「連絡した」として残す
            if e["lead_id"] in has_sends:
                continue
            touches.append({"business_id": bid, "business": biz, "channel": "email", "direction": "out", "kind": "first",
                            "at": e["at"], "source_ref": f"event:{e['id']}"})
        else:
            touches.append({"business_id": bid, "business": biz, "channel": "email", "direction": "in",
                            "kind": "opt_out" if e["detail"] == "opt_out" else "reply", "at": e["at"],
                            "result": e["detail"], "source_ref": f"event:{e['id']}"})
    ids = {s["business_id"] for s in shops}
    for t in touches:  # 写すお店にない連絡（外部キーで落ちないように）
        if t["business_id"] not in ids:
            r = con.execute("SELECT * FROM leads WHERE 'jp:'||dedup_key=?", (t["business_id"],)).fetchone()
            if r:
                shops.append(_shop(r)); ids.add(t["business_id"])
    return shops, touches


def push(cl, shops, touches):
    out = {"shops": 0, "touches": 0}
    for i in range(0, len(shops), BATCH):
        out["shops"] += (cl.rpc("crm_sync", {"p_shops": shops[i:i + BATCH], "p_touches": []}) or {}).get("shops", 0)
    for i in range(0, len(touches), BATCH):
        out["touches"] += (cl.rpc("crm_sync", {"p_shops": [], "p_touches": touches[i:i + BATCH]}) or {}).get("touches", 0)
    return out


def sync(con, cl):
    """調べた・送った・返事のあったお店と、送ったメール・返事を CRM に写す（連絡は前に写した続きだけ）。"""
    con.execute("CREATE TABLE IF NOT EXISTS crm_state (key TEXT PRIMARY KEY, value INTEGER)")
    last = dict(con.execute("SELECT key, value FROM crm_state").fetchall())
    max_send = con.execute("SELECT COALESCE(MAX(id),0) FROM sends").fetchone()[0]
    max_event = con.execute("SELECT COALESCE(MAX(id),0) FROM events").fetchone()[0]
    out = push(cl, *payload(con, last.get("send", 0), last.get("event", 0)))
    # 全部写せたら、次からはこの後の連絡だけ（途中で失敗したら次の夜にもう一度・二重にはならない）
    con.executemany("INSERT OR REPLACE INTO crm_state(key, value) VALUES (?, ?)", [("send", max_send), ("event", max_event)])
    con.commit()
    return out


def log_run(cl, status, summary):
    return cl.rpc("ops_log_run", {"p_status": status, "p_summary": summary})
