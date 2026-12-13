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
        "contact_email": "",  # Overture にメールはない。勝手に探して集めない
        "country": "CA",
        "language": "en",
        "lead_source": "overture_maps (shops.html)",
        "platform": "facebook" if any("facebook" in u for u in social) else ("instagram" if any("instagram" in u for u in social) else ""),
        "phone": x.get("p", ""),
        "town": x.get("t", ""),
        "raw": json.dumps(x, ensure_ascii=False),
    }
