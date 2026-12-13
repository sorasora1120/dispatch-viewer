"""Compliance Agent（日本のメール。特定電子メール法）。
送っていいのは、ぜんぶ満たす時だけ：
  - お店が営業のために自分で公表しているアドレス（法第3条の例外）で、公表しているページに「広告メールお断り」などがない
    → Overture に入っていただけでは送らない。お店のサイトでそのアドレスが見つかり、断りの文がない時だけ published_verified
  - 配信停止していない・前に送っていない・同じアドレスに2回送らない
  - 送信者の名前・住所・連絡先がそろっている（法第4条の表示）
  - 1日の上限以内・送信エラーが続いていない
わからない時は送らない。"""
import re

REFUSE = re.compile(r"(広告|営業|勧誘|宣伝|セールス)[^。\n]{0,20}(メール|ご連絡|お問い合わせ)?[^。\n]{0,10}(お断り|ご遠慮|拒否|禁止|送らないで)|"
                    r"営業目的[^。\n]{0,20}(お断り|ご遠慮|禁止)|no (solicitation|sales)", re.I)
CONTACT_PATHS = ["", "contact", "contact/", "company", "about", "access", "inquiry", "otoiawase"]


def check_page(html, email):
    """そのページにアドレスがあり、断りの文がないか。(found, refused)"""
    text = re.sub(r"<[^>]+>", " ", html or "")
    found = email.lower() in (html or "").lower()
    return found, bool(REFUSE.search(text))


def verify_published(lead, fetch):
    """お店のサイトを見て確かめる。fetch(url)->html（失敗は None）。戻り値 (status, source)。"""
    email, site = lead.get("contact_email"), (lead.get("website") or "").rstrip("/")
    if re.search(r"facebook|instagram|tiktok|youtube|twitter|x\.com|line\.me|linktr|lit\.link|hotpepper|tabelog|retty", site):
        return "unverified", "サイトが SNS・予約サイトなので確かめられない"
    if not email or not site.startswith("http"):
        return "unverified", "サイトがないので確かめられない"
    refused_any = False
    for path in CONTACT_PATHS:
        url = f"{site}/{path}" if path else site
        html = fetch(url)
        if not html:
            continue
        found, refused = check_page(html, email)
        refused_any |= refused
        if refused:
            return "refused", f"{url} に広告メールお断りの文"
        if found:
            return "published_verified", url
    return ("refused", "断りの文あり") if refused_any else ("unverified", "サイトにアドレスが見つからない")


def sender_ok(cfg):
    return all((cfg.get(k) or "").strip() for k in ("SENDER_NAME", "SENDER_ADDRESS", "SENDER_EMAIL"))


def can_send(con, lead, cfg, sent_today, cap):
    if not sender_ok(cfg):
        return False, "送信者の名前・住所・メールが設定されていない"
    if lead["country"] != "JP" or not lead["contact_email"]:
        return False, "日本のメールの相手ではない"
    if lead["opt_out_status"]:
        return False, "配信停止"
    if con.execute("SELECT 1 FROM opt_outs WHERE key IN (?, ?)", (lead["dedup_key"], "email:" + lead["contact_email"])).fetchone():
        return False, "配信停止リスト"
    if lead["contact_permission_status"] != "published_verified":
        return False, f"送信許可が確かめられていない（{lead['contact_permission_status']}）"
    if con.execute("SELECT 1 FROM leads l JOIN events e ON e.lead_id = l.id WHERE e.kind = 'sent' AND l.contact_email = ?",
                   (lead["contact_email"],)).fetchone():
        return False, "このアドレスには送ったことがある"
    if not lead["generated_message"]:
        return False, "文がない"
    if sent_today >= cap:
        return False, "今日の上限"
    return True, ""


def footer(cfg):
    """特定電子メール法 第4条の表示。"""
    return ("\n\n――――――――――\n"
            f"送信者：{cfg['SENDER_NAME']}\n"
            f"住所：{cfg['SENDER_ADDRESS']}\n"
            f"連絡先：{cfg['SENDER_EMAIL']}\n"
            "今後このようなメールが不要な場合は、このメールに「不要」とご返信ください。以後お送りしません。")
