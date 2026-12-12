"""shops.html のお店を fb.html に入れる（2026-12-02〜。Facebook ページがあるお店＋ないけど電話があるお店）。
使い方: python3 tools/fb_list.py   （windsor_shops.py で shops.html を作り直したあと）"""
import json, os, re
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def load(p):
    s = open(p, encoding="utf-8").read(); a = s.index("/*DATA*/") + 8; b = s.index("/*END*/", a); return s, a, b


ss, sa, sb = load(os.path.join(ROOT, "shops.html"))
out = []
for x in json.loads(ss[sa:sb]):
    fb = next((u for u in x.get("s", []) if "facebook.com" in u), "")
    # 12/06「Facebook すらないお店も仕分けて」→ Facebook がないお店も入れる（電話があれば SMS で送る）
    if not fb and not x.get("p"):
        continue
    m = fb and re.search(r"facebook\.com/(?:pages/[^/]+/)?(?:profile\.php\?id=)?([A-Za-z0-9.\-_]+)", fb)
    mid = m.group(1) if m and m.group(1).lower() not in ("pages", "people", "groups") else ""
    out.append({"n": x["n"], "g": x["g"], "c": x["c"], "a": x["a"], "t": x["t"], "lat": x["lat"], "lon": x["lon"], "fb": fb, "mid": mid, "p": x.get("p", ""),
                "ig": next((u for u in x.get("s", []) if "instagram.com" in u), "")})
p = os.path.join(ROOT, "fb.html"); s, a, b = load(p)
open(p, "w", encoding="utf-8").write(s[:a] + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + s[b:])
print("fb.html", len(out))
