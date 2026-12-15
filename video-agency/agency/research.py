"""Lead Research Agent ＋ Business Analysis Agent（Phase 1）。
1日最大 50 件：まだ調べていない候補を選んで、事業の説明・動画ニーズ・優先度を DB に書く。
送信はしない。送信の許可は Phase 3 の Compliance Agent が決めるまで全部 unknown（＝送らない）。"""
import json
from datetime import datetime, timezone

from . import db, score, sources

DAILY_LIMIT = 50
JP_DAILY = 120  # 2026-12-14〜 日本は1日100件以上調べる（送る数とは別）


def import_leads(con, shops=None, to_lead=None):
    """候補を DB に入れる。同じ dedup_key と配信停止リストは入れない。"""
    shops = sources.load_shops() if shops is None else shops
    to_lead = to_lead or sources.shop_to_lead
    opted = {r[0] for r in con.execute("SELECT key FROM opt_outs")}
    added = dup = skipped = 0
    for x in shops:
        lead = to_lead(x)
        if lead["dedup_key"] in opted or ("email:" + lead.get("contact_email", "")) in opted:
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
    if lead["country"] == "JP":
        return f"{lead['industry']}（{where or '日本'}）サイト{'あり' if lead['website'] else 'なし'}・SNS{'あり' if lead['social_media_url'] else 'なし'}・メール{'あり' if lead['contact_email'] else 'なし'}"
    return f"{lead['industry']} in {where or 'Windsor-Essex'} (no own website; " \
           f"{'Facebook/Instagram page' if lead['platform'] else 'no social page found'})"


def _excluded(con, r):
    """日本のお店に外す決まり（exclude.py）を当てる。外したら sending_status='excluded' と理由を残す。"""
    if r["country"] != "JP":
        return False
    from . import exclude
    why = exclude.reason(r["company_name"], r["website"])
    if why and r["sending_status"] != "excluded":
        con.execute("UPDATE leads SET sending_status='excluded', notes=TRIM(IFNULL(notes,'') || ' 外した：' || ?) WHERE id=?", (why, r["id"]))
        db.log(con, r["id"], "excluded", why)
    return bool(why)


def run_daily(con, limit=DAILY_LIMIT, now=None, country=None):
    """まだ調べていない候補を最大 limit 件調べる。優先度は全件ぶん付けてから高い順に選ぶ。"""
    limit = min(limit, JP_DAILY if country == "JP" else DAILY_LIMIT)
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    rows = con.execute("SELECT * FROM leads WHERE researched_at IS NULL AND opt_out_status = 0 AND (? IS NULL OR country = ?)", (country, country)).fetchall()
    rows = [r for r in rows if not _excluded(con, r)]  # ブランド・大企業・チェーンは調べない（理由は残す）
    scored = sorted(((score.score(dict(r)), r) for r in rows), key=lambda t: -t[0][0])[:limit]
    done = []
    for (total, detail), r in scored:
        f = score.fit(dict(r))
        detail = dict(detail, fit={k: {"score": f[k][0], "why": f[k][1]} for k in f})  # Web と動画の適合度と理由
        con.execute(
            """UPDATE leads SET business_description=?, video_quality_assessment=?, estimated_need=?,
               priority_score=?, score_detail=?, researched_at=? WHERE id=?""",
            (describe(r), "unchecked (posts not reviewed yet)", score.need_label(total), total,
             json.dumps(detail, ensure_ascii=False), now, r["id"]))
        db.log(con, r["id"], "researched", f"score={total}")
        done.append((r["company_name"], total))
    con.commit()
    return done


def make_messages(con, limit=DAILY_LIMIT, country=None):
    """調べたお店のうち、まだ文がないものに優先度の高い順で文を作る。文が AI っぽい時と、
    ほかのお店と同じ文になった時は作らない（notes に理由）。送信はしない。"""
    import json as _json
    from . import messages
    seen = {r[0] for r in con.execute("SELECT generated_message FROM leads WHERE generated_message IS NOT NULL")}
    rows = con.execute("""SELECT * FROM leads WHERE researched_at IS NOT NULL AND generated_message IS NULL
                          AND opt_out_status = 0 AND (? IS NULL OR country = ?) ORDER BY priority_score DESC LIMIT ?""", (country, country, limit)).fetchall()
    made = []
    for r in rows:
        m = messages.generate(dict(r))
        body = _json.dumps({k: m[k] for k in m if k != "flags"}, ensure_ascii=False)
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


def _version(gm):
    try:
        return int((json.loads(gm or "{}") or {}).get("version") or 0)
    except Exception:
        return 0


def personalize(con, fetch, limit=60, budget_s=600, browser=None, browser_max=10):
    """送っていいと確かめたお店（published_verified）だけ、サイトのトップを読んで v3 の個別の文を作り、
    レビュー（review.check）に通ったものだけ送れる文にする。落ちたら言い回しを変えて3回まで。だめなら送らない。
    元の generated_message（SNS 用の open/offer）は残して、email・subject を v3 で上書きする。
    fetch(url) は html か (html, 最後の URL)。読めなかったお店は3回でやめる（同じお店で毎晩の枠を埋めない）。"""
    import time
    from . import profile, messages_ja, review, quality
    prev = [r[0] for r in con.execute("SELECT body FROM sends WHERE IFNULL(body,'')!=''")]
    rows = [r for r in con.execute("""SELECT * FROM leads WHERE country='JP' AND contact_permission_status='published_verified'
                          AND sending_status='not_sent' AND opt_out_status=0
                          AND IFNULL(notes,'') NOT LIKE '%[個別文NG]%' AND IFNULL(notes,'') NOT LIKE '%[サイト読めず3]%'
                          ORDER BY priority_score DESC""").fetchall() if _version(r["generated_message"]) < messages_ja.MSG_VERSION][:limit]
    out, t0, left = {"made": 0, "review_failed": 0, "no_facts": 0, "fetch_failed": 0}, time.time(), [browser_max]
    for r in rows:
        if time.time() - t0 > budget_s:
            break
        lead = dict(r)
        site = r["website"] or ""
        url = site if "://" in site else "https://" + site
        got = fetch(url) if site else None
        via_browser = False
        if not got and site and browser and left[0] > 0:  # JavaScript で中身を出すサイト
            left[0] -= 1
            got, via_browser = browser(url), True
        html, final = (got if isinstance(got, tuple) else (got, url)) if got else (None, url)
        if not html:
            out["fetch_failed"] += 1
            n = 1 + sum(f"[サイト読めず{i}]" in (r["notes"] or "") for i in (1, 2))
            con.execute("UPDATE leads SET notes=TRIM(IFNULL(notes,'') || ' ' || ?) WHERE id=?", (f"[サイト読めず{n}]", r["id"]))
            db.log(con, r["id"], "profile_failed", "")
            continue
        prof = profile.extract(html, final, r["company_name"])
        if via_browser:  # ブラウザは body だけ・最後の URL もわからない → スマホ設定と https のことは書かない
            prof["unsure_tech"] = True
        con.execute("UPDATE leads SET profile=? WHERE id=?", (json.dumps(prof, ensure_ascii=False), r["id"]))
        msg, why = None, ["個別の文を作れる情報がサイトになかった"]
        fit, fit_why = quality.industry_fit(lead, prof)
        if fit == "ng":  # 業種が営業先に合わない → 文を作らない（差し戻し）
            why = ["業種が合わない：" + fit_why]
        else:
            for salt in ("", "#2", "#3"):  # 落ちたら言い回しを変えて作り直す（自動の差し戻し・3回まで）
                m = messages_ja.build(lead, prof, profile.web_points(prof), profile.video_points(prof), salt=salt)
                if not m:
                    break
                ok, why = review.check(m, lead, prof, prev)
                if ok:
                    qa = quality.grade(m, lead, prof)
                    if qa["verdict"] == "fail":
                        ok, why = False, qa["reasons"]
                        continue
                    m["qa"] = qa
                    msg = m
                    break
        if msg:
            try:
                base = json.loads(r["generated_message"] or "{}") or {}
            except Exception:
                base = {}
            if base.get("email"):  # 直す前の文を残す（前後の比較用）
                msg["previous"] = {"version": base.get("version"), "subject": base.get("subject"), "email": base.get("email"),
                                   "phrase": (base.get("facts") or {}).get("phrase")}
            msg["review_id"] = quality.review_id(lead)
            msg["human"] = {"status": "pending"}  # 人の最終確認（human_review.txt に ok と書くまで送らない）
            msg["facts"]["source_url"] = prof.get("url")
            msg["facts"]["source_text"] = (prof.get("phrase_src") or "")[:400]
            base.pop("previous", None)
            base.update(msg)
            con.execute("UPDATE leads SET generated_message=? WHERE id=?", (json.dumps(base, ensure_ascii=False), r["id"]))
            db.log(con, r["id"], "personalized", msg["service"])
            prev.append(msg["email"])
            out["made"] += 1
        else:
            key = "no_facts" if why == ["個別の文を作れる情報がサイトになかった"] else "review_failed"
            out[key] += 1
            con.execute("UPDATE leads SET notes=TRIM(IFNULL(notes,'') || ' [個別文NG] ' || ?) WHERE id=?", ("／".join(why), r["id"]))
            db.log(con, r["id"], key, "／".join(why))
    con.commit()
    return out


def verify_emails(con, fetch, limit=DAILY_LIMIT, budget_s=1500, browser=None, browser_max=15):
    """メールのあるお店のサイトを見て、送っていいか確かめる（compliance.verify_published）。
    12/13 から調べ方を広げた（[v2]：トップのリンクをたどる・info[at] も拾う）ので、前に見つからなかったお店ももう1回だけ見る。
    Actions の時間を使いすぎないよう budget_s 秒で止める（続きは次の日）。"""
    import time
    from . import compliance
    rows = con.execute("""SELECT * FROM leads WHERE country='JP' AND contact_email != '' AND researched_at IS NOT NULL
                          AND (contact_permission_status = 'published_address'
                               OR (contact_permission_status = 'unverified' AND IFNULL(permission_source,'') NOT LIKE '%[v2]%'
                                   AND IFNULL(permission_source,'') NOT LIKE '%SNS・予約サイト%'))
                          ORDER BY priority_score DESC LIMIT ?""", (limit,)).fetchall()
    out, t0, browser_left = {}, time.time(), [browser_max]
    for r in rows:
        if time.time() - t0 > budget_s:
            break
        status, src = compliance.verify_published(dict(r), fetch)
        if status == "unverified" and "見つからない" in src and browser and browser_left[0] > 0:
            # JavaScript で中身を出すサイトは、本物のブラウザ（agent-browser）でもう1回だけ見る
            browser_left[0] -= 1
            status, src = compliance.verify_published(dict(r), browser)
            src += " [browser]"
        src += " [v2]"
        con.execute("UPDATE leads SET contact_permission_status=?, permission_source=?, permission_timestamp=datetime('now') WHERE id=?",
                    (status, src if status != "unverified" else (r["permission_source"] or "") + " / " + src, r["id"]))
        db.log(con, r["id"], "verified", f"{status} {src}")
        out[status] = out.get(status, 0) + 1
    con.commit()
    return out


def http_fetch(url, timeout=8):
    """お店のサイトを1ページ読む（失敗は None）。名乗りは一般的な名前にする。"""
    got = http_fetch_final(url, timeout)
    return got[0] if got else None


def http_fetch_final(url, timeout=8):
    """(html, リダイレクトのあとの URL) か None。https かどうかは最後の URL で決める（http→https の転送で間違えないように）。"""
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; site-check)"})
        with urllib.request.urlopen(req, timeout=timeout) as res:
            if "html" not in (res.headers.get("Content-Type") or ""):
                return None
            return res.read(600_000).decode(res.headers.get_content_charset() or "utf-8", errors="ignore"), res.geturl()
    except Exception:
        return None


def browser_fetch(url, timeout=40):
    """agent-browser（Vercel Labs・Apache-2.0）でページを開いて、JavaScript のあとの HTML を返す（失敗は None）。
    ログインはしない・フォームは触らない・見るだけ。入っていない時は None（urllib だけで続ける）。"""
    import shutil, subprocess
    exe = shutil.which("agent-browser")
    if not exe:
        return None
    try:
        o = subprocess.run([exe, "--session", "verify", "open", url], capture_output=True, text=True, timeout=timeout)
        if o.returncode:
            return None
        subprocess.run([exe, "--session", "verify", "wait", "1500"], capture_output=True, text=True, timeout=timeout)
        h = subprocess.run([exe, "--session", "verify", "get", "html", "body"], capture_output=True, text=True, timeout=timeout)
        return h.stdout if h.returncode == 0 and h.stdout.strip() else None
    except Exception:
        return None


def browser_close():
    import shutil, subprocess
    exe = shutil.which("agent-browser")
    if exe:
        subprocess.run([exe, "--session", "verify", "close"], capture_output=True, text=True, timeout=30)
