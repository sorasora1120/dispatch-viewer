"""動画を1本作る流れ（Director → Asset → Editor → Audio/Publishing → Quality → レポート）。
python3 -m studio.make <素材フォルダ> --title "店名" [--seconds 15] [--music 曲.mp3] [--out jobs/]
jobs/<日付-名前>/ に brief.json・assets.json・draft.mp4・final.mp4・qa.json・qa-*.png・report.md を置く。
検査に落ちたら、直せるもの（音量・長さ・形式）は直して最大3回やり直す。直せないもの（素材が止まっている等）はレポートに書く。
編集の本体は video-agency/editor/reel.py（そのまま使う・変えない）。"""
import argparse, datetime, json, os, re, shutil, subprocess, sys

from . import finish, qa

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REEL = os.path.join(ROOT, "video-agency", "editor", "reel.py")
VIDEO_EXT = re.compile(r"\.(mp4|mov|m4v|webm|avi|mkv)$", re.I)


def assets(folder):
    out = []
    for name in sorted(os.listdir(folder)):
        p = os.path.join(folder, name)
        if not VIDEO_EXT.search(name):
            continue
        pr = qa.probe(p)
        v = next((s for s in pr.get("streams", []) if s["codec_type"] == "video"), None)
        out.append({"file": name, "ok": bool(v), "duration": round(float(pr.get("format", {}).get("duration", 0) or 0), 2),
                    "size": v and f'{v["width"]}x{v["height"]}', "audio": any(s["codec_type"] == "audio" for s in pr.get("streams", []))})
    return out


def make(folder, title="", seconds=15, music="", out_root=None, retries=3):
    slug = re.sub(r"[^\w-]+", "-", title or os.path.basename(os.path.abspath(folder))).strip("-")[:40] or "video"
    job = os.path.join(out_root or os.path.join(ROOT, "video-studio", "jobs"), f"{datetime.date.today()}-{slug}")
    os.makedirs(job, exist_ok=True)
    brief = {"title": title, "seconds": seconds, "size": [1080, 1920], "format": "縦長ショート（Instagram リール・TikTok）", "music": bool(music)}
    json.dump(brief, open(os.path.join(job, "brief.json"), "w"), ensure_ascii=False, indent=1)
    al = assets(folder)
    json.dump(al, open(os.path.join(job, "assets.json"), "w"), ensure_ascii=False, indent=1)
    usable = [a for a in al if a["ok"]]
    log = []
    if not usable:
        return _report(job, brief, al, None, ["使える動画がない"], log)
    # Editor
    cmd = [sys.executable, REEL, os.path.abspath(folder), "--title", title, "--seconds", str(seconds)] + (["--music", music] if music else [])
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    draft = os.path.join(folder, "reel", "reel.mp4")
    if p.returncode or not os.path.exists(draft):
        return _report(job, brief, al, None, ["編集でエラー：" + (p.stderr or p.stdout)[-200:]], log)
    shutil.move(draft, os.path.join(job, "draft.mp4"))
    shutil.rmtree(os.path.join(folder, "reel"), ignore_errors=True)
    final, result = os.path.join(job, "final.mp4"), None
    src = os.path.join(job, "draft.mp4")
    for i in range(retries):
        finish.finish(src, final, seconds)
        result = qa.check(final, seconds, 1080, 1920)
        log.append({"try": i + 1, "problems": result["problems"]})
        fixable = [x for x in result["problems"] if re.search(r"音量|割れ|ずれ|尺|形式|再生", x)]
        if result["ok"] or not fixable:
            break
    json.dump(result, open(os.path.join(job, "qa.json"), "w"), ensure_ascii=False, indent=1)
    qa.frames(final, 4, job)
    return _report(job, brief, al, result, result["problems"], log)


def _report(job, brief, al, result, problems, log):
    ok = bool(result and result["ok"])
    lines = [f"# 制作レポート：{brief['title'] or '(名前なし)'}", "",
             f"- 結果：{'✅ 検査に全部通った' if ok else '⚠️ 直せていないところがある（下）'}",
             f"- 目標：{brief['seconds']}秒・1080x1920・{brief['format']}",
             f"- 素材：{len(al)} 本（使える {sum(a['ok'] for a in al)}）"]
    if result:
        f = result["facts"]
        lines += [f"- できたもの：{f.get('duration')}秒・{f.get('size')}・{f.get('video')}/{f.get('audio')}・音量 {f.get('lufs')} LUFS・ピーク {f.get('peak')} dB・音と映像の差 {f.get('av_gap')} 秒",
                  f"- やり直し：{len(log)} 回"]
    lines += ["", "## 問題"] + ([f"- {x}" for x in problems] or ["- なし"])
    lines += ["", "## 人（Claude）が目で見ること", "- qa-0〜3.png：文字化け（□）・文字のはみ出し・フォント・切り抜きで大事な所が切れていないか"]
    open(os.path.join(job, "report.md"), "w").write("\n".join(lines) + "\n")
    return {"job": job, "ok": ok, "problems": problems}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder"); ap.add_argument("--title", default=""); ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--music", default=""); ap.add_argument("--out", default=None)
    a = ap.parse_args()
    r = make(a.folder, a.title, a.seconds, a.music, a.out)
    print(json.dumps(r, ensure_ascii=False))
    print(open(os.path.join(r["job"], "report.md")).read())
