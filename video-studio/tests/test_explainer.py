import os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from studio import explainer, finish, qa


class Explainer(unittest.TestCase):
    def test_wrap_keeps_words(self):
        self.assertEqual(explainer.wrap("返事が来たら、自動で次のメール"), ["返事が来たら、", "自動で次のメール"])
        a, b = explainer.wrap("いちばん大事なのは*送っていいかの確認*です")
        self.assertEqual(a.count("*") % 2, 0)
        self.assertEqual(b.count("*") % 2, 0)

    def test_render_passes_qa(self):
        with tempfile.TemporaryDirectory() as d:
            src, sc, out = (os.path.join(d, x) for x in ("in.mp4", "s.txt", "out.mp4"))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=6",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-shortest", src], check=True)
            open(sc, "w", encoding="utf-8").write("0 3 自動で*営業メール*を送る\n3 6 送る前に検査する\n")
            explainer.make(src, sc, out, "全自動 営業メール", "続きはプロフィールから")
            fin = os.path.join(d, "fin.mp4")
            finish.finish(out, fin, 6)  # 本番と同じ：explainer → finish（音量）→ qa
            r = qa.check(fin, 6, 1080, 1920)
            self.assertTrue(r["ok"], r)


if __name__ == "__main__":
    unittest.main()
