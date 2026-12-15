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

# the flat bar of a synthetic example, 80 x 50 x 12: X 0..80, Y 0..50, Z -12..0
BAR = Bounds(0.0, 0.0, -12.0, 80.0, 50.0, 0.0)


def parts(fixture, stock=BAR):
    return {(b.vise, b.jaw, b.part): b.bounds for b in fixtures.blocks(fixture, stock)}


class TestFixturesModel(unittest.TestCase):
    def test_one_vise(self):
        """The standard vise: jaws 125 x 40 x 14, bodies 29, parallels 10 x 28 x 125,
        rails and bed under them; the bar on the parallels, held its whole height."""
        found = parts(fixtures.vises(1))
        self.assertEqual(len(fixtures.blocks(fixtures.vises(1), BAR)), 9)
        self.assertEqual(fixtures.seat_z(fixtures.vises(1).vises[0], BAR), -40.0)
        self.assertEqual(found[(0, 0, "jaw")], Bounds(-22.5, 50.0, -40.0, 102.5, 64.0, 0.0))
        self.assertEqual(found[(0, 0, "body")], Bounds(-22.5, 64.0, -40.0, 102.5, 93.0, -4.0))
        self.assertEqual(found[(0, 1, "jaw")], Bounds(-22.5, -14.0, -40.0, 102.5, 0.0, 0.0))
        self.assertEqual(found[(0, 1, "body")], Bounds(-22.5, -43.0, -40.0, 102.5, -14.0, -4.0))
        self.assertEqual(found[(0, 0, "parallel")], Bounds(-22.5, 40.0, -40.0, 102.5, 50.0, -12.0))
        self.assertEqual(found[(0, 1, "parallel")], Bounds(-22.5, 0.0, -40.0, 102.5, 10.0, -12.0))
        self.assertEqual(found[(0, None, "bed")], Bounds(-27.0, -51.0, -62.0, 107.0, 101.0, -50.0))
        rails = sorted(b.bounds for b in fixtures.blocks(fixtures.vises(1), BAR) if b.part == "rail")
        self.assertEqual(rails, [Bounds(-22.5, -48.0, -50.0, 16.5, 98.0, -40.0), Bounds(63.5, -48.0, -50.0, 102.5, 98.0, -40.0)])
        self.assertEqual(fixtures.grip(fixtures.vises(1), 0, 1, BAR), (12.0, 0.0))

    def test_two_vises(self):
        """A long bar held near its ends; a short one: the beds do not meet."""
        long_bar = Bounds(0.0, 0.0, -12.0, 300.0, 50.0, 0.0)
        two = fixtures.vises(2)
        self.assertEqual(fixtures.middles(two, long_bar), (62.5, 237.5))
        found = parts(two, long_bar)
        self.assertEqual(len(fixtures.blocks(two, long_bar)), 18)
        self.assertEqual(found[(0, 1, "jaw")].x_min, 0.0)
        self.assertEqual(found[(1, 1, "jaw")].x_max, 300.0)
        beds = parts(two)
        self.assertAlmostEqual(beds[(1, None, "bed")].x_min - beds[(0, None, "bed")].x_max, fixtures.VISE_GAP_MM)
        self.assertEqual(fixtures.fixture_name(two), "2 vises")
        self.assertEqual(fixtures.vise_name(two, 1), "Vise 2")

    def test_across_x(self):
        turned = replace(fixtures.vises(1), along=fixtures.ALONG_X)
        found = parts(turned)
        self.assertEqual(found[(0, 0, "jaw")], Bounds(80.0, -37.5, -40.0, 94.0, 87.5, 0.0))
        self.assertEqual(found[(0, 1, "parallel")], Bounds(0.0, -37.5, -40.0, 10.0, 87.5, -12.0))

    def test_each_jaw_and_vise_on_its_own(self):
        """A lower parallel leaves a gap; a jaw moved takes its body and
        parallel along and stretches the rails; a vise moved takes all."""
        low = fixtures.Jaw(shift_y_mm=-5.0, shift_z_mm=-2.0, parallel=fixtures.Parallel(10.0, 18.0))
        fixture = fixtures.vises(1).with_jaw(0, fixtures.MOVING, low)
        found = parts(fixture)
        self.assertEqual(found[(0, 1, "parallel")], Bounds(-22.5, -5.0, -42.0, 102.5, 5.0, -24.0))
        self.assertEqual(found[(0, 1, "body")], Bounds(-22.5, -48.0, -42.0, 102.5, -19.0, -6.0))
        self.assertEqual(found[(0, 0, "jaw")], Bounds(-22.5, 50.0, -40.0, 102.5, 64.0, 0.0))
        self.assertEqual(found[(0, None, "bed")].y_min, -56.0)
        self.assertEqual(fixtures.grip(fixture, 0, 1, BAR), (10.0, 2.0))
        moved = fixture.with_vise(0, replace(fixture.vises[0], shift_x_mm=3.0, shift_z_mm=1.0))
        found = parts(moved)
        self.assertEqual(found[(0, 0, "jaw")], Bounds(-19.5, 50.0, -39.0, 105.5, 64.0, 1.0))
        self.assertEqual(found[(0, None, "bed")], Bounds(-24.0, -56.0, -61.0, 110.0, 101.0, -49.0))

    def test_parallel_in_under_the_part(self):
        """A parallel moved in from its jaw stands under the part (the user:
        under the edge of the face it lies on); saved and read back; a drill
        through the part over it finds it (its box)."""
        inner = fixtures.Parallel(8.0, 26.0, in_mm=15.0)
        fixture = fixtures.vises(1, (inner, fixtures.Parallel(8.0, 26.0)))
        fixture = fixture.with_vise(0, replace(fixture.vises[0], own_parallel=True))
        found = parts(fixture)
        self.assertEqual(found[(0, 0, "parallel")], Bounds(-22.5, 27.0, -38.0, 102.5, 35.0, -12.0))
        self.assertEqual(found[(0, 1, "parallel")], Bounds(-22.5, 0.0, -38.0, 102.5, 8.0, -12.0))
        self.assertEqual(found[(0, 0, "jaw")].y_min, 50.0)  # the jaw stays at the part
        self.assertEqual(fixtures.from_text(fixtures.to_text(fixture)), fixture)
        old = fixtures.from_text(fixtures.to_text(fixtures.vises(1)))  # files from before: at the jaw
        self.assertEqual(old.vises[0].jaws[0].parallel.in_mm, 0.0)
        with self.assertRaises(fixtures.FixtureError):
            fixtures.vises(1, (fixtures.Parallel(8.0, 26.0, in_mm=-1.0), None)).validate()

    def test_overhang(self):
        """The bar sticks out 9 mm past the jaws at X-: the vise moved along the jaws."""
        one = fixtures.vises(1)
        self.assertEqual(fixtures.overhang(one, 0, BAR), (-22.5, -22.5))
        shift = fixtures.shift_for_overhang(one, 0, BAR, -1, 9.0)
        self.assertEqual(shift, 31.5)
        moved = one.with_vise(0, fixtures.with_shift_along(one, one.vises[0], shift))
        self.assertEqual(fixtures.overhang(moved, 0, BAR), (9.0, -54.0))
        jaw = parts(moved)[(0, 0, "jaw")]
        self.assertEqual(jaw.x_min, 9.0)
        # at X+, jaws across X: the shift is along Y
        turned = replace(one, along=fixtures.ALONG_X)
        shift = fixtures.shift_for_overhang(turned, 0, BAR, 1, 5.0)
        moved = turned.with_vise(0, fixtures.with_shift_along(turned, turned.vises[0], shift))
        self.assertEqual(moved.vises[0].shift_y_mm, shift)
        self.assertAlmostEqual(fixtures.overhang(moved, 0, BAR)[1], 5.0)

    def test_no_parallels_and_no_grip(self):
        bare = fixtures.vises(1, (None, None))
        self.assertEqual(fixtures.seat_z(bare.vises[0], BAR), -12.0)
        self.assertEqual(len(fixtures.blocks(bare, BAR)), 7)
        high = fixtures.vises(1, (fixtures.Parallel(14.0, 42.0), fixtures.Parallel(14.0, 42.0)))
        held, above = fixtures.grip(high, 0, 0, BAR)
        self.assertEqual(held, 0.0)
        self.assertEqual(above, 14.0)  # seat -54, the jaw up to -14

    def test_parallel_set(self):
        self.assertEqual(sum(len(h) for h in fixtures.PARALLEL_SET.values()), 24)
        self.assertTrue(fixtures.Parallel(10.0, 28.0).standard)
        self.assertFalse(fixtures.Parallel(10.0, 29.0).standard)

    def test_saved_as_text(self):
        two = fixtures.vises(2).with_jaw(1, 1, fixtures.Jaw(shift_y_mm=-3.5, parallel=None))
        two = replace(two.with_vise(0, replace(two.vises[0], shift_x_mm=7.0)), along=fixtures.ALONG_X)
        self.assertEqual(fixtures.from_text(fixtures.to_text(two)), two)
        self.assertIsNone(fixtures.from_text(""))
        self.assertIsNone(fixtures.from_text("not json"))
        self.assertIsNone(fixtures.from_text('{"kind": "vise"}'))

    def test_validation(self):
        with self.assertRaises(fixtures.FixtureError):
            fixtures.Fixture(()).validate()
        with self.assertRaises(fixtures.FixtureError):
            fixtures.vises(fixtures.MAX_VISES + 1).validate()
        fixtures.vises(fixtures.MAX_VISES).validate()
        with self.assertRaises(fixtures.FixtureError):
            fixtures.vises(1, (fixtures.Parallel(0.0, 30.0), None)).validate()
        with self.assertRaises(fixtures.FixtureError):
            fixtures.Fixture((fixtures.Vise(jaw_height_mm=-1.0),)).validate()
        with self.assertRaises(fixtures.FixtureError):
            fixtures.Fixture((fixtures.Vise(jaws=(fixtures.Jaw(),)),)).validate()
        fixtures.vises(2).validate()

    def test_nc_vise(self):
        """The NC vise 125: one body under both jaws, the seat 100 mm over
        the table, the jaws 139.5 mm, 44 thick, the body 398 long from the
        fixed jaw's back and the spindle's end 58 in front of it."""
        found = parts(fixtures.vises(1, vise=fixtures.nc_vise()))
        self.assertEqual(set(found), {(0, 0, "jaw"), (0, 0, "parallel"), (0, 1, "jaw"), (0, 1, "parallel"), (0, None, "body"), (0, None, "spindle")})  # fmt: skip
        body = found[(0, None, "body")]
        self.assertEqual((body.z_min, body.z_max), (-140.0, -40.0))  # under the 28 mm parallel
        self.assertEqual((body.y_min, body.y_max), (50.0 + 44.0 - 398.0, 50.0 + 44.0))
        self.assertEqual(body.x_max - body.x_min, 126.0)
        jaw = found[(0, 0, "jaw")]
        self.assertAlmostEqual(jaw.z_max - body.z_min, 139.5)
        self.assertEqual(found[(0, None, "spindle")].y_max, body.y_min)
        self.assertEqual(fixtures.opening(fixtures.vises(1, vise=fixtures.nc_vise()), 0, BAR), 50.0)

    def test_nc_vise_opens_310(self):
        nc = fixtures.vises(1, vise=fixtures.nc_vise())
        wide = Bounds(0.0, 0.0, -12.0, 80.0, 310.0, 0.0)
        self.assertTrue(fixtures.opens_enough(nc, 0, wide))
        wider = Bounds(0.0, 0.0, -12.0, 80.0, 311.0, 0.0)
        self.assertFalse(fixtures.opens_enough(nc, 0, wider))
        self.assertTrue(fixtures.opens_enough(fixtures.vises(1), 0, wider))  # the schematic one: any width
        # the moving jaw moved 5 mm out: 5 more
        moved = nc.with_jaw(0, fixtures.MOVING, fixtures.Jaw(shift_y_mm=-5.0))
        self.assertEqual(fixtures.opening(moved, 0, BAR), 55.0)

    def test_nc_vise_saved(self):
        nc = fixtures.vises(2, vise=fixtures.nc_vise())
        self.assertEqual(fixtures.from_text(fixtures.to_text(nc)), nc)
        # saved before there were kinds: the vise with bed and rails
        old = fixtures.to_text(fixtures.vises(1)).replace(', "kind": "schematic"', "")
        self.assertNotIn('"kind": "schematic"', old)
        self.assertEqual(fixtures.from_text(old).vises[0].kind, fixtures.SCHEMATIC)
        with self.assertRaises(fixtures.FixtureError):
            fixtures.Fixture((fixtures.Vise(kind="other"),)).validate()

    def test_hidden_in_3d(self):
        """The eye in the list: a vise, a jaw (its body and parallel too), the
        table or the whole fixture left out of the drawing, saved with it;
        the blocks checked against the tool stay all there."""
        two = fixtures.vises(2)
        every = fixtures.blocks(two, BAR)
        self.assertEqual(fixtures.shown(two, every), every)
        jaw = two.with_hidden(fixtures.view_key(0, fixtures.MOVING), True)
        left = fixtures.shown(jaw, every)
        self.assertEqual({b.part for b in every if b not in left}, {"jaw", "body", "parallel"})
        self.assertTrue(all(b.vise == 0 and b.jaw == fixtures.MOVING for b in every if b not in left))
        vise = jaw.with_hidden(fixtures.view_key(1), True)
        self.assertTrue(all(b.vise == 0 for b in fixtures.shown(vise, every)))
        self.assertTrue(fixtures.table_shown(vise))
        self.assertFalse(fixtures.table_shown(vise.with_hidden(fixtures.TABLE, True)))
        whole = vise.with_hidden(fixtures.view_key(), True)
        self.assertEqual(fixtures.shown(whole, every), [])
        self.assertFalse(fixtures.table_shown(whole))
        self.assertEqual(fixtures.from_text(fixtures.to_text(whole)), whole)
        self.assertEqual(fixtures.blocks(whole, BAR), every)  # still checked
        shown = whole.with_hidden(fixtures.view_key(), False).with_hidden("1", False).with_hidden("0:1", False)
        self.assertEqual(shown, two)
        self.assertNotIn("hidden", fixtures.to_text(two))  # files without it as before

    def test_part_moved_with_the_vise(self):
        """Edit vise > Move the part with the vise: that vise keeps where it
        holds the part, the part with it goes on the table (Fixture.moved,
        added up, saved), the other vises stay on the table; the vise's size
        and Z its own."""
        two = fixtures.vises(2)
        vise = replace(two.vises[1], shift_x_mm=20.0, shift_y_mm=-5.0, shift_z_mm=-1.0, jaw_height_mm=50.0)
        moved = two.with_part_moved(1, vise)
        self.assertEqual(moved.moved, (20.0, -5.0))
        # the other vise stays on the table: from the part it goes the other way
        self.assertEqual(moved.vises[0], replace(two.vises[0], shift_x_mm=-20.0, shift_y_mm=5.0))
        self.assertEqual(moved.vises[1], replace(vise, shift_x_mm=0.0, shift_y_mm=0.0))
        again = moved.with_part_moved(0, replace(moved.vises[0], shift_x_mm=-15.0))
        self.assertEqual(again.moved, (25.0, -5.0))
        self.assertEqual(again.vises[1].shift[:2], (-5.0, 0.0))
        self.assertEqual(fixtures.from_text(fixtures.to_text(again)), again)
        self.assertNotIn("moved", fixtures.to_text(two))
        with self.assertRaises(fixtures.FixtureError):
            replace(two, moved_x_mm=fixtures.MAX_SHIFT_MM + 1.0).validate()

    def test_more_vises_in_a_row(self):
        """Up to 8 vises: in a row along the jaws, the outer ones near the
        stock's ends, their beds never meeting."""
        long_bar = Bounds(0.0, 0.0, -12.0, 600.0, 50.0, 0.0)
        four = fixtures.vises(4)
        for got, want in zip(fixtures.middles(four, long_bar), (62.5, 62.5 + 475.0 / 3, 62.5 + 950.0 / 3, 537.5)):
            self.assertAlmostEqual(got, want)
        short = fixtures.middles(four, BAR)
        pitch = 125.0 + 2 * fixtures.BED_BEYOND_X_MM + fixtures.VISE_GAP_MM
        self.assertAlmostEqual(short[1] - short[0], pitch)
        self.assertAlmostEqual((short[0] + short[3]) / 2.0, 40.0)
        self.assertEqual(fixtures.fixture_name(four), "4 vises")
        self.assertEqual(fixtures.middles(fixtures.vises(2), long_bar), (62.5, 537.5))  # as before

    def test_vises_copied_and_taken_away(self):
        """Each vise an object of its own: a copy next to it, one taken away,
        the others stay where they are; hidden parts keep their vise."""
        two = fixtures.vises(2, vise=fixtures.nc_vise())
        two = two.with_vise(1, replace(two.vises[1], shift_x_mm=7.0, shift_y_mm=-3.0)).with_hidden("1:0", True)
        before = fixtures.places(two, BAR)
        three = fixtures.copied(two, BAR, 0)
        found = fixtures.places(three, BAR)
        self.assertEqual(len(three.vises), 3)
        self.assertAlmostEqual(found[0], before[0])
        self.assertAlmostEqual(found[2], before[1])
        self.assertAlmostEqual(found[1], before[0] + 126.0 + fixtures.VISE_GAP_MM)
        self.assertEqual(three.vises[2].shift_y_mm, -3.0)
        self.assertEqual(three.hidden, ("2:0",))
        back = fixtures.without(three, BAR, 1)
        self.assertEqual(len(back.vises), 2)
        for a, b in zip(fixtures.places(back, BAR), before):
            self.assertAlmostEqual(a, b)
        self.assertEqual(back.hidden, ("1:0",))
        self.assertEqual(fixtures.without(back, BAR, 1).hidden, ())
        with self.assertRaises(fixtures.FixtureError):
            fixtures.without(fixtures.vises(1), BAR, 0)
        full = fixtures.vises(fixtures.MAX_VISES)
        with self.assertRaises(fixtures.FixtureError):
            fixtures.copied(full, BAR, 0)

    def test_count_changed(self):
        """The Fixture window with another number of vises: not moved, laid
        out in a row again; moved, they stay and the new ones follow."""
        two = fixtures.vises(2)
        four = fixtures.resized(two, fixtures.vises(4), BAR)
        self.assertEqual(four, fixtures.vises(4))
        moved = two.with_vise(1, replace(two.vises[1], shift_x_mm=12.0))
        new = replace(fixtures.vises(4), vises=moved.vises + fixtures.vises(2).vises)
        found = fixtures.places(fixtures.resized(moved, new, BAR), BAR)
        before = fixtures.places(moved, BAR)
        self.assertAlmostEqual(found[0], before[0])
        self.assertAlmostEqual(found[1], before[1])
        self.assertAlmostEqual(found[2] - found[1], 125.0 + 2 * fixtures.BED_BEYOND_X_MM + fixtures.VISE_GAP_MM)
        one = fixtures.resized(moved.with_hidden("1", True), replace(moved, vises=moved.vises[:1]), BAR)
        self.assertEqual(one.hidden, ())

    def test_moving_jaw_takes_the_fixed_jaws_parallel(self):
        """Without Custom the moving jaw has the fixed jaw's parallel, also
        when the fixed one is changed later; with it, its own."""
        vise = fixtures.Vise()
        low = fixtures.Parallel(10.0, 18.0)
        changed = vise.with_jaw(fixtures.FIXED, fixtures.Jaw(parallel=low))
        self.assertEqual(changed.jaws[fixtures.MOVING].parallel, low)
        self.assertFalse(changed.own_parallel)
        own = changed.with_jaw(fixtures.MOVING, fixtures.Jaw(parallel=fixtures.Parallel(12.0, 20.0)))
        self.assertTrue(own.own_parallel)
        kept = own.with_jaw(fixtures.FIXED, fixtures.Jaw(parallel=fixtures.Parallel()))
        self.assertEqual(kept.jaws[fixtures.MOVING].parallel, fixtures.Parallel(12.0, 20.0))
        back = kept.with_jaw(fixtures.MOVING, kept.jaws[fixtures.MOVING], own=False)
        self.assertEqual(back.jaws[fixtures.MOVING].parallel, fixtures.Parallel())
        # saved before Custom: the moving jaw's own when it differs
        text = fixtures.to_text(fixtures.Fixture((own,))).replace(', "own_parallel": true', "")
        self.assertNotIn("own_parallel", text)
        self.assertEqual(fixtures.from_text(text).vises[0], own)

    def test_vise_titles(self):
        """The project list names a vise by its kind, numbered with two."""
        nc = fixtures.Fixture((fixtures.nc_vise(),))
        self.assertEqual(fixtures.vise_title(nc, 0), "NC vise 125")
        self.assertEqual(fixtures.vise_title(fixtures.vises(2), 1), "Vise with bed and rails 2")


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

    def test_fixture_on_the_setup(self):
        from avangardecam.engine import ProjectError
        from avangardecam.model import stock as model_stock

        self.assertIsNone(self.engine.fixture_of(self.job))
        self.assertEqual(self.engine.blocks(self.job), [])
        two = fixtures.vises(2)
        self.doc.openTransaction("Fixture")
        self.engine.set_fixture(self.job, two)
        self.doc.commitTransaction()
        self.assertEqual(self.engine.fixture_of(self.job), two)
        stock = self.cam.stock_bounds(self.job)
        jaw = next(b.bounds for b in self.engine.blocks(self.job) if b.vise == 1 and b.jaw == 1 and b.part == "jaw")
        self.assertAlmostEqual(jaw.y_max, stock.y_min)
        self.assertAlmostEqual(jaw.z_min, stock.z_min - 28.0)
        self.assertEqual(len(self.engine.shapes(self.job)), 18)
        # one jaw of one vise on its own
        self.engine.set_jaw(self.job, 1, 1, fixtures.Jaw(shift_y_mm=-2.0, parallel=None))
        found = self.engine.fixture_of(self.job)
        self.assertIsNone(found.vises[1].jaws[1].parallel)
        self.assertEqual(found.vises[0], two.vises[0])
        self.engine.set_vise(self.job, 0, fixtures.Vise(shift_x_mm=-4.0))
        self.assertEqual(self.engine.fixture_of(self.job).vises[0].shift_x_mm, -4.0)
        with self.assertRaises(ProjectError):
            self.engine.set_jaw(self.job, 2, 0, fixtures.Jaw())
        # a vise copied next to it and taken away again, the others in place
        before = fixtures.places(self.engine.fixture_of(self.job), self.cam.stock_bounds(self.job))
        self.engine.copy_vise(self.job, 1)
        three = self.engine.fixture_of(self.job)
        self.assertEqual(len(three.vises), 3)
        self.assertEqual(three.vises[2].jaws, three.vises[1].jaws)
        self.engine.remove_vise(self.job, 2)
        after = fixtures.places(self.engine.fixture_of(self.job), self.cam.stock_bounds(self.job))
        for a, b in zip(after, before):
            self.assertAlmostEqual(a, b)
        with self.assertRaises(ProjectError):
            self.engine.remove_vise(self.job, 5)
        with self.assertRaises(ProjectError):
            self.engine.set_fixture(self.job, fixtures.vises(1, (fixtures.Parallel(-1.0, 3.0), None)))
        # the fixture follows the stock: 5 mm more on the front side
        self.cam.set_stock(self.job, model_stock.BoxStock(y_neg_mm=6.0))
        jaw = next(b.bounds for b in self.engine.blocks(self.job) if b.vise == 1 and b.jaw == 1 and b.part == "jaw")
        self.assertAlmostEqual(jaw.y_max, self.cam.stock_bounds(self.job).y_min - 2.0)
        self.engine.remove(self.job)
        self.assertIsNone(self.engine.fixture_of(self.job))
        # saved with the file
        import os
        import tempfile

        self.engine.set_fixture(self.job, two)
        path = os.path.join(tempfile.mkdtemp(), "vises.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        self.assertEqual(self.engine.fixture_of(self.cam.find_job(self.doc)), two)

if __name__ == "__main__":
    unittest.main()
