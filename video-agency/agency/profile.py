"""お店のサイトから「本当に書いてあること」だけを拾う（2026-12-14〜。個別の文と、Web／動画のどちらを提案するかに使う）。
推測で書かない：拾えなかった項目は空のまま。文に入れるのはサイトの言葉そのもの（短く）と、機械で確かめられた事実だけ。"""
import html as H
import re

GENERIC = re.compile(r"^(トップ|トップページ|ホーム|home|top|index|公式サイト|公式ホームページ|オフィシャルサイト|official site|ホームページ|"
                     r"welcome|ようこそ|お知らせ|news|menu|メニュー|access|アクセス|contact|お問い合わせ|会社概要)$", re.I)
SPLIT = re.compile(r"\s*[|｜/／\-–—:：・。！!？?]\s*|\s{2,}")


def _text(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", H.unescape(s)).strip()


def _meta(html, name):
    m = re.search(r'<meta[^>]+(?:name|property)=["\']%s["\'][^>]*content=["\']([^"\']+)' % re.escape(name), html, re.I) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:name|property)=["\']%s["\']' % re.escape(name), html, re.I)
    return _text(m.group(1)) if m else ""


BAD_PHRASE = re.compile(r"[@＠]|https?://|www\.|\d{2,4}[-‐ー−]\d{2,4}[-‐ー−]\d{3,4}|営業時間|定休|受付時間|TEL|Tel|電話|FAX|〒|\d{1,2}[:：]\d{2}|当院|当クリニック|診療|治療|\b[\w-]+\.(?:com|jp|net|org|co|io|tokyo|shop|info|biz)\b|[都道府県][^\s、。]{0,6}[区市町村郡]|[区市町村][^\s、。]{0,8}\d|丁目|番地|\d+番\d+号", re.I)  # 住所
PAIRS = ["（）", "()", "「」", "『』", "【】", "[]", "〈〉", "《》"]


def phrase_ok(p):
    """引用してよい言葉か（連絡先・時間・医療・かっこの片方だけ、は×）。review でも同じものを使う。"""
    if BAD_PHRASE.search(p or ""):
        return False
    return all((p or "").count(a) == (p or "").count(b) for a, b in PAIRS)


def _clean_phrase(s, shop):
    """サイトの言葉から、文に入れられる短い1フレーズ（店名と決まり文句を除く）。"""
    shop_k = re.sub(r"\s", "", shop or "").lower()
    best = ""
    for part in SPLIT.split(s or ""):
        p = part.strip(" 　「」『』【】[]()（）!！。、,")
        k = re.sub(r"\s", "", p).lower()
        if not (6 <= len(p) <= 36) or GENERIC.match(p) or (shop_k and (k in shop_k or shop_k in k)):
            continue
        if re.search(r"(株式会社|有限会社|Copyright|All rights|cookie|javascript|ログイン|カート)", p, re.I):
            continue
        if not re.search(r"[ぁ-んァ-ン一-龥]", p):  # 日本語のお店に日本語で書くので、日本語のフレーズだけ
            continue
        if not phrase_ok(p):  # アドレス・電話・営業時間・片方だけのかっこは引用しない（12/14 のチェックで見つかった）
            continue
        if len(p) > len(best):
            best = p
    return best


def extract(html, url, shop=""):
    """url はリダイレクトのあとの本当の URL を渡す（https かどうかはそれで決める）。"""
    raw = html or ""
    h = re.sub(r"<script\b.*?</script>|<style\b.*?</style>|<!--.*?-->", " ", raw, flags=re.I | re.S)  # 中のコードやコメントは見ない
    title = _text((re.search(r"<title[^>]*>(.*?)</title>", h, re.I | re.S) or [None, ""])[1])
    desc = _meta(h, "description") or _meta(h, "og:description")
    heads = [_text(x) for x in re.findall(r"<h[12][^>]*>(.*?)</h[12]>", h, re.I | re.S)][:6]
    foot = (re.findall(r"<footer\b.*?</footer>", h, re.I | re.S) or [h[-3000:]])[-1]  # 年はいちばん下だけ
    years = [int(y) for y in re.findall(r"(?:©|&copy;|copyright)\s*(?:\d{4}\s*[-–]\s*)?(\d{4})", foot, re.I) if 1995 <= int(y) <= 2030]
    phrase, phrase_src = "", ""
    for src in [desc] + heads + [title]:
        phrase = _clean_phrase(src, shop)
        if phrase:
            phrase_src = src
            break
    p = {
        "url": url, "title": title[:80], "desc": desc[:160], "phrase": phrase, "phrase_src": phrase_src[:600],
        "mobile": bool(re.search(r'<meta[^>]+name=["\']?viewport', raw, re.I)),
        "https": (url or "").startswith("https://"),
        "year": max(years) if years else None,
        "instagram": bool(re.search(r"instagram\.com/", h, re.I)),
        "tiktok": bool(re.search(r"tiktok\.com/", h, re.I)),
        "youtube": bool(re.search(r"youtube\.com/|youtu\.be/", h, re.I)),
        "video_on_site": bool(re.search(r"<video|youtube\.com/embed|player\.vimeo", h, re.I)),
        "reserve": bool(re.search(r"(予約|reserve|reservation|booking)", h, re.I)),
        "english": bool(re.search(r'(hreflang=["\']en|/en/|lang=["\']en|English)', raw)),
    }
    return p


def web_points(p):
    """サイトについて、機械で確かめられた改善点だけ（文に入れる言い方）。"""
    out = []
    if p.get("unsure_tech"):
        pass
    elif p.get("url") and not p.get("mobile"):
        out.append("スマホ用の表示の設定が入っていないようで、スマホだと文字が小さく見えるかもしれません")
    if p.get("url") and not p.get("https") and not p.get("unsure_tech"):
        out.append("https になっていないので、ブラウザによっては「保護されていない通信」と出てしまいます")
    if p.get("year") and p["year"] <= 2021:
        out.append(f"サイトのいちばん下の年が{p['year']}年のままでした")
    return out


def video_points(p, industry=""):
    """動画を提案する理由（確かめられたことだけ）。Instagram のリンクがサイトにある＝リールを出す場所がある。"""
    out = []
    if p.get("instagram") and not p.get("video_on_site"):
        out.append("Instagram もされているようなので、リールにそのまま使える縦の動画ならお手伝いできるかもしれません")
    elif p.get("tiktok") or p.get("youtube"):
        out.append("TikTok や YouTube もされているようなので、編集だけでもお手伝いできるかもしれません")
    return out
