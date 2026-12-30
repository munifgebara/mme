import unittest
from mme import serial as s


class SerialTests(unittest.TestCase):

    def block(self, a, b, who="A", scene=1):
        return dict(inicio_ms=a, fim_ms=b, personagem=who, cena=scene)

    def test_alignment(self):
        rows = [self.block(0, 3), self.block(3, 5)]
        self.assertEqual(s.validate_blocks(rows, 5), (rows, 5))
        with self.assertRaises(ValueError):
            s.validate_blocks(rows, 4)
        with self.assertRaises(ValueError):
            s.validate_blocks(rows[::-1], 6)


    def test_speakers(self):
        rows = [self.block(0, 10), self.block(11, 19, "B")]
        cues = [(4, 8, "one"), (9, 17, "two"), (19, 20, "...")]
        self.assertEqual([x[-1] for x in s.speakers(rows, cues)], ["A", "B", None])

