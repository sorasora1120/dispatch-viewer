"""メールごとの品質判定（2026-12-15 Sora「実際のお店に合った提案か」）。お金のかかる AI は使わず、決まりで判定する。
判定は3つ：pass（送ってよい・ただし人の最終確認が要る）／check（要確認：人が見るまで送らない）／fail（送らない・差し戻し）。
理由は必ず残す。人の最終確認は video-agency/human_review.txt（「review_id ok|ng メモ」を1行ずつ）。"""
import hashlib
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUMAN_FILE = os.path.join(HERE, "human_review.txt")

# 営業先にしない業種（夜のお店・医療・アダルトなど）。名前・サイトのタイトル・説明・引用元の文から探す
NG_WORDS = re.compile(r"ホスト|キャバ|ガールズバー|ラウンジ|風俗|ソープ|デリヘル|メンズエステ|パチンコ|スロット|アダルト|出会い|"
                      r"クリニック|医院|歯科|病院|整形|医療|薬局|当院|診療", re.I)
# お店単体ではなく会社・グループのサイト（だれに送っているのか分かりにくい）
COMPANY_WORDS = re.compile(r"グループ|GROUP|ホールディングス|株式会社|会社概要|企業情報|コーポレート|corporate|事業内容", re.I)
# 業種ごとに、サイトの文に出てくるはずの言葉（1つもなければ「業種を確かめられない」＝要確認）
INDUSTRY_WORDS = {
    "Restaurant": r"料理|食|レストラン|ランチ|ディナー|居酒屋|焼|鍋|寿司|ラーメン|そば|うどん|定食|restaurant|dining|menu|メニュー",
    "Café": r"カフェ|喫茶|コーヒー|珈琲|ドリンク|cafe|café|coffee",
    "Bakery": r"パン|ベーカリー|bakery|bread|焼きたて",
    "Desserts": r"菓子|スイーツ|ケーキ|和菓子|洋菓子|パティスリー|あんこ|sweets|cake|dessert",
    "Bar": r"バー|bar|酒|カクテル|ワイン|ビール|cocktail",
    "Barber": r"理容|バーバー|barber|カット|床屋",
    "Hair salon": r"美容室|美容院|ヘア|hair|サロン|カット|カラー|パーマ|髪",
    "Nails": r"ネイル|nail",
    "Lashes & brows": r"まつ|眉|アイラッシュ|lash|brow",
    "Beauty & spa": r"エステ|スパ|美容|サロン|フェイシャル|ボディ|spa|beauty|ケア",
    "Tattoo": r"タトゥー|刺青|tattoo",
    "Gym": r"ジム|トレーニング|フィットネス|パーソナル|筋|ボクシング|キック|格闘|gym|fitness|training|ストレッチ",
    "Yoga & pilates": r"ヨガ|ヨーガ|ピラティス|yoga|pilates|レッスン|クラス",
    "Dance": r"ダンス|dance|バレエ|タンゴ|ヒップホップ|ジャズ|振付|レッスン",
    "Martial arts": r"空手|柔道|剣道|合気道|道場|武道|格闘|ボクシング|キック|柔術|martial",
    "Clothing": r"服|古着|アパレル|セレクト|ファッション|ウェア|wear|clothing|vintage|ヴィンテージ|ブランド|コーディネート",
    "Jewelry": r"指輪|リング|ジュエリー|アクセサリー|ネックレス|jewel|ring",
    "Flowers & gifts": r"花|フラワー|ブーケ|ギフト|flower|gift",
    "Pet grooming": r"トリミング|ペット|犬|猫|grooming|pet",
    "Events": r"イベント|パーティ|会場|スタジオ|event|party",
    "Photography": r"写真|撮影|フォト|photo|スタジオ",
}


def review_id(lead):
    """人の最終確認に使う短い ID（店名もアドレスも出さない）。"""
    return hashlib.sha1((lead["dedup_key"] or "").encode()).hexdigest()[:10]


def industry_fit(lead, prof):
    """('ok'|'check'|'ng', 理由)。"""
    text = " ".join([lead.get("company_name") or "", (prof or {}).get("title") or "", (prof or {}).get("desc") or "",
                     (prof or {}).get("phrase_src") or ""])
    m = NG_WORDS.search(text)
    if m:
        return "ng", f"営業先にしない業種の言葉（{m.group(0)}）"
    ind = lead.get("industry") or ""
    pat = INDUSTRY_WORDS.get(ind)
    if not pat:
        return "check", f"業種「{ind or 'なし'}」の確かめ方がない"
    if not re.search(pat, text, re.I):
        return "check", f"サイトの文から業種（{ind}）を確かめられない"
    m = COMPANY_WORDS.search(text)
    if m:
        return "check", f"会社・グループのサイトかもしれない（{m.group(0)}）"
    return "ok", f"業種（{ind}）とサイトの文が合う"


def scope_ok(msg):
    """無料で作る範囲が書いてあるか：数（1本／1ページ・1枚）・無料・断ってよいこと。"""
    body = msg.get("email") or ""
    unit = "1本" in body if msg.get("service") == "video" else ("1ページ" in body or "1枚" in body)
    out = re.search(r"合わなければ|気に入らなければ|いらなければ|見てから|使わなくて", body)
    return bool(unit and "無料" in body and out)


def grade(msg, lead, prof, page_text=None):
    """{'verdict': 'pass'|'check'|'fail', 'reasons': [...], 'checks': {...}}。
    page_text があれば、引用がそのページに本当にあるかも見る（va-verify で使う）。"""
    from .profile import phrase_ok
    from .review import CLAIMS
    reasons, checks = [], {}
    fit, why = industry_fit(lead, prof)
    checks["industry"] = f"{fit}：{why}"
    ph = (msg.get("facts") or {}).get("phrase") or ""
    src = (prof or {}).get("phrase_src") or ""
    checks["quote_in_source"] = bool(ph) and ph in src
    checks["quote_safe"] = phrase_ok(ph)
    checks["scope"] = scope_ok(msg)
    body = msg.get("email") or ""
    checks["honest"] = ("実績" in body and "ほとんど" in body) and not CLAIMS.search(body.replace(ph, ""))
    if page_text is not None:
        norm = lambda t: re.sub(r"\s+", "", t or "")
        checks["quote_on_page"] = norm(ph) in norm(page_text)
    if fit == "ng":
        reasons.append(why)
    if not checks["quote_in_source"]:
        reasons.append("引用が保存した原文にない")
    if not checks["quote_safe"]:
        reasons.append("引用が決まりに合わない（連絡先・案内の文など）")
    if not checks["scope"]:
        reasons.append("無料で作る範囲（数・断ってよいこと）がはっきりしない")
    if not checks["honest"]:
        reasons.append("実績が少ないことが書かれていない／数字の実績がある")
    if page_text is not None and not checks["quote_on_page"]:
        reasons.append("引用が今のページに見つからない")
    if reasons:
        return {"verdict": "fail", "reasons": reasons, "checks": checks}
    if fit == "check":
        return {"verdict": "check", "reasons": [why], "checks": checks}
    return {"verdict": "pass", "reasons": ["決まりのチェックはすべて通った（送る前に人の確認が要る）"], "checks": checks}


def human_decisions(path=None):
    """human_review.txt を読む：{review_id: ('ok'|'ng', メモ)}。ファイルがなければ空（＝だれも確認していない）。"""
    out = {}
    try:
        for line in open(path or HUMAN_FILE, encoding="utf-8"):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split(None, 2)
            if len(parts) >= 2 and parts[1].lower() in ("ok", "ng"):
                out[parts[0]] = (parts[1].lower(), parts[2] if len(parts) > 2 else "")
    except FileNotFoundError:
        pass
    return out


def page_text(html_src):
    """ページの見える文と、説明文（meta description・og:description・title）を合わせる。
    引用は説明文から取ることがあるので、タグを消すだけだと照合できない（12/15 va-verify で8通が誤って不合格）。"""
    import html as _h
    h = html_src or ""
    metas = re.findall(r'<meta[^>]+(?:name|property)=["\']?(?:description|og:description|og:title)["\']?[^>]*>', h, re.I)
    extra = [(re.search(r'content=["\']([^"\']*)', m, re.I) or [None, ""])[1] for m in metas]
    body = re.sub(r"<script\b.*?</script>|<style\b.*?</style>|<[^>]+>", " ", h, flags=re.S | re.I)
    return _h.unescape(" ".join(extra + [body]))
