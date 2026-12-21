"""営業候補の取り込み。今は shops.html のデータ（Overture Maps のオープンデータ・Windsor の自分のサイトがない個人のお店）。"""
import json, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CATMAP = json.load(open(os.path.join(ROOT, "tools", "call_catmap.json"), encoding="utf-8"))["cmap"]


def norm_name(s):
    s = s.lower().replace("&", "and")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\b(the|inc|ltd|llc|co)\b", " ", s)
    return " ".join(s.split())


def dedup_key(name, phone="", town=""):
    """同じお店を2回入れないための鍵：電話番号があれば番号、なければ名前＋町。"""
    digits = re.sub(r"\D", "", phone or "")[-10:]
    return "tel:" + digits if len(digits) == 10 else "name:" + norm_name(name) + "|" + (town or "").lower()


def load_shops(path=None):
    path = path or os.path.join(ROOT, "shops.html")
    s = open(path, encoding="utf-8").read()
    a = s.index("/*DATA*/") + 8
    return json.loads(s[a:s.index("/*END*/", a)])


def shop_to_lead(x):
    links = x.get("s", [])
    social = [u for u in links if re.search(r"facebook|instagram|tiktok|youtube|twitter|x\.com", u)]
    return {
        "dedup_key": dedup_key(x["n"], x.get("p", ""), x.get("t", "")),
        "company_name": x["n"],
        "industry": CATMAP.get(x["c"], x["c"]),
        "website": "",  # 自分のサイトがないお店だけのデータ
        "social_media_url": " ".join(social),
        "contact_email": "",  # メールは ca_to_lead（お店が自分で公開したものだけ）
        "country": "CA",
        "language": "en",
        "lead_source": "overture_maps (shops.html)",
        "platform": "facebook" if any("facebook" in u for u in social) else ("instagram" if any("instagram" in u for u in social) else ""),
        "phone": x.get("p", ""),
        "town": x.get("t", ""),
        "raw": json.dumps(x, ensure_ascii=False),
    }


def ca_to_lead(x):
    """Windsor のお店＋お店が Facebook ページなどで公開しているメール（source_ca.py が付けた em）。"""
    lead = shop_to_lead(x)
    lead.update(contact_email=x["em"], contact_permission_status="published_ca",
                permission_source="Overture Maps（Meta：お店の Facebook ページの連絡先）", lead_source="overture_maps (ca_windsor.json)")
    return lead


def load_ca():
    return json.load(open(os.path.join(ROOT, "video-agency", "data", "ca_windsor.json"), encoding="utf-8"))


# ---- 日本（2026-12-13〜「カナダではなく日本で」）----
JP_IND = [  # Overture の basic_category → 業種（score.INDUSTRY の名前にそろえる）
    ("ramen|sushi|izakaya|restaurant|eatery", "Restaurant"), ("cafe|coffee", "Café"), ("bakery", "Bakery"), ("dessert|ice_cream", "Desserts"),
    ("bar|pub", "Bar"), ("barber", "Barber"), ("hair", "Hair salon"), ("nail", "Nails"), ("lash", "Lashes & brows"), ("tattoo", "Tattoo"),
    ("beauty|esthetic|spa|massage|wellness|personal_care", "Beauty & spa"), ("yoga|pilates", "Yoga & pilates"), ("dance", "Dance"),
    ("martial|boxing", "Martial arts"), ("fitness|gym", "Gym"), ("jewel|accessor", "Jewelry"), ("fashion|apparel|clothing|boutique|vintage", "Clothing"),
    ("florist|flower|gift", "Flowers & gifts"), ("pet", "Pet grooming"), ("event|wedding|party", "Events"),
    ("real_estate", "Real estate"), ("photograph", "Photography"), ("food", "Restaurant"),
]


def jp_industry(cat):
    for pat, name in JP_IND:
        if re.search(pat, cat or ""):
            return name
    return cat or ""


def load_jp(area="shibuya"):
    from .source_jp import drop_chains
    return drop_chains(json.load(open(os.path.join(ROOT, "video-agency", "data", f"jp_{area}.json"), encoding="utf-8")))


def jp_to_lead(x, area="shibuya"):
    social = [u for u in x.get("s", []) if re.search(r"facebook|instagram|tiktok|youtube|twitter|x\.com|line\.me", u)]
    email = next((e.strip().lower() for e in x.get("e", []) if re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", e.strip(), re.I)), "")
    lead = {
        "dedup_key": "jp:" + (email or dedup_key(x["n"], x.get("p", ""), x.get("t", ""))),
        "company_name": x["n"], "industry": jp_industry(x.get("c")), "website": x.get("web", ""),
        "social_media_url": " ".join(social), "contact_email": email, "country": "JP", "language": "ja",
        "lead_source": f"overture_maps jp_{area}", "platform": "email" if email else ("instagram" if any("instagram" in u for u in social) else ""),
        "phone": x.get("p", ""), "town": x.get("t", ""),
        "raw": json.dumps({"k": x.get("k"), "pu": "2026-11", "pq": "", "a": x.get("a", ""), "c": x.get("c")}, ensure_ascii=False),
    }
    if email:  # 特定電子メール法 第3条の例外：営業のために自分で公表したアドレス。どこで公表されていたかを残す
        lead["contact_permission_status"] = "published_address"
        lead["permission_source"] = f"Overture Maps {os.getenv('OVERTURE_RELEASE', '2026-11-18.0')} place {x.get('id', '')}（元はお店自身が登録したページ）"
    return lead


# ---- ほかのセッション・ほかの道具で調べたリストを入れる（2026-12-13〜）----
CSV_COLUMNS = ["company_name", "industry", "country", "language", "website", "email", "email_source_url",
               "instagram", "facebook", "x", "tiktok", "youtube", "line", "contact_form", "phone", "town", "source"]


def csv_to_lead(x):
    """CSV の1行 → lead。メールは email_source_url（お店が自分で載せていたページ）があっても、送る前に必ずサイトで確かめる。"""
    g = lambda k: (x.get(k) or "").strip()
    social = " ".join(g(k) for k in ("instagram", "facebook", "x", "tiktok", "youtube", "line") if g(k))
    email = g("email").lower()
    country = (g("country") or "JP").upper()
    lead = {
        "dedup_key": ("jp:" if country == "JP" else "") + (email or dedup_key(g("company_name"), g("phone"), g("town"))),
        "company_name": g("company_name"), "industry": g("industry"), "website": g("website"), "social_media_url": social,
        "contact_email": email, "country": country, "language": g("language") or ("ja" if country == "JP" else "en"),
        "lead_source": g("source") or "csv", "platform": "email" if email else ("instagram" if g("instagram") else ""),
        "phone": g("phone"), "town": g("town"),
        "raw": json.dumps({"k": 0.8, "pu": "2026-11", "pq": "", "contact_form": g("contact_form")}, ensure_ascii=False),
    }
    if email and country == "JP":
        lead["contact_permission_status"] = "published_address"
        lead["permission_source"] = g("email_source_url") or "CSV（どこで公表されていたか不明）"
    return lead
