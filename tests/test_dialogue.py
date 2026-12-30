import math
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from mme.dialogue import Line, balance, check_mix, measure
from mme.render import select_encoder


class EncoderTest(unittest.TestCase):
    @patch("mme.render.subprocess.run")
    def test_driver_probe(self, run):
        self.assertEqual(select_encoder("libx264"), "libx264")
        run.assert_not_called()
        run.return_value.returncode = 1
        run.return_value.stderr = b"incompatible driver"
        import io
        from contextlib import redirect_stderr
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(select_encoder("auto"), "libx264")
        self.assertIn("CPU", errors.getvalue())
        self.assertIn("incompatible driver", errors.getvalue())
        with self.assertRaisesRegex(RuntimeError, "driver"):
            select_encoder("h264_nvenc")
        run.return_value.returncode = 0
        self.assertEqual(select_encoder("auto"), "h264_nvenc")


@unittest.skipUnless(shutil.which("ffmpeg"), "Requires FFmpeg")
class DialogueTest(unittest.TestCase):
    def test_alternating_speakers(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst, aac = (Path(tmp) / name for name in ("in.wav", "out.wav", "out.m4a"))
            lines = [Line(0, 1000, "A", "lab"), Line(1200, 2200, "B", "lab"),
                     Line(2400, 3400, "A", "lab", "whisper"),
                     Line(3600, 4600, "B", "lab", "emphatic", -1)]
            with wave.open(str(src), "wb") as w:
                w.setparams((1, 2, 16000, 0, "NONE", "NONE"))
                for amp in (3000, 6000, 900, 11000):
                    w.writeframes(b"".join(int(amp * math.cos(i * math.pi / 16)).to_bytes(
                        2, "little", signed=True) for i in range(16000)) + b"\x05\x00"*3200)
            balance(src, dst, lines, {"B": -6}, {"whisper": 1})
            before = [measure(src, line)["lufs"] for line in lines]
            after = [measure(dst, line)["lufs"] for line in lines]
            self.assertGreater(before[1] - before[0], 5)
            self.assertAlmostEqual(after[1], after[0], delta=.5)
            self.assertAlmostEqual(after[2] - before[2], 1, delta=.3)
            self.assertAlmostEqual(after[3] - before[3], -7, delta=.3)
            self.assertLess(after[2], after[0])
            self.assertGreater(after[3], after[1])
            self.assertTrue(measure(src, Line(0, 200, "A", "lab"))["unreliable"])
            with wave.open(str(src)) as a, wave.open(str(dst)) as b:
                a.setpos(16000)
                b.setpos(16000)
                self.assertEqual(a.readframes(3201), b.readframes(3201))
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(dst), "-c:a", "aac", str(aac)],
                           check=True)
            self.assertLess(check_mix(aac)["true_peak_db"], 0)
            with self.assertRaises(ValueError):
                balance(src, dst, lines[::-1], {})
            with self.assertRaises(ValueError):
                balance(src, dst, lines, {"B": 20})
