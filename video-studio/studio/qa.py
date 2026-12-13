"""Quality Agent：できた動画を実際に測る。「できた」と言うのはここが全部通ってから。
python3 -m studio.qa 動画.mp4 [--seconds 15 --width 1080 --height 1920] → JSON（ok と、落ちた理由）"""
import json, re, subprocess, sys

LUFS, LUFS_TOL, PEAK_MAX = -14.0, 1.5, -0.5


def _run(cmd, timeout=600):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe(path):
    p = _run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    return json.loads(p.stdout or "{}") if p.returncode == 0 else {}


def decode_errors(path):
    p = _run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"])
    return [l for l in p.stderr.splitlines() if l.strip()][:5]


def loudness(path):
    p = _run(["ffmpeg", "-hide_banner", "-i", path, "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S)
    if not m:
        return None
    j = json.loads(m.group(0))
    return {"lufs": float(j["input_i"]), "peak": float(j["input_tp"])}


def detect(path):
    """黒いコマ・止まったコマ・無音（どれも 0.5 秒以上）。"""
    p = _run(["ffmpeg", "-hide_banner", "-i", path, "-vf", "blackdetect=d=0.5:pix_th=0.10,freezedetect=n=0.003:d=1.0",
              "-af", "silencedetect=n=-50dB:d=1.5", "-f", "null", "-"])
    e = p.stderr
    return {"black": re.findall(r"black_start:([\d.]+)", e), "freeze": re.findall(r"freeze_start: ([\d.]+)", e),
            "silence": re.findall(r"silence_start: ([\d.]+)", e)}


def check(path, seconds=None, width=None, height=None, need_audio=True, allow_silence=False, allow_freeze=False):
    """allow_freeze：テロップのカードなど、止まって見せる部分がある時。"""
    out = {"file": path, "problems": [], "facts": {}}
    pr = probe(path)
    if not pr:
        out["problems"].append("ffprobe で読めない（壊れている）")
        out["ok"] = False
        return out
    v = next((s for s in pr.get("streams", []) if s["codec_type"] == "video"), None)
    a = next((s for s in pr.get("streams", []) if s["codec_type"] == "audio"), None)
    dur = float(pr.get("format", {}).get("duration", 0))
    f = out["facts"]
    f.update(duration=round(dur, 2), video=v and v["codec_name"], audio=a and a["codec_name"],
             size=v and f'{v["width"]}x{v["height"]}', fps=v and v.get("avg_frame_rate"))
    P = out["problems"].append
    if not v:
        P("映像がない")
    elif v["codec_name"] != "h264" or v.get("pix_fmt") != "yuv420p":
        P(f"iPhone・SNS で再生しにくい形式（{v['codec_name']} {v.get('pix_fmt')}）")
    if need_audio and not a:
        P("音がない")
    if seconds and abs(dur - seconds) > 0.5:
        P(f"尺が {dur:.1f} 秒（目標 {seconds} 秒）")
    if v and width and height and (v["width"], v["height"]) != (width, height):
        P(f"大きさが {v['width']}x{v['height']}（目標 {width}x{height}）")
    if v and a:
        vd, ad = float(v.get("duration") or dur), float(a.get("duration") or dur)
        f["av_gap"] = round(abs(vd - ad), 3)
        if abs(vd - ad) > 0.1:
            P(f"映像と音の長さが {abs(vd - ad):.2f} 秒ずれている")
    errs = decode_errors(path)
    if errs:
        P("最後まで再生できない：" + errs[0][:120])
    if a:
        ln = loudness(path)
        if ln:
            f.update(ln)
            if abs(ln["lufs"] - LUFS) > LUFS_TOL and ln["lufs"] > -70:
                P(f"音量が {ln['lufs']:.1f} LUFS（目標 {LUFS}）")
            if ln["peak"] > PEAK_MAX:
                P(f"音が割れそう（ピーク {ln['peak']:.1f} dB）")
    d = detect(path)
    f["black_at"], f["freeze_at"] = d["black"], d["freeze"]
    if d["black"]:
        P(f"黒い画面 {len(d['black'])} か所（{', '.join(d['black'][:3])} 秒）")
    if d["freeze"] and not allow_freeze:
        P(f"止まった画面 {len(d['freeze'])} か所（{', '.join(d['freeze'][:3])} 秒）")
    if a and d["silence"] and not allow_silence:
        f["silence_at"] = d["silence"]
    out["ok"] = not out["problems"]
    return out


def frames(path, n=4, outdir="."):
    """コマを n 枚 PNG に（文字化け・はみ出し・フォントは、この画像を Claude が見て確かめる）。"""
    import os
    dur = float(probe(path).get("format", {}).get("duration", 0)) or 1
    paths = []
    for i in range(n):
        t = dur * (i + 0.5) / n
        p = os.path.join(outdir, f"qa-{i}.png")
        _run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=360:-2", p])
        paths.append(p)
    return paths


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("file"); ap.add_argument("--seconds", type=float); ap.add_argument("--width", type=int); ap.add_argument("--height", type=int)
    ap.add_argument("--no-audio", action="store_true"); ap.add_argument("--allow-freeze", action="store_true")
    a = ap.parse_args()
    r = check(a.file, a.seconds, a.width, a.height, need_audio=not a.no_audio, allow_freeze=a.allow_freeze)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0 if r["ok"] else 1)
