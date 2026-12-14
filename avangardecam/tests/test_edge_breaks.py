# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Deburring found by Verify (model.edge_breaks): the model tests are
plain Python (python3 -m unittest avangardecam.tests.test_edge_breaks),
the engine ones need FreeCADCmd (tests/run.py)."""

import math
import unittest

import numpy as np

try:
    import FreeCAD
except ImportError:  # plain Python: only the model tests
    FreeCAD = None

from avangardecam import stocklab
from avangardecam.model import edge_breaks
from avangardecam.model import verify as model_verify
from avangardecam.stocklab import tools as stock_tools

# a part 50 x 20 x 10, its top at Z0; the edge along X at its back top (Y20 Z0)
TOP_BACK = edge_breaks.Edge(
    "Edge top back", np.array([(x, 20.0, 0.0) for x in np.arange(0.25, 50.0, 0.5)]),
    np.array([((0.0, 1.0, 0.0), (0.0, 0.0, 1.0))] * 100), 50.0,
)  # fmt: skip
# its vertical edge at the back right (X50 Y20)
BACK_RIGHT = edge_breaks.Edge(
    "Edge back right", np.array([(50.0, 20.0, z) for z in np.arange(-9.75, 0.0, 0.5)]),
    np.array([((1.0, 0.0, 0.0), (0.0, 1.0, 0.0))] * 20), 10.0,
)  # fmt: skip
CHAMFER = stock_tools.chamfer_mill(6.0, 90.0, 10.0)
MILL = stock_tools.flat_end_mill(6.0, 18.0)


def chamfered(leg=0.2, start=-10.0, end=60.0):
    """A 90 degree chamfer mill along the back top edge: a leg x 45 degree chamfer."""
    # its cone y + z = 20 + 1 - tip, through (20 - leg, 0): tip at Z -(1 + leg)
    return stocklab.Operation(CHAMFER, "+Z", [stocklab.Line((start, 21.0, -1.0 - leg), (end, 21.0, -1.0 - leg))], "Deburr")


def contour(corner=0.0):
    """A Ø6 end mill along the back (Y20), round the back right corner,
    down the right side (X50), the corner rounded off by `corner`."""
    z = -11.0
    r = 3.0 + corner
    c = (50.0 - corner, 20.0 - corner, z)
    moves = [stocklab.Line((-10.0, c[1] + r, z), (c[0], c[1] + r, z))]
    moves.append(stocklab.Arc((c[0], c[1] + r, z), (c[0] + r, c[1], z), (c[0], c[1], 0.0), ccw=False))
    moves.append(stocklab.Line((c[0] + r, c[1], z), (c[0] + r, -10.0, z)))
    return stocklab.Operation(MILL, "+Z", moves, "Contour")


class TestEdgeBreaksModel(unittest.TestCase):
    def test_chamfer(self):
        [found] = edge_breaks.check([TOP_BACK], ["Deburr"], [chamfered()])
        self.assertEqual(found.status, edge_breaks.BROKEN)
        self.assertAlmostEqual(found.size_mm, 0.2, places=3)
        self.assertAlmostEqual(found.deepest_mm, 0.2 / math.sqrt(2.0), places=3)
        self.assertEqual(found.operation, "Deburr")
        self.assertAlmostEqual(found.length_mm, 50.0)

    def test_too_deep(self):
        """Up to 0.35 x 45 degrees a break (technologist: a greater one is mostly on the model)."""
        [found] = edge_breaks.check([TOP_BACK], ["Deburr"], [chamfered(0.35)])
        self.assertEqual(found.status, edge_breaks.BROKEN)
        self.assertAlmostEqual(found.size_mm, 0.35, places=3)
        self.assertEqual(edge_breaks.check([TOP_BACK], ["Deburr"], [chamfered(0.4)]), [], "0.4 x 45: too deep")
        self.assertEqual(edge_breaks.check([TOP_BACK], ["Deburr"], [chamfered(1.0)]), [])

    def test_too_small_a_chamfer(self):
        [found] = edge_breaks.check([TOP_BACK], ["Deburr"], [chamfered(0.02)])
        self.assertEqual(found.status, edge_breaks.SHARP, "0.014 mm off the edge: still sharp")

    def test_partly(self):
        faced = stocklab.Operation(MILL, "+Z", [stocklab.Line((-10.0, 19.0, 0.0), (60.0, 19.0, 0.0))], "Facing")
        [found] = edge_breaks.check([TOP_BACK], ["Deburr"], [chamfered(start=-10.0, end=20.0)])
        self.assertEqual(found.status, edge_breaks.BROKEN, "the rest of it not made here")
        self.assertAlmostEqual(found.made_mm, 20.5, delta=1.0)
        [found] = edge_breaks.check([TOP_BACK], ["Facing", "Deburr"], [faced, chamfered(start=-10.0, end=20.0)])
        self.assertEqual(found.status, edge_breaks.PARTLY)
        # up to X20, and past it as far as the cone reaches the edge (1.2 across, 1 from its axis)
        self.assertAlmostEqual(found.broken, 20.5 / 50.0, delta=0.02)

    def test_rounded_corner(self):
        """A contour rounded off R0.2 at the corner (GRAT-05) breaks its
        vertical edge, 0.2 (sqrt 2 - 1) = 0.083 mm; the top edge along the
        back is cut and left sharp."""
        found = {b.edge: b for b in edge_breaks.check([TOP_BACK, BACK_RIGHT], ["Contour"], [contour(0.2)])}
        self.assertEqual(found["Edge back right"].status, edge_breaks.BROKEN)
        self.assertAlmostEqual(found["Edge back right"].deepest_mm, 0.2 * (math.sqrt(2.0) - 1.0), places=3)
        self.assertAlmostEqual(found["Edge back right"].size_mm, 0.2 * (2.0 - math.sqrt(2.0)), delta=0.002)  # the arc as chords
        self.assertEqual(found["Edge top back"].status, edge_breaks.SHARP)

    def test_sharp_corner(self):
        found = {b.edge: b for b in edge_breaks.check([TOP_BACK, BACK_RIGHT], ["Contour"], [contour(0.0)])}
        self.assertEqual(found["Edge back right"].status, edge_breaks.SHARP)

    def test_not_reached(self):
        far = stocklab.Operation(MILL, "+Z", [stocklab.Line((-10.0, -10.0, -11.0), (60.0, -10.0, -11.0))], "Front")
        self.assertEqual(edge_breaks.check([TOP_BACK, BACK_RIGHT], ["Front"], [far]), [])

    def test_sharp_first(self):
        found = edge_breaks.check([TOP_BACK, BACK_RIGHT], ["Deburr", "Contour"], [chamfered(), contour(0.0)])
        self.assertEqual([b.status for b in found], [edge_breaks.SHARP, edge_breaks.BROKEN])

    def test_later(self):
        """Left sharp here, broken in a later setup: not to deburr by hand."""
        here = edge_breaks.check([TOP_BACK, BACK_RIGHT], ["Contour"], [contour(0.0)])
        found = {b.edge: b for b in edge_breaks.later(here, [("Setup 2", [TOP_BACK], ["Deburr"], [chamfered()])])}
        self.assertEqual(found["Edge top back"].later, "Setup 2: Deburr")
        self.assertEqual(found["Edge back right"].later, "")

    def test_not_gouges(self):
        points = np.array([(10.0, 19.9, 0.0), (10.0, 10.0, 0.0), (10.0, 19.9, -0.05), (10.0, 19.0, 0.0)])
        gouges = model_verify.stock_verify.Gouges(points, np.array([0.07, 0.07, 0.2, 0.6]), 0.01, np.zeros(4, int))
        breaks = edge_breaks.check([TOP_BACK], ["Deburr"], [chamfered()])
        kept = edge_breaks.not_gouges(gouges, breaks)
        self.assertEqual(kept.too_deep().tolist(), [False, True, True, True],
                         "beside the edge; far from it; deeper than the chamfer cut the edge; too deep for a break")  # fmt: skip
        # at the corner of a chamfered edge and one rounded R0.2: as deep as the chamfer
        both = edge_breaks.check([TOP_BACK, BACK_RIGHT], ["Deburr", "Contour"], [chamfered(), contour(0.2)])
        corner = model_verify.stock_verify.Gouges(np.array([(49.95, 19.95, -0.05)]), np.array([0.14]), 0.01, np.zeros(1, int))
        self.assertFalse(edge_breaks.not_gouges(corner, both).too_deep().any())
        sharp = edge_breaks.check([TOP_BACK], ["Contour"], [contour(0.0)])
        self.assertEqual(edge_breaks.not_gouges(gouges, sharp).too_deep().tolist(), [True, True, True, True])

    def test_verify(self):
        """Verify with the edges: the chamfer is no longer too deep."""
        from avangardecam.model import nc
        from avangardecam.model.stock import Bounds
        from avangardecam.tests.test_verify import box_mesh

        vertices, triangles = box_mesh((0.0, 0.0, -10.0), (50.0, 20.0, 0.0))
        planned = [model_verify.Planned("Deburr", nc.DEBURRING, chamfered(), ())]
        stock = Bounds(0.0, 0.0, -10.0, 50.0, 20.0, 0.0)
        bare = model_verify.verify(stock, vertices, triangles, planned, resolution=60)
        self.assertEqual(len(bare.gouges), 1, "without the edges the chamfer is too deep")
        result = model_verify.verify(stock, vertices, triangles, planned, resolution=60, edges=[TOP_BACK])
        self.assertEqual(result.gouges, ())
        self.assertEqual([b.status for b in result.breaks], [edge_breaks.BROKEN])


@unittest.skipIf(FreeCAD is None, "needs FreeCAD")
class TestEdgeBreaksEngine(unittest.TestCase):
    def test_edges_of_a_slotted_block(self):
        """A block 50 x 20 x 10 with a slot 10 wide, 5 deep across its top:
        its convex edges only, not the two in the slot's bottom corners."""
        import Part

        from avangardecam.engine import edge_breaks as engine

        block = Part.makeBox(50, 20, 10).cut(Part.makeBox(10, 20, 5, FreeCAD.Vector(20, 0, 5)))
        found = engine._edges_of("", block, 0.5)
        names = [f[0] for f in found]
        self.assertEqual(len(names), len(set(names)))
        for name, points, normals, length in found:
            along_y = np.allclose(points[:, 2], 5.0) and (np.allclose(points[:, 0], 20.0) or np.allclose(points[:, 0], 30.0))
            self.assertFalse(along_y, "{}: the slot's inner corner".format(name))
            # outward: from the edge along its normals is out of the block
            for n in normals[len(points) // 2]:
                self.assertFalse(block.isInside(FreeCAD.Vector(*(points[len(points) // 2] + 0.1 * n)), 1e-6, True), name)
        # the box's 12 edges, the top ones along X cut in two by the slot (+2);
        # the slot's 2 edges at the top, 4 up its sides, 2 along X at its bottom
        self.assertEqual(len(found), 14 + 2 + 4 + 2)

    def test_hole_edge(self):
        import Part

        from avangardecam.engine import edge_breaks as engine

        plate = Part.makeBox(30, 30, 10).cut(Part.makeCylinder(4, 10, FreeCAD.Vector(15, 15, 0)))
        found = engine._edges_of("", plate, 0.5)
        circles = [f for f in found if np.allclose(np.hypot(f[1][:, 0] - 15, f[1][:, 1] - 15), 4.0)]
        self.assertEqual(len(circles), 2, "the hole's top and bottom edges")
        self.assertAlmostEqual(circles[0][3], 8.0 * math.pi, places=3)


if __name__ == "__main__":
    unittest.main()
