"""日本のお店を Overture Maps（オープンデータ）から取り込む。
使い方: python3.13 -m agency.source_jp [エリア]   → data/jp_<エリア>.json（git に入れない：メールアドレスの一覧を公開リポジトリに置かない）
エリアは AREAS から。動画の需要がありそうな業種だけ、チェーン（同じ名前が3店以上）と病院・役所などは外す。"""
import collections, json, os, re, sys

RELEASE = os.getenv("OVERTURE_RELEASE", "2026-11-18.0")
AREAS = {  # W, E, S, N
    "shibuya": (139.69, 139.715, 35.65, 35.67),
    "shinjuku": (139.69, 139.715, 35.685, 35.70),
    "tokyo23": (139.56, 139.92, 35.53, 35.82),
}
GOOD = re.compile(r"(restaurant|eatery|cafe|coffee|bakery|dessert|ice_cream|\bbar\b|pub|izakaya|ramen|sushi|food|"
                  r"beauty|hair|barber|nail|spa|salon|esthetic|massage|lash|tattoo|wellness|"
                  r"fitness|gym|yoga|pilates|dance|martial|boxing|studio|"
                  r"fashion|apparel|clothing|boutique|jewel|florist|flower|gift|vintage|"
                  r"photograph|event|wedding|real_estate|pet)", re.I)
BAD = re.compile(r"(hospital|clinic|doctor|dentist|medical|pharmacy|school|university|government|park\b|shrine|temple|"
                 r"church|bank|atm|parking|station|post_office|corporate|office|organization|association|embassy|hotel)", re.I)
BAD_NAME = re.compile(r"(クリニック|医院|病院|歯科|整骨|接骨|薬局|銀行|郵便|公園|神社|寺|教会|大使館|区役所|駅$)")


CHAIN_NAME = re.compile(r"(鳥貴族|スターバックス|starbucks|ドトール|タリーズ|マクドナルド|吉野家|松屋|すき家|サイゼリヤ|ガスト|ユニクロ|"
                        r"GU\b|無印良品|ZARA|H&M|chocolate plaza|ローソン|ファミリーマート|セブン|カラオケ|ビッグエコー|まねきねこ|"
                        r"エニタイム|chocoZAP|ゴールドジム|ティップネス|コナミ|カーブス|Rapha|Apple|Nike|adidas)", re.I)


def base_name(name):
    """「鳥貴族 渋谷神南店」→「鳥貴族」。支店名を落として、チェーンかどうか数える。"""
    n = re.split(r"[\s　(（【\-–|/／]", name.strip())[0]
    return re.sub(r"(本店|支店|[^\s]{1,8}店)$", "", n).lower() or name.lower()


def drop_chains(rows):
    count = collections.Counter(base_name(r["n"]) for r in rows)
    return [r for r in rows if count[base_name(r["n"])] < 3 and not CHAIN_NAME.search(r["n"])]


def fetch(area):
    import pyarrow.compute as pc, pyarrow.dataset as ds, pyarrow.fs as fs
    W, E, S, N = AREAS[area]
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY") or None)
    d = ds.dataset(f"overturemaps-us-west-2/release/{RELEASE}/theme=places/type=place/", filesystem=s3, format="parquet")
    f = (pc.field("bbox", "xmin") > W) & (pc.field("bbox", "xmax") < E) & (pc.field("bbox", "ymin") > S) & (pc.field("bbox", "ymax") < N)
    cols = ["id", "names", "basic_category", "websites", "socials", "emails", "phones", "addresses", "confidence"]
    return d.to_table(filter=f, columns=cols).to_pylist()


def pick(rows):
    count = collections.Counter((r["names"] or {}).get("primary", "") for r in rows)
    out = []
    for r in rows:
        name = (r["names"] or {}).get("primary") or ""
        cat = r["basic_category"] or ""
        if not name or not GOOD.search(cat) or BAD.search(cat) or BAD_NAME.search(name) or count[name] >= 3:
            continue
        if (r["confidence"] or 0) < 0.6:
            continue
        a = (r["addresses"] or [{}])[0] or {}
        out.append({"id": r["id"], "n": name, "c": cat, "web": (r["websites"] or [""])[0], "s": r["socials"] or [],
                    "e": r["emails"] or [], "p": (r["phones"] or [""])[0],
                    "t": a.get("locality") or "", "a": a.get("freeform") or "", "k": round(r["confidence"] or 0, 2)})
    return drop_chains(out)


if __name__ == "__main__":
    area = sys.argv[1] if len(sys.argv) > 1 else "shibuya"
    rows = pick(fetch(area))
    here = os.path.join(os.path.dirname(__file__), "..", "data")
    os.makedirs(here, exist_ok=True)
    path = os.path.join(here, f"jp_{area}.json")
    json.dump(rows, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    c = collections.Counter()
    for r in rows:
        c["メールあり"] += bool(r["e"]); c["サイトあり"] += bool(r["web"]); c["SNSあり"] += bool(r["s"])
    print(path, len(rows), dict(c))
    print(collections.Counter(r["c"] for r in rows).most_common(12))
