"""送る前のメールを1通ずつ検証する（読むだけ・送らない・DB に書かない）。2026-12-15 Sora の検証の指示。
引用元のページを今もう一度開いて、引用が本当にあるか・業種と提案が合うか・無料の範囲・実績の書き方を見て、
pass / check（要確認）/ fail を理由つきで出す。アドレスは出さない（@ を含む行は消す）。
使い方: python tools/va_verify.py video-agency/data/agency.db [件数]"""
import json, re, sqlite3, sys
sys.path.insert(0, "video-agency")
from agency import quality, research
from agency.messages_ja import MSG_VERSION

db, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
rows = con.execute("""SELECT * FROM leads WHERE country='JP' AND contact_permission_status='published_verified'
    AND sending_status='not_sent' AND opt_out_status=0 AND generated_message IS NOT NULL ORDER BY priority_score DESC""").fetchall()
human = quality.human_decisions()
count, tally = 0, {"pass": 0, "check": 0, "fail": 0}
for r in rows:
    try:
        m = json.loads(r["generated_message"])
    except Exception:
        continue
    if int(m.get("version") or 0) < MSG_VERSION:
        continue
    count += 1
    lead, prof = dict(r), json.loads(r["profile"] or "{}")
    url = (m.get("facts") or {}).get("source_url") or prof.get("url")
    got = research.http_fetch_final(url) if url else None
    page = got[0] if isinstance(got, tuple) else got
    text = re.sub(r"<script\b.*?</script>|<style\b.*?</style>|<[^>]+>", " ", page or "", flags=re.S | re.I)
    g = quality.grade(m, lead, prof, page_text=text if page else None)
    if not page:
        g["reasons"].append("引用元のページを今は開けなかった（照合できない）")
        if g["verdict"] == "pass":
            g["verdict"] = "check"
    tally[g["verdict"]] += 1
    rid = m.get("review_id") or quality.review_id(lead)
    h = human.get(rid)
    print(f"===== {count}. {r['company_name']}｜業種 {r['industry']}｜提案 {'動画' if m.get('service') == 'video' else 'Web'}｜判定 {g['verdict'].upper()}｜review_id {rid}")
    print("引用元：", url)
    print("引用：「" + ((m.get("facts") or {}).get("phrase") or "") + "」")
    print("原文：", ((m.get("facts") or {}).get("source_text") or prof.get("phrase_src") or "")[:200].replace("\n", " "))
    print("チェック：", json.dumps(g["checks"], ensure_ascii=False))
    print("理由：", " / ".join(g["reasons"]))
    print("人の確認：", h[0] if h else "まだ")
    prev = m.get("previous") or {}
    if prev:
        print(f"直す前（v{prev.get('version')}）の引用：「{prev.get('phrase') or ''}」・件名：{prev.get('subject') or ''}・{len(re.sub(r'\s', '', prev.get('email') or ''))}文字")
    print(f"今の文（{len(re.sub(r'\s', '', m.get('email') or ''))}文字）")
    print("件名：" + (m.get("subject") or ""))
    print("\n".join(l for l in (m.get("email") or "").splitlines() if "@" not in l))
    if count >= n:
        break
print("VERIFY_DONE", json.dumps({"checked": count, **tally}, ensure_ascii=False))
