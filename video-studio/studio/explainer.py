"""解説ショート（2026-12-14、Sora が見せた TikTok の作りを参考にした型。中身・ロゴ・色はオリジナル）。
画面録画などの横長・縦長の動画を 1080x1920 の縦にして、
  - 上：ずっと出ているタイトルの帯（何の動画か一目でわかる）
  - 映像のすぐ下：1カットに1行の大きな字幕（太字・縁取り。強調したい言葉は色）
  - 最後の数秒：行動をうながす帯（例「全部の手順はプロフィールのリンクから」）
を焼き込む。字幕は台本ファイル（1行＝「開始秒 終了秒 文」、強調は *ことば*）。
使い方:
  python3 -m studio.explainer in.mp4 script.txt out.mp4 --title "全自動 営業メール" --cta "続きはプロフィールから"
そのあと finish（音量）と qa（検査）を通す。"""
import argparse, os, re, subprocess, sys, tempfile

FONT = "IPAGothic"
W, H = 1080, 1920


def ts(t):
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def esc(s):
    return s.replace("\\", "＼").replace("{", "｛").replace("}", "｝").replace("\n", " ")


def wrap(s, n=14):
    """長い字幕は2行に。区切り（、。！？ スペース）があれば真ん中に近い所で、なければ真ん中で、
    カタカナ・英数字の途中では切らない（「メー/ル」にしない）。"""
    plain = s.replace("*", "")
    if len(plain) <= n:
        return [s]
    word = re.compile(r"[ァ-ヴー・A-Za-z0-9]")
    mid = len(plain) / 2
    punct = [i + 1 for i, ch in enumerate(plain[:-1]) if ch in "、。！？ "]
    if punct:
        cut = min(punct, key=lambda i: abs(i - mid))
    else:
        cut = int(mid)
        while 0 < cut < len(plain) and word.match(plain[cut - 1]) and word.match(plain[cut]):
            cut -= 1
        cut = cut or int(mid)
    k = j = 0  # 強調の * をとばして、元の文字列の位置に直す
    while k < cut and j < len(s):
        if s[j] != "*":
            k += 1
        j += 1
    a, b = s[:j].strip(), s[j:].strip()
    if a.count("*") % 2:  # 強調が行をまたぐ時は、両方の行で閉じる
        a, b = a + "*", "*" + b
    return [a, b]


def parse(script):
    out = []
    for line in open(script, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        a, b, text = line.split(None, 2)
        out.append((float(a), float(b), text))
    return out


def ass(lines, title, cta, dur, video_bottom):
    sub_y = min(H - 260, video_bottom + 40)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,{FONT},66,&H00FFFFFF,&H00FFFFFF,&H00C06A1E,&H00C06A1E,1,0,0,0,100,100,2,0,3,18,0,8,60,60,250,1
Style: Sub,{FONT},74,&H00FFFFFF,&H00FFFFFF,&H00111111,&H64000000,1,0,0,0,100,100,1,0,1,7,3,8,50,50,{sub_y},1
Style: Cta,{FONT},54,&H00FFFFFF,&H00FFFFFF,&H003030D8,&H003030D8,1,0,0,0,100,100,1,0,3,16,0,2,60,60,170,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = [f"Dialogue: 0,{ts(0)},{ts(dur)},Title,,0,0,0,,{esc(title)}"]
    for a, b, text in lines:
        body = r"\N".join(esc(x) for x in wrap(text))
        body = re.sub(r"\*(.+?)\*", r"{\\c&H0055E0FF&}\1{\\c&H00FFFFFF&}", body)  # 強調は黄色
        ev.append(f"Dialogue: 1,{ts(a)},{ts(b)},Sub,,0,0,0,,{{\\fad(80,0)}}{body}")
    if cta:
        ev.append(f"Dialogue: 2,{ts(max(0, dur - 3.5))},{ts(dur)},Cta,,0,0,0,,{{\\fad(200,0)}}{esc(cta)}")
    return head + "\n".join(ev) + "\n"


def probe(path):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "default=nw=1", path], capture_output=True, text=True, check=True).stdout
    d = dict(x.split("=") for x in o.split())
    return int(d["width"]), int(d["height"]), float(d["duration"])


def make(src, script, out, title, cta="", top=420):
    w, h, dur = probe(src)
    vh = min(H - top - 420, round(W * h / w / 2) * 2)  # 映像は横いっぱい、字幕の場所を残す
    vw = round(vh * w / h / 2) * 2 if vh < W * h / w else W
    lines = parse(script)
    with tempfile.TemporaryDirectory() as d:
        a = os.path.join(d, "s.ass")
        open(a, "w", encoding="utf-8").write(ass(lines, title, cta, dur, top + vh))
        vf = (f"scale={vw}:{vh}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:{top}:color=black,"
              f"setsar=1,ass={a}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", vf, "-r", "30", "-c:v", "libx264", "-preset", "medium",
                        "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], check=True)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("script"); ap.add_argument("out")
    ap.add_argument("--title", required=True); ap.add_argument("--cta", default="")
    x = ap.parse_args()
    print(make(x.src, x.script, x.out, x.title, x.cta))
