"""Lead Research Agent ＋ Business Analysis Agent（Phase 1）。
1日最大 50 件：まだ調べていない候補を選んで、事業の説明・動画ニーズ・優先度を DB に書く。
送信はしない。送信の許可は Phase 3 の Compliance Agent が決めるまで全部 unknown（＝送らない）。"""
import json
from datetime import datetime, timezone

from . import db, score, sources

DAILY_LIMIT = 50


def import_leads(con, shops=None):
    """候補を DB に入れる。同じ dedup_key と配信停止リストは入れない。"""
    shops = sources.load_shops() if shops is None else shops
    opted = {r[0] for r in con.execute("SELECT key FROM opt_outs")}
    added = dup = skipped = 0
    for x in shops:
        lead = sources.shop_to_lead(x)
        if lead["dedup_key"] in opted:
            skipped += 1
            continue
        cols = list(lead)
        cur = con.execute(
            f"INSERT OR IGNORE INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [lead[c] for c in cols])
        if cur.rowcount:
            added += 1
            db.log(con, cur.lastrowid, "imported", lead["lead_source"])
        else:
            dup += 1
    con.commit()
    return {"added": added, "duplicates": dup, "opted_out": skipped}


def describe(lead):
    raw = json.loads(lead["raw"] or "{}")
    where = ", ".join(v for v in (raw.get("a"), lead["town"]) if v)
    return f"{lead['industry']} in {where or 'Windsor-Essex'} (no own website; " \
           f"{'Facebook/Instagram page' if lead['platform'] else 'no social page found'})"


def run_daily(con, limit=DAILY_LIMIT, now=None):
    """まだ調べていない候補を最大 limit 件調べる。優先度は全件ぶん付けてから高い順に選ぶ。"""
    limit = min(limit, DAILY_LIMIT)
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    rows = con.execute("SELECT * FROM leads WHERE researched_at IS NULL AND opt_out_status = 0").fetchall()
    scored = sorted(((score.score(dict(r)), r) for r in rows), key=lambda t: -t[0][0])[:limit]
    done = []
    for (total, detail), r in scored:
        con.execute(
            """UPDATE leads SET business_description=?, video_quality_assessment=?, estimated_need=?,
               priority_score=?, score_detail=?, researched_at=? WHERE id=?""",
            (describe(r), "unchecked (posts not reviewed yet)", score.need_label(total), total,
             json.dumps(detail, ensure_ascii=False), now, r["id"]))
        db.log(con, r["id"], "researched", f"score={total}")
        done.append((r["company_name"], total))
    con.commit()
    return done


def make_messages(con, limit=DAILY_LIMIT):
    """調べたお店のうち、まだ文がないものに優先度の高い順で文を作る。文が AI っぽい時と、
    ほかのお店と同じ文になった時は作らない（notes に理由）。送信はしない。"""
    import json as _json
    from . import messages
    seen = {r[0] for r in con.execute("SELECT generated_message FROM leads WHERE generated_message IS NOT NULL")}
    rows = con.execute("""SELECT * FROM leads WHERE researched_at IS NOT NULL AND generated_message IS NULL
                          AND opt_out_status = 0 ORDER BY priority_score DESC LIMIT ?""", (limit,)).fetchall()
    made = []
    for r in rows:
        m = messages.generate(dict(r))
        body = _json.dumps({k: m[k] for k in ("open", "offer", "sms")}, ensure_ascii=False)
        if m["flags"]:
            con.execute("UPDATE leads SET notes=? WHERE id=?", ("AIっぽい言い回し: " + ", ".join(m["flags"]), r["id"]))
            db.log(con, r["id"], "message_rejected", ",".join(m["flags"]))
            continue
        if body in seen:
            db.log(con, r["id"], "message_rejected", "duplicate")
            continue
        seen.add(body)
        con.execute("UPDATE leads SET generated_message=? WHERE id=?", (body, r["id"]))
        db.log(con, r["id"], "message_generated", "")
        made.append(r["company_name"])
    con.commit()
    return made
