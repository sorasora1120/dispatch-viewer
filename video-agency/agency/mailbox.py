"""Gmail を IMAP で読む（アプリパスワード）。
- 送ったことがあるか（DB が消えても2回送らないため、送信済みフォルダも見る）
- 返信の分類：「不要」などはすぐ配信停止、興味ありは interested、それ以外は other（Sora が読む）"""
import email, imaplib, re
from email.header import decode_header, make_header

from . import db

STOP = re.compile(r"(不要|結構です|けっこうです|配信停止|送らないで|送らない|必要ありません|必要ない|いりません|お断り|迷惑|やめて|unsubscribe|\bstop\b|remove me|not interested|no thanks|no thank you|don'?t (email|contact|message)|take me off)", re.I)
YES = re.compile(r"(興味|お願い(します|したい)|ぜひ|是非|詳しく|やってみたい|作って|送ります|いいですよ|interested|yes|sure)", re.I)


def classify(text):
    if STOP.search(text or ""):
        return "opt_out"
    if YES.search(text or ""):
        return "interested"
    return "other"


class Box:
    def __init__(self, user, password, imap=None):
        self.m = imap or imaplib.IMAP4_SSL("imap.gmail.com")
        self.m.login(user, password)
        self.all = self._special(r"\\All") or '"[Gmail]/All Mail"'

    def _special(self, flag):
        typ, data = self.m.list()
        for line in data or []:
            s = line.decode(errors="ignore")
            if flag in s:
                return s.split(' "/" ')[-1]
        return None

    def ever_sent_to(self, addr):
        self.m.select(self.all, readonly=True)
        typ, data = self.m.search(None, "X-GM-RAW", f'"in:sent to:{addr}"')
        return bool(data and data[0].split())

    def replies_from(self, addr):
        self.m.select("INBOX", readonly=True)
        typ, data = self.m.search(None, "FROM", f'"{addr}"')
        out = []
        for num in (data[0].split() if data and data[0] else [])[-5:]:
            typ, msg = self.m.fetch(num, "(RFC822)")
            em = email.message_from_bytes(msg[0][1])
            body = ""
            for part in em.walk():
                if part.get_content_type() == "text/plain":
                    body = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="ignore")
                    break
            body = body.split("\n>")[0][:2000]  # 引用より前だけ
            out.append({"subject": str(make_header(decode_header(em.get("Subject", "")))), "body": body})
        return out


def check_replies(con, box):
    """送ったお店の返信を見て reply_status を更新。「不要」は即配信停止。"""
    rows = con.execute("SELECT * FROM leads WHERE sending_status='sent' AND reply_status IN ('none','other')").fetchall()
    found = {"opt_out": 0, "interested": 0, "other": 0}
    for r in rows:
        msgs = box.replies_from(r["contact_email"])
        if not msgs:
            continue
        kind = max((classify(m["body"] + m["subject"]) for m in msgs), key=["other", "interested", "opt_out"].index)
        found[kind] += 1
        if kind == "opt_out":
            con.execute("INSERT OR IGNORE INTO opt_outs(key, reason) VALUES (?, ?)", ("email:" + r["contact_email"], "返信で不要"))
            con.execute("UPDATE leads SET opt_out_status=1, reply_status='opt_out' WHERE id=?", (r["id"],))
        else:
            con.execute("UPDATE leads SET reply_status=? WHERE id=?", (kind, r["id"]))
        db.log(con, r["id"], "reply", kind)
    con.commit()
    return found


BOUNCE_FROM = '(from:mailer-daemon OR from:postmaster OR subject:"Delivery Status Notification" OR subject:"Undeliverable")'  # IMAP の検索は ASCII だけ（日本語を入れると UnicodeEncodeError）


def check_bounces(con, box):
    """戻ってきたメール（宛先がない等）を見て、sends.delivery を bounced にする。そのアドレスには二度と送らない。"""
    box.m.select(box.all, readonly=True)
    n = 0
    for r in con.execute("SELECT id, lead_id, to_addr FROM sends WHERE delivery='unknown' AND smtp_status='accepted'").fetchall():
        typ, data = box.m.search(None, "X-GM-RAW", f'"{BOUNCE_FROM} {r["to_addr"]}"')
        if data and data[0] and data[0].split():
            con.execute("UPDATE sends SET delivery='bounced', delivery_detail='戻ってきた（mailer-daemon）' WHERE id=?", (r["id"],))
            con.execute("INSERT OR IGNORE INTO opt_outs(key, reason) VALUES (?, ?)", ("email:" + r["to_addr"], "届かない（bounce）"))
            db.log(con, r["lead_id"], "bounced", "")
            n += 1
    con.commit()
    return n
