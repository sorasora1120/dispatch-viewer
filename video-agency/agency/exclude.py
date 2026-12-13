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
    r"(burberry|バーバリー|louis vuitton|ルイ・?ヴィトン|chanel|シャネル|gucci|グッチ|hermes|hermès|エルメス|prada|プラダ|dior|ディオール|"
    r"fendi|celine|セリーヌ|loewe|ロエベ|bottega|balenciaga|saint laurent|valentino|givenchy|versace|armani|アルマーニ|"
    r"tiffany|ティファニー|cartier|カルティエ|bulgari|bvlgari|ブルガリ|rolex|ロレックス|chopard|van cleef|harry winston|"
    r"moncler|モンクレール|miu ?miu|michael kors|kate spade|ralph lauren|ラルフ|tommy hilfiger|lacoste|"
    r"nike|ナイキ|adidas|アディダス|new balance|asics|アシックス|the north face|ノースフェイス|patagonia|columbia|"
    r"h&m|uniqlo|ユニクロ|無印良品|lululemon|apple|samsung|sony|ソニー|nintendo|任天堂|disney|ディズニー|"
    r"sanrio|サンリオ|pokemon|ポケモン|レゴ|ikea|イケア|nitori|ニトリ|ロフト|東急ハンズ|"
    r"don quijote|ドン・?キホーテ|yodobashi|ヨドバシ|bic ?camera|ビックカメラ|matsumoto ?kiyoshi|マツモトキヨシ|"
    r"united arrows|ユナイテッドアローズ|ビームス|journal standard|baycrews|tomorrowland|"
    r"isetan|伊勢丹|marui|丸井|takashimaya|高島屋|mitsukoshi|三越|odakyu|小田急|keio|京王|tokyu|東急|lumine|ルミネ|"
    r"parco|パルコ|seibu|西武|sogo|そごう|daimaru|大丸|matsuya|松屋銀座|"
    r"hilton|ヒルトン|hyatt|ハイアット|marriott|マリオット|sheraton|westin|ritz|peninsula|apa hotel|アパホテル|"
    r"toyoko inn|東横イン|dormy|ドーミー|super hotel|スーパーホテル|"
    r"mcdonald|starbucks|スターバックス|tully|doutor|ドトール|komeda|コメダ|blue bottle|ブルーボトル|"
    r"krispy|mister donut|ミスタードーナツ|kfc|ケンタッキー|subway|サブウェイ|shake shack|"
    r"ホールディングス|holdings)",
    re.I)
# 短い英語の名前は単語のときだけ（「2hands cafe」「gap」を間違えないため）
BRANDS_WORD = re.compile(r"\b(gap|gu|loft|ships|coach|omega|ysl|puma|lego|muji|zara|beams|hands|tokyu hands|0101)\b", re.I)
LOCATOR_SUB = {"stores", "store", "shop", "shops", "locations", "location", "tenpo", "storelocator", "map", "maps"}
# お店がいくつも載る共有のサービス（ドメインが同じでも会社のチェーンではない）
SHARED_SERVICE = re.compile(
    r"(beauty-park|owst|hitosara|favy|tablecheck|fc2|amebaownd|ameblo|sakura\.ne|yahoo|lin\.ee|line\.me|shopinfo|savorjapan|"
    r"tokyo\.jp|shinjuku-omoide|goldengai|wix|jimdo|peraichi|studio\.site|wordpress|base\.shop|thebase|stores\.jp|square|"
    r"gnavi|tabelog|hotpepper|retty|ekiten|instagram|facebook|tiktok|twitter|x\.com|linktr|lit\.link|google|goo\.gl|"
    r"crayonsite|myshopify|instabio|spacemarket|shop-pro|storeinfo|theshop|ocnk|makeshop|weebly|blogspot|hatena|note\.com|minne|creema|booth|jalan|rakuten|ikyu|booking|airbnb)", re.I)


def domain(url):
    h = urlparse(url or "").netloc.lower().split(":")[0]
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
        _counts = Counter()
        for f in glob.glob(os.path.join(HERE, "data", "jp_*.json")):
            for x in json.load(open(f, encoding="utf-8")):
                if x.get("web") and domain(x["web"]):
                    _counts[domain(x["web"])] += 1
    return _counts


def reason(name, website, counts=None):
    """外す理由（外さないなら ""）。"""
    m = BRANDS.search(name or "") or BRANDS_WORD.search(name or "")
    if m:
        return f"世界的ブランド・大企業・百貨店など（{m.group(0)}）"
    if website:
        host = urlparse(website).netloc.lower()
        sub = host[4:] if host.startswith("www.") else host
        if sub.split(".")[0] in LOCATOR_SUB and sub.count(".") >= 2 and not SHARED_SERVICE.search(sub):
            return f"本社のお店紹介ページ（{host}）"
        d = domain(website)
        n = (counts if counts is not None else domain_counts()).get(d, 0)
        if d and "." in d and n >= 3 and not SHARED_SERVICE.search(d):
            return f"同じ会社のサイトのお店が {n} 店（{d}）"
    return ""
