"""顧客優先度（100点）。仕様書 6 の5項目。
SNS の中身はまだ見ていない（Meta API は Phase 4）ので、頻度と改善余地は「業種・リンク」からの推定。推定だと detail に書く。"""
import json

# 業種ごと：(改善余地 0-25, 継続的な動画需要 0-20)。見た目で売る・新しいものが毎週出る業種ほど高い
INDUSTRY = {
    "Restaurant": (20, 18), "Café": (22, 18), "Bakery": (22, 18), "Desserts": (22, 18), "Pizza": (18, 16),
    "Breakfast & diner": (18, 16), "Bar": (20, 18), "Burgers": (18, 16), "Chinese": (17, 15), "Greek": (17, 15), "Indian": (17, 15), "Italian": (18, 15),
    "Japanese": (18, 15), "Korean": (18, 15), "Middle Eastern": (17, 15), "Thai": (17, 15),
    "Hair salon": (23, 19), "Barber": (23, 19), "Nails": (23, 19), "Beauty & spa": (22, 18), "Lashes & brows": (23, 19),
    "Tattoo": (24, 19), "Gym": (22, 20), "Martial arts": (22, 19), "Massage": (16, 12), "Dance": (22, 19), "Yoga & pilates": (21, 18),
    "Clothing": (21, 19), "Jewelry": (20, 18), "Flowers & gifts": (20, 16), "Pet grooming": (22, 17), "Music": (18, 15), "Pet store": (17, 14),
    "Car wash": (17, 12), "Auto body": (15, 10), "Renovation": (17, 12), "Landscaping": (15, 10),
}
DEFAULT = (12, 10)
INDUSTRY.update({"Events": (20, 15), "Real estate": (18, 14), "Photography": (14, 12)})
LOW = {"Plumbing", "Electrical", "Cleaning", "Dry cleaning", "Printing", "Tires", "Grocery", "Alterations", "Books"}


def score(lead):
    raw = json.loads(lead.get("raw") or "{}")
    links = (lead.get("social_media_url") or "").lower()
    ind = lead.get("industry") or ""
    room, cont = (8, 6) if ind in LOW else INDUSTRY.get(ind, DEFAULT)

    # 動画投稿の頻度（20）：見ていないので、動画が置ける場所があるかで推定
    freq = 0
    if "youtube" in links or "tiktok" in links: freq = 14
    elif "instagram" in links: freq = 10
    elif "facebook" in links: freq = 6

    # 事業の活動状況（20）：データの更新月＋データの確かさ
    pu = raw.get("pu") or ""
    act = 14 if pu >= "2026-06" else 10 if pu >= "2025-01" else 4 if pu else 6
    act += round(6 * float(raw.get("k") or 0))

    # 連絡先の適切性・確認状況（15）：お店の公式な窓口（SNSページ・確かめた番号）があるか
    pq = raw.get("pq") or ""
    if "tiktok" in links or "youtube" in links: freq = max(freq, 14)
    contact = (6 if lead.get("platform") else 0) + (5 if pq == "ok" else 3 if pq in ("one", "yp") else 0) + (4 if lead.get("contact_email") else 0)

    parts = {"frequency": freq, "improvement": room, "activity": min(act, 20), "ongoing_need": cont, "contact": min(contact, 15)}
    detail = dict(parts, estimated=["frequency", "improvement", "ongoing_need"], note="SNSの中身は未確認（業種とリンクから推定）")
    return sum(parts.values()), detail


def need_label(total):
    return "high" if total >= 70 else "medium" if total >= 50 else "low"


# ---- Web と動画で別々の適合度（2026-12-14〜、理由を必ず残す）----
SNS_ONLY = ("instagram", "facebook", "tiktok", "twitter", "x.com", "line.me", "lin.ee", "linktr", "lit.link", "ameblo", "amebaownd",
            "hotpepper", "tabelog", "retty", "gnavi", "beauty-park", "owst", "hitosara", "favy", "tablecheck")
VISUAL = {"Café", "Bakery", "Desserts", "Bar", "Restaurant", "Hair salon", "Barber", "Nails", "Beauty & spa", "Lashes & brows",
          "Tattoo", "Gym", "Martial arts", "Dance", "Yoga & pilates", "Clothing", "Jewelry", "Flowers & gifts", "Pet grooming"}


def fit(lead):
    """{"video": (点 0-100, [理由]), "web": (点, [理由])}。外す決まり（exclude）は先に当ててある前提。"""
    links = (lead.get("social_media_url") or "").lower()
    site = (lead.get("website") or "").lower()
    ind = lead.get("industry") or ""
    v, vr, w, wr = 0, [], 0, []
    if ind in VISUAL:
        v += 40; vr.append(f"見た目で選ばれる業種（{ind}）")
    elif ind in LOW:
        vr.append(f"動画で売りにくい業種（{ind}）")
    else:
        v += 20; vr.append(f"業種は中くらい（{ind or '不明'}）")
    if "tiktok" in links or "youtube" in links:
        v += 30; vr.append("TikTok・YouTube がある（動画を出す場所がある）")
    elif "instagram" in links:
        v += 25; vr.append("Instagram がある（リールを出せる）")
    else:
        vr.append("動画を出す SNS が見つからない")
    if lead.get("contact_email"):
        v += 15; w += 15; vr.append("公開のメールあり"); wr.append("公開のメールあり")
    own_site = site.startswith("http") and not any(s in site for s in SNS_ONLY)
    if not site:
        w += 60; wr.append("サイトが見つからない")
    elif not own_site:
        w += 50; wr.append("サイトが SNS・予約サイトだけ")
    else:
        w += 10; wr.append("自分のサイトがある（作り直しの提案だけ）")
    if ind in VISUAL:
        w += 15; wr.append("写真で見せる業種")
    if links:
        v += 15; vr.append("SNS のリンクがある（今のお店の様子が見られる）")
    return {"video": (min(v, 100), vr), "web": (min(w, 100), wr)}
