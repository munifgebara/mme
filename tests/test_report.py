import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from mme.report import technical_report
from mme.sync import check_caption_text, decode_check
from mme.timeline import Timeline, Shot


class ReportTests(unittest.TestCase):
    def test_caption_round_trip(self):
        reference = [(0, 1000, "Café da manhã")]
        check_caption_text(reference, [(0, 1000, "Cafe\u0301\nda manhã")])
        self.assertRaises(ValueError, check_caption_text, reference, [])
        with self.assertRaisesRegex(ValueError, "cue 1") as ctx:
            check_caption_text(reference, [(0, 1000, "Cafe da manhã")])
        self.assertNotIn("Café", str(ctx.exception))

    @patch("mme.sync.subprocess.run")
    def test_strict_decode(self, run):
        for expected in [False, True]:
            decode_check(Path("example.mp4"), audio=expected)
            args = run.call_args.args[0]
            self.assertTrue(run.call_args.kwargs["check"])
            self.assertIn("-xerror", args)
            self.assertIn("0:v:0", args)
            self.assertEqual("0:a:0" in args, expected)

    @patch("mme.report.verify_mp4", return_value=.001)
    @patch("mme.report.subprocess.check_output")
    def test_summary_excludes_private_data(self, probe, verify):
        probe.return_value = json.dumps(dict(
            streams=[dict(codec_name="h264", codec_type="video", width=1280,
                          height=720, avg_frame_rate="24/1")],
            chapters=[dict(id=0, title="PRIVATE")]))
        with TemporaryDirectory() as d:
            movie = Path(d)/"PRIVATE.mp4"
            movie.write_bytes(b"test")
            shot = Shot(movie, 48, 1, 1, (.5, .5), None)
            timeline = Timeline(24, (shot,), None, None)
            report = technical_report(movie, timeline)
            verify.assert_called_once_with(movie, timeline)
            self.assertEqual((report["fps"], report["scenes"], report["frames"]), (24, 1, 48))
            self.assertIsNone(report["mix"])
            self.assertNotIn("PRIVATE", json.dumps(report))
