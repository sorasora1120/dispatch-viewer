"""営業先から外す決まり（2026-12-14、Burberry Childrenswear が候補の上に来た件）。
点数を付ける前・送る前の両方で当てる。外した理由は残す。
  1. 世界的ブランド・大企業・百貨店・ホテルチェーンなど（名前）
  2. サイトが本社のお店紹介ページ（stores.〇〇 / shop.〇〇 / locations.〇〇 など）
  3. サイトのドメインが3店以上で同じ（＝会社がいくつもお店を持っている）。ただし予約・ブログなどの共有サービスは別
  4. 前からの決まり（同じ名前が3店以上・CHAIN_NAME・病院など）は source_jp.py"""
import glob, json, os, re
from collections import Counter
from urllib.parse import urlparse

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

BRANDS = re.compile(
    r"(burberry|バーバリー|louis vuitton|ルイ・?ヴィトン|chanel|シャネル|gucci|グッチ|hermes|hermès|エルメス|prada|プラダ|ディオール|"
    r"fendi|celine|セリーヌ|loewe|ロエベ|bottega|balenciaga|saint laurent|valentino|givenchy|versace|armani|アルマーニ|"
    r"tiffany|ティファニー|cartier|カルティエ|bulgari|bvlgari|ブルガリ|rolex|ロレックス|chopard|van cleef|harry winston|"
    r"moncler|モンクレール|miu ?miu|michael kors|kate spade|ralph lauren|ラルフ|tommy hilfiger|lacoste|"
    r"nike|ナイキ|adidas|アディダス|new balance|asics|アシックス|the north face|ノースフェイス|patagonia|"
    r"h&m|uniqlo|ユニクロ|無印良品|lululemon|samsung|sony|ソニー|nintendo|任天堂|disney|ディズニー|"
    r"sanrio|サンリオ|pokemon|ポケモン|レゴ|ikea|イケア|nitori|ニトリ|ロフト|東急ハンズ|"
    r"don quijote|ドン・?キホーテ|yodobashi|ヨドバシ|bic ?camera|ビックカメラ|matsumoto ?kiyoshi|マツモトキヨシ|"
    r"united arrows|ユナイテッドアローズ|ビームス|journal standard|baycrews|tomorrowland|"
    r"isetan|伊勢丹|marui|丸井|takashimaya|高島屋|mitsukoshi|三越|小田急百貨店|京王百貨店|東急百貨店|lumine|ルミネ|"
    r"パルコ|西武百貨店|sogo|そごう|daimaru|大丸|matsuya|松屋銀座|"
    r"hilton|ヒルトン|hyatt|ハイアット|marriott|マリオット|sheraton|westin|ritz.?carlton|リッツ・?カールトン|peninsula|apa hotel|アパホテル|"
    r"toyoko inn|東横イン|dormy|ドーミー|super hotel|スーパーホテル|"
    r"mcdonald|starbucks|スターバックス|tully|doutor|ドトール|komeda|コメダ|blue bottle|ブルーボトル|"
    r"krispy|mister donut|ミスタードーナツ|kfc|ケンタッキー|subway|サブウェイ|shake shack|"
    r"ホールディングス|holdings)",
    re.I)
# 短い英語の名前は単語のときだけ（「2hands cafe」「gap」を間違えないため）
BRANDS_WORD = re.compile(r"(?<![A-Za-z0-9])(gap|gu|loft|ships|omega|ysl|puma|lego|muji|zara|beams|apple|dior|columbia|parco|0101)(?![A-Za-z0-9])", re.I)
LOCATOR_SUB = {"stores", "store", "shop", "shops", "locations", "location", "tenpo", "storelocator", "map", "maps"}
# お店がいくつも載る共有のサービス（ドメインが同じでも会社のチェーンではない）
SHARED_LIST = (
    "beauty-park.jp owst.jp hitosara.com favy.jp tablecheck.com fc2.com sakura.ne.jp yahoo.co.jp lin.ee line.me shopinfo.jp savorjapan.com "
    "tokyo.jp shinjuku-omoide.com goldengai.net wix.com wixsite.com jimdo.com jimdofree.com peraichi.com studio.site wordpress.com base.shop thebase.in stores.jp square.site "
    "gnavi.co.jp tabelog.com hotpepper.jp retty.me ekiten.jp instagram.com facebook.com tiktok.com twitter.com x.com linktr.ee lit.link google.com goo.gl "
    "crayonsite.net crayonsite.com myshopify.com instabio.cc spacemarket.com shop-pro.jp storeinfo.jp theshop.jp ocnk.net makeshop.jp weebly.com blogspot.com "
    "hatena.ne.jp hatenablog.com note.com minne.com creema.jp booth.pm jalan.net rakuten.co.jp ikyu.com booking.com airbnb.com gorp.jp ocn.ne.jp exblog.jp "
    "amebaownd.com ameblo.jp coubic.com reserva.be airrsv.net").split()


def _shared(host_or_domain):
    h = (host_or_domain or "").lower().rstrip(".")
    return any(h == x or h.endswith("." + x) for x in SHARED_LIST)


def _host(url):
    u = (url or "").strip()
    if u and "//" not in u:
        u = "//" + u  # www.example.jp のように http がないもの
    try:
        return urlparse(u).netloc.lower().split("@")[-1].split(":")[0].rstrip(".")
    except ValueError:
        return ""


def domain(url):
    h = _host(url)
    h = h[4:] if h.startswith("www.") else h
    p = h.split(".")
    if len(p) >= 3 and p[-1] == "jp" and p[-2] in ("co", "or", "ne", "ac", "go", "ed", "lg"):
        return ".".join(p[-3:])
    return ".".join(p[-2:])


_counts = None


def domain_counts():
    """全エリアのお店のデータで、サイトのドメインごとのお店の数。"""
    global _counts
    if _counts is None:
        _counts, seen = Counter(), set()
        for f in glob.glob(os.path.join(HERE, "data", "jp_*.json")):
            for x in json.load(open(f, encoding="utf-8")):
                key = x.get("id") or (x.get("n"), x.get("web"))
                if key in seen:  # 2つのエリアに入っている同じお店は1回だけ数える
                    continue
                seen.add(key)
                if x.get("web") and domain(x["web"]):
                    _counts[domain(x["web"])] += 1
    return _counts


def reason(name, website, counts=None):
    """外す理由（外さないなら ""）。"""
    m = BRANDS.search(name or "") or BRANDS_WORD.search(name or "")
    if m:
        return f"世界的ブランド・大企業・百貨店など（{m.group(0)}）"
    if website:
        host = _host(website)
        sub = host[4:] if host.startswith("www.") else host
        if sub.split(".")[0] in LOCATOR_SUB and sub.count(".") >= 2 and not _shared(sub):
            return f"本社のお店紹介ページ（{host}）"
        d = domain(website)
        n = (counts if counts is not None else domain_counts()).get(d, 0)
        if d and "." in d and n >= 3 and not _shared(d):
            return f"同じ会社のサイトのお店が {n} 店（{d}）"
    return ""
