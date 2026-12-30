import unittest

from mme.preflight import check_sources


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id="1", voz="a", personagem="A", texto="Line", words=[{}])

    def test_padding(self):
        info = check_sources([self.row], 3000, 3040, {"a": -1})
        self.assertEqual(info["padding_ms"], 40)
        self.assertRaises(ValueError, check_sources, [self.row], 3000, 3100, {"a": -1})

    def test_missing_voice_or_words(self):
        for gains in ({}, {"a": 13}, {"a": float("nan")}):
            self.assertRaises(ValueError, check_sources, [self.row], 3000, 3000, gains)
        row = dict(self.row, words=[])
        self.assertRaises(ValueError, check_sources, [row], 3000, 3000, {"a": 0})
        self.assertEqual(check_sources([row], 3000, 3000, {"a": 0}, require_words=False)["voices"], 1)
