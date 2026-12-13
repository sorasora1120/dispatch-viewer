"""Discord に毎日のレポートを送る（段階1：Webhook。ボタンは段階2で Bot を作ってから）。
AGENCY_CONFIG に DISCORD_WEBHOOK=（Sora 専用の非公開チャンネルの Webhook の URL）を1行足すと送る。なければ何もしない。
メールアドレス・送信者の情報・パスワードは送らない（チャンネルが漏れても困らないように）。"""
import json, re, urllib.request

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
DASH = "https://sorasora1120.github.io/dispatch-viewer/video-agency/dashboard.html"


def summary(status, plan=None):
    t = status.get("today", {})
    blocked = "\n".join(f"・{k}：{v}" for k, v in list((t.get("blocked") or {}).items())[:6]) or "・なし"
    hot = "\n".join(f"・{h['n']}（{h['c']}）" for h in status.get("hot", [])[:10]) or "・まだなし"
    todo = "\n".join("・" + x for x in (status.get("todo") or [])) or "・なし（SNS の20店だけ送れば OK）"
    f = status.get("funnel") or {}
    rate = lambda x: "-" if x is None else f"{x}%"
    lines = [
        f"**動画営業 日次レポート**（{status.get('updated')} JST）",
        f"今日 調べた {f.get('researched', 0)}・営業先にしない {f.get('excluded', 0)}（データ内の重複は全体で {f.get('duplicates', 0)} 件外してある）",
        f"候補（業種とリンクからの推定）Web向け {f.get('web_fit', 0)}・動画向け {f.get('video_fit', 0)}",
        f"送れると確認 {f.get('verified', 0)}",
        f"個別の文 合格 {f.get('personalized', 0)}（Web {f.get('personal_web', 0)}・動画 {f.get('personal_video', 0)}）・レビュー不合格 {f.get('review_failed', 0)}・サイトに材料なし {f.get('no_facts', 0)}",
        f"実際に送った {f.get('sent', 0)}・今日の営業停止 {f.get('opt_out', 0)}",
        f"累計 返信率 {rate(f.get('reply_rate'))}・興味あり率 {rate(f.get('interest_rate'))}",
        f"送った：今日 {t.get('sent', 0)} / 上限 {t.get('cap', '-')}　合計 {status.get('sent_total', 0)}",
        f"返信 {status.get('replies', 0)}・興味あり {status.get('interested', 0)}・配信停止 {status.get('opt_out', 0)}",
        f"送ってOKと確認 {status.get('verified', 0)}・順番待ち {status.get('waiting', 0)}・作ったリール {status.get('reels', 0)}",
        f"エラー：{t.get('stopped') or t.get('errors', 0)}",
        "", "**送らなかった理由**", blocked, "", "**興味あり（商談候補）**", hot, "", "**Sora がやること**", todo,
    ]
    if plan:
        lines += ["", "**今日の予定**"] + ["・" + p for p in plan]
    lines += ["", DASH]
    return EMAIL.sub("（メール）", "\n".join(lines))[:1900]


def post(url, text, opener=None):
    if not url or not url.startswith("https://discord.com/api/webhooks/"):
        return False
    req = urllib.request.Request(url + "?wait=true", data=json.dumps({"content": text, "allowed_mentions": {"parse": []}}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "video-agency (daily report)"})
    with (opener or urllib.request.urlopen)(req, timeout=20) as r:
        return 200 <= r.status < 300
