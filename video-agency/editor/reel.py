"""お店から届いた動画を、Instagram・TikTok 用の縦長リール（1080x1920・15秒）にする。家の PC で動かす。
使い方:  python reel.py <動画のフォルダ> --title "店名" [--music 音楽.mp3] [--seconds 15] [--end "最後の一言"]
  - フォルダの動画（mp4/mov/m4v）を名前順に使う。各動画から「動きがある所」を選んで切り出す（ブレやすい最初と最後は使わない）
  - 縦長に切り抜き、最初に店名、最後に一言（なくてもいい）、音楽があれば元の音を小さくして重ねる
  - できるもの: <フォルダ>/reel/reel.mp4 と サムネ thumb.jpg。仕上げは CapCut で手で直す前提
必要なもの: ffmpeg（Windows は  winget install Gyan.FFmpeg ）。お客さんの動画はこのリポジトリに入れない"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

W, H, FPS = 1080, 1920, 30
EXTS = (".mp4", ".mov", ".m4v", ".avi", ".mkv")
FONTS = ["C:/Windows/Fonts/YuGothB.ttc", "C:/Windows/Fonts/meiryob.ttc", "C:/Windows/Fonts/meiryo.ttc",
         "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
         "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf"]


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if p.returncode:
        sys.exit("ffmpeg でエラー:\n" + p.stderr[-1500:])
    return p


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "json", path]).stdout
    j = json.loads(out)
    return float(j["format"]["duration"]), any(s["codec_type"] == "audio" for s in j.get("streams", []))


def motion(path, dur):
    """1秒ごとの「動きの量」（画面の変わり方）。小さく縮めてから測るので速い。"""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=160:-2,fps=6,select='gte(scene,0)',metadata=print",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    per = [0.0] * (int(dur) + 1)
    t = None
    for line in p.stderr.splitlines() + p.stdout.splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            t = float(m.group(1))
        m = re.search(r"lavfi\.scene_score=([\d.]+)", line)
        if m and t is not None and int(t) < len(per):
            per[int(t)] += float(m.group(1))
    return per


def best_window(per, dur, length):
    """動きがほどよくある length 秒を選ぶ（最初と最後の 0.5 秒は使わない。激しすぎる所＝カメラを振った所は避ける）。"""
    lo, hi = min(0.5, dur / 4), max(dur - 0.5, dur * 3 / 4)
    if hi - lo <= length:
        return max(0.0, (dur - length) / 2), min(length, dur)
    best, start = -1, lo
    s = lo
    while s + length <= hi:
        vals = per[int(s):int(s + length) + 1] or [0]
        score = sum(min(v, 0.6) for v in vals) / len(vals)  # 0.6 以上はカメラのブレとして頭打ち
        if score > best:
            best, start = score, s
        s += 0.5
    return start, length


def plan(clips, total):
    """動画の数と長さから、それぞれ何秒使うか。1本あたり 1.5〜4 秒、短い動画は短く。"""
    n = len(clips)
    each = max(1.5, min(4.0, total / n))
    use = clips[: max(1, int(total // 1.5))]
    secs = [min(each, d - 0.2) for _, d, _ in use]
    while sum(secs) < total - 0.05:  # 足りない時は長い動画から伸ばす
        grow = [i for i, (_, d, _) in enumerate(use) if secs[i] < d - 0.3]
        if not grow:
            break
        for i in grow:
            secs[i] = min(use[i][1] - 0.2, secs[i] + 0.5)
            if sum(secs) >= total:
                break
    while sum(secs) > total + 0.05:
        i = secs.index(max(secs))
        secs[i] -= min(0.5, sum(secs) - total)
    return use, secs


def font():
    return next((f for f in FONTS if os.path.exists(f)), None)


def esc(path):
    return path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--title", default="")
    ap.add_argument("--end", default="")
    ap.add_argument("--music", default="")
    ap.add_argument("--seconds", type=float, default=15)
    a = ap.parse_args(argv)
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg がありません。Windows なら  winget install Gyan.FFmpeg  で入れてください")
    files = sorted(f for f in os.listdir(a.folder) if f.lower().endswith(EXTS))
    if not files:
        sys.exit("フォルダに動画がありません")
    clips = []
    for f in files:
        p = os.path.join(a.folder, f)
        d, has_a = probe(p)
        if d >= 1.2:
            clips.append((p, d, has_a))
    use, secs = plan(clips, a.seconds)
    out_dir = os.path.join(a.folder, "reel")
    os.makedirs(out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp()
    parts = []
    for i, ((p, d, has_a), sec) in enumerate(zip(use, secs)):
        start, length = best_window(motion(p, d), d, sec)
        o = os.path.join(tmp, f"p{i}.mp4")
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,format=yuv420p"
        cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", p]
        if has_a:
            cmd += ["-map", "0:v:0", "-map", "0:a:0"]
        else:  # 音がない動画には無音を付ける（つなぐ時にそろえるため）
            cmd += ["-f", "lavfi", "-t", f"{length:.2f}", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v:0", "-map", "1:a"]
        cmd += ["-vf", vf, "-af", "aresample=48000,aformat=channel_layouts=stereo", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "20", "-c:a", "aac", "-b:a", "128k", "-shortest", o]
        run(cmd)
        parts.append(o)
        print(f"  {os.path.basename(p)}: {start:.1f}秒から {length:.1f}秒")
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w", encoding="utf-8").write("".join(f"file '{p}'\n" for p in parts))
    joined = os.path.join(tmp, "joined.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
    total, _ = probe(joined)

    # 文字・フェード・音楽
    f = font()
    vf = [f"fade=t=in:st=0:d=0.4", f"fade=t=out:st={max(0, total - 0.6):.2f}:d=0.6"]
    for text, frm, to, y in ((a.title, 0.2, min(2.8, total / 3), "h*0.72"), (a.end, max(0, total - 2.6), total, "h*0.45")):
        if text and f:
            tf = os.path.join(tmp, f"t{len(vf)}.txt")
            open(tf, "w", encoding="utf-8").write(text)
            vf.append(f"drawtext=fontfile='{esc(f)}':textfile='{esc(tf)}':fontsize=84:fontcolor=white:borderw=6:bordercolor=black@0.55:"
                      f"x=(w-text_w)/2:y={y}:enable='between(t,{frm:.2f},{to:.2f})':alpha='min(1,(t-{frm:.2f})/0.3)'")
    out = os.path.join(out_dir, "reel.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", joined]
    if a.music:
        cmd += ["-stream_loop", "-1", "-i", a.music, "-filter_complex",
                f"[0:v]{','.join(vf)}[v];[0:a]volume=0.18[a0];[1:a]volume=0.9,afade=t=out:st={max(0, total - 1.2):.2f}:d=1.2[a1];"
                f"[a0][a1]amix=inputs=2:duration=first:normalize=0[a]", "-map", "[v]", "-map", "[a]"]
    else:
        cmd += ["-vf", ",".join(vf), "-af", f"afade=t=out:st={max(0, total - 0.8):.2f}:d=0.8"]
    cmd += ["-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out]
    run(cmd)
    run(["ffmpeg", "-y", "-v", "error", "-ss", "1.2", "-i", out, "-frames:v", "1", "-q:v", "3", os.path.join(out_dir, "thumb.jpg")])
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"できた: {out}（{total:.1f}秒）")
    return out


if __name__ == "__main__":
    main()
