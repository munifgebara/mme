import hashlib
from pathlib import Path
import tempfile
import unittest

from mme.collection import checksums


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

    def test_bad_lists(self):
        for files in ([], [self.movie]*2, [self.root/"absent.mp4"], [self.root/"line\n.mp4"]):
            self.assertRaises(ValueError, checksums, files, self.output)
        self.assertFalse(self.output.exists())
