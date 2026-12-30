import hashlib
from pathlib import Path
import tempfile
import unittest

from mme.collection import checksums, playlist


class CollectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.movie = self.root/"Vídeo 1.mp4"
        self.movie.write_bytes(b"sample")
        self.output = self.root/"SHA256SUMS"

    def test_portable_and_exclusive(self):
        checksums([self.movie], self.output)
        digest = hashlib.sha256(b"sample").hexdigest()
        self.assertEqual(self.output.read_text(encoding="utf-8"), f"{digest} *Vídeo 1.mp4\n")
        self.assertRaises(FileExistsError, checksums, [self.movie], self.output)

    def test_playlist_order_and_encoding(self):
        other = self.root/"#2.mp4"
        other.write_bytes(b"other")
        listing = self.root/"videos.m3u8"
        rows = [(other, "Título\n2", 1500), (self.movie, "First", 999)]
        playlist(rows, listing)
        self.assertEqual(listing.read_text(encoding="utf-8").splitlines(),
                         ["#EXTM3U", "#EXTINF:1.500,Título 2", "./#2.mp4",
                          "#EXTINF:0.999,First", "./Vídeo 1.mp4"])
        self.assertRaises(FileExistsError, playlist, rows, listing)
        self.assertRaises(ValueError, playlist, rows, self.root.parent/"bad.m3u8")
        self.assertRaises(ValueError, playlist, [(other, "Short", 0)], listing)

    def test_bad_lists(self):
        for files in ([], [self.movie]*2, [self.root/"absent.mp4"], [self.root/"line\n.mp4"]):
            self.assertRaises(ValueError, checksums, files, self.output)
        self.assertFalse(self.output.exists())
