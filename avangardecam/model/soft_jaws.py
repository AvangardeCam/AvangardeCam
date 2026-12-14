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
and each jaw is cut where the part is: a V along the jaws for a bar
turned about them, a pocket of the part's outline in the jaw's face for a
plate turned the other way (user 2026-12-14: a plate at 45° clamped on its
flat sides). The steel jaws
stand behind the soft ones; a soft jaw too thin for the part is made
thicker (MIN_WALL_MM left behind the cut), one too low higher
(MIN_FLOOR_MM under the part).

The cut is worked out in cells of BAND_MM up the jaw and CELL_MM along
it: in each cell the furthest the part reaches across, rounded outward to
ROUND_MM, so the cut is never smaller than the part. Plain Python and numpy; the part as triangles (model.start_stock.Mesh)
or, for a stock that is a box, as its box.
"""

from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

MAX_MM = 500.0
BAND_MM = 0.5
CELL_MM = 1.0  # along the jaws
ROUND_MM = 0.1  # the cut rounded outward to it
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
    u_min: float = -float("inf")  # where it is along the jaws
    u_max: float = float("inf")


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
    u0, u1 = (stock.x_min, stock.x_max) if along_y else (stock.y_min, stock.y_max)
    return (Band(max(z0, stock.z_min), min(z1, stock.z_max), low, high, u0, u1),)


def mesh_bands(vertices, triangles, along_y, z0, z1, band=BAND_MM, cell=CELL_MM):
    """The part's section across the jaws (Y for jaws across Y, else X) in
    cells of band mm up from z0 to z1 and cell mm along the jaws: in each
    the lowest and highest the part reaches across, exactly (where the part
    is in the cell: its corners in it, its faces cut by the cell's sides).
    Cells next to each other along the jaws that need the same cut are one
    band; cells the part does not reach are left out."""
    points = np.asarray(vertices, float)
    tri = np.asarray(triangles, np.int64).reshape(-1, 3)
    if not len(tri) or z1 <= z0:
        return ()
    u = points[:, 0 if along_y else 1]
    v = points[:, 1 if along_y else 0]
    z = points[:, 2]
    tz = z[tri]
    tri = tri[(tz.max(axis=1) >= z0) & (tz.min(axis=1) <= z1)]
    if not len(tri):
        return ()
    count = max(1, int(np.ceil((z1 - z0) / band - 1e-9)))
    planes = z0 + np.arange(count + 1) * ((z1 - z0) / count)
    u_lo, u_hi = u[tri].min(), u[tri].max()
    slices = max(1, int(np.ceil((u_hi - u_lo) / cell - 1e-9)))
    sides = u_lo + np.arange(slices + 1) * cell
    low = np.full((count, slices), np.inf)
    high = np.full((count, slices), -np.inf)
    _sections(z, u, v, tri, planes, sides, low, high)  # the faces cut level
    low_t, high_t = low.T.copy(), high.T.copy()
    _sections(u, z, v, tri, sides, planes, low_t, high_t)  # and by the cells' sides
    low, high = np.minimum(low, low_t.T), np.maximum(high, high_t.T)
    used = np.unique(tri)
    inside = used[(z[used] >= z0) & (z[used] <= z1)]
    k = np.clip(((z[inside] - z0) / (z1 - z0) * count).astype(np.int64), 0, count - 1)
    j = np.clip(((u[inside] - u_lo) / cell).astype(np.int64), 0, slices - 1)
    np.minimum.at(low, (k, j), v[inside])  # corners inside a cell reach further
    np.maximum.at(high, (k, j), v[inside])
    low = np.floor(low / ROUND_MM - 1e-6) * ROUND_MM  # outward, so cells alike join
    high = np.ceil(high / ROUND_MM + 1e-6) * ROUND_MM
    result = []
    for i in range(count):
        run = None
        for j in range(slices):
            if not low[i, j] <= high[i, j]:
                run = None
                continue
            if run is not None and run[2] == low[i, j] and run[3] == high[i, j]:
                run[5] = sides[j + 1]
                continue
            run = [planes[i], planes[i + 1], low[i, j], high[i, j], sides[j], sides[j + 1]]
            result.append(run)
    return tuple(Band(*(float(x) for x in r)) for r in result)


def _sections(a, b, v, tri, planes, edges, low, high):
    """The part's faces cut by planes of a (z, or u along the jaws): each
    face a segment in (b, v), its reach across (v) put in the cells it
    crosses: low/high[i, j], i between planes i and i + 1, j between edges
    j and j + 1 of b."""
    A, B, V = a[tri], b[tri], v[tri]
    a_lo, a_hi = A.min(axis=1), A.max(axis=1)
    cells, slices = low.shape
    for p, h in enumerate(planes):
        hit = (a_lo <= h) & (a_hi >= h) & (a_hi > a_lo)
        if not hit.any():
            continue
        Ah, Bh, Vh = A[hit], B[hit], V[hit]
        bs, vs, ok = [], [], []
        for i, k in ((0, 1), (1, 2), (2, 0)):
            si, sk = Ah[:, i] - h, Ah[:, k] - h
            cross = (si * sk <= 0) & (si != sk)
            t = np.where(cross, si / np.where(si != sk, si - sk, 1.0), 0.0)
            bs.append(Bh[:, i] + t * (Bh[:, k] - Bh[:, i]))
            vs.append(Vh[:, i] + t * (Vh[:, k] - Vh[:, i]))
            ok.append(cross)
        bs, vs, ok = np.stack(bs, 1), np.stack(vs, 1), np.stack(ok, 1)
        n = np.arange(len(bs))
        first, last = np.where(ok, bs, np.inf).argmin(axis=1), np.where(ok, bs, -np.inf).argmax(axis=1)
        b0, b1, v0, v1 = bs[n, first], bs[n, last], vs[n, first], vs[n, last]
        v_min, v_max = np.where(ok, vs, np.inf).min(axis=1), np.where(ok, vs, -np.inf).max(axis=1)
        step = edges[1] - edges[0]
        j0 = np.clip(np.floor((b0 - edges[0]) / step).astype(np.int64), 0, slices - 1)
        j1 = np.clip(np.floor((b1 - edges[0]) / step).astype(np.int64), 0, slices - 1)
        many = j1 - j0 + 1
        seg = np.repeat(n, many)
        j = np.repeat(j0, many) + np.arange(many.sum()) - np.repeat(np.cumsum(many) - many, many)
        span = (b1 - b0)[seg]
        flat = span < 1e-9
        c0 = np.maximum(b0[seg], edges[j])
        c1 = np.minimum(b1[seg], edges[j + 1])
        f0 = np.where(flat, 0.0, (c0 - b0[seg]) / np.where(flat, 1.0, span))
        f1 = np.where(flat, 0.0, (c1 - b0[seg]) / np.where(flat, 1.0, span))
        w0 = v0[seg] + f0 * (v1 - v0)[seg]
        w1 = v0[seg] + f1 * (v1 - v0)[seg]
        inside = c1 >= c0 - 1e-9  # not past the ends of the cells
        lo = np.where(flat, v_min[seg], np.minimum(w0, w1))[inside]
        hi = np.where(flat, v_max[seg], np.maximum(w0, w1))[inside]
        j = j[inside]
        for cell in (p - 1, p):
            if 0 <= cell < cells:
                np.minimum.at(low[cell], j, lo)
                np.maximum.at(high[cell], j, hi)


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


def pieces(found, side, u0, u1):
    """The material of one soft jaw (side +1: the fixed jaw's, toward +v;
    -1: the moving jaw's) from u0 to u1 along the jaws, as boxes (u0, u1,
    v0, v1, z0, z1): the part's shape cut out of it, boxes alike joined."""
    near = found.middle + side * found.inner
    far = found.middle + side * (found.inner + found.thickness)
    bands = [b for b in found.bands if min(b.z_max, found.top) > max(b.z_min, found.bottom) and b.u_max > u0 and b.u_min < u1]
    levels = sorted({found.bottom, found.top} | {min(max(z, found.bottom), found.top) for b in bands for z in (b.z_min, b.z_max)})
    result, open_ = [], {}  # open_: (u0, u1, cut) -> its box in result, still growing up
    for za, zb in zip(levels, levels[1:]):
        if zb - za < 1e-9:
            continue
        here = sorted((max(b.u_min, u0), min(b.u_max, u1), b) for b in bands if b.z_min < zb - 1e-9 and b.z_max > za + 1e-9)
        row, at = [], u0
        for a, c, b in here:
            reach = b.high if side > 0 else b.low
            cut = max(near, reach) if side > 0 else min(near, reach)
            if a > at + 1e-9:
                row.append([at, a, near])
            a = max(a, at)
            if c > a + 1e-9:
                row.append([a, c, cut])
                at = c
        if u1 > at + 1e-9:
            row.append([at, u1, near])
        joined = []
        for piece in row:
            if joined and abs(joined[-1][2] - piece[2]) < 1e-9 and abs(joined[-1][1] - piece[0]) < 1e-9:
                joined[-1][1] = piece[1]
            else:
                joined.append(piece)
        grown = {}
        for a, c, cut in joined:
            key = (round(a, 6), round(c, 6), round(cut, 6))
            box = open_.get(key)
            if box is not None and abs(result[box][5] - za) < 1e-9:
                result[box][5] = zb
            else:
                v0, v1 = sorted((cut, far))
                result.append([a, c, v0, v1, za, zb])
                box = len(result) - 1
            grown[key] = box
        open_ = grown
    return [tuple(r) for r in result if r[1] - r[0] > 1e-9]


def describe(found):
    """(thickness, height, held) of the soft jaws as laid out."""
    return found.thickness, found.top - found.bottom, found.held


def wider(soft, found):
    """Whether the soft jaws had to be made thicker or higher for the part."""
    return found.thickness > soft.thickness_mm + 1e-9 or (found.top - found.bottom) > soft.height_mm + 1e-9

