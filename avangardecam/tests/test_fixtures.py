# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Fixture tests (Others > Fixture): the model ones are plain Python
(python3 -m unittest avangardecam.tests.test_fixtures), the engine ones
need FreeCADCmd (tests/run.py)."""

import unittest
from dataclasses import replace

try:
    import FreeCAD
except ImportError:  # plain Python: only the model tests
    FreeCAD = None

from avangardecam.model import fixtures
from avangardecam.model.stock import Bounds

# a stock 42 x 22 x 13: X -21..21, Y -11..11, Z 0..13
STOCK = Bounds(-21.0, -11.0, 0.0, 21.0, 11.0, 13.0)


def parts(vise, stock=STOCK):
    return {(b.jaw, b.part): b.bounds for b in fixtures.blocks(vise, stock)}


class TestFixturesModel(unittest.TestCase):
    def test_two_jaws_across_y(self):
        vise = fixtures.two_jaws(fixtures.Parallel(8.0, 40.0))
        found = parts(vise)
        self.assertEqual(len(found), 4)
        # the stock rests on the parallels: the bed 40 under it
        self.assertEqual(fixtures.bed_z(vise, STOCK), -40.0)
        # the fixed jaw behind the stock (Y+), the moving one in front, 150 wide in the middle
        self.assertEqual(found[(0, "jaw")], Bounds(-75.0, 11.0, -40.0, 75.0, 31.0, 10.0))
        self.assertEqual(found[(1, "jaw")], Bounds(-75.0, -31.0, -40.0, 75.0, -11.0, 10.0))
        # each parallel on the inside of its jaw, under the stock
        self.assertEqual(found[(0, "parallel")], Bounds(-75.0, 3.0, -40.0, 75.0, 11.0, 0.0))
        self.assertEqual(found[(1, "parallel")], Bounds(-75.0, -11.0, -40.0, 75.0, -3.0, 0.0))
        # the jaws 50 high hold 10 of the stock, 3 stand above them
        self.assertEqual(fixtures.grip(vise, 0, STOCK), (10.0, 3.0))

    def test_one_jaw_across_x(self):
        vise = replace(fixtures.one_jaw(fixtures.Parallel(5.0, 30.0)), along=fixtures.ALONG_X)
        found = parts(vise)
        self.assertEqual(set(found), {(0, "jaw"), (0, "parallel")})
        self.assertEqual(found[(0, "jaw")], Bounds(21.0, -75.0, -30.0, 41.0, 75.0, 20.0))
        self.assertEqual(found[(0, "parallel")], Bounds(16.0, -75.0, -30.0, 21.0, 75.0, 0.0))
        self.assertEqual(fixtures.jaw_name(vise, 0), "Jaw")

    def test_each_jaw_on_its_own(self):
        """A lower parallel leaves a gap under the stock; a jaw moved takes its
        parallel along, the other jaw stays."""
        low = fixtures.Jaw(parallel=fixtures.Parallel(8.0, 30.0), shift_x_mm=5.0, shift_z_mm=-2.0)
        vise = fixtures.two_jaws(fixtures.Parallel(8.0, 40.0)).with_jaw(fixtures.MOVING, low)
        found = parts(vise)
        self.assertEqual(found[(1, "parallel")], Bounds(-70.0, -11.0, -42.0, 80.0, -3.0, -12.0))
        self.assertEqual(found[(1, "jaw")], Bounds(-70.0, -31.0, -42.0, 80.0, -11.0, 8.0))
        self.assertEqual(found[(0, "jaw")], Bounds(-75.0, 11.0, -40.0, 75.0, 31.0, 10.0))
        self.assertEqual(fixtures.grip(vise, 1, STOCK), (8.0, 5.0))

    def test_no_parallels_and_no_grip(self):
        vise = fixtures.two_jaws(None)
        self.assertEqual(fixtures.bed_z(vise, STOCK), 0.0)
        self.assertEqual(len(parts(vise)), 2)
        high = fixtures.two_jaws(fixtures.Parallel(8.0, 60.0))
        held, above = fixtures.grip(high, 0, STOCK)
        self.assertEqual(held, 0.0)
        self.assertEqual(above, 23.0)

    def test_saved_as_text(self):
        vise = fixtures.two_jaws().with_jaw(1, fixtures.Jaw(parallel=None, shift_y_mm=-3.5))
        vise = replace(vise, along=fixtures.ALONG_X)
        self.assertEqual(fixtures.from_text(fixtures.to_text(vise)), vise)
        self.assertIsNone(fixtures.from_text(""))
        self.assertIsNone(fixtures.from_text("not json"))

    def test_validation(self):
        with self.assertRaises(fixtures.FixtureError):
            fixtures.Vise(()).validate()
        with self.assertRaises(fixtures.FixtureError):
            fixtures.two_jaws(fixtures.Parallel(0.0, 30.0)).validate()
        with self.assertRaises(fixtures.FixtureError):
            fixtures.Vise((fixtures.Jaw(height_mm=-1.0),)).validate()
        fixtures.two_jaws().validate()


@unittest.skipIf(FreeCAD is None, "needs FreeCAD (run inside FreeCADCmd)")
class TestFixturesEngine(unittest.TestCase):
    """The part with holes of test_engine (40 x 20 x 12), Setup 1 from the
    top with the default stock (1 mm around, 1 on top)."""

    def setUp(self):
        from avangardecam.engine import fixtures as engine
        from avangardecam.engine import freecad_cam as cam
        from avangardecam.tests.test_engine import TestEngine

        self.cam, self.engine = cam, engine
        self.helpers = TestEngine("setUp")
        self.helpers.setUp()
        self.doc = self.helpers.doc
        self.job = cam.ensure_job(self.doc, [self.helpers.model_with_holes()])

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def test_vise_on_the_setup(self):
        from avangardecam.engine import ProjectError

        self.assertIsNone(self.engine.vise_of(self.job))
        self.assertEqual(self.engine.blocks(self.job), [])
        vise = fixtures.two_jaws(fixtures.Parallel(8.0, 40.0))
        self.doc.openTransaction("Fixture")
        self.engine.set_vise(self.job, vise)
        self.doc.commitTransaction()
        self.assertEqual(self.engine.vise_of(self.job), vise)
        stock = self.cam.stock_bounds(self.job)
        jaw = next(b.bounds for b in self.engine.blocks(self.job) if b.jaw == 1 and b.part == "jaw")
        self.assertAlmostEqual(jaw.y_max, stock.y_min)
        self.assertAlmostEqual(jaw.z_min, stock.z_min - 40.0)
        self.assertEqual(len(self.engine.shapes(self.job)), 4)
        # each jaw on its own
        self.engine.set_jaw(self.job, 1, fixtures.Jaw(parallel=None, shift_y_mm=-2.0))
        self.assertIsNone(self.engine.vise_of(self.job).jaws[1].parallel)
        self.assertEqual(self.engine.vise_of(self.job).jaws[0], vise.jaws[0])
        with self.assertRaises(ProjectError):
            self.engine.set_jaw(self.job, 2, fixtures.Jaw())
        with self.assertRaises(ProjectError):
            self.engine.set_vise(self.job, fixtures.two_jaws(fixtures.Parallel(-1.0, 3.0)))
        # the vise follows the stock: 5 mm more on the front side
        from avangardecam.model import stock as model_stock

        self.cam.set_stock(self.job, model_stock.BoxStock(y_neg_mm=6.0))
        jaw = next(b.bounds for b in self.engine.blocks(self.job) if b.jaw == 1 and b.part == "jaw")
        self.assertAlmostEqual(jaw.y_max, self.cam.stock_bounds(self.job).y_min - 2.0)
        self.engine.remove(self.job)
        self.assertIsNone(self.engine.vise_of(self.job))
        # saved with the file
        import os
        import tempfile

        self.engine.set_vise(self.job, vise)
        path = os.path.join(tempfile.mkdtemp(), "vise.FCStd")
        self.doc.saveAs(path)
        name = self.doc.Name
        FreeCAD.closeDocument(name)
        self.doc = FreeCAD.openDocument(path)
        job = self.cam.find_job(self.doc)
        self.assertEqual(self.engine.vise_of(job), vise)


if __name__ == "__main__":
    unittest.main()
