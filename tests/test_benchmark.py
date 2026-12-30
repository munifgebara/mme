import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from examples.benchmark import excerpt, measure
from mme.comic import Panel
from mme.sync import read_srt, write_srt
from mme.timeline import Shot, Timeline


class BenchmarkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = self.root / "source.png"
        self.overlay = self.root / "source.ass"
        panel = Panel(500)
        panel.caption(0, 500, "ORIGINAL", y=400)
        panel.save(self.overlay)
        shot = Shot(self.image, 12, 1, 1, (0.5, 0.5), self.overlay)
        self.srt = self.root / "source.srt"
        write_srt(self.srt, [(500, 1010, "One"), (1100, 1300, "Two")])
        self.script = Timeline(24, (shot,) * 3, None, self.srt, 25)

    def test_excerpt(self):
        for count in (0, -1, 4):
            with self.assertRaises(ValueError):
                excerpt(self.script, count, self.root)
        self.assertIsNone(excerpt(self.script, 1, self.root).subtitles)
        clip = excerpt(self.script, 2, self.root)
        self.assertEqual(clip.subtitle_offset_ms, 0)
        self.assertEqual(read_srt(clip.subtitles), [(525, 1000, "One")])
        self.assertEqual(read_srt(self.srt)[0], (500, 1010, "One"))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed")
    def test_reuse_and_edit(self):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180",
                        "-frames:v", "1", str(self.image)], check=True)
        original = self.overlay.read_bytes()
        rows = list(measure(self.script, self.root, "libx264", True, reuse=True))
        # All three shots initially share a segment.
        self.assertEqual([row["new_segments"] for row in rows], [1, 0, 1])
        self.assertEqual(rows[-1]["edited_shot"], 2)
        self.assertEqual(self.overlay.read_bytes(), original)

        def frames(name):
            data = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(self.root / name),
                                            "-map", "0:v:0", "-f", "framemd5", "-"])
            return [line for line in data.splitlines() if not line.startswith(b"#")]

        cold = frames("cold.mp4")
        edit = frames("edit.mp4")
        self.assertEqual(cold, frames("warm.mp4"))
        self.assertEqual(cold[:12], edit[:12])
        self.assertNotEqual(cold[12:24], edit[12:24])
        self.assertEqual(cold[24:], edit[24:])
