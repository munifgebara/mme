from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from mme.parallax import depth_at, frames, moves, room
from mme.render import render
from mme.sync import verify_mp4
from mme.timeline import load
from mme.variety import window

READY = find_spec("cv2") and find_spec("numpy")


class RoomTest(unittest.TestCase):
    def test_no_border(self):
        for zoom in ([1, 1.07], [1.5, 1.5], [1.18, 1]):
            for focus in ([.5, .5], [0, 1], [1, 0]):
                view = room(dict(zoom=zoom, focus=focus), [.06, 0, .03], .4)
                for z in view["zoom"]:
                    left, top, size = window(z, view["focus"])
                    # Worst case: depth 1 or 0 at the first or last frame.
                    self.assertGreaterEqual(left+1e-9, .045*.6)
                    self.assertLessEqual(left+size, 1-.045*.6+1e-9)
                    self.assertGreaterEqual(top+1e-9, .015*.6)

    def test_roomy_view_is_kept(self):
        view = dict(zoom=[1.5, 1.6], focus=[.4, .5])
        self.assertEqual(room(view, [.02, 0, 0], .5), view)


@unittest.skipUnless(READY, "NumPy and OpenCV")
class ParallaxTest(unittest.TestCase):
    def setUp(self):
        import cv2
        import numpy as np

        self.np = np
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # A red post in front of a blue wall with a white mark.
        image = np.zeros((720, 1280, 3), np.uint8)
        image[:] = 160, 40, 20
        image[300:420, 300:340] = 255
        image[100:720, 600:680] = 20, 20, 220
        depth = np.full((360, 640), .1, np.float32)
        depth[50:, 300:340] = .9
        matte = np.zeros((360, 640), np.float32)
        matte[50:, 300:340] = 1
        from mme.depth import PARTS, split
        self.planes = split(image, depth, matte)
        self.scene = self.root/"post"
        self.scene.mkdir()
        for name, plane in self.planes.items():
            cv2.imwrite(str(self.scene/PARTS[name]), plane)
        cv2.imwrite(str(self.root/"post.png"), image)

    def plan(self, **more):
        path = self.root/"test.json"
        shot = dict(image="post.png", end_ms=1000, zoom=[1.2, 1.2],
                    parallax=dict(dict(scene="post"), **more))
        path.write_text(json.dumps(dict(version=1, fps=12, shots=[shot])))
        return load(path)

    def centers(self, frame):
        """Columns of the red post and of the white mark on one row."""
        row = frame[360].astype(int)
        red = self.np.flatnonzero((row[:, 2] > 130) & (row[:, 1] < 90))
        white = self.np.flatnonzero(row.min(axis=1) > 160)
        return red.mean(), white.mean()

    def test_split_completes_the_wall(self):
        wall = self.planes["plate"][200:700, 560:720].astype(int)
        self.assertLess(abs(wall-self.np.array([160, 40, 20])).max(), 12)
        self.assertGreater(self.planes["front"][400, 640, 3], 250)
        self.assertEqual(self.planes["front"][400, 100, 3], 0)

    def test_forced_areas_and_scraps(self):
        from mme.depth import split
        image = self.np.full((720, 1280, 3), 128, self.np.uint8)
        depth = self.np.full((360, 640), .1, self.np.float32)
        matte = self.np.zeros((360, 640), self.np.float32)
        matte[100:300, 300:400] = 1
        matte[50:62, 100:112] = 1  # a scrap, about .06% of the panel
        box = lambda x: [(x, .4), (x+.1, .4), (x+.1, .7), (x, .7)]
        alpha = lambda **more: split(image, depth, matte, **more)["front"][..., 3]
        plain = alpha()
        self.assertGreater(plain[400, 700], 250)
        self.assertEqual(plain[112, 212], 0)
        self.assertEqual(plain[400, 1090], 0)
        self.assertGreater(alpha(solid_areas=[box(.8)])[400, 1090], 250)
        self.assertLess(alpha(far_areas=[box(.5)])[400, 700], 5)

    def test_planes_slide_and_pivot_holds(self):
        shot = self.plan(move=[.05, 0, 0], pivot=.9).shots[0]
        clip = list(frames(shot, 720))
        self.assertEqual((len(clip), clip[0].shape), (12, (720, 1280, 3)))
        posts, marks = zip(*map(self.centers, clip))
        self.assertLess(max(posts)-min(posts), 1)
        # Depth .1 against pivot .9: the mark crosses .8*.05 of the zoomed width.
        self.assertAlmostEqual(marks[0]-marks[-1], .8*.05*1280*1.2, delta=2)
        steps = self.np.diff(marks)
        # Positions are measured in whole pixels.
        self.assertLessEqual(steps.max()-steps.min(), 1)

    def test_still_camera_matches_ffmpeg(self):
        plan = self.plan()
        paths = self.root/"depth.mp4", self.root/"flat.mp4"
        render(plan, paths[0])
        self.assertLessEqual(verify_mp4(paths[0], plan), 1000/12)
        data = json.loads((self.root/"test.json").read_text())
        del data["shots"][0]["parallax"]
        (self.root/"flat.json").write_text(json.dumps(data))
        render(load(self.root/"flat.json"), paths[1])
        a, b = (self.np.frombuffer(subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(p), "-frames:v", "1", "-f", "rawvideo",
             "-pix_fmt", "gray", "-"]), self.np.uint8).astype(int) for p in paths)
        self.assertLess(abs(a-b).mean(), 1.5)

    def test_change_of_move_makes_a_new_segment(self):
        for i, move in enumerate(([0, 0, 0], [.02, 0, 0])):
            render(self.plan(move=move), self.root/f"{i}.mp4")
        self.assertEqual(len(list((self.root/".mme-cache").glob("*.mp4"))), 2)

    def test_moves(self):
        faces = dict(Ana=(.5, .5))
        shots = [dict(scene=self.scene, length=4000, faces=faces, speaker="Ana"),
                 dict(scene=self.scene, length=60000, faces=faces), dict(length=4000)]
        views = [dict(zoom=[1.5, 1.5], focus=[.5, .5]), dict(zoom=[1, 1.07], focus=[.5, .5]),
                 dict(zoom=[1, 1], focus=[.5, .5])]
        first, second, third = moves(shots, views)
        self.assertAlmostEqual(first["parallax"]["pivot"], depth_at(self.scene, (.5, .5)), 3)
        self.assertGreater(first["parallax"]["pivot"], .85)
        self.assertEqual(first["parallax"]["move"][2], 0)
        self.assertLess(first["parallax"]["move"][0]*second["parallax"]["move"][0], 0)
        self.assertLessEqual(abs(second["parallax"]["move"][0]), .06)
        self.assertEqual(third, views[2])

    def test_tight_and_calm_shots_slide_less(self):
        def travel(zoom, **more):
            view = dict(zoom=[zoom, zoom], focus=[.5, .5])
            shot = dict(scene=self.scene, length=4000, **more)
            return abs(moves([shot], [view])[0]["parallax"]["move"][0])
        self.assertAlmostEqual(travel(3.6), travel(1.5)/2, 5)
        self.assertAlmostEqual(travel(1.5, depth_scale=.5), travel(1.5)/2, 5)

    def test_person_in_the_backdrop_stays_sharp_and_still(self):
        view = dict(zoom=[1.5, 1.5], focus=[.5, .5])
        near, far = (moves([dict(scene=self.scene, length=4000, speaker="Ana",
                                 faces=dict(Ana=point))], [view])[0]["parallax"]
                     for point in ((.5, .5), (.25, .5)))
        self.assertGreater(near["defocus"], 0)
        self.assertEqual(far["defocus"], 0)
        self.assertLess(far["pivot"], .2)

    def test_empty_insert_stays_sharp(self):
        def soft(x):
            view = dict(zoom=[2.5, 2.5], focus=[x, .5])
            return moves([dict(scene=self.scene, length=4000)], [view])[0]["parallax"]["defocus"]
        self.assertGreater(soft(.5), 0)
        self.assertEqual(soft(.2), 0)

    def test_bad_values(self):
        for bad in (dict(scene="none"), dict(scene=1), dict(move=[1, 0, 0]), dict(move=[0, 0]),
                    dict(pivot=True), dict(defocus=-1), dict(extra=1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.plan(**bad)


if __name__ == "__main__":
    unittest.main()
