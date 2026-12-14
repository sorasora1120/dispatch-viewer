"""SORA AI COMPANY の Discord 司令塔（2026-12-14 夜〜、まだ本番につないでいない）。
- report()：動画（video-agency）と Web（control-center・sales-agent）の毎日のまとめ＋ボタン
- handle()：ボタンが押された時の処理。Discord の署名を確かめた（verified=True）ものだけ受け付ける。
  承認・STOP・RESUME・RETRY は Supabase の関数（ops_decide・ops_command）がやる。押した人が承認できる人か・期限・
  二重押しは SQL 側で確かめる（ここでは「署名がない」「知らないボタン」をはじくだけ）。
- 署名の確かめ（Ed25519）は Bot の受け口（Vercel など）でやる。ここで仮の認証は作らない。
アドレス・トークンはメッセージに入れない。"""
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
STAGES = ["未着手", "調査済み", "実装中", "実装済み", "テスト済み", "本番接続済み"]


def _clip(s, n=1900):
    return EMAIL.sub("（メール）", s)[:n]


def report(video=None, web=None, overview=None, tasks=None, progress=None):
    """video: video-agency の status.json の中身（なければ None＝データなし）
    web: control-center / sales-agent のまとめ（今はない → None）
    overview: CRM の ops_overview（承認待ち・実行・コマンド。なければ None）
    tasks: まだのタスク（文字列のリスト）、progress: {名前: 段階}"""
    L = ["**SORA AI COMPANY 日次レポート**"]
    if video and video.get("funnel"):
        f, t = video.get("funnel") or {}, video.get("today") or {}
        L += ["", "__動画（Video Agency）__",
              f"調べた {f.get('researched', 0)}・送れると確認 {f.get('verified', 0)}・個別の文 {f.get('personalized', 0)}・送った {f.get('sent', 0)}",
              f"返信 {video.get('replies', 0)}・興味あり {video.get('interested', 0)}・配信停止 {video.get('opt_out', 0)}・合計送信 {video.get('sent_total', 0)}",
              f"止まっている理由：{t.get('stopped') or 'なし'}"]
    else:
        L += ["", "__動画（Video Agency）__", "データなし（status.json がない、または数字の形が古い）"]
    L += ["", "__Web（Website Factory）__"]
    L += [f"見本サイト {web.get('samples', 0)}・制作中 {web.get('in_progress', 0)}・承認待ち {web.get('pending', 0)}"] if web else \
         ["データなし（control-center は家の PC の中だけ。GitHub と CRM にまだつながっていない）"]
    if overview:
        L += ["", f"__全体__ STOP：{'止めている' if overview.get('stop_all') == 'on' else '動いている'}"]
        runs = overview.get("runs") or []
        L += ["最近の実行：" + ("、".join(f"{r.get('source')} {r.get('status')}" for r in runs[:5]) or "なし")]
        errs = [r for r in runs if r.get("status") not in ("ok",)]
        L += ["エラー・停止：" + ("、".join(f"{r.get('source')} {r.get('status')}" for r in errs[:5]) or "なし")]
        pend = overview.get("pending") or []
        L += ["", f"**承認待ち {len(pend)}**"] + [f"・#{p['id']} {p.get('business') or ''} {p['action']} → {p.get('target') or ''}（期限 {str(p.get('expires_at'))[:16]}）" for p in pend[:5]]
    else:
        L += ["", "__全体__ CRM 未接続（承認・STOP・RETRY はまだ使えない）"]
    if progress:
        L += ["", "__進み具合__"] + [f"・{k}：{v}" for k, v in progress.items()]
    if tasks:
        L += ["", f"__まだのこと {len(tasks)}__"] + ["・" + x for x in tasks[:8]]
    return {"content": _clip("\n".join(L)), "allowed_mentions": {"parse": []}, "components": buttons(overview)}


def buttons(overview):
    """Discord のボタン（custom_id は短く、中に秘密を入れない）。"""
    row = [{"type": 2, "style": 1, "label": "今日の業務を開始", "custom_id": "start:video-agency"},
           {"type": 2, "style": 2, "label": "詳細", "custom_id": "status"},
           {"type": 2, "style": 4, "label": "停止", "custom_id": "stop"},
           {"type": 2, "style": 2, "label": "失敗をやり直す", "custom_id": "retry:video-agency"},
           {"type": 2, "style": 2, "label": "AIに質問", "custom_id": "ask"}]
    comps = [{"type": 1, "components": row}]
    if overview and overview.get("stop_all") == "on":
        row[2] = {"type": 2, "style": 3, "label": "再開", "custom_id": "resume"}
    for p in (overview or {}).get("pending", [])[:2]:
        comps.append({"type": 1, "components": [
            {"type": 2, "style": 3, "label": f"#{p['id']} 承認", "custom_id": f"approve:{p['id']}"},
            {"type": 2, "style": 4, "label": f"#{p['id']} 却下", "custom_id": f"reject:{p['id']}"}]})
    return comps


def _reply(text):
    return {"type": 4, "data": {"content": _clip(text, 1500), "flags": 64}}  # 64 = 押した人にだけ見える


def handle(interaction, verified, rpc):
    """ボタンの処理。rpc(name, args) は discord-bot のトークンで Supabase の関数をよぶもの。
    返り値は Discord への返事。署名がないものは 401 相当で何もしない。"""
    if not verified:
        return {"status": 401}
    if interaction.get("type") == 1:  # Discord の PING
        return {"type": 1}
    data = interaction.get("data") or {}
    cid = data.get("custom_id") or ""
    user = ((interaction.get("member") or {}).get("user") or interaction.get("user") or {}).get("id")
    msg_id = (interaction.get("message") or {}).get("id") or interaction.get("id")
    idem = f"{cid}@{msg_id}"  # 同じメッセージの同じボタンは何回押しても1回（二重クリック）
    if not user:
        return _reply("だれが押したかわからないので何もしなかった")
    if cid == "status":
        o = rpc("ops_overview", {})
        return _reply(f"STOP：{o.get('stop_all')}・承認待ち {len(o.get('pending') or [])}・最近の実行 {len(o.get('runs') or [])}")
    if cid == "ask":
        return _reply("質問は Claude の会話に貼ってね（ここからは自動で答えない：有料の API を使わないため）")
    m = re.fullmatch(r"(approve|reject):(\d+)", cid)
    if m:
        r = rpc("ops_decide", {"p_id": int(m.group(2)), "p_decision": "approved" if m.group(1) == "approve" else "rejected", "p_actor": user})
        if not r.get("ok") and r.get("why"):
            return _reply("できなかった：" + {"not an approver": "承認できる人ではない", "no such approval": "その承認はない"}.get(r["why"], "エラー"))
        return _reply(f"#{m.group(2)}：{r.get('status')}" + ("（もう決まっていた）" if r.get("already") else ""))
    m = re.fullmatch(r"(stop|resume|start|retry)(?::([\w-]+))?", cid)
    if m:
        r = rpc("ops_command", {"p_command": m.group(1).upper(), "p_target": m.group(2), "p_actor": user, "p_idem": idem})
        if not r.get("ok"):
            return _reply("できなかった：承認できる人ではない")
        if m.group(1) in ("stop", "resume"):  # 返事は「押した」ではなく、今の本当の状態から作る
            state = r.get("stop_all")
            word = "今：全部止まっている（新しい送信はしない）" if state == "on" else ("今：動いている" if state == "off" else "今の状態がわからない（詳細で確かめて）")
        else:
            word = {"start": "今日の業務を頼んだ（記録した。受け取って動かす所はまだ作っていない）",
                    "retry": "やり直しを頼んだ（記録した。受け取って動かす所はまだ作っていない）"}[m.group(1)]
        return _reply(word + ("（このボタンはもう押されていた）" if r.get("already") else ""))
    return _reply("知らないボタン")
