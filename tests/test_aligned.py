import json
from pathlib import Path
import tempfile
import unittest

from mme.aligned import CONNECTORS, classic_script, read_aligned, split_cues


class AlignedTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id="one", inicio_ms=50, fim_ms=3600, cena=1,
                        personagem="A", texto="One two three four")

    def test_block_identity_and_word_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)/"alignment.json"
            data = dict(blocos=[self.row], palavras=[{"id": "one", "fim_ms": ms}
                                                    for ms in (2900, 340, 3200, 1150)])
            src.write_text(json.dumps(data))
            row, = read_aligned(src, 4000)
            self.assertEqual(list(split_cues(row, 10)),
                             [(50, 1150, "One two"), (1150, 3600, "three four")])
            data["palavras"][0]["id"] = "missing"
            src.write_text(json.dumps(data))
            self.assertRaises(ValueError, read_aligned, src, 4000)

    def test_fallback_preserves_text_and_gaps(self):
        for end in (3600, 210, 890):
            row = dict(self.row, fim_ms=end, words=[dict(fim_ms=5000)])
            parts = list(split_cues(row, 5))
            self.assertEqual(" ".join(part[2] for part in parts), row["texto"])
            self.assertTrue(all(a < b for a, b, _ in parts))
            self.assertEqual([x[1] for x in parts[:-1]], [x[0] for x in parts[1:]])
            self.assertEqual((parts[0][0], parts[-1][1]), (50, end))

    def test_break_keeps_connectors_with_their_phrase(self):
        text = ("O robô azul da oficina levou uma caixa de parafusos "
                "para o depósito e guardou a chave na gaveta do armário")
        row = dict(self.row, texto=text, fim_ms=9000)
        parts = [part[2] for part in split_cues(row, 83)]
        self.assertEqual(" ".join(parts), text)
        self.assertEqual(len(parts), 2)
        self.assertLess(abs(len(parts[0])-len(parts[1])), 20)
        for limit in range(20, 84):
            parts = [part[2] for part in split_cues(row, limit)]
            self.assertEqual(" ".join(parts), text)
            self.assertLessEqual(max(map(len, parts)), limit)
            for part in parts[:-1]:
                self.assertNotIn(part.split()[-1], CONNECTORS)

    def test_script_end_follows_audio(self):
        shots = [dict(image="a.jpg", end_ms=800), dict(image="b.jpg", end_ms=990)]
        result = classic_script(shots, "voice.wav", "captions.srt", 1300)
        self.assertEqual((result["height"], result["fps"]), (720, 24))
        self.assertEqual(result["shots"][-1]["end_ms"], 1300)
        self.assertEqual(shots[-1]["end_ms"], 990)
        self.assertRaises(ValueError, classic_script, shots, "a", "s", 801)
