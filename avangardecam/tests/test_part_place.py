# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Move part: the part along the jaws of the fixture's vises and turned in
them (model.fixtures PartOut, engine.fixtures.place_part, ui.part_place):
plain Python (python3 -m unittest avangardecam.tests.test_part_place)."""

import unittest
from dataclasses import replace

try:
    import FreeCAD
except ImportError:  # plain Python: only the model tests
    FreeCAD = None

from avangardecam.model import fixtures
from avangardecam.model.stock import Bounds

STOCK = Bounds(-100.0, -15.0, -20.0, 100.0, 15.0, 0.0)  # 200 long along X, jaws across Y


def jaws(fixture, stock=STOCK):
    """(x_min, x_max) of each vise's fixed jaw."""
    return [(b.bounds.x_min, b.bounds.x_max) for b in fixtures.blocks(fixture, stock) if b.part == "jaw" and b.jaw == fixtures.FIXED]


class TestPartPlaceModel(unittest.TestCase):
    def test_sticks_out_as_asked(self):
        fixture = replace(fixtures.vises(1), part_out=fixtures.PartOut(1, 9.0))
        (x0, x1), = jaws(fixture)
        self.assertAlmostEqual(x1, 100.0 - 9.0)
        self.assertAlmostEqual(x1 - x0, 125.0)
        self.assertAlmostEqual(fixtures.overhang(fixture, 0, STOCK)[1], 9.0)
        self.assertAlmostEqual(fixtures.part_move(fixture, STOCK), -(100.0 - 9.0 - 62.5), msg="less out at X+: the part moved toward X-")
        inside = replace(fixture, part_out=fixtures.PartOut(-1, -5.0))
        self.assertAlmostEqual(jaws(inside)[0][0], -105.0, msg="minus: the part's end inside the jaw")
        # kept as asked: a longer stock still sticks out 9
        longer = Bounds(-100.0, -15.0, -20.0, 160.0, 15.0, 0.0)
        self.assertAlmostEqual(jaws(fixture, longer)[0][1], 151.0)
        self.assertEqual(fixtures.from_text(fixtures.to_text(fixture)), fixture)
        self.assertIsNone(fixtures.from_text(fixtures.to_text(fixtures.vises(1))).part_out)
        with self.assertRaises(fixtures.FixtureError):
            replace(fixture, part_out=fixtures.PartOut(0, 9.0)).validate()

    def test_more_vises_from_the_outermost_jaw(self):
        fixture = replace(fixtures.vises(2), part_out=fixtures.PartOut(-1, 20.0))
        found = jaws(fixture)
        self.assertAlmostEqual(min(x0 for x0, _ in found), -80.0)
        middle = jaws(fixtures.vises(2))
        self.assertAlmostEqual(found[1][0] - found[0][0], middle[1][0] - middle[0][0], msg="the vises go together")

    def test_move_and_overhang_go_together(self):
        fixture = fixtures.vises(1)
        self.assertAlmostEqual(fixtures.part_out_at(fixture, STOCK, 1), 37.5)
        out = fixtures.out_for_move(fixture, STOCK, 20.0)
        self.assertEqual(out, fixtures.PartOut(1, 57.5))
        out = fixtures.out_for_move(fixture, STOCK, -10.0)
        self.assertEqual(out, fixtures.PartOut(-1, 47.5))
        self.assertAlmostEqual(fixtures.part_move(replace(fixture, part_out=out), STOCK), -10.0)

    def test_a_vise_moved_alone_keeps_the_part(self):
        """Edit vise moves that vise only; the part's overhang is taken as it
        then is (repinned), the other vise stays."""
        fixture = replace(fixtures.vises(2), part_out=fixtures.PartOut(1, 10.0))
        before = jaws(fixture)
        vise = fixture.vises[1]
        edited = fixtures.repinned(fixture, fixture.with_vise(1, replace(vise, shift_x_mm=vise.shift_x_mm + 15.0)), STOCK)
        after = jaws(edited)
        self.assertAlmostEqual(after[0][0], before[0][0])
        self.assertAlmostEqual(after[1][0], before[1][0] + 15.0)
        self.assertEqual(edited.part_out, fixtures.PartOut(1, -5.0))
        # a vise copied: the others stay
        copied = fixtures.repinned(fixture, fixtures.copied(fixture, STOCK, 0), STOCK)
        self.assertAlmostEqual(jaws(copied)[0][0], before[0][0])
        self.assertAlmostEqual(jaws(copied)[2][0], before[1][0])
        # not repinned: the part moved itself
        moved = replace(fixture, part_out=fixtures.PartOut(1, 0.0))
        self.assertEqual(fixtures.repinned(fixture, moved, STOCK), moved)
        self.assertIsNone(fixtures.unmoved(fixture).part_out)


@unittest.skipIf(FreeCAD is None, "needs FreeCAD (run inside FreeCADCmd)")
class TestPartPlaceEngine(unittest.TestCase):
    """The part with holes of test_engine (40 x 20 x 12), Setup 1 from the top."""

    def setUp(self):
        from avangardecam.engine import freecad_cam as cam
        from avangardecam.tests.test_engine import TestEngine

        self.helpers = TestEngine("setUp")
        self.helpers.setUp()
        self.doc = self.helpers.doc
        self.cam = cam
        self.job = cam.ensure_job(self.doc, [self.helpers.model_with_holes()])

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def test_part_moved_and_turned(self):
        from avangardecam.engine import fixtures as engine
        from avangardecam.engine import machine_table
        from avangardecam.tests.test_machine_table import MACHINE

        engine.set_fixture(self.job, replace(fixtures.vises(1), table=True))
        table = machine_table.top(self.job)
        preset = machine_table.preset(self.job, MACHINE)
        engine.place_part(self.job, fixtures.PartOut(1, 9.0))
        stock = self.cam.stock_bounds(self.job)
        fixture = engine.fixture_of(self.job)
        self.assertAlmostEqual(fixtures.overhang(fixture, 0, stock)[1], 9.0)
        moved = fixtures.part_offset(fixture, stock)
        self.assertAlmostEqual(machine_table.top(self.job)[0], table[0] + moved, msg="the table goes with the vises")
        self.assertAlmostEqual(machine_table.preset(self.job, MACHINE)[0], preset[0] - moved, msg="the part elsewhere on the table")
        # Edit vise on it keeps the part where it sits
        vise = fixture.vises[0]
        engine.set_vise(self.job, 0, replace(vise, shift_z_mm=5.0))
        self.assertAlmostEqual(fixtures.overhang(engine.fixture_of(self.job), 0, stock)[1], 9.0)
        # turned 90° in the vise: the zero point turns, the part still sticks out 9 at X+
        engine.place_part(self.job, fixtures.PartOut(1, 9.0), 90.0)
        self.assertAlmostEqual(self.cam.zero_rotation(self.job) % 360.0, 90.0)
        stock = self.cam.stock_bounds(self.job)
        self.assertAlmostEqual(stock.x_max - stock.x_min, 22.0, places=3, msg="the 40 x 20 part now 20 long along X (+ allowances)")
        self.assertAlmostEqual(fixtures.overhang(engine.fixture_of(self.job), 0, stock)[1], 9.0)
        engine.place_part(self.job, None)
        self.assertIsNone(engine.fixture_of(self.job).part_out)


if __name__ == "__main__":
    unittest.main()
