"""日本のお店へのメール v3（2026-12-14〜「AI っぽい・熱意がない」）。
送る人は、カナダに留学中の高校生のソラ本人。ていねいだけど固すぎない、自分の言葉で、短く。
- そのお店のサイトに本当に書いてある言葉（profile.phrase）を1つ入れて、連絡した理由を具体的に
- Web か動画か、合う方だけを提案（両方は言わない）。理由は機械で確かめられたことだけ
- 実績はほとんどないことを正直に。数字・成果・お客さんの声は作らない
- 同じお店にはいつも同じ文。お店ごとに言い回しを変える（_pick）"""
import hashlib

HOOK = {
    "Restaurant": "料理ができあがるところ", "Café": "ドリンクを作る手元", "Bakery": "焼きたてのパンが並ぶところ",
    "Desserts": "スイーツを仕上げる手元", "Bar": "カクテルを作るところ", "Barber": "カットのビフォーアフター",
    "Hair salon": "カットやカラーのビフォーアフター", "Nails": "ネイルを仕上げる手元", "Lashes & brows": "まつげや眉のビフォーアフター",
    "Beauty & spa": "お店の雰囲気", "Tattoo": "デザインが仕上がるまで", "Gym": "トレーニングの様子", "Yoga & pilates": "レッスンの雰囲気",
    "Dance": "レッスンの振り付け", "Martial arts": "練習の様子", "Clothing": "服のコーディネート", "Jewelry": "新作のアクセサリーを手元で見せるところ", "Flowers & gifts": "花束ができるまで",
    "Pet grooming": "トリミングのビフォーアフター", "Events": "イベントの様子", "Photography": "撮影の裏側",
}

# 12/15 人の確認で：カバンのお店に「服のコーディネート」、タンゴ教室に「トレーニングの様子」と書いていた。
# 業種の言葉がサイトの文に出てくる時だけ、その業種の言い方を使う。先に下の細かい決まりを見る。
HOOK_NEED = {
    "Gym": r"トレーニング|ジム|フィットネス|筋|ボクシング|キック|パーソナル|gym|fitness|training",
    "Clothing": r"服|コーデ|アパレル|ファッション|ウェア|古着|wear|clothing",
    "Yoga & pilates": r"ヨガ|ピラティス|yoga|pilates", "Dance": r"ダンス|タンゴ|バレエ|dance",
    "Café": r"ドリンク|コーヒー|珈琲|ラテ|紅茶|coffee|tea|latte",
    "Nails": r"ネイル|nail", "Hair salon": r"美容室|美容院|ヘア|hair|カット|カラー",
}
SUB_HOOK = [
    (r"タンゴ|ダンス|バレエ|dance", "レッスンの雰囲気"), (r"ヨガ|ピラティス|yoga|pilates", "レッスンの雰囲気"),
    (r"時計|ウォッチ|watch|ジュエリー|指輪", "商品を手元で見せるところ"),
    (r"バッグ|財布|キーケース|革小物|レザー|leather", "商品を手元で見せるところ"),
    (r"プリン|ケーキ|スイーツ|パフェ|タルト|ドーナツ", "スイーツを仕上げる手元"),
    (r"ネイル|nail", "ネイルを仕上げる手元"), (r"ヘッドスパ|カラー|カット", "カットやカラーのビフォーアフター"),
]


def pick_hook(industry, text):
    text = text or ""
    need = HOOK_NEED.get(industry)
    if industry in HOOK and (not need or re.search(need, text, re.I)):
        return HOOK[industry]
    for pat, hook in SUB_HOOK:
        if re.search(pat, text, re.I):
            return hook
    return "お店の雰囲気"


import re


def _name(n):
    """あいさつ用の店名：株式会社・有限会社などを外す。長い名前は途中で切らずに区切りまで。"""
    n = re.sub(r"(株式会社|有限会社|合同会社|\(株\)|（株）)\s*", "", n or "").strip() or (n or "")
    if re.search(r"[｜|：:]", n):  # 「キャッチコピー：店名」「店名｜説明」→ いちばん短いかたまり（かっこの中は外す）
        parts = [re.sub(r"[（(].*?[)）]", "", x).strip() for x in re.split(r"[｜|：:]", n)]
        n = min([x for x in parts if len(x) >= 2] or [n], key=len)
    if len(n) > 24:
        n = re.split(r"[ 　|｜/／・\-]", n)[0][:24] or n[:24]
    return n


def _pick(opts, key, salt):
    return opts[int(hashlib.sha256(f"{key}|{salt}".encode()).hexdigest(), 16) % len(opts)]


def choose_service(lead, prof, web_pts, video_pts):
    """('web'|'video'|'', 理由)。確かめられた改善点がある方。両方なら Web の点が2つ以上なら Web、そうでなければ動画。"""
    if len(web_pts) >= 2 or (web_pts and not video_pts):
        return "web", web_pts
    if video_pts:
        return "video", video_pts
    return "", []


# v4（2026-12-14 Sora 承認「短く・自然に・お店にとって何がいいか」、docs/project/email-quality-review.md）：
# 約500文字 → 約250〜330文字。「〜と思い」を重ねない・あやまるのは多くて1回・相手のメリットを1文入れる
MSG_VERSION = 11  # 12/15 3回目：途中で切れた引用・スイーツ。 12/15 2回目：店名の表記・お店に合わない言い方・案内の文の引用。 12/15 品質判定・人の確認・引用元を保存。 12/14 4回目（FAQ・通販・会社のスローガン）。 12/14 3回目の決まり。 12/14 引用の決まり・店名の切り方を足した → 前の文も作り直す
SUBJ = {
    "video": ["{name}さんへ、ショート動画のご相談", "{name}さんへ（高校生からのショート動画のご相談）", "ショート動画のご相談です（{name}さんへ）"],
    "web": ["{name}さんへ、サイトの見本のご相談", "{name}さんのサイトについてのご相談です", "{name}さんへ（高校生からのサイトのご相談）"],
}
OPEN = [
    "{name}さん\n\nはじめまして。カナダに留学中の高校生、ソラです。",
    "{name}さん\n\nはじめまして、ソラといいます。いまカナダに留学している高校生です。",
    "{name}さん\n\nはじめてご連絡します。カナダで勉強している高校生のソラです。",
    "{name}さん\n\n突然のメールですみません。カナダに留学中の高校生、ソラです。",
    "{name}さん\n\nはじめまして。高校生のソラです。いまはカナダに留学しています。",
    "{name}さん\n\nこんにちは。カナダで留学中の高校生、ソラと申します。",
]
WHY = [
    "サイトの「{phrase}」を読んで、連絡しました。{wish}。",
    "{name}さんのサイトで「{phrase}」という言葉を見つけて、メールしています。{wish}。",
    "サイトにあった「{phrase}」という一文が気になって、連絡しました。{wish}。",
    "「{phrase}」。{name}さんのサイトでこの言葉を読んだのが、連絡したきっかけです。{wish}。",
    "{name}さんのサイトを見ていて、「{phrase}」というところが目にとまり、メールしました。{wish}。",
]
WISH = {
    "video": ["{hook}を、短い動画で見てみたいです", "この雰囲気は、縦の短い動画でも伝わりそうです", "{hook}を動画にしたら、もっと伝わりそうです"],
    "web": ["このよさが、スマホのページでももっと伝わったらいいなと思いました", "はじめて見る人にも、この感じがすぐ伝わるページにできそうです",
            "この言葉が、もっと目に入るページにできそうです"],
}
NOTICE = {
    "video": ["{point}。"],
    "web": ["サイトを見ていて気づいたのですが、{point}。", "失礼かもしれませんが、見ていて気づいたことがあります。{point}。"],
}
SELF = [
    "{what}づくりは始めたばかりで、実績はまだほとんどありません。そのぶん1{unit}ずつていねいに作ります。",
    "正直に言うと、{what}を作り始めたばかりで実績はほとんどありません。そのぶん手は抜きません。",
    "{what}を作り始めてまだ日が浅く、実績はほとんどありません。",
    "まだ実績と呼べるものはほとんどありませんが、{what}を1{unit}ずつ作っています。",
    "{what}づくりの経験はまだ少なく、実績もほとんどありません。そのぶん、直してほしいところは何度でも直します。",
]
WHAT = {"video": "ショート動画", "web": "Webサイト"}
UNIT = {"video": "本", "web": "ページ"}
ASK = {
    "video": ["スマホで撮った動画を数本送ってもらえれば、15秒くらいの縦の動画を1本、無料で作ってお返しします。そのまま投稿に使えますし、気に入らなければ使わなくて大丈夫です。",
              "お試しで1本、無料で作らせてもらえませんか。素材はスマホの動画で十分で、編集の手間はかかりません。見てから使うか決めてください。",
              "普段撮っている動画から、投稿できる縦の動画を1本、無料で作らせてください。撮るだけで、編集はこちらでやります。",
              "撮りためた動画があれば、それをつないで15秒ほどの縦の動画を1本、無料でお作りします。見てみて、合わなければそれで終わりで大丈夫です。"],
    "web": ["今のサイトに書かれている内容だけで、スマホで見やすい見本を1ページ、無料で作らせてもらえませんか。見てから決めてもらえれば十分です。",
            "サイトの内容をもとに、スマホで見やすい見本ページを1枚、無料で作ってお送りしてもいいでしょうか。合わなければ捨ててもらって大丈夫です。",
            "お試しで、スマホで見やすくした見本ページを1枚、無料で作らせてください。お店の方の作業はありません。",
            "サイトにある文章と写真の内容だけを使って、スマホ向けの見本を1ページ、無料でお作りします。見て、いらなければ返信なしで大丈夫です。"],
}
CLOSE_HEAD = ["気になったら、一言だけ返信をもらえるとうれしいです。",
              "「見てみたい」の一言だけでも、返信をもらえたらうれしいです。",
              "興味があれば、このメールに返信してください。",
              "少しでも気になったら、返信で教えてもらえるとうれしいです。"]
OPTOUT = "「不要」と返信をいただければ、もう連絡はしません。"
SIGN = "ソラ\n（未成年なので、メールの下の送信者は保護者の名前になっています）"


def build(lead, prof, web_pts, video_pts, salt=""):
    """{'service','subject','email','facts','why'} か None（固有の情報や確かな理由がない時は作らない）。"""
    service, pts = choose_service(lead, prof, web_pts, video_pts)
    phrase = (prof or {}).get("phrase") or ""
    if not service or not phrase:
        return None
    key = lead["dedup_key"] + salt  # salt：レビューに落ちた時に別の言い回しで作り直す
    name = _name(lead["company_name"])
    p = prof or {}
    hook = pick_hook(lead.get("industry") or "", " ".join([lead.get("company_name") or "", p.get("title") or "", p.get("desc") or "", p.get("phrase_src") or ""]))
    town = lead.get("town") or ""
    f = dict(name=name, phrase=phrase, town=town, hook=hook, what=WHAT[service], unit=UNIT[service])
    why_opts = WHY
    f["wish"] = _pick(WISH[service], key, "w").format(**f)
    parts = [_pick(OPEN, key, "o").format(**f), _pick(why_opts, key, "y").format(**f),
             _pick(NOTICE[service], key, "n").format(point=pts[0]), _pick(SELF, key, "s").format(**f), _pick(ASK[service], key, "a").format(**f),
             _pick(CLOSE_HEAD, key, "c") + "\n" + OPTOUT + "\n\n" + SIGN]
    return {"service": service, "subject": _pick(SUBJ[service], key, "j").format(**f), "email": "\n\n".join(parts),
            "facts": {"phrase": phrase, "point": pts[0], "source": (prof or {}).get("url")}, "version": MSG_VERSION}
