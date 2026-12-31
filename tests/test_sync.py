import json
import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
import wave
from array import array
from dataclasses import replace
from pathlib import Path

from mme.render import render, _filters
from mme.sync import mix_audio, read_srt, verify_mp4, write_srt
from mme.timeline import Shot, load


class SyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.srt = self.root / "speech.srt"

    def test_srt(self):
        cues = [(100, 450, "Olá!\nTudo bem?"), (450, 900, "Sim.")]
        write_srt(self.srt, cues)
        self.assertEqual(read_srt(self.srt), cues)
        self.assertEqual(read_srt(self.srt, -100)[1], (350, 800, "Sim."))
        with self.assertRaises(ValueError):
            read_srt(self.srt, -101)
        for start, end in [(449, 800), (500, 500), (800, 700)]:
            write_srt(self.srt, [cues[0], (start, end, "Erro")])
            with self.assertRaisesRegex(ValueError, "SRT 2"):
                read_srt(self.srt)
        for text in ["", "1\n00:00:60,000 --> 00:01:02,000\nA", "1\n00:00:01,000 --> 00:00:02,000"]:
            self.srt.write_text(text)
            with self.assertRaises(ValueError):
                read_srt(self.srt)

    def test_bounds(self):
        (self.root / "chart.png").touch()
        write_srt(self.srt, [(0, 1000, "A")])
        script = self.root / "plan.json"
        for offset in [1, False, -1]:
            script.write_text(json.dumps(dict(version=1, shots=[dict(image="chart.png", end_ms=1000)],
                                              subtitles=self.srt.name, subtitle_offset_ms=offset)))
            with self.assertRaises(ValueError):
                load(script)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg")
    def test_gain_and_clipping(self):
        src = self.root / "voice.wav"
        out = self.root / "out.wav"
        with wave.open(str(src), "wb") as w:
            w.setparams((1, 2, 48000, 0, "NONE", "NONE"))
            w.writeframes(array("h", [16384] * 4800))
        with self.assertRaisesRegex(ValueError, "saturação"):
            mix_audio([(src, 0)] * 3, out)
        self.assertFalse(out.exists())
        peak = mix_audio([(src, -6), (src, -12), (src, -12)], out)
        self.assertAlmostEqual(peak, -6, delta=.05)
        with wave.open(str(out)) as w:
            self.assertEqual(w.getnframes(), 4800)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg")
    def test_stable_zoom(self):
        shot = Shot(Path("test.png"), 48, 1.9, 2.1, (.5, .5), None)
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
            "color=black:s=1280x720,drawbox=x=635:y=350:w=10:h=20:color=white:t=fill",
            "-vf", _filters(shot, 24) + ",crop=100:2:590:360,format=gray",
            "-r", "24", "-frames:v", "48", "-f", "rawvideo", "-"
        ])
        self.assertEqual(len(raw), 48*200)
        rows = [raw[i:i+100] for i in range(0, len(raw), 200)]
        centers = [sum(i*v for i, v in enumerate(row))/sum(row) for row in rows]
        self.assertLess(max(centers) - min(centers), .25)
        self.assertGreater(sum(rows[-1])/sum(rows[0]), 1.08)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg")
    def test_pan_between_focus_points(self):
        shot = Shot(Path("test.png"), 24, 2, 2, (.25, .5), None, focus_end=(.75, .5))
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
            "color=black:s=1280x720,drawbox=x=635:y=0:w=10:h=720:color=white:t=fill",
            "-vf", _filters(shot, 24) + ",crop=1280:2:0:360,format=gray",
            "-r", "24", "-frames:v", "24", "-f", "rawvideo", "-"
        ])
        rows = [raw[i:i+1280] for i in range(0, len(raw), 2560)]
        centers = [sum(i*v for i, v in enumerate(row))/max(1, sum(row)) for row in rows]
        self.assertGreater(centers[0], 1240)
        self.assertLess(centers[-1], 40)
        self.assertEqual(centers, sorted(centers, reverse=True))

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg")
    def test_closeup_keeps_source_detail(self):
        # One-pixel source lines vanish if the frame is reduced before the zoom.
        shot = Shot(Path("test.png"), 1, 2, 2, (.5, .5), None)
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
            "color=black:s=2560x1440,geq=lum='255*mod(X\\,2)':cb=128:cr=128",
            "-vf", _filters(shot, 24) + ",crop=100:2:590:360,format=gray",
            "-frames:v", "1", "-f", "rawvideo", "-"
        ])[:100]
        self.assertGreater(max(raw)-min(raw), 150)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg e FFprobe")
    def test_return_to_full_frame(self):
        shot = Shot(Path("test.png"), 189, 1.035, 1, (.51, .5), None)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=1280x720",
                        "-vf", _filters(shot, 24), "-frames:v", "189", "-f", "null", "-"],
                       check=True)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg e FFprobe")
    def test_long_sequence(self):
        # 1.080 planos de 1/3 s. Um erro de 0,33 ms por plano acumularia 360 ms.
        src = self.root / "black.png"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=128x72",
                        "-frames:v", "1", str(src)], check=True)
        with wave.open(str(self.root / "voice.wav"), "wb") as w:
            w.setparams((1, 2, 48000, 0, "NONE", "NONE"))
            for _ in range(360):
                w.writeframes(bytes(4800) + array("h", [8000]*480).tobytes() + bytes(90240))
        write_srt(self.srt, [(i+40, i+240, "Marca") for i in range(0, 360000, 1000)])
        script = self.root / "plan.json"
        script.write_text(json.dumps(dict(version=1, fps=12, subtitles=self.srt.name,
                                          subtitle_offset_ms=10, audio="voice.wav",
                                          shots=[dict(image=src.name, end_ms=round(i*1000/3))
                                                 for i in range(1, 1081)])))
        plan = load(script)
        out = self.root / "test.mp4"
        with contextlib.redirect_stdout(io.StringIO()):
            render(plan, out, jobs=1)
        # Compare cada pulso decodificado ao quadro mais próximo do marcador.
        pcm = array("h", subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(out), "-map", "0:a", "-ar", "8000",
            "-ac", "1", "-f", "s16le", "-"
        ]))
        for second in range(360):
            offset = second * 8000
            samples = pcm[offset:offset+8000]
            onset = next(i for i, sample in enumerate(samples) if abs(sample) > 1800)
            marker = second + .05
            self.assertLess(abs(onset/8000 - .05), .005)
            self.assertLess(abs(second + onset/8000 - round(marker*plan.fps)/plan.fps),
                            1/plan.fps)
        self.assertLess(verify_mp4(out, plan), 1000/plan.fps)
        with self.assertRaisesRegex(ValueError, "Desvio"):
            verify_mp4(out, replace(plan, subtitle_offset_ms=200))
