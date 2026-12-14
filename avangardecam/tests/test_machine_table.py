# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The machine's table under the fixture (model.machine_table): the model
tests are plain Python (python3 -m unittest
avangardecam.tests.test_machine_table), the engine one needs FreeCADCmd
(tests/run.py)."""

import unittest
from dataclasses import replace

try:
    import FreeCAD
except ImportError:  # plain Python: only the model tests
    FreeCAD = None

from avangardecam.model import fixtures
from avangardecam.model import machine_table as table
from avangardecam.model.stock import Bounds

# the flat bar of a synthetic example, 80 x 50 x 12: X 0..80, Y 0..50, Z -12..0
BAR = Bounds(0.0, 0.0, -12.0, 80.0, 50.0, 0.0)
MACHINE = table.BRIDGEPORT_V1000


class TestMachineTableModel(unittest.TestCase):
    def test_slots_from_the_middle(self):
        """18 x 5 x 100: five slots every 100 mm, the middle one in the table's
        axis; the lands at the long edges wider than those between the slots."""
        t = MACHINE.table
        self.assertEqual(t.slots(), (-200.0, -100.0, 0.0, 100.0, 200.0))
        widths = [b - a for a, b in t.lands()]
        self.assertEqual(widths, [91.0, 82.0, 82.0, 82.0, 82.0, 91.0])
        self.assertAlmostEqual(sum(widths) + t.slot_count * t.slot_width_mm, t.width_mm)

    def test_table_under_one_vise(self):
        """The table's top under the vise's bed, its middle under the vise."""
        vise = fixtures.blocks(fixtures.vises(1), BAR)
        top = table.under(vise)
        self.assertEqual(top, (40.0, 25.0, -62.0))  # the bed: X -27..107, Y -51..101, Z -62..-50
        found = table.blocks(MACHINE.table, top)
        self.assertEqual(len(found), 7)  # six lands and the base
        whole = [b.bounds for b in found]
        self.assertEqual(min(b.x_min for b in whole), 40.0 - 600.0)
        self.assertEqual(max(b.y_max for b in whole), 25.0 + 300.0)
        self.assertEqual(max(b.z_max for b in whole), -62.0)
        self.assertEqual(min(b.z_min for b in whole), -62.0 - 80.0)
        # the middle slot under the vise's middle: no land there
        self.assertFalse(any(b.y_min < 25.0 < b.y_max for b in whole if b.z_max == -62.0))

    def test_preset(self):
        """The setup's zero in REF: the table's top at REF Z -211.046, 62 mm
        under the zero; its middle at REF X 504.5, Y -303."""
        top = table.under(fixtures.blocks(fixtures.vises(2), BAR))
        self.assertEqual(top[:2], (40.0, 25.0))
        x, y, z = table.preset(MACHINE, top)
        self.assertAlmostEqual(x, 464.5)
        self.assertAlmostEqual(y, -328.0)
        self.assertAlmostEqual(z, -149.046)

    def test_table_under_the_nc_vise(self):
        """The NC vise stands on the table: the seat 100 mm over it."""
        nc = fixtures.blocks(fixtures.vises(1, vise=fixtures.nc_vise()), BAR)
        top = table.under(nc)
        self.assertEqual(top[2], -40.0 - 100.0)
        self.assertAlmostEqual(table.preset(MACHINE, top)[2], -211.046 + 140.0)

    def test_known_machines(self):
        self.assertIs(table.find("bridgeport_v1000"), MACHINE)
        self.assertIsNone(table.find("soraluce_t35"))  # its table not known yet
        self.assertIsNone(table.under([]))


@unittest.skipIf(FreeCAD is None, "needs FreeCAD (run inside FreeCADCmd)")
class TestMachineTableEngine(unittest.TestCase):
    """The part with holes of test_engine (40 x 20 x 12), Setup 1 from the top."""

    def setUp(self):
        from avangardecam.engine import freecad_cam as cam
        from avangardecam.tests.test_engine import TestEngine

        self.helpers = TestEngine("setUp")
        self.helpers.setUp()
        self.doc = self.helpers.doc
        self.job = cam.ensure_job(self.doc, [self.helpers.model_with_holes()])

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def test_table_under_the_setups_fixture(self):
        from avangardecam.engine import fixtures as engine_fixtures
        from avangardecam.engine import machine_table as engine

        self.assertEqual(engine.blocks(self.job, MACHINE), [])
        self.assertIsNone(engine.preset(self.job, MACHINE))
        engine_fixtures.set_fixture(self.job, fixtures.vises(1))
        self.assertEqual(engine.blocks(self.job, MACHINE), [], "the table not turned on")
        self.assertIsNotNone(engine.preset(self.job, MACHINE), "the preset all the same")
        engine_fixtures.set_fixture(self.job, replace(fixtures.vises(1), table=True))
        bed = next(b.bounds for b in engine_fixtures.blocks(self.job) if b.part == "bed")
        found = engine.blocks(self.job, MACHINE)
        self.assertEqual(len(found), 7)
        self.assertAlmostEqual(max(b.bounds.z_max for b in found), bed.z_min)
        self.assertEqual(engine.blocks(self.job, None), [])
        x, y, z = engine.preset(self.job, MACHINE)
        self.assertAlmostEqual(z, -211.046 - bed.z_min)
        self.assertAlmostEqual(x, 504.5 - (bed.x_min + bed.x_max) / 2.0)
        # the part with the vise moved X +30, Y -10 on the table: the table and the preset follow
        fixture = engine_fixtures.fixture_of(self.job)
        moved = fixture.with_part_moved(0, replace(fixture.vises[0], shift_x_mm=30.0, shift_y_mm=-10.0))
        engine_fixtures.set_fixture(self.job, moved)
        bx, by, bz = engine.preset(self.job, MACHINE)
        self.assertAlmostEqual(bx, x + 30.0)
        self.assertAlmostEqual(by, y - 10.0)
        self.assertAlmostEqual(bz, z)
        again = engine.blocks(self.job, MACHINE)
        self.assertAlmostEqual(again[0].bounds.x_min, found[0].bounds.x_min - 30.0)
        self.assertAlmostEqual(again[0].bounds.y_min, found[0].bounds.y_min + 10.0)
        # a vise moved alone goes on the table: the table stays under the part
        vise = engine_fixtures.fixture_of(self.job).vises[0]
        engine_fixtures.set_vise(self.job, 0, replace(vise, shift_x_mm=55.0))
        self.assertEqual(engine.preset(self.job, MACHINE), (bx, by, bz))
        engine_fixtures.set_fixture(self.job, replace(fixtures.vises(1), table=True, on=False))
        self.assertEqual(engine.blocks(self.job, MACHINE), [], "the fixture turned off: no table either")


if __name__ == "__main__":
    unittest.main()
