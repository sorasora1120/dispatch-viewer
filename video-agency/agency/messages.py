"""Message Generation Agent（Phase 2）。
お店ごとの最初のメッセージを作る。送らない（送るのは Sora が手で。自動送信は Phase 3 以降の Compliance が許可した相手だけ）。
fb.html と同じ方針：最初は売り込まない。自然なあいさつ＋その業種の動画の話＋答えやすい質問1つ。
相手が動画や SNS の話に乗ってきたら、2通目で「無料で1本つくる」を出す（OFFER）。
Claude API は使わない（お金がかかるため）。業種ごとの言い回しを、お店ごとに決まった組み合わせで変える。"""
import hashlib, re

# 業種ごとに「そのお店で撮れそうな短い動画」の例。ウソにならないよう「〜とか」くらいの軽い言い方にする
HOOK = {
    "Barber": ["fade transformations", "before and after cuts", "quick fade timelapses"],
    "Hair salon": ["before and after color reveals", "blowout transformations", "quick styling clips"],
    "Nails": ["nail art close-ups", "quick set timelapses", "before and after sets"],
    "Beauty & spa": ["before and after treatments", "relaxing treatment clips", "quick glow-up reels"],
    "Lashes & brows": ["lash reveals", "before and after brows"],
    "Tattoo": ["tattoo timelapses", "fresh ink reveals", "stencil to finished piece clips"],
    "Gym": ["workout clips", "member transformation stories", "quick class highlights"],
    "Martial arts": ["sparring highlights", "class clips", "technique breakdowns"],
    "Dance": ["routine clips", "class highlights"],
    "Yoga & pilates": ["calm flow clips", "class highlights"],
    "Café": ["latte art pours", "drink-making clips", "cozy morning clips"],
    "Bakery": ["fresh-out-of-the-oven clips", "decorating timelapses"],
    "Desserts": ["dessert-making clips", "close-up treat shots"],
    "Pizza": ["dough-to-oven clips", "cheese pull shots"],
    "Burgers": ["grill clips", "burger build shots"],
    "Bar": ["cocktail-making clips", "night vibe clips"],
    "Clothing": ["outfit try-on clips", "new arrival reels"], "Jewelry": ["close-up clips of new pieces"],
    "Flowers & gifts": ["bouquet-making timelapses", "arrangement close-ups"],
    "Pet grooming": ["before and after grooms", "fluffy dog reveals"],
    "Car wash": ["before and after cleans", "foam wash clips"],
    "Auto body": ["before and after repairs"],
    "Renovation": ["before and after projects"],
}
FOOD = ["kitchen clips", "dish close-ups", "behind the counter clips"]
DEFAULT = ["short behind-the-scenes clips", "quick before and after clips"]
FOOD_IND = {"Restaurant", "Breakfast & diner", "Chinese", "Greek", "Indian", "Italian", "Japanese", "Korean", "Middle Eastern", "Thai"}

GREET = ["Hey {name} team!", "Hi {name}!", "Hey there!", "Hi there, {name}!"]
INTRO = [
    "I'm Sora, a student in Windsor learning video editing.",
    "I'm Sora, a student here in Windsor and I've been getting into editing short videos.",
    "My name's Sora, I'm a student in Windsor and I edit short videos as practice.",
]
WHY = [
    "I was looking at local spots on Facebook and yours caught my eye.",
    "I came across your page while looking at {town} businesses.",
    "I found your page while checking out places around {town}.",
]
ASK = [
    "Do you ever post short videos like {hook}, or mostly photos?",
    "Quick question, do you post videos like {hook} at all, or is it mostly photos?",
    "Just curious, have you tried posting {hook}? Or is that too much work lol",
]
OFFER = [
    "If you ever want, I could edit one short video for free from clips you already have (like {hook}). No catch, I just want real practice. Wanna try?",
    "Would you be okay if I made you one free 15-sec reel? You'd just send a few clips from your phone (like {hook}) and I'd edit it. Totally fine if not!",
]
STOP_SMS = "Reply STOP and I won't text again."

# ---- メール（2026-12-21〜 Windsor のお店が公開しているメールに。12/24 に日本に帰るので「Windsor にいる」とは書かない）----
SUBJ_EN = ["Quick question about {name}", "Short videos for {name}?", "Hi from a student who studied in Windsor"]
INTRO_MAIL = [
    "I'm Sora, a student who's been studying in Windsor this year, and I edit short videos for small businesses as practice.",
    "My name's Sora. I've been an exchange student in Windsor this year and I'm getting into editing short videos for local shops.",
]
WHY_MAIL = [
    "I came across {name} while looking at {town} businesses on Facebook.",
    "I found your Facebook page while checking out places around {town}.",
]
CLOSE_MAIL = ["No pressure at all, even a one-line reply would help me a lot.", "Totally fine if you're busy, a quick reply is plenty."]

# ---- 日本語（2026-12-13〜 日本のお店。メールで送る）----
HOOK_JA = {
    "Restaurant": ["料理ができあがるまでの短い動画", "盛り付けのアップの動画", "厨房の裏側の動画"],
    "Café": ["ラテアートを注ぐ動画", "ドリンクを作る手元の動画"], "Bakery": ["焼きたてのパンが出てくる動画"],
    "Desserts": ["スイーツを仕上げる手元の動画"], "Bar": ["カクテルを作る動画", "お店の夜の雰囲気の動画"],
    "Barber": ["カットのビフォーアフター動画"], "Hair salon": ["カラーやカットのビフォーアフター動画", "スタイリングの短い動画"],
    "Nails": ["ネイルを仕上げる手元の動画"], "Lashes & brows": ["まつげ・眉のビフォーアフター動画"],
    "Beauty & spa": ["施術のビフォーアフター動画", "お店の雰囲気が伝わる短い動画"], "Tattoo": ["タトゥーが仕上がるまでのタイムラプス"],
    "Gym": ["トレーニングの短い動画", "会員さんの変化の動画"], "Yoga & pilates": ["レッスンの雰囲気の動画"], "Dance": ["レッスンの振り付け動画"],
    "Martial arts": ["練習の様子の動画"], "Clothing": ["新作の着用動画", "コーディネートの短い動画"], "Jewelry": ["新作を手元で見せる短い動画"],
    "Flowers & gifts": ["花束を作るタイムラプス"], "Pet grooming": ["トリミングのビフォーアフター動画"],
    "Events": ["イベントのハイライト動画"], "Real estate": ["物件の中を歩いて見せる動画"], "Photography": ["撮影の裏側の動画"],
}
SUBJ_JA = ["{name}様　ショート動画のご相談", "{name}様へ　動画編集のご提案（1本無料）", "{name}様　Instagram・TikTok用の短い動画について"]
OPEN_JA = [
    "{name}様\n\nはじめまして。ショート動画の編集をしているソラと申します。カナダに留学中の学生で、日本のお店の動画づくりの経験を積みたいと思っています。\n\n{town}のお店を探していて、{name}様のことを知りました。",
    "{name}様\n\n突然のご連絡失礼します。Instagram や TikTok のショート動画を編集しているソラと申します（カナダに留学中の学生です）。\n\n{town}のお店を調べていて、{name}様を見つけました。",
]
BODY_JA = [
    "{hook}があると、お店の雰囲気がスマホで伝わりやすいと思っています。\n\nもしよければ、お手元のスマホで撮った動画（数本・数十秒で大丈夫です）から、15秒ほどの動画を1本、無料で編集させていただけませんか。練習と実績づくりのためなので、費用はかかりませんし、気に入らなければ使わなくて大丈夫です。",
    "たとえば{hook}を15秒ほどにまとめると、投稿にそのまま使えます。\n\nお試しとして、お手元の動画から1本だけ無料で編集させてください。撮った動画を送っていただくだけで、2〜3日でお返しします。費用はかかりません。",
]
CLOSE_JA = "ご興味があれば、このメールにご返信ください。\n不要でしたら、お手数ですが「不要」とだけご返信いただければ、今後ご連絡はいたしません。"

DM_JA = [
    "はじめまして！カナダに留学中の学生で、ショート動画の編集をしているソラです。{name}さんの投稿を見てメッセージしました。{hook}みたいな短い動画って、投稿されたりしてますか？",
    "こんにちは！ショート動画の編集を勉強しているソラといいます（カナダに留学中の学生です）。{town}のお店を見ていて{name}さんを知りました。{hook}って撮ったりしますか？",
    "はじめまして、ソラです。カナダで留学しながら、Instagram や TikTok の短い動画の編集をしています。{name}さん、{hook}を出したらすごく合いそうだなと思ってメッセージしました。動画の投稿ってされてますか？",
]


def dm_ja(lead):
    """SNS の最初の DM（日本語）。売り込まない：自己紹介＋その業種の動画の例で質問1つ。"""
    key = lead["dedup_key"]
    f = dict(name=short_name(lead["company_name"]), town=lead.get("town") or "近く",
             hook=_pick(HOOK_JA.get(lead.get("industry") or "", ["お店の雰囲気が伝わる短い動画"]), key, "hj"))
    return _pick(DM_JA, key, "dj").format(**f)


# AI っぽい・営業っぽい言い回し（Phase 2 の「不自然なAI文章の検出」）。1つでも入っていたら出さない
AI_PHRASES = [
    "i hope this message finds you well", "i hope this finds you well", "elevate", "leverage", "unlock", "game-changer",
    "game changer", "seamless", "delve", "in today's digital", "boost your", "take your business to the next level",
    "next level", "cutting-edge", "synergy", "skyrocket", "engagement", "dear sir", "dear madam", "to whom it may concern",
    "limited time", "act now", "guaranteed", "100%", "click here", "—",
]


AI_PHRASES_JA = ["いかがでしょうか！", "爆伸び", "必ず", "絶対に", "今だけ", "限定", "先着", "100%", "売上アップ保証", "革新的", "最先端",
                 "シームレス", "包括的", "させていただきますでしょうか", "実績多数", "プロが"]


def ai_flags_ja(text):
    return [p for p in AI_PHRASES_JA if p in text]


def ai_flags(text):
    t = text.lower()
    return [p for p in AI_PHRASES if p in t]


def _pick(options, key, salt):
    h = int(hashlib.sha256(f"{key}|{salt}".encode()).hexdigest(), 16)
    return options[h % len(options)]


def short_name(name):
    """「Joe's Barbershop & Spa Inc.」→「Joe's Barbershop」。長い店名はそのまま入れると不自然なので短くする。"""
    n = re.split(r"\s+[-|–(]\s*|\s+&\s+|,", name)[0].strip()
    n = re.sub(r"\b(inc|ltd|llc|corp)\.?$", "", n, flags=re.I).strip()
    return n if 2 <= len(n) <= 32 else name[:32].strip()


def hooks_for(industry):
    return HOOK.get(industry) or (FOOD if industry in FOOD_IND else DEFAULT)


def generate(lead):
    """lead（dict）から {open, offer, sms, flags} を作る。同じお店にはいつも同じ文（作り直しても変わらない）。"""
    key = lead["dedup_key"]
    town = lead.get("town") or "Windsor"
    name = short_name(lead["company_name"])
    hook = _pick(hooks_for(lead.get("industry") or ""), key, "hook")
    if (lead.get("language") or "en") == "ja":
        f = dict(name=lead["company_name"][:30], town=(lead.get("town") or "近く"), hook=_pick(HOOK_JA.get(lead.get("industry") or "", ["お店の雰囲気が伝わる短い動画"]), key, "hj"))
        subject = _pick(SUBJ_JA, key, "sj").format(**f)
        body = "\n\n".join([_pick(OPEN_JA, key, "oj").format(**f), _pick(BODY_JA, key, "bj").format(**f), CLOSE_JA])
        return {"subject": subject, "email": body, "flags": ai_flags_ja(subject + body)}
    f = dict(name=name, town=town, hook=hook)
    parts = [_pick(GREET, key, "g"), _pick(INTRO, key, "i"), _pick(WHY, key, "w"), _pick(ASK, key, "a")]
    opener = " ".join(p.format(**f) for p in parts)
    offer = _pick(OFFER, key, "o").format(**f)
    sms = opener + " " + STOP_SMS
    subject = _pick(SUBJ_EN, key, "se").format(**f)
    email = "\n\n".join([_pick(GREET, key, "g").format(**f),
                          _pick(INTRO_MAIL, key, "im") + " " + _pick(WHY_MAIL, key, "wm").format(**f),
                          _pick(ASK, key, "a").format(**f).replace(" lol", ""),
                          _pick(CLOSE_MAIL, key, "cm"), "Thanks,\nSora"])
    return {"open": opener, "offer": offer, "sms": sms, "subject": subject, "email": email,
            "flags": ai_flags(opener) + ai_flags(offer) + ai_flags(subject + " " + email)}
