import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from mme.comic import Panel
from mme.render import render
from mme.sync import verify_mp4
from mme.timeline import load


class EngineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "plano.json"
        self.img = self.root / "quadro 01.png"
        self.img.touch()
        self.shot = {"image": self.img.name, "end_ms": 500}

    def parse(self, **fields):
        data = {"version": 1, "shots": [self.shot], **fields}
        self.path.write_text(json.dumps(data), encoding="utf-8")
        return load(self.path)

    def test_relative_path_and_defaults(self):
        timeline = self.parse()
        self.assertEqual(timeline.shots[0].image, self.img.resolve())
        self.assertEqual(timeline.frames, 12)

    def test_absolute_times(self):
        shots = [dict(self.shot, end_ms=i * 334) for i in range(1, 1001)]
        self.assertEqual(self.parse(shots=shots, fps=12).frames, 4008)

    def test_invalid_scripts(self):
        for fields in ({"version": True}, {"version": 2}, {"fps": 0}, {"fps": 1.5},
                       {"shots": []}, {"extra": 1}, {"audio": "absent.wav"},
                       {"shots": [self.shot, self.shot]}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.parse(**fields)

    def test_invalid_shots(self):
        for update in ({"end_ms": 1}, {"end_ms": -8}, {"zoom": [0.2, 1]},
                       {"focus": [0, 2]}, {"focus": [False, 1]}, {"image": "none.png"},
                       {"overlay": "a.ass"}, {"typo": 12}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.parse(shots=[{**self.shot, **update}])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg e FFprobe")
    def test_render_and_reuse(self):
        self.img.unlink()
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180",
                        "-frames:v", "1", str(self.img)], check=True)
        with wave.open(str(self.root / "test.wav"), "wb") as w:
            w.setparams((1, 2, 8000, 0, "NONE", "NONE"))
            w.writeframes(bytes(16000))
        (self.root / "test.srt").write_text("1\n00:00:00,000 --> 00:00:00,900\nOlá!\n", encoding="utf8")
        panel = Panel(500)
        panel.frame()
        panel.speech(0, 500, "A", "Olá!")
        panel.save(self.root / "test.ass")
        plan = self.parse(audio="test.wav", subtitles="test.srt", shots=[
            self.shot, dict(self.shot, end_ms=1000, zoom=[1, 2], overlay="test.ass"),
        ])
        out = self.root / "test.mp4"
        render(plan, out)
        streams = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)
        ]))["streams"]
        self.assertEqual([s["codec_name"] for s in streams], ["h264", "aac", "mov_text"])
        self.assertEqual(int(streams[0]["nb_frames"]), plan.frames)
        self.assertAlmostEqual(float(streams[0]["duration"]), 1, places=3)
        cache = self.root / ".mme-cache"

        def times():
            return {f.name: f.stat().st_mtime_ns for f in cache.glob("*.mp4")}

        before = times()
        self.assertEqual(len(before), 2)
        render(plan, self.root / "other.mp4")
        self.assertEqual(times(), before)
        # Uma correção no balão deve substituir apenas o segundo plano na montagem.
        panel = Panel(500)
        panel.frame()
        panel.speech(0, 500, "A", "Até logo!")
        panel.save(self.root / "test.ass")
        edited = self.root / "edited.mp4"
        render(plan, edited)
        after = times()
        self.assertEqual(len(after.keys() - before.keys()), 1)
        self.assertEqual({name: after[name] for name in before}, before)
        self.assertLessEqual(verify_mp4(edited, plan), 1000 / plan.fps)

        def frame_hashes(video):
            hashes = subprocess.check_output([
                "ffmpeg", "-v", "error", "-i", str(video), "-map", "0:v:0",
                "-f", "framehash", "-"
            ])
            return [line.rsplit(b",", 1)[-1] for line in hashes.splitlines()
                    if not line.startswith(b"#")]

        original_frames = frame_hashes(out)
        edited_frames = frame_hashes(edited)
        cut = plan.shots[0].frames
        self.assertEqual(len(edited_frames), plan.frames)
        self.assertEqual(original_frames[:cut], edited_frames[:cut])
        self.assertNotEqual(original_frames[cut:], edited_frames[cut:])
        preview = self.root / "preview.mp4"
        render(plan, preview, preview=True)
        self.assertLessEqual(verify_mp4(preview, plan), 1000 / plan.fps)
        size = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                        "-show_entries", "stream=width,height", "-of", "csv=p=0",
                                        str(preview)])
        self.assertEqual(size.strip(), b"640,360")
        with self.assertRaises(FileExistsError):
            render(plan, out)
