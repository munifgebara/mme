import unittest

from mme.accents import inset_position, progress, reveal
from mme.comic import Panel


class AccentTests(unittest.TestCase):
    def test_move_or_omit_inset(self):
        self.assertEqual(inset_position({}), (918, 320))
        self.assertEqual(inset_position({"a": (1040, 340)}), (42, 320))
        self.assertIsNone(inset_position({"a": (1040, 310), "b": (200, 310)}))

    def test_progress_across_cuts(self):
        self.assertEqual(progress(Panel(3000), 0, 10000, 50), (0, 15))
        self.assertEqual(progress(Panel(7000), 3000, 10000, 50), (15, 50))
        self.assertRaises(ValueError, progress, Panel(4000), 2000, 5000)

    def test_reveal_and_hold(self):
        panel = Panel(5000)
        reveal(panel, [((40, 100), (160, 100))], start=300, steps=2)
        self.assertEqual(len(panel.events), 6)
        self.assertIn("0:00:05.00", panel.events[-1])
        self.assertIn("160 103", panel.events[-3])

    def test_degenerate_segment_and_bounds(self):
        panel = Panel(1000)
        reveal(panel, [((45, 70), (45, 70))])
        self.assertFalse(panel.events)
        self.assertRaises(ValueError, reveal, panel, [((45, 70), (45, -1))])
