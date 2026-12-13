"""お店から届いた動画を自動で編集する（2026-12-13「PC いるの？」→ PC なしで）。
興味ありのお店からのメールに動画の添付があれば、editor/reel.py で15秒の縦長にして、Sora の Gmail に送る。
お店に送るのは Sora が見てから（転送するだけ）。Google ドライブなどのリンクで来た時は、レポートで知らせる。
動画はリポジトリにもログにも残さない（一時フォルダだけ）。"""
import email, os, re, subprocess, sys, tempfile
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from . import db

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LINK = re.compile(r"https?://\S*(drive\.google|gigafile|dropbox|icloud|onedrive|1drv|firestorage|wetransfer)\S*", re.I)
MAX_MAIL = 24 * 1024 * 1024


def fetch_new(box, addr, seen):
    """そのアドレスから来た、まだ見ていないメール：[(msgid, [(name, bytes)], links)]"""
    box.m.select("INBOX", readonly=True)
    typ, data = box.m.search(None, "FROM", f'"{addr}"')
    out = []
    for num in (data[0].split() if data and data[0] else [])[-10:]:
        typ, msg = box.m.fetch(num, "(RFC822)")
        em = email.message_from_bytes(msg[0][1])
        mid = em.get("Message-ID", "") or f"num-{num.decode()}"
        if mid in seen:
            continue
        files, text = [], ""
        for part in em.walk():
            ct = part.get_content_type()
            name = part.get_filename() or ""
            if ct.startswith("video/") or re.search(r"\.(mp4|mov|m4v|avi|webm)$", name, re.I):
                files.append((re.sub(r"[^\w.-]", "_", name or "clip.mp4"), part.get_payload(decode=True) or b""))
            elif ct == "text/plain" and not text:
                text = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="ignore")
        out.append((mid, files, [m.group(0) for m in LINK.finditer(text)]))
    return out


def make_reel(files, title):
    """一時フォルダで reel.py を動かして、(mp4 の bytes, エラー) を返す。"""
    with tempfile.TemporaryDirectory() as d:
        for i, (name, data) in enumerate(files):
            open(os.path.join(d, f"{i:02d}_{name}"), "wb").write(data)
        # video-studio の流れ（編集 → 音量・長さを直す → 実物の検査）。検査に落ちたら送らない
        studio = os.path.join(HERE, "..", "video-studio")
        p = subprocess.run([sys.executable, "-m", "studio.make", d, "--title", title, "--out", os.path.join(d, "jobs")],
                           capture_output=True, text=True, timeout=1800, cwd=studio)
        import glob, json
        jobs = glob.glob(os.path.join(d, "jobs", "*", "final.mp4"))
        if p.returncode or not jobs:
            return None, (p.stderr or p.stdout)[-300:]
        r = json.loads((p.stdout or "{}").splitlines()[0])
        if not r.get("ok"):
            return None, "検査に落ちた：" + "、".join(r.get("problems", []))[:250]
        return open(jobs[0], "rb").read(), ""


def to_sora(cfg, lead, reel, smtp):
    m = MIMEMultipart()
    m["Subject"] = f"【動画できた】{lead['company_name']}（見て OK ならお店に転送）"
    m["From"] = m["To"] = cfg["GMAIL_USER"]
    m.attach(MIMEText(f"{lead['company_name']} から届いた動画で、15秒の縦長を自動で作りました。\n"
                      f"見て大丈夫なら、お店のメール（{lead['contact_email']}）に転送してください。\n"
                      "直したいところがあれば Claude に言ってください。", "plain", "utf-8"))
    a = MIMEApplication(reel, Name="reel.mp4")
    a["Content-Disposition"] = 'attachment; filename="reel.mp4"'
    m.attach(a)
    smtp.send_message(m)


def run(con, box, cfg, smtp_factory, make=make_reel):
    """戻り値 {"made": n, "links": [店名], "failed": [店名]}"""
    res = {"made": 0, "links": [], "failed": []}
    rows = con.execute("SELECT * FROM leads WHERE sending_status='sent' AND reply_status='interested' AND opt_out_status=0").fetchall()
    smtp = None
    for r in rows:
        seen = {e[0] for e in con.execute("SELECT detail FROM events WHERE lead_id=? AND kind='mail_seen'", (r["id"],))}
        for mid, files, links in fetch_new(box, r["contact_email"], seen):
            db.log(con, r["id"], "mail_seen", mid)
            if links and not files:
                res["links"].append(r["company_name"])
                db.log(con, r["id"], "clips_link", "リンクで届いた")
            if not files:
                continue
            reel, err = make(files, r["company_name"])
            if not reel or len(reel) > MAX_MAIL:
                res["failed"].append(r["company_name"])
                db.log(con, r["id"], "reel_failed", err[:200] if err else "大きすぎる")
                continue
            if smtp is None:
                smtp = smtp_factory()
                smtp.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"])
            to_sora(cfg, dict(r), reel, smtp)
            db.log(con, r["id"], "reel_made", "Sora に送った")
            res["made"] += 1
        con.commit()
    if smtp:
        try: smtp.quit()
        except Exception: pass
    return res
