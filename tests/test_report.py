import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from mme.report import technical_report
from mme.timeline import Timeline, Shot


class ReportTests(unittest.TestCase):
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
