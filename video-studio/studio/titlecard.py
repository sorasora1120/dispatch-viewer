"""Motion Graphics：HyperFrames で日本語のテロップのカード（縦長）を作る。
使い方の送信はしない（HYPERFRAMES_NO_TELEMETRY=1・DO_NOT_TRACK=1）。cloud・share・publish は使わない。
文字は <wbr> で区切れる所を指定（日本語の変な改行を防ぐ。区切り = 「｜」）。書き出したら qa で検査。
python3 -m studio.titlecard "渋谷・パン屋" "焼きたて、｜毎朝7時から" out.mp4 [--seconds 4]"""
import html, os, shutil, subprocess, sys, tempfile

from . import qa

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, "..", "templates", "titlecard")
FONTS = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
         r"C:\Windows\Fonts\YuGothB.ttc", r"C:\Windows\Fonts\meiryob.ttc", r"C:\Windows\Fonts\meiryo.ttc"]
ENV = dict(os.environ, HYPERFRAMES_NO_TELEMETRY="1", DO_NOT_TRACK="1")
NPX = "npx.cmd" if os.name == "nt" else "npx"
VERSION = "hyperframes@0.10.41"


def font():
    return next((f for f in FONTS if os.path.exists(f)), None)


def render(kicker, title, out, seconds=4):
    f = font()
    if not f:
        raise RuntimeError("日本語のフォントが見つからない")
    with tempfile.TemporaryDirectory() as d:
        proj = os.path.join(d, "card")
        shutil.copytree(TPL, proj)
        os.makedirs(os.path.join(proj, "fonts"))
        shutil.copy(f, os.path.join(proj, "fonts", os.path.basename(f)))
        t = "<wbr>".join(html.escape(x) for x in title.split("｜"))
        p = os.path.join(proj, "index.html")
        s = open(p, encoding="utf-8").read().replace("__FONT__", os.path.basename(f)).replace("__KICKER__", html.escape(kicker))
        open(p, "w", encoding="utf-8").write(s.replace("__TITLE__", t).replace("__SEC__", str(seconds)))
        for step in (["lint"], ["check", "--json"]):
            r = subprocess.run([NPX, "-y", VERSION, *step], cwd=proj, env=ENV, capture_output=True, text=True, timeout=600)
            if r.returncode:
                raise RuntimeError(f"hyperframes {step[0]} に落ちた：" + (r.stdout + r.stderr)[-300:])
        r = subprocess.run([NPX, "-y", VERSION, "render", "--quality", "looks", "-o", os.path.abspath(out)],
                           cwd=proj, env=ENV, capture_output=True, text=True, timeout=1800)
        if r.returncode or not os.path.exists(out):
            raise RuntimeError("render に失敗：" + (r.stdout + r.stderr)[-300:])
    res = qa.check(out, seconds, 1080, 1920, need_audio=False, allow_freeze=True)
    return res


if __name__ == "__main__":
    import argparse, json
    ap = argparse.ArgumentParser()
    ap.add_argument("kicker"); ap.add_argument("title"); ap.add_argument("out"); ap.add_argument("--seconds", type=float, default=4)
    a = ap.parse_args()
    r = render(a.kicker, a.title, a.out, a.seconds)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0 if r["ok"] else 1)
