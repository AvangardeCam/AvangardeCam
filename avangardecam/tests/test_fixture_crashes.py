# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The tool running into the fixture or the machine's table
(model.fixture_crashes): the model tests are plain Python (python3 -m
unittest avangardecam.tests.test_fixture_crashes), the engine ones need
FreeCADCmd (tests/run.py)."""

import math
import unittest

try:
    import FreeCAD
except ImportError:  # plain Python: only the model tests
    FreeCAD = None

from avangardecam.model import fixture_crashes as crashes
from avangardecam.model.stock import Bounds
from avangardecam.model.tools import Tool

JAW = Bounds(0.0, 0.0, -40.0, 100.0, 14.0, 0.0)  # its top at Z0, its face at Y0
CUTTER = (crashes.Band(0.0, 50.0, 5.0),)  # Ø10, 50 long


class TestFixtureCrashesModel(unittest.TestCase):
    def into(self, a, b, tool=CUTTER, box=JAW):
        return bool(crashes.into([a], [b], tool, box)[0])

    def test_through_and_over(self):
        self.assertTrue(self.into((-20, 7, -5), (120, 7, -5)), "through the jaw")
        self.assertFalse(self.into((-20, 7, 1), (120, 7, 1)), "over it")
        self.assertFalse(self.into((-20, 7, 0), (120, 7, 0)), "on its top: touching")
        self.assertTrue(self.into((-20, 7, -0.1), (120, 7, -0.1)), "0.1 mm into its top")
        self.assertFalse(self.into((-20, 7, -100), (120, 7, -100)), "under it, the tool too short to reach")
        self.assertTrue(self.into((-20, 7, -85), (120, 7, -85)), "under it, the tool's top in it")

    def test_beside(self):
        self.assertFalse(self.into((-20, -5, -5), (120, -5, -5)), "along its face, the tool's side on it")
        self.assertTrue(self.into((-20, -4, -5), (120, -4, -5)), "1 mm into its face")
        # past its corner: the tool round, 5 mm from the corner along the diagonal
        d = 5.0 / math.sqrt(2.0) + 0.1
        self.assertFalse(self.into((-d - 10, -d + 10, -5), (-d + 10, -d - 10, -5)), "past the corner, round")
        self.assertTrue(self.into((-20, 7, 5), (50, 7, -5)), "down into it, sloping")

    def test_arc_points(self):
        whole = crashes.arc_points((10.0, 0.0, 0.0), (10.0, 0.0, -2.0), (0.0, 0.0), True)
        self.assertAlmostEqual(min(p[0] for p in whole), -10.0, delta=0.02)
        self.assertEqual(whole[-1], (10.0, 0.0, -2.0))
        quarter = crashes.arc_points((10.0, 0.0, 0.0), (0.0, 10.0, 0.0), (0.0, 0.0), True)
        self.assertTrue(all(p[0] >= -1e-9 and p[1] >= -1e-9 for p in quarter), "ccw: the short way")
        other = crashes.arc_points((10.0, 0.0, 0.0), (0.0, 10.0, 0.0), (0.0, 0.0), False)
        self.assertAlmostEqual(min(p[1] for p in other), -10.0, delta=0.02)
        for p, q in zip(quarter[:-1], quarter[1:]):  # the chords stay near the arc
            middle = math.hypot((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0)
            self.assertLess(10.0 - middle, crashes.SAG_MM + 1e-9)

    def test_hits(self):
        jaw = crashes.Obstacle("Vise, fixed jaw", JAW)
        table = crashes.Obstacle("Machine table", Bounds(-500, -300, -160, 500, 300, -60))
        moves = [(0, [(-20, 7, 10), (-20, 7, -5)]), (1, [(-20, 7, -5), (120, 7, -5)]), (2, [(120, 7, -5), (120, 7, -6)]),
                 (3, [(120, 7, -6), (-20, 7, -6)])]  # fmt: skip
        found = crashes.hits([(0, CUTTER, moves), (1, None, moves)], [jaw, table])
        self.assertEqual(len(found), 1, "the table out of reach, no tool known: not checked")
        hit = found[0]
        self.assertEqual((hit.operation, hit.move, hit.obstacle, hit.moves), (0, 1, "Vise, fixed jaw", 2))
        self.assertEqual(hit.start, (-20, 7, -5))

    def test_the_simulations_tool(self):
        """The bands of the tool as the simulation has it: the cutting part,
        the shank up to the tool's length; a ball end in BAND_SPLIT bands."""
        from avangardecam.model import crashes as model_crashes
        from avangardecam.model import verify

        def bands(tool):
            return crashes.bands(verify.stock_tool(tool), model_crashes.shank_tool(tool))

        end_mill = Tool("T1", "Endmill", 10.0, cutting_length_mm=20.0, length_mm=60.0, shank_diameter_mm=12.0)
        self.assertEqual(bands(end_mill), (crashes.Band(0.0, 20.0, 5.0), crashes.Band(20.0, 60.0, 6.0)))
        self.assertEqual(bands(Tool("T2", "Endmill", 6.0, cutting_length_mm=10.0)), (crashes.Band(0.0, 10.0, 3.0), crashes.Band(10.0, 22.0, 3.0)))  # fmt: skip
        ball = bands(Tool("T3", "Ballend", 10.0, cutting_length_mm=20.0, length_mm=50.0))
        self.assertEqual(len(ball), crashes.BAND_SPLIT + 2)
        self.assertLess(ball[0].radius, 5.0)
        self.assertAlmostEqual(ball[crashes.BAND_SPLIT - 1].radius, 5.0)
        # a shank wider than the cutter, its tip under the jaw's top: the shank above the jaw's top misses it
        narrow = (crashes.Band(0.0, 10.0, 2.0), crashes.Band(10.0, 50.0, 8.0))
        self.assertFalse(self.into((-20, -3, -5), (120, -3, -5), narrow), "only the cutter at the jaw's height, beside it")
        self.assertTrue(self.into((-20, -3, -15), (120, -3, -15), narrow), "the wide shank down at the jaw")

    def test_checker(self):
        """As it plays: each operation and obstacle once."""
        jaw = crashes.Obstacle("Vise, fixed jaw", JAW)
        checker = crashes.Checker([jaw])
        self.assertEqual(checker.check(0, CUTTER, [(0, [(-20, 7, 10), (-20, 7, 5)])]), [])
        found = checker.check(0, CUTTER, [(1, [(-20, 7, -5), (120, 7, -5)])])
        self.assertEqual([(h.move, h.obstacle) for h in found], [(1, "Vise, fixed jaw")])
        self.assertEqual(checker.check(0, CUTTER, [(2, [(120, 7, -5), (-20, 7, -5)])]), [], "found once")
        self.assertEqual(len(checker.check(1, CUTTER, [(3, [(120, 7, -5), (-20, 7, -5)])])), 1, "another operation")


@unittest.skipIf(FreeCAD is None, "needs FreeCAD (run inside FreeCADCmd)")
class TestFixtureCrashesEngine(unittest.TestCase):
    """The plate of the adaptive tests (40 x 20, the stock 1 mm around and
    on top), faced: the tool goes out past the stock's sides, where the
    jaws are."""

    def setUp(self):
        from avangardecam.engine import facing as engine_facing
        from avangardecam.engine import freecad_cam as cam
        from avangardecam.model import facing, library
        from avangardecam.tests.test_engine import TestEngine
        from avangardecam.tests.test_model import LIBRARY

        self.cam = cam
        self.helpers = TestEngine("setUp")
        self.doc = FreeCAD.newDocument("AvangardeCamFixtureCrashes")
        self.helpers.doc = self.doc
        self.helpers.library = library.load(LIBRARY)
        self.plate, self.job, self.tc = self.helpers.adaptive_setup()
        engine_facing.add_facing(self.job, facing.Facing(), self.tc, self.plate, [self.helpers.floor(self.plate, 12.0)])
        self.doc.recompute()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def checked(self, machine=None):
        from avangardecam.engine import fixture_crashes, verify

        prepared = verify.prepare(self.job)
        return fixture_crashes.verify_hits(prepared.planned, fixture_crashes.obstacles(self.job, machine))

    def test_facing_and_the_jaws(self):
        from dataclasses import replace

        from avangardecam.engine import fixture_crashes, fixtures, playback
        from avangardecam.model import fixtures as model
        from avangardecam.model import machine_table

        self.assertEqual(self.checked(), ([], []), "no fixture: nothing to run into")
        stock = self.cam.stock_bounds(self.job)
        # jaws 1 mm under the stock's top: the facing (1 mm) passes over them
        height = stock.z_max - stock.z_min - 1.0
        low = model.vises(1, (model.Parallel(10.0, 28.0), model.Parallel(10.0, 28.0)), model.Vise(jaw_height_mm=28.0 + height))  # fmt: skip
        fixtures.set_fixture(self.job, low)
        self.assertEqual(self.checked(), ([], []), "the jaws' tops level with the face: touching")
        tall = replace(low, vises=(replace(low.vises[0], jaw_height_mm=28.0 + height + 5.0),))
        fixtures.set_fixture(self.job, tall)
        hits, tilted = self.checked()
        self.assertEqual(tilted, [])
        self.assertEqual(sorted(h.obstacle for h in hits), ["Vise, fixed jaw", "Vise, moving jaw"])
        # Play finds them too, as it plays: none before the facing starts
        prepared = playback.prepare(self.job)
        checker = fixture_crashes.PlayChecker(prepared.timeline, prepared.tools, fixture_crashes.obstacles(self.job, None))
        self.assertEqual(checker.upto(0.0), [])
        found = checker.upto(prepared.timeline.total_s)
        self.assertEqual(sorted(h.obstacle for h, _step in found), ["Vise, fixed jaw", "Vise, moving jaw"])
        self.assertEqual(checker.upto(prepared.timeline.total_s), [], "found once")
        # turned off: nothing
        fixtures.set_fixture(self.job, replace(tall, on=False))
        self.assertEqual(self.checked(), ([], []))
        # the table only when it is on; out of the facing's reach
        fixtures.set_fixture(self.job, replace(low, table=True))
        names = [o.name for o in fixture_crashes.obstacles(self.job, machine_table.BRIDGEPORT_V1000)]
        self.assertIn(fixture_crashes.TABLE, names)
        self.assertEqual(self.checked(machine_table.BRIDGEPORT_V1000), ([], []))


if __name__ == "__main__":
    unittest.main()
