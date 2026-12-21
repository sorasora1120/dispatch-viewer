"""Windsor のお店（shops.html）に、お店が自分で公開しているメールを付ける（2026-12-21「Windsor も自動メールで」）。
使い方: python3 -m agency.source_ca   → data/ca_windsor.json（git に入れない：メールアドレスの一覧を公開リポジトリに置かない）
メールは Overture Maps のうち、出どころが Meta（お店の Facebook ページの連絡先＝お店が自分で載せたもの）か、
お店の情報を管理するサービス（Uberall）のものだけ。電話番号でお店と結びつける（名前だけでは結びつけない）。
CASL：仕事用に目立つ形で公開されたアドレスに、その仕事に関係する内容を送るのは「みなし同意」（s.10(9)(b)）。"""
import json, os, re, sys

from . import sources

RELEASE = os.getenv("OVERTURE_RELEASE", "2026-11-18.0")
W, E, S, N = -83.145, -82.84, 42.20, 42.37  # tools/windsor_shops.py と同じ
OK_SOURCES = {"meta", "Uberall"}
EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def phone10(p):
    d = re.sub(r"\D", "", p or "")[-10:]
    return d if len(d) == 10 else ""


def attach(shops, rows):
    """shops（shops.html のお店）に、電話番号が同じ Overture の行のメールを付ける。付いたお店だけ返す。"""
    by_phone = {}
    for r in rows:
        if not r.get("emails") or not any((s or {}).get("dataset") in OK_SOURCES for s in (r.get("sources") or [])):
            continue
        for p in r.get("phones") or []:
            if phone10(p):
                by_phone.setdefault(phone10(p), [])
                by_phone[phone10(p)] += [e.strip().lower() for e in r["emails"] if e and EMAIL.match(e.strip())]
    owners = {}  # 同じアドレスが別のお店の番号にもある → どのお店のものかわからないので使わない
    for p, es in by_phone.items():
        for e in set(es):
            owners.setdefault(e, set()).add(p)
    out = []
    for x in shops:
        es = [e for e in dict.fromkeys(by_phone.get(phone10(x.get("p")), [])) if len(owners[e]) == 1]
        if es:
            out.append(dict(x, em=es[0]))
    return out


def fetch():
    import pyarrow.compute as pc, pyarrow.dataset as ds, pyarrow.fs as fs
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY") or None)
    d = ds.dataset(f"overturemaps-us-west-2/release/{RELEASE}/theme=places/type=place/", filesystem=s3, format="parquet")
    f = (pc.field("bbox", "xmin") > W) & (pc.field("bbox", "xmax") < E) & (pc.field("bbox", "ymin") > S) & (pc.field("bbox", "ymax") < N)
    return d.to_table(filter=f, columns=["phones", "emails", "sources"]).to_pylist()


def main():
    out = attach(sources.load_shops(), fetch())
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    json.dump(out, open(os.path.join(HERE, "data", "ca_windsor.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("ca_windsor:", len(out), "shops with a published email")


if __name__ == "__main__":
    main()
