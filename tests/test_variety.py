import unittest

from mme.variety import beats, cropped, framings, overlap, repetition, schedule


class VarietyTests(unittest.TestCase):
    def test_schedule_keeps_order_and_limits_holds(self):
        order = schedule(14, "ABC", hold=3)
        self.assertEqual(sorted(set(order)), list("ABC"))
        self.assertEqual([order.index(x) for x in "ABC"], sorted(order.index(x) for x in "ABC"))
        for k in range(len(order)-3):
            self.assertGreater(len(set(order[k:k+4])), 1)
        self.assertEqual(schedule(5, ["one"], hold=2), ["one"]*5)
        for bad in ((0, "A"), (2, ""), (2, "AA")):
            self.assertRaises(ValueError, schedule, *bad)

    def test_beats_cut_long_blocks_and_turns(self):
        def split(row):
            return [(a, a+3000, "x") for a in range(row["a"], row["b"], 3000)]

        rows = [dict(personagem=who, a=a, b=b) for who, a, b in
                (("NARRADOR", 0, 21000), ("Ana", 21000, 24000), ("Rui", 24000, 27000))]
        groups = beats(rows, split)
        self.assertEqual([c for g in groups for c in g],
                         [(r, *c) for r in rows for c in split(r)])
        self.assertLessEqual(max(g[-1][2]-g[0][1] for g in groups), 8000)
        for group in groups:
            self.assertLess(len({c[0]["personagem"] for c in group}-{"NARRADOR"}), 2)
        self.assertRaises(ValueError, beats, rows, split, 1000, 2000)

    def test_overlap(self):
        full = (1, (.5, .5))
        self.assertAlmostEqual(overlap(full, full), 1)
        self.assertAlmostEqual(overlap(full, (2, (0, 0))), .25)
        self.assertEqual(overlap((2, (0, 0)), (2, (1, 1))), 0)

    def test_one_image_changes_framing(self):
        faces = {"A": (.25, .35), "B": (.7, .4)}
        shots = [dict(image="x", faces=faces, speaker=who)
                 for who in (None, "A", "B", None, "A", "A", None, None, "B", None)]
        views = framings(shots)
        items = [dict(image="x", end_ms=1000*(i+1), **v) for i, v in enumerate(views)]
        self.assertEqual(repetition(items), dict(shots=10, longest_hold_ms=10000, similar_cuts=0))
        for shot, view in zip(shots, views):
            if shot["speaker"]:
                self.assertEqual(view["zoom"][0], view["zoom"][1])
                self.assertNotIn("focus_end", view)

    def test_heads_stay_whole(self):
        faces = {"A": (.3, .4)}
        self.assertEqual(cropped(faces, 1, (.5, .5)), 0)
        self.assertEqual(cropped(faces, 2, (.55, .5)), 1)
        self.assertEqual(cropped(faces, 2, (1, 1)), 0)
        shots = [dict(image="x", faces={"A": (.3, .4), "B": (.6, .4)}) for _ in range(6)]
        for view in framings(shots):
            self.assertEqual(cropped(shots[0]["faces"], view["zoom"][0], view["focus"]), 0)

    def test_small_files_limit_zoom(self):
        views = framings([dict(image="x", limit=1.1)]*8)
        self.assertLessEqual(max(max(v["zoom"]) for v in views), 1.1)

    def test_zooms_share_one_pace(self):
        for length in (2000, 6000):
            zoom = framings([dict(image="x", length=length)])[0]["zoom"]
            self.assertAlmostEqual((zoom[1]/zoom[0]-1)/length*1000, .015)
        self.assertLessEqual(framings([dict(image="x", length=60000)])[0]["zoom"][1], 1.12)

    def test_static_plan_is_flagged(self):
        items = [dict(image="x", end_ms=ms) for ms in (1000, 3000, 4000)]
        self.assertEqual(repetition(items), dict(shots=3, longest_hold_ms=4000, similar_cuts=2))
