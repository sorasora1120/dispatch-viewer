"""Audio + Publishing：音量を -14 LUFS にそろえ、音の長さを映像に合わせ、尺を目標にして、SNS で再生しやすい形で書き出す。
元のファイルは変えない（新しいファイルを作る）。GPU（NVENC）があれば使う。"""
import json, re, subprocess

from . import qa


def _encoder():
    p = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    if "h264_nvenc" in p.stdout:
        t = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
                           capture_output=True, text=True)
        if t.returncode == 0:
            return ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "20"]


def finish(src, dst, seconds=None, lufs=-14.0, peak=-1.5):
    pr = qa.probe(src)
    vdur = float(next(s for s in pr["streams"] if s["codec_type"] == "video").get("duration") or pr["format"]["duration"])
    dur = min(seconds, vdur) if seconds else vdur
    has_audio = any(s["codec_type"] == "audio" for s in pr["streams"])
    m = qa.loudness(src) if has_audio else None
    if m and m["lufs"] > -70:
        p = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-af", f"loudnorm=I={lufs}:TP={peak}:LRA=11:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True)
        j = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S).group(0))
        af = (f"loudnorm=I={lufs}:TP={peak}:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
              f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,")
    else:
        af = ""
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", src]
    if not has_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-t", f"{dur:.3f}", "-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0",
            "-af", f"{af}aresample=48000,apad,atrim=0:{dur:.3f}", *_encoder(), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", dst]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-300:])
    return dst
