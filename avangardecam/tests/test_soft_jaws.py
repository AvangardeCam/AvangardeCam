# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Soft jaws cut to the part (model.soft_jaws, model.fixtures with soft
jaws): plain Python (python3 -m unittest avangardecam.tests.test_soft_jaws)."""

import math
import unittest
from dataclasses import replace

import numpy as np

try:
    import FreeCAD
except ImportError:  # plain Python: only the model tests
    FreeCAD = None

from avangardecam.model import fixtures, soft_jaws
from avangardecam.model.stock import Bounds

# the faces of a box as triangles, its corners numbered by bits (x, y, z)
_BOX_TRIANGLES = np.array(
    [
        (0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6),  # x low, x high
        (0, 1, 5), (0, 5, 4), (2, 6, 7), (2, 7, 3),  # y low, y high
        (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5),  # z low, z high
    ]
)  # fmt: skip


def bar_turned(length=80.0, side=20.0, degrees=45.0):
    """A square bar along X turned about X: its corners (vertices) and triangles."""
    corners = np.array([(x, y, z) for x in (0.0, length) for y in (-side / 2, side / 2) for z in (-side / 2, side / 2)])
    a = math.radians(degrees)
    turn = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    return corners @ turn.T, _BOX_TRIANGLES


def bounds_of(vertices):
    low, high = vertices.min(axis=0), vertices.max(axis=0)
    return Bounds(*low, *high)


class TestSoftJaws(unittest.TestCase):
    def test_section_of_a_bar_turned_45(self):
        """The bar's section across Y widens from its lowest edge up: at a
        height h over its lowest edge, 2 h wide (45° on each side)."""
        points, triangles = bar_turned()
        stock = bounds_of(points)
        bands = soft_jaws.mesh_bands(points, triangles, True, stock.z_min, stock.z_min + 10.0, band=1.0)
        self.assertEqual(len(bands), 10)
        for b in bands:
            h = b.z_max - stock.z_min  # the widest in the band: at its top
            self.assertAlmostEqual(b.high, h, places=6)
            self.assertAlmostEqual(b.low, -h, places=6)
        self.assertEqual(soft_jaws.mesh_bands(points, triangles, True, stock.z_max + 1.0, stock.z_max + 5.0), ())

    def test_cut_follows_the_part(self):
        """Each soft jaw cut where the part is (a V for the bar at 45°), full
        under it, a gap apart in the middle, the part held a third of its
        height when not said."""
        points, triangles = bar_turned()
        stock = bounds_of(points)
        soft = soft_jaws.SoftJaws(thickness_mm=25.0, height_mm=30.0, gap_mm=2.0)
        bands = soft_jaws.mesh_bands(points, triangles, True, stock.z_min, stock.z_max)
        found = soft_jaws.layout(soft, stock, True, bands)
        height = stock.z_max - stock.z_min  # 28.28
        self.assertAlmostEqual(found.held, round(height / 3.0, 1))
        self.assertAlmostEqual(found.top, stock.z_min + found.held)
        self.assertAlmostEqual(found.top - found.bottom, 30.0)
        self.assertEqual(found.thickness, 25.0)
        fixed = soft_jaws.pieces(found, 1)
        self.assertAlmostEqual(fixed[0][0], 1.0)  # under the part: whole, from the gap
        self.assertAlmostEqual(fixed[0][2], found.bottom)
        self.assertAlmostEqual(fixed[0][3], stock.z_min + 1.0, delta=0.5)  # until the part is wider than the gap
        self.assertAlmostEqual(fixed[-1][0], found.held, delta=soft_jaws.BAND_MM)  # at the top the V as wide as the part
        self.assertAlmostEqual(fixed[-1][1], 26.0)
        self.assertAlmostEqual(fixed[-1][3], found.top)
        moving = soft_jaws.pieces(found, -1)
        self.assertAlmostEqual(moving[-1][1], -found.held, delta=soft_jaws.BAND_MM)
        self.assertAlmostEqual(moving[-1][0], -26.0)

    def test_made_thicker_and_higher_for_the_part(self):
        stock = Bounds(0.0, 0.0, -20.0, 80.0, 70.0, 0.0)
        soft = soft_jaws.SoftJaws(thickness_mm=20.0, height_mm=10.0, held_mm=15.0)
        found = soft_jaws.layout(soft, stock, True)
        self.assertAlmostEqual(found.thickness, 35.0 - 1.0 + soft_jaws.MIN_WALL_MM)
        self.assertAlmostEqual(found.top - found.bottom, 15.0 + soft_jaws.MIN_FLOOR_MM)
        self.assertTrue(soft_jaws.wider(soft, found))
        with self.assertRaises(soft_jaws.SoftJawError):
            soft_jaws.SoftJaws(thickness_mm=0.0).validate()

    def test_vise_with_soft_jaws(self):
        """The vise snaps to the part as without soft jaws: the steel jaws
        behind the soft ones, no parallels, the grip the part's depth in
        them; saved with the fixture."""
        points, triangles = bar_turned()
        stock = bounds_of(points)
        soft = soft_jaws.SoftJaws(thickness_mm=25.0, height_mm=30.0, gap_mm=2.0, held_mm=8.0)
        fixture = fixtures.Fixture((replace(fixtures.nc_vise(), soft=soft),))
        bands = soft_jaws.mesh_bands(points, triangles, True, stock.z_min, stock.z_min + 8.0)
        found = fixtures.blocks(fixture, stock, bands)
        parts = {b.part for b in found}
        self.assertNotIn("parallel", parts)
        self.assertIn("soft jaw", parts)
        jaw = next(b.bounds for b in found if b.jaw == fixtures.FIXED and b.part == "jaw")
        self.assertAlmostEqual(jaw.y_min, 26.0)  # behind the fixed soft jaw: gap/2 + 25
        moving = next(b.bounds for b in found if b.jaw == fixtures.MOVING and b.part == "jaw")
        self.assertAlmostEqual(moving.y_max, -26.0)
        self.assertAlmostEqual(fixtures.opening(fixture, 0, stock, bands), 52.0)
        held, above = fixtures.grip(fixture, 0, fixtures.FIXED, stock, bands)
        self.assertAlmostEqual(held, 8.0)
        self.assertAlmostEqual(above, stock.z_max - stock.z_min - 8.0)
        body = next(b.bounds for b in found if b.part == "body")
        self.assertAlmostEqual(body.z_max, stock.z_min + 8.0 - 30.0)  # the seat under the soft jaws
        self.assertEqual(fixtures.from_text(fixtures.to_text(fixture)), fixture)
        with self.assertRaises(fixtures.FixtureError):
            fixtures.Fixture((replace(fixtures.nc_vise(), soft=soft_jaws.SoftJaws(height_mm=-1.0)),)).validate()


@unittest.skipIf(FreeCAD is None, "needs FreeCAD (run inside FreeCADCmd)")
class TestSoftJawsEngine(unittest.TestCase):
    """A bar 60 x 30 x 20 with a 45° chamfer 10 mm on its top back edge,
    clamped on the chamfer (Snap-0-Point on it), its blank the bar itself
    from a STEP file: the soft jaws are cut to it turned 45°."""

    def setUp(self):
        import os
        import tempfile

        import Part

        from avangardecam.engine import freecad_cam as cam
        from avangardecam.engine import geometry

        V = FreeCAD.Vector
        self.doc = FreeCAD.newDocument("AvangardeCamSoftJaws")
        shape = Part.makeBox(60, 30, 20, V(-30, -15, 0))
        edge = next(e for e in shape.Edges if abs(e.BoundBox.YMin - 15) < 1e-6 and abs(e.BoundBox.ZMin - 20) < 1e-6)
        shape = shape.makeChamfer(10, [edge])
        part = self.doc.addObject("Part::Feature", "Bar")
        part.Shape = shape
        self.doc.recompute()
        face = next(i for i, f in enumerate(part.Shape.Faces) if abs(f.normalAt(0, 0).y - f.normalAt(0, 0).z) < 1e-6 and f.normalAt(0, 0).y > 0.5)  # fmt: skip
        cam.ensure_job(self.doc, [part])
        self.job = cam.new_setup(self.doc, geometry.zero_on_face([part], part, "Face{}".format(face + 1)))
        self.path = os.path.join(tempfile.mkdtemp(), "bar.step")
        shape.exportStep(self.path)
        self.cam = cam

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def test_cut_at_45(self):
        from avangardecam.engine import fixtures as engine_fixtures
        from avangardecam.engine import next_setup

        next_setup.set_custom_stock(self.job, self.path)
        soft = soft_jaws.SoftJaws(thickness_mm=30.0, height_mm=40.0, gap_mm=2.0, held_mm=10.0)
        fixture = fixtures.Fixture((replace(fixtures.nc_vise(), soft=soft),))
        engine_fixtures.set_fixture(self.job, fixture)
        bands = engine_fixtures.section(self.job, fixture)
        self.assertTrue(bands)
        stock = self.cam.stock_bounds(self.job)
        # the bar turned 45°: its lowest edge, the section widening up as a V
        widths = [b.high - b.low for b in bands]
        self.assertLess(widths[0], 1.5)
        self.assertGreater(widths[-1], 15.0)
        self.assertTrue(all(b >= a - 1e-6 for a, b in zip(widths, widths[1:])))
        cut = [b for b in engine_fixtures.blocks(self.job) if b.part == "soft jaw" and b.jaw == fixtures.FIXED]
        self.assertGreater(len(cut), 5)  # stepped along the slant
        held, _above = engine_fixtures.grip(self.job, 0, fixtures.FIXED)
        self.assertAlmostEqual(held, 10.0)
        self.assertAlmostEqual(max(b.bounds.z_max for b in cut), stock.z_min + 10.0)
        self.assertIs(engine_fixtures.section(self.job, fixture), bands, "kept until the stock or the fixture changes")


if __name__ == "__main__":
    unittest.main()
