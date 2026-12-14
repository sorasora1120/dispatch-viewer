"""送る前の v4 の文を何通か見る（読むだけ・送らない）。Sora が文を確かめる用。
使い方: python tools/va_preview.py video-agency/data/agency.db [件数]
アドレスは出さない（@ を含む行は消す）。送る直前の決まり（compliance と同じ引用チェック）を通るものだけ。"""
import json, sqlite3, sys
sys.path.insert(0, "video-agency")
from agency import profile
from agency.messages_ja import MSG_VERSION

db, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 10
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
rows = con.execute("""SELECT company_name, generated_message FROM leads WHERE country='JP'
    AND contact_permission_status='published_verified' AND sending_status='not_sent' AND opt_out_status=0
    AND generated_message IS NOT NULL ORDER BY priority_score DESC""").fetchall()
shown = 0
for r in rows:
    try:
        m = json.loads(r["generated_message"])
    except Exception:
        continue
    if int(m.get("version") or 0) < MSG_VERSION or not profile.phrase_ok((m.get("facts") or {}).get("phrase") or ""):
        continue
    shown += 1
    print(f"===== {shown}. {r['company_name']}（{'動画' if m.get('service') == 'video' else 'Web'}）")
    print("件名：" + (m.get("subject") or ""))
    print("\n".join(l for l in (m.get("email") or "").splitlines() if "@" not in l))
    if shown >= n:
        break
print(f"PREVIEW_DONE {shown}")
