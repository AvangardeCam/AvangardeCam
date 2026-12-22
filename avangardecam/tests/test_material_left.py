# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Whether an area still has material for Adaptive (model.material_left),
and what it says of an area it has no path into (engine.adaptive_left).
The model ones are plain Python with numpy:

    python3 -m unittest avangardecam.tests.test_material_left   (from src/Mod/AvangardeCam)

the engine ones run inside FreeCADCmd (avangardecam/tests/run.py) and are
skipped without FreeCAD.
"""

import unittest

from avangardecam import stocklab
from avangardecam.model import material_left, operations
from avangardecam.model.stock import Bounds
from avangardecam.stocklab.cut import cut_line
from avangardecam.stocklab.tools import flat_end_mill

try:
    import FreeCAD
except ImportError:
    FreeCAD = None

PLATE = Bounds(-499.0, -76.5, -25.0, 499.0, 76.5, 0.0)


def _rectangle(x0, y0, x1, y1):
    return [(x0, y0, x1, y0), (x1, y1, x1, y0), (x1, y1, x0, y1), (x0, y0, x0, y1)]  # in any direction


class MaterialLeftTest(unittest.TestCase):
    def stock(self, cells=250):
        """The plate at cells of 4 mm (250 on its longest edge)."""
        return stocklab.Stock.box(PLATE[:3], PLATE[3:], cells)

    def test_cells_by_the_shape_of_the_stock(self):
        self.assertEqual(material_left.cells(Bounds(0, 0, 0, 100, 100, 100)), 250)
        self.assertEqual(material_left.cells(Bounds(0, 0, 0, 100, 100, 100), 150), 150)
        across = material_left.cells(PLATE)
        self.assertAlmostEqual(998.0 / across, 0.98, delta=0.02)
        for bounds in (PLATE, Bounds(0, 0, 0, 303, 96, 20), Bounds(0, 0, 0, 20, 20, 3000)):
            stock = stocklab.Stock.box(bounds[:3], bounds[3:], material_left.cells(bounds))
            rays = sum(family.shape[0] * family.shape[1] for family in stock.rays)
            self.assertAlmostEqual(rays / 187500.0, 1.0, delta=0.08)

    def test_a_notch_narrower_than_the_cells_would_tell(self):
        """20 x 11.5 mm full of material at cells of 4 mm: taken for empty
        before (2026-12-22), nearer than 11.4 mm to its edges."""
        stock = self.stock()
        self.assertTrue(material_left.found(stock, _rectangle(90.6, -76.5, 109.4, -65.6), True, -21.5, 0.0))
        self.assertFalse(material_left.found(stock, _rectangle(90.6, -76.5, 109.4, -65.6), True, 0.0, 5.0))  # over the stock
        self.assertFalse(material_left.found(stock, [], True, -21.5, 0.0))
        self.assertTrue(material_left.found(stock, [], False, -21.5, 0.0))  # nothing kept out

    def test_what_a_tool_left_beside_a_wall(self):
        """A slot 12 mm wide cut along X: between its walls nothing, whatever
        the cells; with 1 mm of the wall there is material."""
        for cells in (250, 1000):
            stock = self.stock(cells)
            cut_line(stock, flat_end_mill(12.0, 40.0), "+Z", (-100.0, 0.0, -10.0), (100.0, 0.0, -10.0))
            self.assertFalse(material_left.found(stock, _rectangle(-99.0, -5.9, 99.0, 5.9), True, -10.0, 0.0))
            self.assertTrue(material_left.found(stock, _rectangle(-99.0, -5.9, 99.0, 7.0), True, -10.0, 0.0))
            self.assertTrue(material_left.found(stock, _rectangle(-99.0, -5.9, 99.0, 5.9), True, -10.5, 0.0), "under its floor")

    def test_only_what_the_tool_gets_to(self):
        """Material in a corner the tool does not get to does not count."""
        stock = self.stock(1000)
        cut_line(stock, flat_end_mill(40.0, 40.0), "+Z", (-100.0, 0.0, -10.0), (100.0, 0.0, -10.0))
        slot = _rectangle(-119.0, -19.4, 119.0, 19.4)  # its ends are round: material in the corners
        self.assertTrue(material_left.found(stock, slot, True, -10.0, 0.0))
        self.assertFalse(material_left.found(stock, slot, True, -10.0, 0.0, lambda p: abs(p[:, 0]) <= 100.0))
        self.assertTrue(material_left.found(stock, slot, True, -10.0, 0.0, lambda p: p[:, 0] > 115.0))

    def test_outside_an_area(self):
        stock = self.stock()
        self.assertFalse(material_left.found(stock, _rectangle(-500.0, -77.0, 500.0, 77.0), False, -25.0, 0.0))
        self.assertTrue(material_left.found(stock, _rectangle(-500.0, -77.0, 500.0, 75.5), False, -25.0, 0.0))  # 1 mm on Y+


@unittest.skipIf(FreeCAD is None, "needs FreeCAD (run inside FreeCADCmd)")
class TestAdaptiveLeft(unittest.TestCase):
    """A plate 500 x 40 x 10, the stock 1 mm around and on top (cells of 2 mm
    at 250 on its longest edge), with a pocket 30 x 24 x 5 at x -200, a
    pocket 10 x 10 x 5 at x 0 and a slot 5 x 20 x 5 at x 200; a Ø6 tool."""

    def setUp(self):
        import Part

        from avangardecam.engine import adaptive_left
        from avangardecam.engine import freecad_cam as cam
        from avangardecam.tests.test_engine import TestEngine

        self.cam, self.left = cam, adaptive_left
        self.helpers = TestEngine("setUp")
        self.helpers.setUp()
        self.doc = self.helpers.doc
        shape = Part.makeBox(500, 40, 10, FreeCAD.Vector(-250, -20, 0))
        for x, width, height in ((-200, 30, 24), (0, 10, 10), (200, 5, 20)):
            shape = shape.cut(Part.makeBox(width, height, 5, FreeCAD.Vector(x - width / 2, -height / 2, 5)))
        self.plate = self.doc.addObject("Part::Feature", "Plate")
        self.plate.Shape = shape
        self.doc.recompute()
        self.job = cam.ensure_job(self.doc, [self.plate])
        self.tc = cam.add_tool(self.job, self.helpers.variant(5, "Aluminium"))

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def floor(self, x):
        for i, f in enumerate(self.plate.Shape.Faces, start=1):
            if f.BoundBox.ZLength < 1e-9 and abs(f.BoundBox.ZMin - 5.0) < 1e-9 and f.BoundBox.XMin < x < f.BoundBox.XMax:
                return "Face{}".format(i)
        raise AssertionError("no floor at x {}".format(x))

    def adaptive(self, x, tc=None):
        settings = operations.Adaptive(-5.0, z_step_mm=6.0, finish_xy_mm=0.1)
        return self.cam.add_adaptive(self.job, settings, tc or self.tc, self.plate, [self.floor(x)])

    def test_a_small_pocket_after_an_operation(self):
        """The pocket 10 x 10 is cleared after another operation as before
        it: the stock model's cells do not hide its material."""
        first = self.adaptive(0)
        alone = self.helpers.cuts(first)[-5.0]
        self.cam.remove_operation(first)
        self.adaptive(-200)
        op = self.adaptive(0)
        self.assertEqual(self.helpers.cuts(op).get(-5.0), alone)
        self.assertEqual(self.left.of(op), [])
        again = self.adaptive(-200)  # cleared already: no path round its walls
        self.assertLess(sum(1 for _ in self.helpers.cuts(again).get(-5.0, [])), 5)

    def test_a_floor_without_a_path_is_said(self):
        """A picked slot 5 mm wide and a Ø6 tool: no path, and the operation
        says where; with a Ø4 tool it is cleared and says nothing."""
        for before in (False, True):  # on the box stock, and after an operation
            if before:
                self.adaptive(-200)
            op = self.adaptive(200)
            self.assertEqual(self.helpers.cuts(op), {})
            (area,) = self.left.of(op)
            self.assertAlmostEqual(area.x_min, 197.5, delta=0.01)
            self.assertAlmostEqual(area.x_max, 202.5, delta=0.01)
            self.assertAlmostEqual(area.level, -5.0)
            self.assertIn("X 197.5 to 202.5", self.left.text([area]))
        smaller = self.adaptive(200, self.cam.add_tool(self.job, self.helpers.variant(3, "Aluminium")))
        self.assertIn(-5.0, self.helpers.cuts(smaller))
        self.assertEqual(self.left.of(smaller), [])
        self.assertEqual(self.left.text([]), "")

    def test_holes_smaller_than_the_tool_are_not_said(self):
        """Around the whole model a slot the tool does not fit in is no
        news (holes are drilled)."""
        op = self.cam.add_adaptive(self.job, operations.Adaptive(-5.0, z_step_mm=6.0, finish_xy_mm=0.1), self.tc)
        self.assertIn(-5.0, self.helpers.cuts(op))
        self.assertEqual(self.left.of(op), [])

    def test_shrunk_past_its_middle(self):
        """An area shrunk keeps off its edges, or nothing is left of it.
        FreeCAD's makeOffset2D gave a shelf 36 mm wide with small steps in
        its outline, shrunk by 33 mm, as a face 43 mm wide going 9 mm out
        of it (only with the outline's exact points: here a face that
        answers so), and at 7.4 mm two slivers beside the right one."""
        import Part

        from avangardecam.engine import adaptive_regions

        def plane(x0, y0, x1, y1):
            return Part.makePlane(x1 - x0, y1 - y0, FreeCAD.Vector(x0, y0, 0))

        shelf = plane(-60, 3, 60, 39)
        (left,) = adaptive_regions.shrunk(shelf, 7.4)
        self.assertAlmostEqual(left.Area, (120 - 14.8) * (36 - 14.8), places=3)
        self.assertEqual(adaptive_regions.shrunk(shelf, 33.0), [])
        self.assertEqual(adaptive_regions.shrunk(shelf, 0.0), [shelf])

        class Wrong:
            """The shelf, shrunk wrong."""

            def __init__(self, faces):
                self.Area, self.Edges, self.faces = shelf.Area, shelf.Edges, faces

            def makeOffset2D(self, _distance, join=0):
                return Part.makeCompound(self.faces)

        self.assertEqual(adaptive_regions.shrunk(Wrong([plane(-50, 6, 50, 49)]), 33.0), [])  # out of it
        self.assertEqual(adaptive_regions.shrunk(Wrong([plane(-50, 10, 50, 30)]), 17.0), [])  # too near its edges
        (kept,) = adaptive_regions.shrunk(Wrong([left, plane(52, 17, 54, 23)]), 7.4)
        self.assertAlmostEqual(kept.Area, left.Area, places=6)
