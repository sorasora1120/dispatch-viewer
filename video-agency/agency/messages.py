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
    "Clothing": ["outfit try-on clips", "new arrival reels"],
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

JA = {
    "open": "{name} さま、はじめまして。Windsor で動画編集を勉強している学生のソラです。{town}のお店を見ていてページを見つけました。{hook_ja}のような短い動画は投稿されていますか？それとも写真が多いですか？",
    "offer": "もしよければ、お手元の動画から短い動画を1本無料で編集させてください。練習のためなので費用はかかりません。いかがですか？",
}

# AI っぽい・営業っぽい言い回し（Phase 2 の「不自然なAI文章の検出」）。1つでも入っていたら出さない
AI_PHRASES = [
    "i hope this message finds you well", "i hope this finds you well", "elevate", "leverage", "unlock", "game-changer",
    "game changer", "seamless", "delve", "in today's digital", "boost your", "take your business to the next level",
    "next level", "cutting-edge", "synergy", "skyrocket", "engagement", "dear sir", "dear madam", "to whom it may concern",
    "limited time", "act now", "guaranteed", "100%", "click here", "—",
]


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
        f = dict(name=name, town=town, hook_ja=hook)
        return {"open": JA["open"].format(**f), "offer": JA["offer"], "sms": "", "flags": []}
    f = dict(name=name, town=town, hook=hook)
    parts = [_pick(GREET, key, "g"), _pick(INTRO, key, "i"), _pick(WHY, key, "w"), _pick(ASK, key, "a")]
    opener = " ".join(p.format(**f) for p in parts)
    offer = _pick(OFFER, key, "o").format(**f)
    sms = opener + " " + STOP_SMS
    return {"open": opener, "offer": offer, "sms": sms, "flags": ai_flags(opener) + ai_flags(offer)}
