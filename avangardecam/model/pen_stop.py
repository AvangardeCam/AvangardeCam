# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The pen stop: the part laid against a pen at the start of a setup
(user 2026-12-16).

A part made in two setups, the top first, then turned over and the bottom
cut off, must lie in the second setup where its program expects it. One
way is to cut a side in the first setup and find it again. The other
needs no cut: the pen, a precise cylinder in a tool holder (tool 99 in
the machine's table, a tip 20 wide and 10 long on a shank 10 wide), comes
down where the part's wall will be, the program stops (M0), the operator
lays the part in the vise against the pen and presses Start, the pen moves
away sideways and only then up, and the setup is machined.

The pen touches the wall finished in the setup before, not the raw
material that setup held in its jaws (the cap, cut off now): its wide tip
goes in under the cap, its narrow shank passes it. Otherwise it makes no
sense (user 2026-12-16): the cap is as rough as the bar it was cut from.
So the pen goes down before the part is there, and away sideways before
it goes up.

Where: on a side of the part (X+, X-, Y+, Y-), at a point along that wall
(from its middle), the tip just under the cap (TIP_GAP_MM below it) unless
a height is asked. The setup's material and its finished part are given
as their reach outward (the side's direction) in bands up the wall
(Profile, the caller works them out in the pen's width); place() finds the
tip's height and says what is wrong: material at the tip sticking out past
the wall it touches (raw, or the cap), the shank too near the cap, too
little of the tip on the finished wall (MIN_CONTACT_MM), the cap in the
way when the pen goes up.

Plain Python, no FreeCAD.
"""

import json
from dataclasses import asdict, dataclass
from typing import NamedTuple, Optional

KIND = "pen_stop"
SIDES = ("X+", "X-", "Y+", "Y-")
MAX_MM = 1000.0

FINISHED_MM = 0.4  # material this close to the part's wall is the wall (the simulated stock is in cells)
TIP_GAP_MM = 0.5  # the tip's top under the cap
SHANK_GAP_MM = 1.0  # the shank at least so far from the cap
MIN_CONTACT_MM = 2.0  # of the tip on the finished wall
SAFE_Z_MM = 100.0  # the pen comes and goes this high (or above the stock)
NEAR_MM = 2.0  # fast down to this over the stock's top
OVERLAP_MM = 0.01  # a band less in the tip's height than this is not at the tip


class PenError(ValueError):
    """A pen stop the program cannot use; the message is for the user."""


@dataclass(frozen=True)
class Pen:
    """The pen as it is in the machine's tool table."""

    number: int = 99
    tip_diameter_mm: float = 20.0
    tip_length_mm: float = 10.0
    shank_diameter_mm: float = 10.0
    shank_length_mm: float = 60.0  # above the tip, as far as it is drawn and checked

    @property
    def tip_radius(self):
        return self.tip_diameter_mm / 2.0

    @property
    def shank_radius(self):
        return self.shank_diameter_mm / 2.0


@dataclass(frozen=True)
class PenStop:
    side: str = "X+"
    along_mm: float = 0.0  # where along the wall, from its middle
    tip_z_mm: Optional[float] = None  # the tip's bottom; None: just under the cap
    away_mm: float = 20.0  # sideways past the tip's radius before going up
    feed_mm_min: float = 1000.0  # down the last bit and away
    pen: Pen = Pen()

    def validate(self):
        if self.side not in SIDES:
            raise PenError("The pen's side must be one of {}.".format(", ".join(SIDES)))
        pen = self.pen
        if not 0 < pen.number <= 32767 or int(pen.number) != pen.number:
            raise PenError("The pen's tool number must be a whole number from 1.")
        for name, value in (
            ("tip's diameter", pen.tip_diameter_mm), ("tip's length", pen.tip_length_mm),
            ("shank's diameter", pen.shank_diameter_mm), ("shank's length", pen.shank_length_mm),
            ("way away", self.away_mm), ("feed", self.feed_mm_min),
        ):  # fmt: skip
            if not 0.0 < value <= (100000.0 if name == "feed" else MAX_MM):
                raise PenError("The pen's {} must be more than 0.".format(name))
        if pen.shank_diameter_mm > pen.tip_diameter_mm:
            raise PenError("The pen's shank must not be wider than its tip: the tip goes in under the cap.")
        if abs(self.along_mm) > MAX_MM or (self.tip_z_mm is not None and abs(self.tip_z_mm) > MAX_MM):
            raise PenError("The pen's place must be within {:g} mm.".format(MAX_MM))


def to_text(stop):
    data = asdict(stop)
    data["kind"] = KIND
    return json.dumps(data, sort_keys=True)


def from_text(text):
    """The pen stop saved by to_text, None for none (an empty or unknown text)."""
    if not text:
        return None
    try:
        data = json.loads(text)
        if data.pop("kind", None) != KIND:
            return None
        pen = Pen(**data.pop("pen", {}))
        stop = PenStop(pen=pen, **data)
        stop.validate()
        return stop
    except (ValueError, KeyError, TypeError):
        return None


def axis(side):
    """(0 for X, 1 for Y, the sign outward) of a side."""
    return (0 if side[0] == "X" else 1), (1.0 if side[1] == "+" else -1.0)


class Profile(NamedTuple):
    """A band up the wall, in the pen's width: how far out the setup's
    material and the finished part reach (outward along the side; None: not there)."""

    z0: float
    z1: float
    stock: Optional[float]
    part: Optional[float]


class Placement(NamedTuple):
    x: float  # the pen's axis, in the setup's coordinates
    y: float
    tip_z: float  # the tip's bottom
    wall: float  # the wall it touches, outward (x for X+, -x for X-, ...)
    contact_mm: float  # of the tip on the finished wall
    away: tuple  # (x, y) of the pen's axis after it moved away
    near_z: float  # fast down to here
    safe_z: float  # it comes and goes this high
    problems: tuple  # for the user; () when the pen can stand there
    auto: bool  # the height found, not asked


def _reach(values):
    values = [v for v in values if v is not None]
    return max(values) if values else None


def _check(stop, profiles, tip_z, top):
    """(the wall, contact mm, problems) with the tip's bottom at tip_z."""
    pen = stop.pen
    tip_top = tip_z + pen.tip_length_mm
    at_tip = [p for p in profiles if p.z1 > tip_z + OVERLAP_MM and p.z0 < tip_top - OVERLAP_MM]
    wall = _reach(p.part for p in at_tip)
    problems = []
    if wall is None:
        return None, 0.0, ("At this height the part has no wall on this side for the pen.",)
    contact = sum(
        min(p.z1, tip_top) - max(p.z0, tip_z)
        for p in at_tip
        if p.part is not None and p.part >= wall - FINISHED_MM and p.stock is not None and p.stock <= wall + FINISHED_MM
    )
    out = [p for p in at_tip if p.stock is not None and p.stock > wall + FINISHED_MM]
    if out:
        problems.append(
            "Material sticks out {:.1f} mm past the finished wall at the tip (Z{:+.1f}): the pen would touch raw "
            "material, not the wall finished before.".format(max(p.stock for p in out) - wall, min(p.z0 for p in out))
        )
    if contact < MIN_CONTACT_MM - 1e-9:
        problems.append("Only {:.1f} mm of the tip on the finished wall (at least {:g}).".format(contact, MIN_CONTACT_MM))
    room = pen.tip_radius - pen.shank_radius - SHANK_GAP_MM
    above = [p for p in profiles if p.z1 > tip_top + OVERLAP_MM and p.z0 < top and p.stock is not None]
    near = [p for p in above if p.stock > wall + room]
    if near:
        problems.append(
            "The cap sticks out {:.1f} mm: the shank passes it closer than {:g} mm.".format(
                max(p.stock for p in near) - wall, SHANK_GAP_MM
            )
        )
    return wall, contact, tuple(problems)


def place(stop, profiles, middle, top, bottom):
    """Where the pen stands (Placement), or None: the part has no wall on
    that side. profiles: Profile bands up the wall (see the module's doc);
    middle: the middle of the part's wall along it; top, bottom: the
    material's top and bottom (z)."""
    profiles = sorted(profiles, key=lambda p: p.z0)
    if not any(p.part is not None for p in profiles):
        return None
    pen = stop.pen
    auto = stop.tip_z_mm is None
    if auto:
        found = None
        tops = sorted({round(p.z1, 2) for p in profiles} | {top}, reverse=True)
        best = None
        for t in tops:  # the tip's top, from high to low, so the pen goes down least
            tip_z = t - pen.tip_length_mm - TIP_GAP_MM
            if t <= bottom + MIN_CONTACT_MM:
                break
            wall, contact, problems = _check(stop, profiles, tip_z, top)
            # the gap above the tip: no material out past the wall there either
            gap = [p for p in profiles if p.z1 > t - TIP_GAP_MM + OVERLAP_MM and p.z0 < t - OVERLAP_MM and p.stock is not None]
            if wall is not None and any(p.stock > wall + FINISHED_MM for p in gap):
                continue
            if wall is not None and not problems:
                found = tip_z
                break
            if wall is not None and best is None and contact >= MIN_CONTACT_MM:
                best = tip_z
        tip_z = found if found is not None else best
        if tip_z is None:  # no good height: under the stock's top, it says why
            tip_z = top - pen.tip_length_mm - TIP_GAP_MM
    else:
        tip_z = stop.tip_z_mm
    wall, contact, problems = _check(stop, profiles, tip_z, top)
    if wall is None:
        wall = _reach(p.part for p in profiles)
    k, sign = axis(stop.side)
    centre = [0.0, 0.0]
    centre[k] = sign * (wall + pen.tip_radius)
    centre[1 - k] = middle + stop.along_mm
    gone = list(centre)
    gone[k] = sign * (wall + pen.tip_radius + stop.away_mm)
    caught = [p for p in profiles if p.stock is not None and p.z1 > tip_z + 1e-9 and p.stock > wall + stop.away_mm - 1e-9]
    problems = list(problems)
    if caught:
        problems.append("Going up, the pen would catch material {:.1f} mm out: move it further away.".format(max(p.stock for p in caught) - wall))
    safe = max(SAFE_Z_MM, top + 10.0)
    return Placement(centre[0], centre[1], tip_z, wall, contact, tuple(gone), top + NEAR_MM, safe, tuple(problems), auto)


def moves(placement):
    """The pen's way as straight moves of its tip: (start, end, cuts) with
    cuts False: rapid. Down at its place, away, up."""
    p = placement
    over = (p.x, p.y, p.safe_z)
    near = (p.x, p.y, p.near_z)
    down = (p.x, p.y, p.tip_z)
    away = (p.away[0], p.away[1], p.tip_z)
    up = (p.away[0], p.away[1], p.safe_z)
    return ((over, near, False), (near, down, True), (down, away, True), (away, up, False))


def tool(pen):
    """The pen as a tool (model.tools.Tool) for Play: its tip the cutting
    part, its shank above it (it cuts nothing: model.playback marks it)."""
    from avangardecam.model.tools import Tool

    return Tool(
        "Pen T{}".format(pen.number), "Endmill", pen.tip_diameter_mm, cutting_length_mm=pen.tip_length_mm,
        length_mm=pen.tip_length_mm + pen.shank_length_mm, shank_diameter_mm=pen.shank_diameter_mm,
    )  # fmt: skip


def describe(stop, placement):
    """One line for the user."""
    if placement is None:
        return "The part has no wall at {} for the pen.".format(stop.side)
    k, sign = axis(stop.side)
    at = "{}{:+.3f}".format("XY"[k], sign * placement.wall)
    return "T{} at {}: the tip at Z{:+.2f} touches the finished wall {} over {:.1f} mm{}.".format(
        stop.pen.number, stop.side, placement.tip_z, at, placement.contact_mm,
        " (just under the cap)" if placement.auto and not placement.problems else "",
    )  # fmt: skip

