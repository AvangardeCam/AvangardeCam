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

from avangardecam.model import soft_jaws
from avangardecam.model.stock import Bounds

MAX_MM = 2000.0  # a jaw, a parallel
MAX_SHIFT_MM = 2000.0
KIND = "vises"
MAX_VISES = 8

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
    """A parallel on the inside of a jaw, in the middle of it; in_mm: moved
    that far from the jaw in under the part (the user: a parallel under the
    edge of the face the part lies on, e.g. beside a step that would hang
    over a parallel at the jaw; also how a drill going through is checked
    against it). 0: stuck to the jaw."""

    thickness_mm: float = 10.0  # across the jaw
    height_mm: float = 28.0
    length_mm: float = 125.0  # along the jaw
    in_mm: float = 0.0  # from the jaw in under the part

    def validate(self):
        _check("parallel's thickness", self.thickness_mm)
        _check("parallel's height", self.height_mm)
        _check("parallel's length", self.length_mm)
        if not 0.0 <= self.in_mm <= MAX_SHIFT_MM:
            raise FixtureError("A parallel moves in from its jaw 0 to {:g} mm.".format(MAX_SHIFT_MM))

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
    own_parallel: bool = False  # the moving jaw's own parallel; else the fixed jaw's (Custom)
    soft: Optional[soft_jaws.SoftJaws] = None  # soft jaws cut to the part (no parallels then)

    def __post_init__(self):
        """Without its own parallel the moving jaw has the fixed jaw's."""
        if len(self.jaws) == 2 and not self.own_parallel and self.jaws[MOVING].parallel != self.jaws[FIXED].parallel:
            moving = replace(self.jaws[MOVING], parallel=self.jaws[FIXED].parallel)
            object.__setattr__(self, "jaws", (self.jaws[FIXED], moving))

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
        if self.soft is not None:
            try:
                self.soft.validate()
            except soft_jaws.SoftJawError as exc:
                raise FixtureError(str(exc))

    @property
    def shift(self):
        return (self.shift_x_mm, self.shift_y_mm, self.shift_z_mm)

    def with_jaw(self, index, jaw, own=None):
        """The vise with a jaw changed. own: whether the moving jaw keeps a
        parallel of its own (None: when it differs from the fixed jaw's; a
        changed fixed jaw's parallel goes to the moving jaw without one)."""
        jaws = list(self.jaws)
        jaws[index] = jaw
        if own is None:
            own = self.own_parallel if index == FIXED else jaws[MOVING].parallel != jaws[FIXED].parallel
        return replace(self, jaws=tuple(jaws), own_parallel=own)


@dataclass(frozen=True)
class PartOut:
    """Where the part sits along the jaws (Move part): how far it sticks out
    past the outermost jaw at one end, kept as the user asked for it (a
    stock changed later keeps it sticking out as far)."""

    side: int  # -1: the minus end along the jaws (X- for jaws across Y), +1: the plus end
    mm: float  # past the jaw's end; minus: the part ends inside the jaw

    def validate(self):
        if self.side not in (-1, 1):
            raise FixtureError("The part sticks out at the minus or the plus end.")
        if not -MAX_SHIFT_MM <= self.mm <= MAX_SHIFT_MM:
            raise FixtureError("How far the part sticks out must be within ±{:g} mm.".format(MAX_SHIFT_MM))


@dataclass(frozen=True)
class Fixture:
    vises: tuple = (Vise(),)  # one or two, side by side along the jaws
    along: str = ALONG_Y
    on: bool = True  # off: kept, but neither drawn nor checked against
    table: bool = False  # the machine's table drawn under it and checked against
    hidden: tuple = ()  # parts not drawn, still checked (view_key: ALL, TABLE, "<vise>", "<vise>:<jaw>")
    moved_x_mm: float = 0.0  # the part with the vises moved on the machine's table, the setup's X
    moved_y_mm: float = 0.0  # and Y (Edit vise > Move the part with the vise)
    part_out: Optional[PartOut] = None  # the part along the jaws (Move part); None: in the middle

    def validate(self):
        _check_shift(self.moved + (0.0,))
        if self.part_out is not None:
            self.part_out.validate()
        if not 1 <= len(self.vises) <= MAX_VISES:
            raise FixtureError("A fixture has 1 to {} vises.".format(MAX_VISES))
        if self.along not in (ALONG_X, ALONG_Y):
            raise FixtureError("The jaws stand across X or across Y.")
        for vise in self.vises:
            vise.validate()

    def with_vise(self, index, vise):
        vises = list(self.vises)
        vises[index] = vise
        return replace(self, vises=tuple(vises))

    def with_jaw(self, vise, index, jaw, own=None):
        return self.with_vise(vise, self.vises[vise].with_jaw(index, jaw, own))

    @property
    def moved(self):
        return (self.moved_x_mm, self.moved_y_mm)

    def with_part_moved(self, index, vise):
        """The fixture with a vise changed as typed in Edit vise, but its move
        along X and Y taken by the part too: that vise with the part goes
        that far on the machine's table, the other vises stay where they
        stand on it (so they move the other way from the part). Z is the
        vise's own (it stands on the table)."""
        old = self.vises[index]
        dx, dy = vise.shift_x_mm - old.shift_x_mm, vise.shift_y_mm - old.shift_y_mm
        vises = [
            replace(vise, shift_x_mm=old.shift_x_mm, shift_y_mm=old.shift_y_mm) if i == index
            else replace(v, shift_x_mm=v.shift_x_mm - dx, shift_y_mm=v.shift_y_mm - dy)
            for i, v in enumerate(self.vises)
        ]  # fmt: skip
        return replace(self, vises=tuple(vises), moved_x_mm=self.moved_x_mm + dx, moved_y_mm=self.moved_y_mm + dy)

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
    own = parallels[MOVING] != parallels[FIXED]
    return Fixture(tuple(replace(vise, jaws=jaws, own_parallel=own) for _ in range(count)))


def fixture_name(fixture):
    return "One vise" if len(fixture.vises) == 1 else "{} vises".format(len(fixture.vises))


def vise_name(fixture, index):
    return "Vise" if len(fixture.vises) == 1 else "Vise {}".format(index + 1)


def vise_title(fixture, index):
    """A vise in the project list: its kind, numbered with more vises."""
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
    if fixture.part_out is not None:
        data["part_out"] = [fixture.part_out.side, fixture.part_out.mm]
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
            if "own_parallel" not in item:  # saved before: its own when it differs
                item["own_parallel"] = len(jaws) == 2 and jaws[MOVING].parallel != jaws[FIXED].parallel
            soft = item.pop("soft", None)
            found.append(Vise(jaws=jaws, soft=soft_jaws.SoftJaws(**soft) if soft else None, **item))
        hidden = tuple(str(k) for k in data.get("hidden", ()))
        mx, my = (float(v) for v in data.get("moved", (0.0, 0.0)))
        out = data.get("part_out")
        out = PartOut(int(out[0]), float(out[1])) if out else None
        return Fixture(tuple(found), data.get("along", ALONG_Y), bool(data.get("on", True)), bool(data.get("table", False)), hidden, mx, my, out)  # fmt: skip
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


# -- laying it out ----------------------------------------------------------------------


class Block(NamedTuple):
    vise: int  # index of the vise
    jaw: Optional[int]  # index of the jaw it goes with, None: the vise's bed and rails
    part: str  # "bed", "rail", "body", "jaw", "parallel", "soft jaw"
    bounds: Bounds


def soft_layout(fixture, index, stock, bands=None):
    """The soft jaws of a vise laid around the stock (model.soft_jaws.Layout),
    None without them. bands: the part's section across the jaws
    (soft_jaws.mesh_bands; None: the stock is a box)."""
    vise = fixture.vises[index]
    if vise.soft is None:
        return None
    return soft_jaws.layout(vise.soft, stock, fixture.along == ALONG_Y, bands)


def _faces(fixture, index, stock, bands=None):
    """(z of the seat, where the fixed jaw's inside stands across the jaws,
    where the moving one's) before the jaws are moved: at the stock's
    sides, or behind the soft jaws."""
    vise = fixture.vises[index]
    _mid, back, front, _length = _frame(fixture, stock)
    soft = soft_layout(fixture, index, stock, bands)
    if soft is None:
        return seat_z(vise, stock), back, front
    reach = soft.inner + soft.thickness
    return soft.bottom + vise.shift_z_mm, soft.middle + reach, soft.middle - reach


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
    one vise in the middle of the stock; more in a row along the jaws, the
    outer ones holding the stock near its ends, at least far enough apart
    for their beds not to meet."""
    mid, _back, _front, length = _frame(fixture, stock)
    n = len(fixture.vises)
    if n == 1:
        return (mid,)
    widest = max(v.jaw_width_mm for v in fixture.vises)
    pitch = max((length - widest) / (n - 1), widest + 2 * BED_BEYOND_X_MM + VISE_GAP_MM)
    return tuple(mid + (i - (n - 1) / 2.0) * pitch for i in range(n))


# -- vises as objects of their own: added, copied, taken away, the others stay ----------------


def footprint(vise):
    """How wide a vise is along its jaws (mm)."""
    if vise.kind == NC:
        return max(vise.jaw_width_mm, NC_BODY_WIDTH_MM)
    return vise.jaw_width_mm + 2 * BED_BEYOND_X_MM


def places(fixture, stock):
    """Where the middle of each vise is along the jaws, as it is moved (the
    part's place along the jaws, part_offset, left out: all the vises go
    with it)."""
    return tuple(m + _across(fixture, v.shift)[0] for m, v in zip(middles(fixture, stock), fixture.vises))


def at_places(fixture, stock, vises, found):
    """The fixture with these vises, each moved along the jaws so that its
    middle is at its place in found."""
    new = replace(fixture, vises=tuple(vises))
    moved = [with_shift_along(new, v, p - m) for v, p, m in zip(vises, found, middles(new, stock))]
    return replace(new, vises=tuple(moved))


def _renumbered(hidden, number):
    """Fixture.hidden with the vises renumbered (number(old) -> new, None: gone)."""
    result = []
    for key in hidden:
        head, sep, rest = key.partition(":")
        if not head.isdigit():
            result.append(key)
            continue
        new = number(int(head))
        if new is not None:
            result.append(str(new) + sep + rest)
    return tuple(sorted(result))


def copied(fixture, stock, index):
    """A copy of a vise next to it along the jaws (after it in the list);
    the other vises stay where they are."""
    if len(fixture.vises) >= MAX_VISES:
        raise FixtureError("A fixture has at most {} vises.".format(MAX_VISES))
    vise = fixture.vises[index]
    vises, found = list(fixture.vises), list(places(fixture, stock))
    vises.insert(index + 1, vise)
    found.insert(index + 1, found[index] + footprint(vise) + VISE_GAP_MM)
    hidden = _renumbered(fixture.hidden, lambda k: k + 1 if k > index else k)
    return replace(at_places(fixture, stock, vises, found), hidden=hidden)


def without(fixture, stock, index):
    """The fixture without a vise; the others stay where they are."""
    if len(fixture.vises) < 2:
        raise FixtureError("A fixture has at least one vise; delete the fixture instead.")
    vises, found = list(fixture.vises), list(places(fixture, stock))
    del vises[index], found[index]
    hidden = _renumbered(fixture.hidden, lambda k: None if k == index else (k - 1 if k > index else k))
    return replace(at_places(fixture, stock, vises, found), hidden=hidden)


def resized(old, new, stock):
    """A fixture made anew with another number of vises (the Fixture window):
    vises not moved along the jaws are laid out in a row again; moved ones
    stay where they are, the vises added follow the last one."""
    if old is None or len(old.vises) == len(new.vises):
        return new
    keep = min(len(old.vises), len(new.vises))
    gone = lambda k: k if k < keep else None  # noqa: E731
    if not any(_across(old, v.shift)[0] for v in old.vises):
        return replace(new, hidden=_renumbered(new.hidden, gone))
    found = list(places(old, stock))[:keep]
    while len(found) < len(new.vises):
        found.append(found[-1] + footprint(new.vises[len(found) - 1]) + VISE_GAP_MM)
    vises = [with_shift_along(new, v, 0.0) for v in new.vises]
    return replace(at_places(new, stock, vises, found), hidden=_renumbered(new.hidden, gone))


def unmoved(fixture):
    """The fixture as first laid out: no vise or jaw moved along X or Y
    (where the machine's table stands under it)."""
    def jaw(j):
        return replace(j, shift_x_mm=0.0, shift_y_mm=0.0)

    vises = tuple(replace(v, shift_x_mm=0.0, shift_y_mm=0.0, jaws=tuple(jaw(j) for j in v.jaws)) for v in fixture.vises)
    return replace(fixture, vises=vises, part_out=None)


def blocks(fixture, stock, bands=None):
    """The fixture's boxes around the stock (Bounds in the setup's
    coordinates); bands: the part's section for soft jaws (soft_layout)."""
    result = []
    offset = part_offset(fixture, stock)
    for index, (vise, middle) in enumerate(zip(fixture.vises, middles(fixture, stock))):
        middle += offset
        seat, back, front = _faces(fixture, index, stock, bands)
        soft = soft_layout(fixture, index, stock, bands)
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
            if soft is not None:  # in front of the jaw, the part's shape cut out; no parallel
                # cut where the part is: a vise moved along the jaws holds the part elsewhere in them
                along = _across(fixture, shift)[0]
                for a, b, v0, v1, z0, z1 in soft_jaws.pieces(soft, 1 if j == FIXED else -1, u0 + along, u1 + along):
                    box = _box(a - along, b - along, v0, v1, z0 + vise.shift_z_mm, z1 + vise.shift_z_mm, fixture.along, shift)  # fmt: skip
                    result.append(Block(index, j, "soft jaw", box))
            if vise.kind != NC:
                v0, v1 = sorted((jaw_end, body_end))
                box = _box(u0, u1, v0, v1, seat, seat + vise.jaw_height_mm - BODY_LOWER_MM, fixture.along, shift)
                result.append(Block(index, j, "body", box))
            if jaw.parallel is not None and soft is None:
                p = jaw.parallel
                p0, p1 = middle - p.length_mm / 2.0, middle + p.length_mm / 2.0
                inner = face - out * p.in_mm  # moved in under the part
                v0, v1 = sorted((inner, inner - out * p.thickness_mm))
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


def opening(fixture, index, stock, bands=None):
    """How far apart a vise's jaws stand (mm), as they hold the stock and are moved."""
    vise = fixture.vises[index]
    _seat, back, front = _faces(fixture, index, stock, bands)
    fixed, moving = (_across(fixture, jaw.shift)[1] for jaw in vise.jaws)
    return (back + fixed) - (front + moving)


def opens_enough(fixture, index, stock, bands=None):
    """Whether the vise opens as wide as it holds the stock (the NC vise up
    to NC_OPENING_MM; the schematic one any width)."""
    vise = fixture.vises[index]
    return vise.kind != NC or opening(fixture, index, stock, bands) <= NC_OPENING_MM + 1e-9


def overhang(fixture, index, stock):
    """How far the stock sticks out past the ends of a vise's jaws along
    them: (on the minus side, on the plus side), mm; minus: the jaw reaches
    past the stock there. The jaws' own shifts are left out: the vise's."""
    vise = fixture.vises[index]
    middle = middles(fixture, stock)[index] + _across(fixture, vise.shift)[0] + part_offset(fixture, stock)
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


# -- the part along the jaws (Move part) --------------------------------------------------------
#
# The vises stand where they are laid out and moved (places); where the part
# sits along the jaws moves all of them together, by part_offset, so that the
# part sticks out past the outermost jaw as asked (PartOut). Moving one vise
# (Edit vise) or adding one keeps the others where they are: the part's
# overhang is taken as it then is (repinned).


def _along_stock(fixture, stock):
    return (stock.x_min, stock.x_max) if fixture.along == ALONG_Y else (stock.y_min, stock.y_max)


def _jaw_ends(fixture, stock):
    """The outermost jaw ends along the jaws (low, high), part_offset left out."""
    ends = [(p - v.jaw_width_mm / 2.0, p + v.jaw_width_mm / 2.0) for p, v in zip(places(fixture, stock), fixture.vises)]
    return min(e[0] for e in ends), max(e[1] for e in ends)


def part_offset(fixture, stock):
    """How far all the vises are moved along the jaws for the part to sit
    where PartOut asks (0: no PartOut)."""
    out = fixture.part_out
    if out is None:
        return 0.0
    lo, hi = _along_stock(fixture, stock)
    low, high = _jaw_ends(fixture, stock)
    return (hi - out.mm - high) if out.side > 0 else (lo + out.mm - low)


def part_out_at(fixture, stock, side, offset=None):
    """How far the part sticks out past the outermost jaw at side (-1, +1)
    with the vises moved by offset (None: as they are)."""
    if offset is None:
        offset = part_offset(fixture, stock)
    lo, hi = _along_stock(fixture, stock)
    low, high = _jaw_ends(fixture, stock)
    return hi - (high + offset) if side > 0 else (low + offset) - lo


def part_move(fixture, stock):
    """How far the part is moved along the jaws from the middle (the vises
    the other way), mm along the setup's X for jaws across Y, else Y."""
    return -part_offset(fixture, stock)


def out_for_move(fixture, stock, move):
    """The PartOut that moves the part move mm along the jaws from the
    middle: at the end it moves toward (the plus end for 0)."""
    side = -1 if move < 0 else 1
    return PartOut(side, round(part_out_at(fixture, stock, side, -move), 6))


def repinned(old, new, stock):
    """new, a change of old that is not a move of the part (Edit vise, Copy
    vise, the Fixture window), with the part where it sits in old: the
    vises not changed stay where they stand, the part's overhang is taken
    as it then is."""
    if old is None or new.part_out is None or new.part_out != old.part_out or new.along != old.along:
        return new
    offset = part_offset(old, stock)
    side = new.part_out.side
    return replace(new, part_out=PartOut(side, round(part_out_at(new, stock, side, offset), 6)))


def with_shift_along(fixture, vise, value):
    """The vise with its shift along the jaws set to value."""
    if fixture.along == ALONG_Y:
        return replace(vise, shift_x_mm=value)
    return replace(vise, shift_y_mm=value)


def grip(fixture, vise, index, stock, bands=None):
    """How high a jaw (its soft jaw if it has one) holds the stock (mm, 0
    when it does not reach it) and how far the stock's top stands above
    the jaw (minus: below it)."""
    part = "jaw" if fixture.vises[vise].soft is None else "soft jaw"
    found = [b.bounds for b in blocks(fixture, stock, bands) if b.vise == vise and b.jaw == index and b.part == part]
    top = max(b.z_max for b in found)
    bottom = min(b.z_min for b in found)
    held = max(0.0, min(top, stock.z_max) - max(bottom, stock.z_min))
    return held, stock.z_max - top
