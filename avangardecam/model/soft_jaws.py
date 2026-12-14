# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Soft jaws cut to the part (user 2026-12-14): a part clamped at an angle,
e.g. turned 45° to machine a face at 45° on a 3-axis machine, lies in two
aluminium jaws with its shape cut into them.

The angle is the setup's: Snap-0-Point (or Next setup) on the slanted face
turns the part so that the face is level. The vise stays square to the
machine and snaps to the part as it does without soft jaws: the two soft
jaws stand a gap apart around the middle of the stock across the jaws, the
part sinks into them as far as asked (held_mm, from its lowest point),
and each jaw is cut where the part is (the part's shape seen along the
jaws, as soft jaws are cut with a profile along them). The steel jaws
stand behind the soft ones; a soft jaw too thin for the part is made
thicker (MIN_WALL_MM left behind the cut), one too low higher
(MIN_FLOOR_MM under the part).

The cut is worked out in bands of BAND_MM up the jaw: in each band the
widest the part is across (section), so the cut is never smaller than the
part. Plain Python and numpy; the part as triangles (model.start_stock.Mesh)
or, for a stock that is a box, as its box.
"""

from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

MAX_MM = 500.0
BAND_MM = 0.5
MIN_WALL_MM = 3.0  # of a soft jaw behind the cut
MIN_FLOOR_MM = 3.0  # of the soft jaws under the part
HELD_SHARE = 1.0 / 3.0  # of the stock's height in the jaws, when not given


class SoftJawError(ValueError):
    """Soft jaws the program cannot use; the message is for the user."""


@dataclass(frozen=True)
class SoftJaws:
    thickness_mm: float = 25.0  # each jaw, across the jaws
    height_mm: float = 40.0  # from the vise's seat
    gap_mm: float = 2.0  # between the two jaws as they clamp
    held_mm: float = 0.0  # how far the part sits in them from its lowest point; 0: a third of the stock

    def validate(self):
        for name, value in (("soft jaw's thickness", self.thickness_mm), ("soft jaw's height", self.height_mm)):
            if not 0.0 < value <= MAX_MM:
                raise SoftJawError("The {} must be more than 0 and at most {:g} mm.".format(name, MAX_MM))
        if not 0.0 <= self.gap_mm <= MAX_MM:
            raise SoftJawError("The gap between the soft jaws must be 0 to {:g} mm.".format(MAX_MM))
        if not 0.0 <= self.held_mm <= MAX_MM:
            raise SoftJawError("How deep the part sits must be 0 to {:g} mm.".format(MAX_MM))


class Band(NamedTuple):
    z_min: float
    z_max: float
    low: float  # the part across the jaws in this band (the moving jaw's side)
    high: float  # (the fixed jaw's side)


class Layout(NamedTuple):
    """The soft jaws laid around the part, across the jaws (v) and up (z)."""

    middle: float  # between the two soft jaws
    inner: float  # each soft jaw's inside, from the middle (half the gap)
    thickness: float  # each soft jaw, as made (MIN_WALL_MM behind the cut)
    bottom: float  # z of the soft jaws' bottom (the vise's seat)
    top: float  # z of their top
    held: float  # how far the part sits in them
    bands: tuple  # Band, the part's section from bottom to top (empty bands left out)


def held(soft, stock):
    """How far the part sits in the soft jaws (mm)."""
    if soft.held_mm > 0.0:
        return soft.held_mm
    return round((stock.z_max - stock.z_min) * HELD_SHARE, 1)


def box_bands(stock, along_y, z0, z1):
    """The bands of a stock that is a box."""
    low, high = (stock.y_min, stock.y_max) if along_y else (stock.x_min, stock.x_max)
    return (Band(max(z0, stock.z_min), min(z1, stock.z_max), low, high),)


def mesh_bands(vertices, triangles, along_y, z0, z1, band=BAND_MM):
    """The part's section across the jaws (Y for jaws across Y, else X) in
    bands of band mm from z0 to z1: in each band the lowest and highest
    the part reaches across. Bands the part does not reach are left out."""
    points = np.asarray(vertices, float)
    tri = np.asarray(triangles, np.int64).reshape(-1, 3)
    if not len(tri) or z1 <= z0:
        return ()
    v = points[:, 1 if along_y else 0]
    z = points[:, 2]
    edges = np.unique(np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1), axis=0)
    a, b = edges[:, 0], edges[:, 1]
    za, zb, va, vb = z[a], z[b], v[a], v[b]
    lo_e, hi_e = np.minimum(za, zb), np.maximum(za, zb)
    count = max(1, int(np.ceil((z1 - z0) / band - 1e-9)))
    planes = z0 + np.arange(count + 1) * ((z1 - z0) / count)
    plane_low = np.full(count + 1, np.inf)
    plane_high = np.full(count + 1, -np.inf)
    for k, h in enumerate(planes):  # the section's ends at each plane
        cut = (lo_e <= h) & (hi_e >= h) & (hi_e > lo_e)
        if cut.any():
            t = (h - za[cut]) / (zb[cut] - za[cut])
            at = va[cut] + t * (vb[cut] - va[cut])
            plane_low[k], plane_high[k] = at.min(), at.max()
    used = np.unique(tri)
    inside = used[(z[used] > z0) & (z[used] < z1)]
    k = np.minimum(((z[inside] - z0) / (z1 - z0) * count).astype(np.int64), count - 1)
    low = np.minimum(plane_low[:-1], plane_low[1:])
    high = np.maximum(plane_high[:-1], plane_high[1:])
    np.minimum.at(low, k, v[inside])  # corners inside a band reach further
    np.maximum.at(high, k, v[inside])
    return tuple(
        Band(float(planes[i]), float(planes[i + 1]), float(low[i]), float(high[i]))
        for i in range(count)
        if low[i] <= high[i]
    )


def layout(soft, stock, along_y, bands=None):
    """The soft jaws around the stock (model.stock.Bounds): bands, the part's
    section (mesh_bands over the jaws' height; None: the stock is a box)."""
    soft.validate()
    middle = (stock.y_min + stock.y_max) / 2.0 if along_y else (stock.x_min + stock.x_max) / 2.0
    deep = held(soft, stock)
    top = stock.z_min + deep
    bottom = top - max(soft.height_mm, deep + MIN_FLOOR_MM)
    if bands is None:
        bands = box_bands(stock, along_y, bottom, top)
    bands = tuple(b for b in bands if b.z_max > bottom and b.z_min < top)
    inner = soft.gap_mm / 2.0
    reach = max([max(b.high - middle, middle - b.low) for b in bands] + [0.0])
    thickness = max(soft.thickness_mm, reach - inner + MIN_WALL_MM)
    return Layout(middle, inner, thickness, bottom, top, deep, bands)


def pieces(found, side):
    """The material of one soft jaw (side +1: the fixed jaw's, toward +v;
    -1: the moving jaw's) as boxes across and up: (v0, v1, z0, z1), the cut
    left out, bands alike joined."""
    near = found.middle + side * found.inner
    far = found.middle + side * (found.inner + found.thickness)
    result = []

    def add(z0, z1, cut):
        v0, v1 = sorted((cut, far))
        if result and abs(result[-1][0] - v0) < 1e-6 and abs(result[-1][1] - v1) < 1e-6 and abs(result[-1][3] - z0) < 1e-6:
            result[-1] = (v0, v1, result[-1][2], z1)
        elif z1 > z0:
            result.append((v0, v1, z0, z1))

    z = found.bottom
    for b in sorted(found.bands):
        z0, z1 = max(b.z_min, found.bottom), min(b.z_max, found.top)
        if z1 <= z0:
            continue
        if z0 > z:
            add(z, z0, near)  # no part here: the whole jaw
        reach = b.high if side > 0 else b.low
        cut = max(near, reach) if side > 0 else min(near, reach)
        add(z0, z1, cut)
        z = z1
    if found.top > z:
        add(z, found.top, near)
    return result


def describe(found):
    """(thickness, height, held) of the soft jaws as laid out."""
    return found.thickness, found.top - found.bottom, found.held


def wider(soft, found):
    """Whether the soft jaws had to be made thicker or higher for the part."""
    return found.thickness > soft.thickness_mm + 1e-9 or (found.top - found.bottom) > soft.height_mm + 1e-9

