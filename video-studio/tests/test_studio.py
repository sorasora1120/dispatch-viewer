import os, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from studio import finish, make, qa  # noqa: E402


def clip(path, dur, moving=True, audio=True):
    v = f"testsrc2=s=1280x720:r=30:d={dur}" if moving else f"color=c=blue:s=1280x720:r=30:d={dur}"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", v]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=f=440:d={dur}"]
    subprocess.run(cmd + ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-shortest", path], check=True)


class Studio(unittest.TestCase):
    def test_qa_catches_and_finish_fixes(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "s.mp4")
            # 音が映像より長い・音量が小さい
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=6", "-f", "lavfi",
                            "-i", "sine=f=440:d=7", "-af", "volume=0.05", "-c:v", "libx264", "-pix_fmt", "yuv420p", src], check=True)
            r = qa.check(src, 6, 1080, 1920)
            self.assertFalse(r["ok"])
            self.assertTrue(any("音量" in p for p in r["problems"]))
            out = finish.finish(src, os.path.join(d, "f.mp4"), 6)
            r2 = qa.check(out, 6, 1080, 1920)
            self.assertTrue(r2["ok"], r2["problems"])

    def test_qa_broken_file(self):
        with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
            f.write(b"not a video"); f.flush()
            self.assertFalse(qa.check(f.name)["ok"])

    def test_make_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in"); os.makedirs(src)
            clip(os.path.join(src, "a.mp4"), 6); clip(os.path.join(src, "b.mp4"), 6); clip(os.path.join(src, "c.mp4"), 6)
            r = make.make(src, "テスト", 10, out_root=os.path.join(d, "jobs"))
            self.assertTrue(r["ok"], r["problems"])
            for f in ["final.mp4", "qa.json", "report.md", "qa-0.png", "brief.json", "assets.json"]:
                self.assertTrue(os.path.exists(os.path.join(r["job"], f)), f)


if __name__ == "__main__":
    unittest.main()
