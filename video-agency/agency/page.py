"""メール以外（Instagram・Facebook・X・TikTok・LINE）で送るページ send.html を作る。
DM は公式に自動で送れないので、タップで「文をコピー → アプリを開く → 送ったの印」まで。送信ボタンは Sora が押す。
使い方: python3 -m agency.page [エリア ...]（なしなら渋谷・新宿）  → video-agency/send.html（メールアドレスは入れない）"""
import hashlib, json, os, re

from . import exclude, messages, research, score, sources

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PLAT = [("instagram", r"instagram\.com"), ("tiktok", r"tiktok\.com"), ("x", r"(twitter|x)\.com"), ("facebook", r"facebook\.com"), ("line", r"line\.me")]


def build(area="shibuya", limit=400):
    rows = []
    for x in sources.load_jp(area):
        lead = sources.jp_to_lead(x, area)
        if exclude.reason(x["n"], x.get("web")):  # ブランド・大企業・チェーンには DM も送らない
            continue
        links = {}
        for name, pat in PLAT:
            u = next((u for u in x.get("s", []) if re.search(pat, u)), "")
            if u:
                links[name] = u
        if not links:
            continue
        total, _ = score.score(lead)  # id はハッシュにする（dedup_key はメールアドレスのことがある）
        rows.append({"id": hashlib.sha1(lead["dedup_key"].encode()).hexdigest()[:12], "n": x["n"], "c": lead["industry"], "t": x.get("t", ""),
                     "sc": total, "l": links, "m": messages.dm_ja(lead), "mail": bool(lead["contact_email"])})
    # メールで送れるお店は後ろ（メールは自動で送るので、DM は他のお店から）
    rows.sort(key=lambda r: (r["mail"], -r["sc"]))
    return rows[:limit]


def write(areas=("shibuya", "shinjuku")):
    rows, seen = [], set()
    for a in areas:  # 先のエリアが上（前に送った印は id が同じなので残る）
        for r in build(a):
            if r["id"] not in seen:
                seen.add(r["id"]); rows.append(r)
    tpl = open(os.path.join(HERE, "send.template.html"), encoding="utf-8").read()
    data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    out = os.path.join(HERE, "send.html")
    open(out, "w", encoding="utf-8").write(tpl.replace("/*DATA*/[]", data))
    return out, len(rows)


if __name__ == "__main__":
    import sys
    print(write(sys.argv[1:] or ("shibuya", "shinjuku")))
