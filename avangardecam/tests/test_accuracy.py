# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The accuracy of a stock model: Rough, Medium, Fine (model.accuracy).
Plain Python with numpy:

    python3 -m unittest avangardecam.tests.test_accuracy   (from src/Mod/AvangardeCam)
"""

import unittest

import numpy as np

from avangardecam import stocklab
from avangardecam.model import accuracy
from avangardecam.model.stock import Bounds
from avangardecam.stocklab.model import _grid_cell, closest_on_triangles
from avangardecam.tests.test_start_stock import box_mesh

PLATE = Bounds(-499.0, -76.5, -25.0, 499.0, 76.5, 0.0)
SMALL = Bounds(0, 0, 0, 103, 63, 20)


class AccuracyTest(unittest.TestCase):
    def test_a_compact_part_as_before(self):
        for number in (150, 250, 500):
            self.assertEqual(accuracy.cells(SMALL, number), number)
            self.assertEqual(accuracy.cells(Bounds(0, 0, 0, 100, 100, 100), number), number)

    def test_a_long_part_gets_smaller_cells(self):
        """The plate's cells at Medium 1 mm, 4 mm before (user, 2026-12-22)."""
        rough, medium, fine = (accuracy.cell_mm(PLATE, number) for number in (150, 250, 500))
        self.assertAlmostEqual(medium, 0.98, delta=0.02)
        self.assertTrue(2.0 > rough > medium > fine)
        # 303 mm long: 0.5 mm is enough for Medium
        self.assertAlmostEqual(accuracy.cell_mm(Bounds(0, 0, 0, 303, 96, 20), 250), 0.5, delta=0.01)

    def test_no_more_rays_than_a_compact_part_has(self):
        for bounds in (PLATE, Bounds(0, 0, 0, 303, 96, 20), Bounds(0, 0, 0, 3000, 1500, 100), Bounds(0, 0, 0, 20, 20, 3000)):
            for number in (150, 250, 500):
                stock = stocklab.Stock.box(bounds[:3], bounds[3:], accuracy.cells(bounds, number))
                rays = sum(family.shape[0] * family.shape[1] for family in stock.rays)
                self.assertLess(rays, 1.08 * 3 * number**2)

    def test_another_number_is_the_cells(self):
        self.assertEqual(accuracy.cells(PLATE, 1000), 1000)  # worked out by a macro at 1000 cells

    def test_distances_on_a_long_part(self):
        """Verify's distances to a long part, kept in a grid of smaller cells
        than before: as worked out triangle by triangle."""
        plate = box_mesh((-499.0, -75.0, -20.0), (499.0, 75.0, 0.0))
        rib = box_mesh((-300.0, -4.0, 0.0), (310.0, 4.0, 7.0))
        vertices = np.concatenate((plate[0], rib[0]))
        triangles = np.concatenate((plate[1], np.asarray(rib[1]) + len(plate[0])))
        part = stocklab.Model(vertices, triangles)
        points = np.random.default_rng(2).uniform((-505, -80, -25), (505, 80, 12), (3000, 3))
        a, b, c = part.corners()
        near = closest_on_triangles(points[:, None, :], a[None], b[None], c[None])
        exact = np.minimum(np.linalg.norm(near - points[:, None, :], axis=2).min(axis=1), 3.0)
        np.testing.assert_allclose(part.distance(points, 3.0), exact, atol=1e-9)
        self.assertLess(_grid_cell(np.zeros((1, 3)), np.array([[998.0, 153.0, 25.0]]), 6.0, 998.0), 7.0)
        many = np.zeros((100, 3)), np.full((100, 3), 998.0)  # long triangles askew: no smaller than before
        self.assertAlmostEqual(_grid_cell(*many, 6.0, 998.0), 998.0 / 40.0)


if __name__ == "__main__":
    unittest.main()
