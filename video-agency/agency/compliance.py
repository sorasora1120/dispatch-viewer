"""Compliance Agent（日本のメール。特定電子メール法）。
送っていいのは、ぜんぶ満たす時だけ：
  - お店が営業のために自分で公表しているアドレス（法第3条の例外）で、公表しているページに「広告メールお断り」などがない
    → Overture に入っていただけでは送らない。お店のサイトでそのアドレスが見つかり、断りの文がない時だけ published_verified
  - 配信停止していない・前に送っていない・同じアドレスに2回送らない
  - 送信者の名前・住所・連絡先がそろっている（法第4条の表示）
  - 1日の上限以内・送信エラーが続いていない
わからない時は送らない。"""
import json
import re

REFUSE = re.compile(r"(広告|営業|勧誘|宣伝|セールス)[^。\n]{0,20}(メール|ご連絡|お問い合わせ)?[^。\n]{0,10}(お断り|ご遠慮|拒否|禁止|送らないで)|"
                    r"営業目的[^。\n]{0,20}(お断り|ご遠慮|禁止)|no (solicitation|sales)", re.I)
CONTACT_PATHS = ["", "contact", "contact/", "company", "about", "access", "inquiry", "otoiawase"]


LINK_WORDS = re.compile(r"(contact|inquiry|otoiawase|toiawase|company|about|access|info|shop|お問い?合わ?せ|会社概要|店舗|アクセス|ご予約|連絡)", re.I)


def _norm(html):
    """info[at]shop.jp・info＠shop.jp・info (at) shop.jp のような書き方も @ にそろえる。"""
    h = (html or "").lower().replace("＠", "@").replace("&#64;", "@").replace("%40", "@")
    return re.sub(r"\s*[\[(（]\s*at\s*[\])）]\s*", "@", h)


def check_page(html, email):
    """そのページにアドレスがあり、断りの文がないか。(found, refused)"""
    text = re.sub(r"<[^>]+>", " ", html or "")
    found = email.lower() in _norm(html)
    return found, bool(REFUSE.search(text))


def inner_links(html, base):
    """トップページから、問い合わせ・会社概要などのページへのリンク（同じサイトの中だけ・4つまで）。"""
    from urllib.parse import urljoin, urlparse
    host, out = urlparse(base).netloc, []
    for href, label in re.findall(r"<a[^>]+href=[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", html or "", re.I | re.S):
        url = urljoin(base + "/", href)
        if urlparse(url).netloc == host and LINK_WORDS.search(href + " " + re.sub(r"<[^>]+>", "", label)) and url not in out:
            out.append(url)
    return out[:4]


def verify_published(lead, fetch):
    """お店のサイトを見て確かめる。fetch(url)->html（失敗は None）。戻り値 (status, source)。"""
    email, site = lead.get("contact_email"), (lead.get("website") or "").rstrip("/")
    if re.search(r"facebook|instagram|tiktok|youtube|twitter|x\.com|line\.me|linktr|lit\.link|hotpepper|tabelog|retty", site):
        return "unverified", "サイトが SNS・予約サイトなので確かめられない"
    if not email or not site.startswith("http"):
        return "unverified", "サイトがないので確かめられない"
    from urllib.parse import urlparse
    u = urlparse(site)
    root = f"{u.scheme}://{u.netloc}"
    urls = [site] + ([root] if root != site else []) + [f"{root}/{p}" for p in CONTACT_PATHS if p]
    refused_any, seen, i = False, set(), 0
    while i < len(urls) and i < 16:
        url = urls[i]; i += 1
        if url in seen:
            continue
        seen.add(url)
        html = fetch(url)
        if html and url in (site, root):
            urls[i:i] = [x for x in inner_links(html, url) if x not in seen]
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
    from . import exclude  # 送る直前にもう一度（前に調べたお店にも効くように）
    why = exclude.reason(lead["company_name"], lead["website"])
    if why:
        return False, "営業先にしない：" + why.split("（")[0]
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
    try:
        from .messages_ja import MSG_VERSION  # 2026-12-14〜 v4（短い文）だけ。前の長い v3 は送らない
        v3 = int((json.loads(lead["generated_message"]) or {}).get("version") or 0) >= MSG_VERSION
    except Exception:
        v3 = False
    if not v3:  # 2026-12-14〜 個別の文（レビュー済み）だけ送る
        return False, "個別の文がまだ（レビュー前）"
    from .profile import phrase_ok  # 送る直前にも引用を確かめる（前に作った文でも、あとで足した決まりで止める）
    ph = ((json.loads(lead["generated_message"]) or {}).get("facts") or {}).get("phrase") or ""
    if not ph or not phrase_ok(ph):
        return False, "引用に連絡先・住所などが入っている"
    gm = json.loads(lead["generated_message"]) or {}
    qa = gm.get("qa") or {}
    if qa.get("verdict") != "pass":  # 2026-12-15〜 品質判定が pass のものだけ
        return False, "品質判定が合格でない（" + (qa.get("verdict") or "未判定") + "）"
    from . import quality
    dec = quality.human_decisions().get(gm.get("review_id") or quality.review_id(lead))
    if not dec or dec[0] != "ok":  # 人の最終確認（human_review.txt）で ok のものだけ
        return False, "人の最終確認がまだ" if not dec else "人の確認で NG"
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


# ---- カナダ（CASL。2026-12-21〜 Windsor のお店）----
# 送っていいのは、ぜんぶ満たす時だけ：
#   - お店が自分で公開したアドレス（source_ca.py：出どころが Meta＝お店の Facebook ページの連絡先などで、電話番号でお店と結びついたもの）
#     → 仕事用に目立つ形で公開され、内容がその仕事に関係する時の「みなし同意」（CASL s.10(9)(b)）。内容はお店の動画の話だけ
#   - 配信停止していない・同じアドレスに送ったことがない・名前・住所・メールと配信停止の方法が入る（s.6(2)）
#   - CA_SEND=1（日本とは別のスイッチ）・カナダの1日の上限以内


def footer_en(cfg):
    """CASL の表示（送信者の名前・郵便の住所・連絡先・配信停止の方法。停止は60日以上受け付け、すぐ止める）。"""
    return ("\n\n--\n"
            f"Sent by {cfg['SENDER_NAME']}\n"
            f"Mailing address: {cfg['SENDER_ADDRESS']}\n"
            f"Email: {cfg['SENDER_EMAIL']}\n"
            "Don't want emails like this? Reply \"unsubscribe\" and I'll never email you again.")


def can_send_ca(con, lead, cfg, sent_today, cap):
    if not sender_ok(cfg):
        return False, "送信者の名前・住所・メールが設定されていない"
    if lead["country"] != "CA" or not lead["contact_email"]:
        return False, "カナダのメールの相手ではない"
    if lead["contact_permission_status"] != "published_ca":
        return False, "公開されたアドレスか確かめられていない"
    if lead["opt_out_status"]:
        return False, "配信停止"
    if con.execute("SELECT 1 FROM opt_outs WHERE key IN (?, ?)", (lead["dedup_key"], "email:" + lead["contact_email"])).fetchone():
        return False, "配信停止リスト"
    if con.execute("SELECT 1 FROM leads l JOIN events e ON e.lead_id = l.id WHERE e.kind = 'sent' AND l.contact_email = ?",
                   (lead["contact_email"],)).fetchone():
        return False, "このアドレスには送ったことがある"
    gm = json.loads(lead["generated_message"] or "{}")
    if not gm.get("email") or not gm.get("subject"):
        return False, "文がない"
    if sent_today >= cap:
        return False, "今日の上限"
    return True, ""
