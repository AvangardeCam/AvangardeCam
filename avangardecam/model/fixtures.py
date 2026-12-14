# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Fixtures of a setup (Others > Fixture, user 2026-12-14): one machine
vise or two side by side, each with its two jaws and a parallel stuck to
the inside of each jaw.

A vise is one of two kinds (VISE_KINDS): a compact NC vise 125 (NC: one
long body under both jaws, the seat 100 mm over the table, the jaws 39.5
mm higher, opening up to 310 mm; a simplified standard vise) or the
schematic vise of the synthetic examples (SCHEMATIC: a bed, two rails, a
body behind each jaw, the jaws 125 x 40 mm). The parallels are 125 mm long
from a standard set (PARALLEL_SET). It is laid
around the setup's stock: the jaws at the stock's sides across the
clamping axis (Y, or X when the vise is turned), the stock on the highest
parallel of the vise, every parallel and jaw on the vise's seat, so a
lower parallel leaves a gap. Two vises stand side by side along the jaws,
holding a long stock near its ends. A vise can be moved along the setup's
axes, each jaw on its own (its body and parallel go with it).

Plain Python, no FreeCAD: boxes are model.stock.Bounds in the setup's
coordinates (the stock's, as freecad_cam.stock_bounds gives them).
"""

import json
from dataclasses import asdict, dataclass, field, replace
from typing import NamedTuple, Optional

from avangardecam.model.stock import Bounds

MAX_MM = 2000.0  # a jaw, a parallel
MAX_SHIFT_MM = 2000.0
KIND = "vises"

ALONG_Y = "Y"  # jaws across Y: the stock held at its Y sides
ALONG_X = "X"
FIXED, MOVING = 0, 1  # the jaw at the back (Y+ or X+), the one in front

# a standard set of precision parallels: thickness -> heights (mm)
PARALLEL_SET = {
    8.0: (11.0, 16.0, 21.0, 26.0, 31.0, 36.0),
    10.0: (13.0, 18.0, 23.0, 28.0, 33.0, 38.0),
    12.0: (15.0, 20.0, 25.0, 30.0, 35.0, 40.0),
    14.0: (17.0, 22.0, 27.0, 32.0, 37.0, 42.0),
}

# the schematic parts of a vise, besides its jaws (mm)
RAIL_WIDTH_MM = 39.0  # along the jaw, at both ends of the jaw
RAIL_HEIGHT_MM = 10.0
RAIL_BEYOND_MM = 5.0  # past the bodies' backs
BED_HEIGHT_MM = 12.0
BED_BEYOND_X_MM = 4.5  # past the jaw's ends
BED_BEYOND_Y_MM = 8.0  # past the bodies' backs
BODY_LOWER_MM = 4.0  # a body is this much lower than its jaw
VISE_GAP_MM = 10.0  # between the beds of two vises with a short stock

SCHEMATIC = "schematic"  # a bed, two rails, a body behind each jaw
NC = "nc125"  # a compact NC vise 125: one long body under both jaws
VISE_KINDS = (NC, SCHEMATIC)
# the NC vise, simplified (mm): what holds and what the tool can hit
NC_JAW_WIDTH_MM = 125.0
NC_JAW_HEIGHT_MM = 39.5  # over the seat: 139.5 over the table
NC_JAW_THICKNESS_MM = 44.0  # across the jaw
NC_BODY_HEIGHT_MM = 100.0  # the table to the seat (where the parallels stand)
NC_BODY_WIDTH_MM = 126.0  # along the jaws
NC_BODY_LENGTH_MM = 398.0  # across the jaws, from the fixed jaw's back
NC_END_LENGTH_MM = 58.0  # the spindle's end past the body, in front (456 in all)
NC_END_WIDTH_MM = 88.0  # drawn
NC_END_HEIGHT_MM = 70.0  # drawn
NC_END_OVER_TABLE_MM = 15.0  # drawn
NC_OPENING_MM = 310.0  # the most the jaws open (as they are set on the body)


class FixtureError(ValueError):
    """A fixture the program cannot lay out; the message is for the user."""


def _check(name, value, maximum=MAX_MM):
    if not 0.0 < value <= maximum:
        raise FixtureError("The {} must be more than 0 and at most {:g} mm.".format(name, maximum))


def _check_shift(shift):
    if any(abs(v) > MAX_SHIFT_MM for v in shift):
        raise FixtureError("A vise or a jaw moves at most {:g} mm.".format(MAX_SHIFT_MM))


@dataclass(frozen=True)
class Parallel:
    """A parallel stuck to the inside of a jaw, in the middle of it."""

    thickness_mm: float = 10.0  # across the jaw
    height_mm: float = 28.0
    length_mm: float = 125.0  # along the jaw

    def validate(self):
        _check("parallel's thickness", self.thickness_mm)
        _check("parallel's height", self.height_mm)
        _check("parallel's length", self.length_mm)

    @property
    def standard(self):
        return self.height_mm in PARALLEL_SET.get(self.thickness_mm, ())


@dataclass(frozen=True)
class Jaw:
    shift_x_mm: float = 0.0  # moved along the setup's axes, from where it holds the stock
    shift_y_mm: float = 0.0
    shift_z_mm: float = 0.0
    parallel: Optional[Parallel] = field(default_factory=Parallel)

    def validate(self):
        _check_shift(self.shift)
        if self.parallel is not None:
            self.parallel.validate()

    @property
    def shift(self):
        return (self.shift_x_mm, self.shift_y_mm, self.shift_z_mm)


@dataclass(frozen=True)
class Vise:
    jaw_width_mm: float = 125.0  # along the jaw
    jaw_height_mm: float = 40.0  # from the seat
    jaw_thickness_mm: float = 14.0  # across the jaw
    body_thickness_mm: float = 29.0  # behind each jaw
    shift_x_mm: float = 0.0  # the whole vise moved along the setup's axes
    shift_y_mm: float = 0.0
    shift_z_mm: float = 0.0
    jaws: tuple = (Jaw(), Jaw())  # FIXED, MOVING
    kind: str = SCHEMATIC  # VISE_KINDS

    def validate(self):
        if self.kind not in VISE_KINDS:
            raise FixtureError("Unknown vise.")
        _check("jaw's width", self.jaw_width_mm)
        _check("jaw's height", self.jaw_height_mm)
        _check("jaw's thickness", self.jaw_thickness_mm)
        _check("body's thickness", self.body_thickness_mm)
        if self.jaw_height_mm <= BODY_LOWER_MM:
            raise FixtureError("The jaw must be higher than {:g} mm.".format(BODY_LOWER_MM))
        _check_shift(self.shift)
        if len(self.jaws) != 2:
            raise FixtureError("A vise has two jaws.")
        for jaw in self.jaws:
            jaw.validate()

    @property
    def shift(self):
        return (self.shift_x_mm, self.shift_y_mm, self.shift_z_mm)

    def with_jaw(self, index, jaw):
        jaws = list(self.jaws)
        jaws[index] = jaw
        return replace(self, jaws=tuple(jaws))


@dataclass(frozen=True)
class Fixture:
    vises: tuple = (Vise(),)  # one or two, side by side along the jaws
    along: str = ALONG_Y
    on: bool = True  # off: kept, but neither drawn nor checked against
    table: bool = False  # the machine's table drawn under it and checked against
    hidden: tuple = ()  # parts not drawn, still checked (view_key: ALL, TABLE, "<vise>", "<vise>:<jaw>")
    moved_x_mm: float = 0.0  # the part with the vises moved on the machine's table, the setup's X
    moved_y_mm: float = 0.0  # and Y (Edit vise > Move the part with the vise)

    def validate(self):
        _check_shift(self.moved + (0.0,))
        if len(self.vises) not in (1, 2):
            raise FixtureError("A fixture has one vise or two.")
        if self.along not in (ALONG_X, ALONG_Y):
            raise FixtureError("The jaws stand across X or across Y.")
        for vise in self.vises:
            vise.validate()

    def with_vise(self, index, vise):
        vises = list(self.vises)
        vises[index] = vise
        return replace(self, vises=tuple(vises))

    def with_jaw(self, vise, index, jaw):
        return self.with_vise(vise, self.vises[vise].with_jaw(index, jaw))

    @property
    def moved(self):
        return (self.moved_x_mm, self.moved_y_mm)

    def with_part_moved(self, index, vise):
        """The fixture with a vise changed as typed in Edit vise, but its move
        along X and Y taken by the part: the part with all the vises goes
        that far on the machine's table (two vises hold one part), the vises
        stay where they hold it. Z is the vise's own (it stands on the table)."""
        old = self.vises[index]
        dx, dy = vise.shift_x_mm - old.shift_x_mm, vise.shift_y_mm - old.shift_y_mm
        kept = replace(vise, shift_x_mm=old.shift_x_mm, shift_y_mm=old.shift_y_mm)
        return replace(self.with_vise(index, kept), moved_x_mm=self.moved_x_mm + dx, moved_y_mm=self.moved_y_mm + dy)

    def with_hidden(self, key, hide):
        """The fixture with a part hidden in 3D or shown again (only the view)."""
        rest = tuple(k for k in self.hidden if k != key)
        return replace(self, hidden=tuple(sorted(rest + (key,))) if hide else rest)


# -- hiding parts in 3D (the eye in the project list; checks go on) ------------------------

ALL = "all"  # the whole fixture with the table
TABLE = "table"  # the machine's table


def view_key(vise=None, jaw=None):
    """The key of the whole fixture (no vise), a vise or a jaw in Fixture.hidden."""
    if vise is None:
        return ALL
    return str(vise) if jaw is None else "{}:{}".format(vise, jaw)


def is_hidden(fixture, key):
    return key in fixture.hidden


def shown(fixture, found):
    """The blocks of the fixture drawn in 3D: those of hidden vises and
    jaws left out (all of them with the whole fixture hidden)."""
    hidden = set(fixture.hidden)
    if ALL in hidden:
        return []
    return [b for b in found if view_key(b.vise) not in hidden and (b.jaw is None or view_key(b.vise, b.jaw) not in hidden)]


def table_shown(fixture):
    return not ({ALL, TABLE} & set(fixture.hidden))


def nc_vise():
    """The NC vise 125 as it comes."""
    return Vise(NC_JAW_WIDTH_MM, NC_JAW_HEIGHT_MM, NC_JAW_THICKNESS_MM, kind=NC)


def kind_name(kind):
    return "NC vise 125" if kind == NC else "Vise with bed and rails"


def vises(count, parallels=(Parallel(), Parallel()), vise=Vise()):
    """A fixture of count vises alike, the jaws with these parallels (FIXED, MOVING; None: no parallel)."""
    jaws = tuple(Jaw(parallel=p) for p in parallels)
    return Fixture(tuple(replace(vise, jaws=jaws) for _ in range(count)))


def fixture_name(fixture):
    return "One vise" if len(fixture.vises) == 1 else "Two vises"


def vise_name(fixture, index):
    return "Vise" if len(fixture.vises) == 1 else "Vise {}".format(index + 1)


def vise_title(fixture, index):
    """A vise in the project list: its kind, numbered with two vises."""
    name = kind_name(fixture.vises[index].kind)
    return name if len(fixture.vises) == 1 else "{} {}".format(name, index + 1)


def jaw_name(index):
    return "Fixed jaw" if index == FIXED else "Moving jaw"


# -- saving --------------------------------------------------------------------------


def to_text(fixture):
    data = {"kind": KIND, "along": fixture.along, "vises": [asdict(v) for v in fixture.vises], "on": fixture.on, "table": fixture.table}
    if fixture.hidden:
        data["hidden"] = list(fixture.hidden)
    if any(fixture.moved):
        data["moved"] = list(fixture.moved)
    return json.dumps(data, sort_keys=True)


def _jaw(item):
    item = dict(item)
    parallel = item.pop("parallel", None)
    return Jaw(parallel=Parallel(**parallel) if parallel else None, **item)


def from_text(text):
    """The fixture saved by to_text, or None for none (an empty or unknown text)."""
    if not text:
        return None
    try:
        data = json.loads(text)
        if data.get("kind") != KIND:
            return None
        found = []
        for item in data["vises"]:
            item = dict(item)
            jaws = tuple(_jaw(j) for j in item.pop("jaws"))
            found.append(Vise(jaws=jaws, **item))
        hidden = tuple(str(k) for k in data.get("hidden", ()))
        mx, my = (float(v) for v in data.get("moved", (0.0, 0.0)))
        return Fixture(tuple(found), data.get("along", ALONG_Y), bool(data.get("on", True)), bool(data.get("table", False)), hidden, mx, my)  # fmt: skip
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


# -- laying it out ----------------------------------------------------------------------


class Block(NamedTuple):
    vise: int  # index of the vise
    jaw: Optional[int]  # index of the jaw it goes with, None: the vise's bed and rails
    part: str  # "bed", "rail", "body", "jaw", "parallel"
    bounds: Bounds


def seat_z(vise, stock):
    """Z of the vise's seat (where jaws and parallels stand): under the
    stock by the vise's highest parallel, then moved with the vise."""
    heights = [jaw.parallel.height_mm for jaw in vise.jaws if jaw.parallel is not None]
    return stock.z_min - (max(heights) if heights else 0.0) + vise.shift_z_mm


def _frame(fixture, stock):
    """(middle along the jaws, back face, front face, stock length along the jaws)."""
    if fixture.along == ALONG_Y:
        return (stock.x_min + stock.x_max) / 2.0, stock.y_max, stock.y_min, stock.x_max - stock.x_min
    return (stock.y_min + stock.y_max) / 2.0, stock.x_max, stock.x_min, stock.y_max - stock.y_min


def _box(u0, u1, v0, v1, z0, z1, along, shift):
    """A box from the vise's coordinates (u along the jaws, v across them)
    to the setup's, moved by shift (in the setup's axes)."""
    if along == ALONG_Y:
        x0, x1, y0, y1 = u0, u1, v0, v1
    else:
        x0, x1, y0, y1 = v0, v1, u0, u1
    dx, dy, dz = shift
    return Bounds(x0 + dx, y0 + dy, z0 + dz, x1 + dx, y1 + dy, z1 + dz)


def _across(fixture, shift):
    """A shift in the setup's axes split into (along the jaws, across them)."""
    return (shift[0], shift[1]) if fixture.along == ALONG_Y else (shift[1], shift[0])


def middles(fixture, stock):
    """Where the middle of each vise is along the jaws, before it is moved:
    one vise in the middle of the stock; two holding the stock near its
    ends, at least far enough apart for their beds not to meet."""
    mid, _back, _front, length = _frame(fixture, stock)
    if len(fixture.vises) == 1:
        return (mid,)
    widest = max(v.jaw_width_mm for v in fixture.vises)
    apart = max(length - widest, widest + 2 * BED_BEYOND_X_MM + VISE_GAP_MM) / 2.0
    return (mid - apart, mid + apart)


def blocks(fixture, stock):
    """The fixture's boxes around the stock (Bounds in the setup's coordinates)."""
    _mid, back, front, _length = _frame(fixture, stock)
    result = []
    for index, (vise, middle) in enumerate(zip(fixture.vises, middles(fixture, stock))):
        seat = seat_z(vise, stock)
        u0, u1 = middle - vise.jaw_width_mm / 2.0, middle + vise.jaw_width_mm / 2.0
        backs = []  # the backs of the bodies across the jaws, as their jaws were moved
        for j, jaw in enumerate(vise.jaws):
            face, out = (back, 1.0) if j == FIXED else (front, -1.0)  # out: away from the stock
            # the vise's own Z is in its seat
            shift = (vise.shift_x_mm + jaw.shift_x_mm, vise.shift_y_mm + jaw.shift_y_mm, jaw.shift_z_mm)
            jaw_end = face + out * vise.jaw_thickness_mm
            body_end = jaw_end if vise.kind == NC else jaw_end + out * vise.body_thickness_mm
            v0, v1 = sorted((face, jaw_end))
            box = _box(u0, u1, v0, v1, seat, seat + vise.jaw_height_mm, fixture.along, shift)
            result.append(Block(index, j, "jaw", box))
            if vise.kind != NC:
                v0, v1 = sorted((jaw_end, body_end))
                box = _box(u0, u1, v0, v1, seat, seat + vise.jaw_height_mm - BODY_LOWER_MM, fixture.along, shift)
                result.append(Block(index, j, "body", box))
            if jaw.parallel is not None:
                p = jaw.parallel
                p0, p1 = middle - p.length_mm / 2.0, middle + p.length_mm / 2.0
                v0, v1 = sorted((face, face - out * p.thickness_mm))
                box = _box(p0, p1, v0, v1, seat, seat + p.height_mm, fixture.along, shift)
                result.append(Block(index, j, "parallel", box))
            backs.append(body_end + _across(fixture, jaw.shift)[1])
        shift = (vise.shift_x_mm, vise.shift_y_mm, 0.0)
        if vise.kind == NC:
            result += _nc_body(index, middle, backs[FIXED], seat, fixture.along, shift)
            continue
        # the bed and the rails under both bodies, moved with the vise only
        lo, hi = min(backs), max(backs)
        for r0 in (u0, u1 - RAIL_WIDTH_MM):
            box = _box(r0, r0 + RAIL_WIDTH_MM, lo - RAIL_BEYOND_MM, hi + RAIL_BEYOND_MM, seat - RAIL_HEIGHT_MM, seat, fixture.along, shift)  # fmt: skip
            result.append(Block(index, None, "rail", box))
        z0 = seat - RAIL_HEIGHT_MM - BED_HEIGHT_MM
        box = _box(u0 - BED_BEYOND_X_MM, u1 + BED_BEYOND_X_MM, lo - BED_BEYOND_Y_MM, hi + BED_BEYOND_Y_MM, z0, seat - RAIL_HEIGHT_MM, fixture.along, shift)  # fmt: skip
        result.append(Block(index, None, "bed", box))
    return result


def _nc_body(index, middle, back, seat, along, shift):
    """The NC vise's body from the fixed jaw's back to the front, and the
    spindle's end past it."""
    u0, u1 = middle - NC_BODY_WIDTH_MM / 2.0, middle + NC_BODY_WIDTH_MM / 2.0
    front = back - NC_BODY_LENGTH_MM
    table = seat - NC_BODY_HEIGHT_MM
    body = _box(u0, u1, front, back, table, seat, along, shift)
    e0, e1 = middle - NC_END_WIDTH_MM / 2.0, middle + NC_END_WIDTH_MM / 2.0
    z0 = table + NC_END_OVER_TABLE_MM
    end = _box(e0, e1, front - NC_END_LENGTH_MM, front, z0, z0 + NC_END_HEIGHT_MM, along, shift)
    return [Block(index, None, "body", body), Block(index, None, "spindle", end)]


def opening(fixture, index, stock):
    """How far apart a vise's jaws stand (mm), as they hold the stock and are moved."""
    vise = fixture.vises[index]
    _mid, back, front, _length = _frame(fixture, stock)
    fixed, moving = (_across(fixture, jaw.shift)[1] for jaw in vise.jaws)
    return (back + fixed) - (front + moving)


def opens_enough(fixture, index, stock):
    """Whether the vise opens as wide as it holds the stock (the NC vise up
    to NC_OPENING_MM; the schematic one any width)."""
    vise = fixture.vises[index]
    return vise.kind != NC or opening(fixture, index, stock) <= NC_OPENING_MM + 1e-9


def overhang(fixture, index, stock):
    """How far the stock sticks out past the ends of a vise's jaws along
    them: (on the minus side, on the plus side), mm; minus: the jaw reaches
    past the stock there. The jaws' own shifts are left out: the vise's."""
    vise = fixture.vises[index]
    middle = middles(fixture, stock)[index] + _across(fixture, vise.shift)[0]
    low, high = (stock.x_min, stock.x_max) if fixture.along == ALONG_Y else (stock.y_min, stock.y_max)
    return (middle - vise.jaw_width_mm / 2.0) - low, high - (middle + vise.jaw_width_mm / 2.0)


def shift_for_overhang(fixture, index, stock, side, mm):
    """The vise's shift along the jaws (in the setup's X for jaws across Y,
    else Y) that makes the stock stick out mm past the jaws on side (-1:
    the minus side, +1: the plus side)."""
    vise = fixture.vises[index]
    along = _across(fixture, vise.shift)[0]
    neg, pos = overhang(fixture, index, stock)
    return along + (mm - neg) if side < 0 else along - (mm - pos)


def with_shift_along(fixture, vise, value):
    """The vise with its shift along the jaws set to value."""
    if fixture.along == ALONG_Y:
        return replace(vise, shift_x_mm=value)
    return replace(vise, shift_y_mm=value)


def grip(fixture, vise, index, stock):
    """How high a jaw holds the stock (mm, 0 when it does not reach it)
    and how far the stock's top stands above the jaw (minus: below it)."""
    jaw = next(b.bounds for b in blocks(fixture, stock) if b.vise == vise and b.jaw == index and b.part == "jaw")
    held = max(0.0, min(jaw.z_max, stock.z_max) - max(jaw.z_min, stock.z_min))
    return held, stock.z_max - jaw.z_max
