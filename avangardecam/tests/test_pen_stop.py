# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The pen stop (model.pen_stop, engine.pen_stop, the Heidenhain post):
plain Python for the model and the post (python3 -m unittest
avangardecam.tests.test_pen_stop), the engine inside FreeCAD."""

import unittest
from dataclasses import replace

try:
    import FreeCAD
except ImportError:  # plain Python: only the model and post tests
    FreeCAD = None

from avangardecam.model import nc
from avangardecam.model import pen_stop as model
from avangardecam.post import heidenhain
from avangardecam.tests import test_post


def turned(cap_mm=1.5, cap_from=0.0, top=4.5, bottom=-15.0, wall=50.0, band=0.5):
    """A part's second setup: the wall finished in the first setup from the
    bottom up to cap_from, the cap held in the first setup's jaws above it,
    sticking out cap_mm."""
    result = []
    z = bottom
    while z < top - 1e-9:
        in_cap = z >= cap_from - 1e-9
        result.append(model.Profile(z, z + band, wall + (cap_mm if in_cap else 0.0), None if in_cap else wall))
        z += band
    return result


class TestPenStopModel(unittest.TestCase):
    def test_tip_under_the_cap(self):
        stop = model.PenStop()
        found = model.place(stop, turned(), 0.0, 4.5, -15.0)
        self.assertEqual(found.problems, ())
        self.assertAlmostEqual(found.tip_z, -10.5, msg="tip's top 0.5 under the cap")
        self.assertAlmostEqual(found.x, 60.0, msg="on the wall by the tip's radius")
        self.assertAlmostEqual(found.y, 0.0)
        self.assertAlmostEqual(found.contact_mm, 10.0)
        self.assertAlmostEqual(found.away[0], 80.0)
        self.assertTrue(found.auto)
        self.assertAlmostEqual(found.near_z, 6.5)
        self.assertAlmostEqual(found.safe_z, 100.0)
        way = model.moves(found)
        self.assertEqual([w[2] for w in way], [False, True, True, False])
        self.assertEqual(way[1][1], (60.0, 0.0, -10.5))
        self.assertEqual(way[2][1], (80.0, 0.0, -10.5), msg="away sideways first")
        self.assertEqual(way[3][1], (80.0, 0.0, 100.0), msg="then up")
        self.assertIn("touches the finished wall X+50.000", model.describe(stop, found))

    def test_other_sides(self):
        found = model.place(model.PenStop(side="X-", along_mm=7.0), turned(), 3.0, 4.5, -15.0)
        self.assertAlmostEqual(found.x, -60.0)
        self.assertAlmostEqual(found.y, 10.0, msg="along the wall from its middle")
        self.assertAlmostEqual(found.away[0], -80.0)
        found = model.place(model.PenStop(side="Y+"), turned(wall=30.0), 0.0, 4.5, -15.0)
        self.assertAlmostEqual(found.y, 40.0)
        self.assertAlmostEqual(found.x, 0.0)

    def test_tip_on_the_cap_is_wrong(self):
        found = model.place(model.PenStop(tip_z_mm=-6.0), turned(), 0.0, 4.5, -15.0)
        self.assertFalse(found.auto)
        self.assertTrue(any("raw material" in p for p in found.problems), found.problems)

    def test_cap_too_wide_for_the_shank(self):
        found = model.place(model.PenStop(), turned(cap_mm=4.5), 0.0, 4.5, -15.0)
        self.assertTrue(any("shank" in p for p in found.problems), found.problems)
        wider = model.PenStop(pen=model.Pen(shank_diameter_mm=6.0))
        self.assertEqual(model.place(wider, turned(cap_mm=4.5), 0.0, 4.5, -15.0).problems, ())

    def test_raw_everywhere(self):
        """A box of raw material around the part: no finished wall to touch."""
        raw = [p._replace(stock=51.5, part=50.0) for p in turned()]
        found = model.place(model.PenStop(), raw, 0.0, 4.5, -15.0)
        self.assertTrue(found.problems)
        self.assertIsNone(model.place(model.PenStop(), [p._replace(part=None) for p in raw], 0.0, 4.5, -15.0))

    def test_little_wall(self):
        found = model.place(model.PenStop(), turned(bottom=-1.5), 0.0, 4.5, -1.5)
        self.assertTrue(any("tip on the finished wall" in p for p in found.problems), found.problems)

    def test_cap_in_the_way_going_up(self):
        found = model.place(model.PenStop(away_mm=1.0), turned(), 0.0, 4.5, -15.0)
        self.assertTrue(any("further away" in p for p in found.problems), found.problems)

    def test_text(self):
        stop = model.PenStop("Y-", 3.0, -9.0, 25.0, 800.0, model.Pen(98, 16.0, 8.0, 8.0, 50.0))
        self.assertEqual(model.from_text(model.to_text(stop)), stop)
        self.assertIsNone(model.from_text(""))
        self.assertIsNone(model.from_text('{"kind": "other"}'))
        for wrong in (replace(stop, side="Z+"), replace(stop, pen=model.Pen(shank_diameter_mm=30.0)), replace(stop, away_mm=0.0)):
            with self.assertRaises(model.PenError):
                wrong.validate()


PEN = nc.PenStop(99, 20.0, 60.0, 0.0, -10.5, 6.5, 100.0, 80.0, 0.0, 1000.0, "X+")


class TestPenStopPost(unittest.TestCase):
    def test_blocks(self):
        first = test_post.setup(1, test_post.contour(test_post.MILL_12))
        second = replace(test_post.setup(2, test_post.drilling()), pen=PEN)
        text = test_post.blocks(heidenhain.write(test_post.program(first, second)))
        call = text.index("TOOL CALL 99 Z S0")
        self.assertGreater(call, text.index("CYCL DEF 247 REF.PUNT VASTL. ~", text.index("TOOL CALL 8 Z S12000 DL0 DR0;VHM ALU Frees 12mm")))
        self.assertEqual(
            text[call : call + 10],
            ["TOOL CALL 99 Z S0", "TOOL DEF 42", "L Z+100. R0 FMAX M5 M9", "L X+60. Y+0. R0 FMAX", "L Z+6.5 R0 FMAX",
             "L Z-10.5 R0 F1000", "*- Product tegen de pen, START", "M0", "L X+80. Y+0. R0 F1000", "L Z+100. R0 FMAX"],
        )  # fmt: skip
        self.assertEqual(text[call - 1], "  *- Pen - TOOL#: 99 - Diameter: Ø+20.")
        self.assertIn("TOOL CALL 42 Z S2185 DL0 DR0;", text[call:], "the setup's tool called after the pen")
        self.assertIn("TOOL DEF 99", text[: call], "the pen called next after the first setup's tool")
        self.assertEqual(text[: call].count("M01"), 1, "the first tool put away before the pen")

    def test_first_setup(self):
        only = replace(test_post.setup(1, test_post.contour(test_post.MILL_12)), pen=PEN)
        text = test_post.blocks(heidenhain.write(test_post.program(only)))
        self.assertLess(text.index("BLK FORM 0.2 X+55. Y+55. Z+0."), text.index("TOOL CALL 99 Z S0"))
        self.assertEqual(text[text.index("TOOL CALL 99 Z S0") + 1], "TOOL DEF 8")
        self.assertNotIn("M01", text[: text.index("TOOL CALL 8 Z S12000 DL0 DR0;VHM ALU Frees 12mm")])

    def test_soraluce_refuses(self):
        from avangardecam.post import soraluce

        with self.assertRaises(ValueError):
            soraluce.write(test_post.program(replace(test_post.setup(1, test_post.contour(test_post.MILL_12)), pen=PEN)))


class TestPenStopZeroAndPlay(unittest.TestCase):
    def test_on_the_zero_point_active(self):
        """Counted from another zero point than the preset (the one active
        when the program is made): shifted there first."""
        from avangardecam.model.frame import Frame

        shifted = replace(PEN, zero=Frame((10.0, 0.0, -5.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))
        only = replace(test_post.setup(1, test_post.contour(test_post.MILL_12)), pen=shifted)
        text = test_post.blocks(heidenhain.write(test_post.program(only)))
        call = text.index("TOOL CALL 99 Z S0")
        self.assertEqual(text[call - 6 : call - 2], ["CYCL DEF 7.0 NULPUNT", "CYCL DEF 7.1  X+10.", "CYCL DEF 7.2  Y+0.", "CYCL DEF 7.3  Z-5."])
        self.assertIn("CYCL DEF 7.1  X+0.", text[call:], "back on the preset for the contour")
        turned = replace(PEN, zero=Frame((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))
        with self.assertRaises(ValueError):
            heidenhain.write(test_post.program(replace(only, pen=turned)))

    def test_played(self):
        """Play: the pen first, its own entry, standing at M0 on its line;
        it cuts nothing though it comes down through the stock's corner."""
        from avangardecam.model import playback, playback_stock
        from avangardecam.tests import test_playback

        prog = test_playback.program()
        pen = replace(PEN, x=50.0, tip_z=-6.0, near_z=2.0, away_x=70.0)
        prog = replace(prog, setups=(replace(prog.setups[0], pen=pen),))
        lines, lines_of = heidenhain.numbered(prog)
        line = playback.timeline(prog.setups[0], 0, lines, lines_of)
        first = line.operations[0]
        self.assertTrue(first.pen)
        self.assertEqual(first.label, "Pen stop T99 at X+")
        self.assertEqual([o.label for o in line.operations[1:]], ["Contour", "Drilling", "Thread"])
        kinds = [s.kind for s in line.steps[first.first : first.end]]
        self.assertEqual(kinds, [playback.TOOL_CHANGE, nc.RAPID, nc.LINE, playback.STOP, nc.LINE, nc.RAPID])
        stop = line.steps[first.first + 3]
        self.assertEqual(lines[stop.line].split(" ", 1)[1], "M0")
        self.assertAlmostEqual(stop.duration_s, playback.STOP_S)
        self.assertEqual(tuple(line.position(stop.start_s + 1.0)), (50.0, 0.0, -6.0), "standing down at M0")
        self.assertEqual(lines[line.steps[first.first].line].split(" ", 1)[1], "TOOL CALL 99 Z S0")
        self.assertTrue(all(s.operation > 0 for s in line.steps[first.end :]))
        from avangardecam.model import cycle_time

        self.assertAlmostEqual(stop.duration_s, 30.0, msg="30 s to lay the part against the pen")
        times = cycle_time.setup_time(prog.setups[0])
        self.assertEqual(times.operations[0].label, "Pen stop T99 at X+")
        self.assertAlmostEqual(times.operations[0].dwell_s, 30.0)
        self.assertAlmostEqual(times.total_s, line.total_s, places=6, msg="Play as long as the cycle time")
        self.assertAlmostEqual(times.total_s - cycle_time.setup_time(test_playback.program().setups[0]).total_s, first.duration_s, places=6)
        tools = dict(test_playback.TOOLS)
        tools[99] = model.tool(model.Pen())
        material = playback_stock.Material(line, test_playback.BOUNDS, tools, 80)
        whole = material.volume()
        self.assertAlmostEqual(float(material.cut_to(first.end_s).volume()), float(whole), delta=1e-6)
        self.assertLess(float(material.cut_to(line.total_s).volume()), float(whole), "the operations after it cut")


@unittest.skipIf(FreeCAD is None, "needs FreeCAD")
class TestPenStopEngine(unittest.TestCase):
    """A plate 100 x 60 x 15 in its second setup (turned over): the stock
    the first left is the plate with a cap 4.5 high, 1.5 wider all round."""

    def setUp(self):
        import Part

        from avangardecam.engine import freecad_cam as cam
        from avangardecam.engine import pen_stop, soft_jaws
        from avangardecam.model import start_stock, stock
        import numpy as np

        self.cam, self.engine = cam, pen_stop
        self.doc = FreeCAD.newDocument("PenStop")
        plate = self.doc.addObject("Part::Feature", "Plate")
        plate.Shape = Part.makeBox(100, 60, 15, FreeCAD.Vector(-50, -30, -15))
        self.doc.recompute()
        self.job = cam.new_setup(self.doc, FreeCAD.Placement(), [plate])
        cam.set_stock(self.job, stock.BoxStock(1.5, 1.5, 1.5, 1.5, 0.0, 4.5))
        self.doc.recompute()
        left = Part.makeBox(100, 60, 15, FreeCAD.Vector(-50, -30, -15)).fuse(Part.makeBox(103, 63, 4.5, FreeCAD.Vector(-51.5, -31.5, 0)))
        points, faces = left.tessellate(0.01)
        mesh = start_stock.Mesh(np.array([(p.x, p.y, p.z) for p in points], float), np.array(faces, np.int64))
        self._material = soft_jaws.material

        def material(job):  # in the active zero point's coordinates (only shifted here)
            base = cam.zero(job).Base
            return mesh._replace(vertices=mesh.vertices - np.array([base.x, base.y, base.z]))

        soft_jaws.material = material

    def tearDown(self):
        from avangardecam.engine import soft_jaws

        soft_jaws.material = self._material
        FreeCAD.closeDocument(self.doc.Name)

    def test_placed_and_written(self):
        self.assertIsNone(self.engine.stop_of(self.job))
        self.engine.set_stop(self.job, model.PenStop(along_mm=5.0))
        found = self.engine.placement(self.job)
        self.assertEqual(found.problems, ())
        self.assertAlmostEqual(found.wall, 50.0, places=6, msg="exactly on the part's wall")
        self.assertAlmostEqual(found.x, 60.0, places=6)
        self.assertAlmostEqual(found.y, 5.0, places=6)
        self.assertAlmostEqual(found.tip_z, -10.5, places=6)
        pen = self.engine.nc_pen(self.job)
        self.assertEqual((pen.number, pen.side), (99, "X+"))
        self.assertAlmostEqual(pen.away_x, 80.0, places=6)
        program = self.cam.nc_program(self.doc, "Pen")
        self.assertEqual(program.setups[0].pen, pen)
        self.assertEqual(self.engine.crashes(self.job, None), [], "no fixture: nothing to run into")
        self.engine.set_stop(self.job, None)
        self.assertIsNone(self.cam.nc_program(self.doc, "Pen").setups[0].pen)

    def test_on_the_active_zero_point(self):
        """The zero point moved (another one active): the pen counts from it,
        shifted there from the preset in the program."""
        from avangardecam.engine import move_zero

        self.engine.set_stop(self.job, model.PenStop())
        move_zero.move(self.job, (20.0, 10.0, 0.0))
        found = self.engine.placement(self.job)
        self.assertEqual(found.problems, ())
        self.assertAlmostEqual(found.x, 40.0, places=6)
        self.assertAlmostEqual(found.y, -10.0, places=6)
        pen = self.engine.nc_pen(self.job)
        self.assertEqual(tuple(round(v, 6) for v in pen.zero.origin), (20.0, 10.0, 0.0))
        self.assertAlmostEqual(pen.x + pen.zero.origin[0], 60.0, places=6, msg="where it stood on the preset")

    def test_into_the_vise(self):
        """The pen at Y+ comes down where the jaw stands: it runs into it."""
        from avangardecam.engine import fixtures as engine_fixtures
        from avangardecam.model import fixtures

        engine_fixtures.set_fixture(self.job, fixtures.vises(1))
        self.engine.set_stop(self.job, model.PenStop(side="Y+"))
        hit = self.engine.crashes(self.job, None)
        self.assertTrue(any("jaw" in name for name in hit), hit)
        self.engine.set_stop(self.job, model.PenStop(side="X+"))
        self.assertFalse(any("jaw" in name for name in self.engine.crashes(self.job, None)))


if __name__ == "__main__":
    unittest.main()
