# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Fixtures of a setup (Others > Fixture, user 2026-12-14): to begin with a
machine vise with one jaw or two, and a parallel stuck to the inside of
each jaw.

The vise is laid around the setup's stock: the jaws stand at its sides
across the clamping axis (Y, or X when the part lies the other way), the
parallels under it. The stock rests on the highest parallel; every
parallel and jaw stands on the vise's bed under it, so a lower parallel
leaves a gap. Each jaw can be moved along the setup's axes on its own (its
parallel goes with it) and has its own size and parallel.

Plain Python, no FreeCAD: boxes are model.stock.Bounds in the setup's
coordinates (the stock's, as freecad_cam.stock_bounds gives them).
"""

import json
from dataclasses import asdict, dataclass, field, replace
from typing import NamedTuple, Optional

from avangardecam.model.stock import Bounds

MAX_MM = 2000.0  # a jaw, a parallel
MAX_SHIFT_MM = 2000.0

VISE = "vise"
ALONG_Y = "Y"  # jaws across Y (the part clamped at its Y sides)
ALONG_X = "X"
FIXED, MOVING = 0, 1  # the jaw at the back (Y+ or X+), the one in front


class FixtureError(ValueError):
    """A fixture the program cannot lay out; the message is for the user."""


@dataclass(frozen=True)
class Parallel:
    """A parallel stuck to the inside of a jaw: as long as the jaw is wide."""

    thickness_mm: float = 8.0  # across the jaw
    height_mm: float = 40.0

    def validate(self):
        for name, value in (("thickness", self.thickness_mm), ("height", self.height_mm)):
            if not 0.0 < value <= MAX_MM:
                raise FixtureError("The parallel's {} must be more than 0 and at most {:g} mm.".format(name, MAX_MM))


@dataclass(frozen=True)
class Jaw:
    width_mm: float = 150.0  # along the jaw
    height_mm: float = 50.0
    thickness_mm: float = 20.0  # across the jaw
    shift_x_mm: float = 0.0  # moved along the setup's axes, from where it clamps the stock
    shift_y_mm: float = 0.0
    shift_z_mm: float = 0.0
    parallel: Optional[Parallel] = field(default_factory=Parallel)

    def validate(self):
        for name, value in (("width", self.width_mm), ("height", self.height_mm), ("thickness", self.thickness_mm)):
            if not 0.0 < value <= MAX_MM:
                raise FixtureError("The jaw's {} must be more than 0 and at most {:g} mm.".format(name, MAX_MM))
        for value in (self.shift_x_mm, self.shift_y_mm, self.shift_z_mm):
            if abs(value) > MAX_SHIFT_MM:
                raise FixtureError("A jaw moves at most {:g} mm.".format(MAX_SHIFT_MM))
        if self.parallel is not None:
            self.parallel.validate()

    @property
    def shift(self):
        return (self.shift_x_mm, self.shift_y_mm, self.shift_z_mm)


@dataclass(frozen=True)
class Vise:
    jaws: tuple = (Jaw(), Jaw())  # FIXED, then MOVING
    along: str = ALONG_Y

    def validate(self):
        if len(self.jaws) not in (1, 2):
            raise FixtureError("A vise has one jaw or two.")
        if self.along not in (ALONG_X, ALONG_Y):
            raise FixtureError("The jaws stand across X or across Y.")
        for jaw in self.jaws:
            jaw.validate()

    def with_jaw(self, index, jaw):
        jaws = list(self.jaws)
        jaws[index] = jaw
        return replace(self, jaws=tuple(jaws))


def one_jaw(parallel=Parallel()):
    return Vise((Jaw(parallel=parallel),))


def two_jaws(parallel=Parallel()):
    return Vise((Jaw(parallel=parallel), Jaw(parallel=parallel)))


def jaw_name(vise, index):
    """What the user calls a jaw."""
    if len(vise.jaws) == 1:
        return "Jaw"
    return "Fixed jaw" if index == FIXED else "Moving jaw"


def vise_name(vise):
    return "Vise, one jaw" if len(vise.jaws) == 1 else "Vise, two jaws"


# -- saving --------------------------------------------------------------------------


def to_text(vise):
    data = {"kind": VISE, "along": vise.along, "jaws": [asdict(jaw) for jaw in vise.jaws]}
    return json.dumps(data, sort_keys=True)


def from_text(text):
    """The vise saved by to_text, or None for no fixture (an empty text)."""
    if not text:
        return None
    try:
        data = json.loads(text)
        if data.get("kind") != VISE:
            return None
        jaws = []
        for item in data["jaws"]:
            item = dict(item)
            parallel = item.pop("parallel", None)
            jaws.append(Jaw(parallel=Parallel(**parallel) if parallel else None, **item))
        return Vise(tuple(jaws), data.get("along", ALONG_Y))
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


# -- laying it out ----------------------------------------------------------------------


class Block(NamedTuple):
    jaw: int  # index of the jaw it belongs to
    part: str  # "jaw" or "parallel"
    bounds: Bounds


def bed_z(vise, stock):
    """Z of the vise's bed: under the stock by the highest parallel."""
    heights = [jaw.parallel.height_mm for jaw in vise.jaws if jaw.parallel is not None]
    return stock.z_min - (max(heights) if heights else 0.0)


def _box(u0, u1, v0, v1, z0, z1, along, shift):
    """A box from the jaw's coordinates (u along it, v across it) to the
    setup's, moved by shift."""
    if along == ALONG_Y:
        x0, x1, y0, y1 = u0, u1, v0, v1
    else:
        x0, x1, y0, y1 = v0, v1, u0, u1
    dx, dy, dz = shift
    return Bounds(x0 + dx, y0 + dy, z0 + dz, x1 + dx, y1 + dy, z1 + dz)


def blocks(vise, stock):
    """The vise's boxes around the stock (Bounds in the setup's coordinates):
    each jaw against its side of the stock, its parallel on the inside."""
    if vise.along == ALONG_Y:
        u_mid = (stock.x_min + stock.x_max) / 2.0
        back, front = stock.y_max, stock.y_min
    else:
        u_mid = (stock.y_min + stock.y_max) / 2.0
        back, front = stock.x_max, stock.x_min
    bed = bed_z(vise, stock)
    result = []
    for index, jaw in enumerate(vise.jaws):
        u0, u1 = u_mid - jaw.width_mm / 2.0, u_mid + jaw.width_mm / 2.0
        if index == FIXED:
            face, out = back, 1.0  # the jaw lies outside the face, beyond it
        else:
            face, out = front, -1.0
        v0, v1 = sorted((face, face + out * jaw.thickness_mm))
        result.append(Block(index, "jaw", _box(u0, u1, v0, v1, bed, bed + jaw.height_mm, vise.along, jaw.shift)))
        if jaw.parallel is not None:
            p = jaw.parallel
            v0, v1 = sorted((face, face - out * p.thickness_mm))
            result.append(Block(index, "parallel", _box(u0, u1, v0, v1, bed, bed + p.height_mm, vise.along, jaw.shift)))
    return result


def grip(vise, index, stock):
    """How high the jaw holds the stock (mm, 0 when it does not reach it)
    and how far the stock's top stands above the jaw (minus: below it)."""
    jaw = next(b.bounds for b in blocks(vise, stock) if b.jaw == index and b.part == "jaw")
    held = max(0.0, min(jaw.z_max, stock.z_max) - max(jaw.z_min, stock.z_min))
    return held, stock.z_max - jaw.z_max
