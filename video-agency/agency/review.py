"""送る前の文章の検査（レビュー担当）。お金のかかる AI は使わず、決まりで確かめる。落ちたら送らない。
Claude（チャット）が毎回のレポートの文を読んで、決まりを直していく（docs/company-os.md）。"""
import re

from .messages_ja import OPTOUT, SIGN  # 止め方と署名は毎回同じでないといけないので、似ているかを比べる時は外す

BANNED = ["いかがでしょうか", "させていただきますでしょうか", "ぜひともご検討", "貴社", "御社", "弊社", "幸いです", "爆伸び", "必ず", "絶対",
          "今だけ", "限定", "先着", "100%", "保証", "売上アップ", "集客アップ", "革新的", "最先端", "シームレス", "包括的", "最大化",
          "実績多数", "プロが", "素晴らしい", "魅力的", "唯一無二", "圧倒的", "ワクワク", "〜", "!!", "！！"]
CLAIMS = re.compile(r"(\d+\s*(件|社|店|名|人|%|％|倍)の?(実績|お客|フォロワー|再生|増))|(実績が(あり|多数)|お客様の声|満足度)")


def grams(t, n=3):
    t = re.sub(r"\s+", "", t)
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def similarity(a, b):
    A, B = grams(a), grams(b)
    return len(A & B) / max(1, len(A | B))


def check(msg, lead, prof, previous_bodies, fit_service=None, threshold=0.62):
    """(ok, [落ちた理由])。previous_bodies：前に送った本文（店名と引用を除いて比べる）。"""
    why = []
    body = msg.get("email", "")
    if not msg.get("facts", {}).get("phrase") or msg["facts"]["phrase"] not in body:
        why.append("お店のサイトの言葉が入っていない")
    if prof and msg["facts"]["phrase"] not in (prof.get("phrase_src") or ""):  # 引用はサイトの元の文にそのままあること
        why.append("引用がサイトの言葉と合わない")
    from .profile import phrase_ok
    if msg.get("facts", {}).get("phrase") and not phrase_ok(msg["facts"]["phrase"]):
        why.append("引用に連絡先・時間・医療の言葉・片方だけのかっこが入っている")
    if "連絡" not in body and "メール" not in body:
        why.append("連絡した理由がない")
    if "高校生" not in body or "実績" not in body:
        why.append("本人（高校生）であることと、実績が少ないことが書かれていない")
    own = body.replace(msg.get("facts", {}).get("phrase") or "\0", "")  # お店の言葉は検査しない（引用なので）
    hit = [w for w in BANNED if w in own]
    if hit:
        why.append("AI・営業っぽい言い回し：" + "、".join(hit))
    if CLAIMS.search(own):
        why.append("数字の実績・成果を書いている")
    n = len(re.sub(r"\s", "", body))
    if not 180 <= n <= 450:  # v4：短く（2026-12-14 Sora「約500文字ではなく、短く読みやすく」）
        why.append(f"長さが {n} 文字（180〜450）")
    if msg.get("service") not in ("web", "video"):
        why.append("提案が Web か動画か決まっていない")
    if "Webサイト" in body and "動画" in body.replace("動画で", ""):
        if msg["service"] == "web" and "縦長の動画" in body:
            why.append("Web と動画を両方すすめている")
    if fit_service and msg.get("service") != fit_service:
        why.append(f"適合度は {fit_service} なのに {msg.get('service')} を提案")
    if OPTOUT not in body:
        why.append("止め方（不要と返信）がない")
    from .messages_ja import _name
    strip = lambda t: t.replace(_name(lead["company_name"]), "").replace(msg["facts"]["phrase"], "").replace(OPTOUT, "").replace(SIGN, "")
    top = max((similarity(strip(body), strip(p)) for p in previous_bodies), default=0)
    if top >= threshold:
        why.append(f"前に送った文と似すぎ（{top:.2f}）")
    return (not why), why
