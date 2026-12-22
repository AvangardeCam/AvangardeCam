# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Adaptive in an area with holes the operations before it made, drilled or
milled (engine.adaptive._without_empty, engine.op_stock,
model.start_stock.cleared). The model ones are plain Python with numpy:

    python3 -m unittest avangardecam.tests.test_cleared_before   (from src/Mod/AvangardeCam)

the engine ones run inside FreeCADCmd (avangardecam/tests/run.py) and are
skipped without FreeCAD.
"""

import unittest

import numpy as np

from avangardecam import stocklab
from avangardecam.model import crashes, operations, start_stock
from avangardecam.stocklab.section import contains, signed_area

try:
    import FreeCAD
except ImportError:
    FreeCAD = None


class ClearedTest(unittest.TestCase):
    def stock(self, *gone):
        """100 x 60 x 10, cells of 0.5 mm, without the material over where
        each of gone (a function of the arrays x, y) is True."""
        stock = stocklab.Stock.box((0, 0, -10), (100, 60, 0), 200)
        x, y = np.meshgrid(stock.centers(0), stock.centers(1), indexing="ij")
        for where in gone:
            stock.rays[2].hi[where(x, y)] = -10.0
        return stock

    def test_grown_mask(self):
        mask = np.random.default_rng(1).random((40, 31)) < 0.02
        p, q = np.nonzero(mask)
        u, v = np.meshgrid(np.arange(40), np.arange(31), indexing="ij")
        near = np.hypot((u[..., None] - p) * 1.0, (v[..., None] - q) * 0.7).min(axis=-1) <= 4.3
        np.testing.assert_array_equal(stocklab.grown_mask(mask, (1.0, 0.7), 4.3), near)

    def test_cleared_keeps_off_the_material(self):
        stock = self.stock(lambda x, y: (abs(x - 50) < 40) & (abs(y - 30) < 20))
        (loop,) = start_stock.cleared(stock, -9.0, 0.0, 12.0)
        self.assertGreaterEqual(loop[:, 0].min(), 22.0)
        self.assertLessEqual(loop[:, 1].max(), 38.0)
        self.assertAlmostEqual(signed_area(loop), 56.0 * 16.0, delta=2 * (56 + 16) * 1.5)
        self.assertEqual(start_stock.cleared(stock, -9.0, 0.0, 21.0), [])  # nowhere that far
        self.assertEqual(start_stock.cleared(stock, 1.0, 2.0, 1.0), [])  # over the stock: closed in by nothing

    def test_cleared_round_a_piece_of_material(self):
        stock = self.stock(lambda x, y: (abs(x - 50) < 40) & (abs(y - 30) < 20) & (np.hypot(x - 50, y - 30) > 3))
        loops = start_stock.cleared(stock, -9.0, 0.0, 5.0)
        self.assertEqual(sorted(np.sign([signed_area(loop) for loop in loops])), [-1.0, 1.0])
        self.assertEqual(contains(loops, [(50.0, 30.0), (50.0, 36.0), (50.0, 40.0)]).tolist(), [False, False, True])

    def test_open_to_the_edge_is_no_hole(self):
        self.assertEqual(start_stock.cleared(self.stock(lambda x, y: (x > 60) & (abs(y - 30) < 20)), -9.0, 0.0, 5.0), [])

    def test_holes_the_tool_does_not_go_into(self):
        def hole(x0, radius):
            return lambda x, y: np.hypot(x - x0, y - 30) < radius

        stock = self.stock(hole(20, 2.5), hole(60, 10.0))
        self.assertEqual(len(start_stock.area(stock, -9.0, 0.0)[1]), 2)
        (left,) = start_stock.area(stock, -9.0, 0.0, 12.0)[1]
        self.assertAlmostEqual(left[:, 0].mean(), 60.0, delta=1.0)
        self.assertEqual(start_stock.area(stock, -9.0, 0.0, 25.0)[1], [])


@unittest.skipIf(FreeCAD is None, "needs FreeCAD (run inside FreeCADCmd)")
class TestAdaptiveAfterHoles(unittest.TestCase):
    """A block 120 x 70 x 25 with a pocket 80 x 40 x 10 in its middle, a
    Ø12 tool."""

    def setUp(self):
        import Part

        from avangardecam.engine import freecad_cam as cam
        from avangardecam.engine import op_stock
        from avangardecam.tests.test_engine import TestEngine

        self.cam, self.op_stock = cam, op_stock
        self.helpers = TestEngine("setUp")
        self.helpers.setUp()
        self.doc = self.helpers.doc
        shape = Part.makeBox(120, 70, 25, FreeCAD.Vector(-60, -35, -25))
        shape = shape.cut(Part.makeBox(80, 40, 10, FreeCAD.Vector(-40, -20, -10)))
        self.block = self.doc.addObject("Part::Feature", "Block")
        self.block.Shape = shape
        self.doc.recompute()
        self.job = cam.new_setup(self.doc, FreeCAD.Placement(), [self.block])

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def tool(self, shape, diameter):
        from avangardecam import tool_library_path
        from avangardecam.model import library

        entry = next(
            e for e in library.load(tool_library_path()) if e.tool.shape == shape and abs(e.tool.diameter_mm - diameter) < 1e-9
        )
        return self.cam.library_tool(self.job, entry)  # the one there when it is in the project already

    def circles(self, diameter, *centres):
        import Part

        sketch = self.doc.addObject("Sketcher::SketchObject", "Circles")
        for x, y in centres:
            sketch.addGeometry(Part.Circle(FreeCAD.Vector(x, y, 0), FreeCAD.Vector(0, 0, 1), diameter / 2.0), False)
        self.doc.recompute()
        return sketch

    def drill(self, diameter, *centres):
        settings = operations.Drilling(-20.0, peck_mm=None, chip_break_mm=0)
        return self.cam.add_drilling(self.job, self.circles(diameter, *centres), settings, self.tool("Drill", diameter))

    def adaptive(self, pattern, picked=True):
        floor = next(
            "Face{}".format(i) for i, f in enumerate(self.block.Shape.Faces, start=1)
            if f.BoundBox.ZLength < 1e-9 and abs(f.BoundBox.ZMin + 10.0) < 1e-9
        )  # fmt: skip
        settings = operations.Adaptive(-10.0, finish_xy_mm=0.1, pattern=pattern)
        where = (self.block, [floor]) if picked else ()
        return self.cam.add_adaptive(self.job, settings, self.tool("Endmill", 12.0), *where)

    def left_mm2(self):
        """The material the setup's program leaves on the pocket's floor,
        0.3 mm off its walls and out of its corners (the tool is round)."""
        from avangardecam.engine import verify

        prepared = verify.prepare(self.job)
        material = start_stock.block(prepared.stock, prepared.start, 500)
        crashes.simulate(material, [p.operation for p in prepared.planned], [p.shank for p in prepared.planned])
        mask = stocklab.material_mask(material, "+Z", -9.9)
        x, y = np.meshgrid(material.centers(0), material.centers(1), indexing="ij")
        corners = (abs(x) > 33.5) & (abs(y) > 13.5)
        inside = (abs(x) < 39.7) & (abs(y) < 19.7) & ~corners
        return float((mask & inside).sum() * material.spacing[0] * material.spacing[1])

    def test_a_hole_milled_before_is_no_wall(self):
        """A Ø20 hole milled in the pocket: the Ø12 tool does not fit between
        it and the pocket's walls, and left 600 mm² of the pocket there
        without a word (2026-12-22)."""
        from avangardecam.engine import helix as engine_helix
        from avangardecam.model import helix

        circles = self.circles(20.0, (-20, 0))
        engine_helix.add_helix_milling(self.job, circles, helix.HelixMilling(depth_mm=-12.0), self.tool("Endmill", 12.0))
        for pattern in (operations.PATTERN_ADAPTIVE, operations.PATTERN_OFFSET):
            for picked in (True, False):
                with self.subTest(pattern=pattern, picked=picked):
                    op = self.adaptive(pattern, picked)
                    self.assertEqual(self.left_mm2(), 0.0)
                    self.cam.remove_operation(op)

    def test_drilled_holes_are_empty(self):
        """What a drilling took is no material for Adaptive, and no wall."""
        self.drill(20.0, (-20, 0))
        self.drill(5.0, (10, 5), (25, -8))
        op = self.adaptive(operations.PATTERN_ADAPTIVE)
        material = self.op_stock.before(op)
        for x, y, radius in ((-20, 0, 10.0), (10, 5, 2.5), (25, -8, 2.5)):
            (low, high), = material.ray_at(2, (x, y, 0.0))
            self.assertLess(high, -19.0)
            (low, high), = material.ray_at(2, (x + radius + 0.5, y, 0.0))
            self.assertAlmostEqual(high, 1.0, places=6)  # the stock 1 mm over the block
        self.assertEqual(self.left_mm2(), 0.0)

    def test_small_holes_drilled_before_change_nothing(self):
        """The tool goes over holes narrower than itself: the same path."""
        alone = self.adaptive(operations.PATTERN_ADAPTIVE)
        path = self.helpers.cuts(alone)
        self.cam.remove_operation(alone)
        self.drill(5.0, (10, 5), (25, -8))
        after = self.helpers.cuts(self.adaptive(operations.PATTERN_ADAPTIVE))
        self.assertEqual(sorted(path), sorted(after))
        for level in path:
            self.assertEqual(len(path[level]), len(after[level]))

    def test_a_place_cleared_before_is_left_out(self):
        """A pocket the same tool cleared before is not cleared again (what
        is left in its corners the tool does not get to), and a place cleared
        in an area is taken out of it."""
        import Part

        first = self.adaptive(operations.PATTERN_ADAPTIVE)
        whole = first.Path.Length
        again = self.adaptive(operations.PATTERN_ADAPTIVE)
        self.assertLess(sum(len(c) for c in self.helpers.cuts(again).values()), 5)  # nothing left
        self.assertGreater(whole, 1000.0)
        region = Part.makePlane(80, 40, FreeCAD.Vector(-40, -20, 0))
        empty = Part.makePlane(30, 4, FreeCAD.Vector(-15, -2, 0))
        from avangardecam.engine import adaptive

        self.assertAlmostEqual(adaptive._without_empty(region, empty, True).Area, 3200.0 - 120.0, places=6)
        self.assertAlmostEqual(adaptive._without_empty(region, None, True).Area, 3200.0, places=6)
        self.assertGreaterEqual(adaptive._reach(12.0, 0.1), 12.0 + 0.2)


if __name__ == "__main__":
    unittest.main()
