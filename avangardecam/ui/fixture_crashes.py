# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The tool running into the fixture or the machine's table, as Verify
reports it and Play shows it (engine.fixture_crashes), while the setup's
fixture is turned on (and its table, for the table)."""

import html
from typing import NamedTuple, Optional

from avangardecam import tr
from avangardecam.engine import fixture_crashes as engine

KIND = "fixture:"  # the kind of a crash into it in Play: KIND + what it ran into
COLOR = (0.23, 0.39, 0.54)  # its boxes in Play's window


class FixtureCrash(NamedTuple):
    """A crash into the fixture on Play's time line, like
    model.playback_stock.PlayedCrash (found as it is played)."""

    kind: str  # KIND + the obstacle's name
    segment: int
    volume_mm3: float
    start_s: float
    end_s: float
    step: int
    line: Optional[int]
    obstacle: str


def _obstacles(job):
    from avangardecam.ui import machine_table

    return engine.obstacles(job, machine_table.machine())


# -- Verify ------------------------------------------------------------------------


class Checked(NamedTuple):
    hits: list  # model.fixture_crashes.Hit
    tilted: list  # labels of operations not checked
    labels: list  # of the operations, by index
    table: bool  # the table among the obstacles


def verify_obstacles(job):
    """What Verify checks the tool against: reads FreeCAD, in its thread."""
    return _obstacles(job)


def verify_check(found, prepared):
    """What Verify's operations (engine.verify.Prepared) run into of found
    (verify_obstacles); None without obstacles. Needs no FreeCAD: in
    Verify's thread, with the cutting."""
    if not found:
        return None
    hits, tilted = engine.verify_hits(prepared.planned, found)
    return Checked(hits, tilted, [p.label for p in prepared.planned], any(o.name == engine.TABLE for o in found))


def _point(p):
    return "X{:+.3f} Y{:+.3f} Z{:+.3f}".format(*(round(float(v), 3) + 0.0 for v in p))


def verify_html(checked):
    """The report's part on the fixture, "" without one."""
    if checked is None:
        return ""
    what = tr("the fixture and the machine's table") if checked.table else tr("the fixture")
    parts = []
    if checked.hits:
        rows = "".join(
            "<li><b>{}</b>: {} <b>{}</b> {} → {} ({})</li>".format(
                html.escape(checked.labels[h.operation]), tr("into"), html.escape(tr(h.obstacle)), _point(h.start),
                _point(h.end), tr("{} moves").format(h.moves) if h.moves > 1 else tr("1 move"),
            )
            for h in checked.hits
        )  # fmt: skip
        parts.append("<p><span style='color:#c00'><b>{}</b></span></p><ul>{}</ul>".format(tr("The tool runs into {}").format(what), rows))  # fmt: skip
    else:
        parts.append("<p><b>{}</b></p>".format(tr("The tool stays out of {}.").format(what)))
    if checked.tilted:
        rows = "".join("<li>{}</li>".format(html.escape(label)) for label in checked.tilted)
        parts.append("<p><b>{}</b></p><ul>{}</ul>".format(tr("Not checked against the fixture: the tool turned off the Z axis"), rows))  # fmt: skip
    return "".join(parts)


# -- Play --------------------------------------------------------------------------


class Player:
    """The fixture checked as Play plays (engine.fixture_crashes.PlayChecker)."""

    def __init__(self, job, prepared):
        self.timeline = prepared.timeline
        self.checker = engine.PlayChecker(prepared.timeline, prepared.tools, _obstacles(job))

    @property
    def obstacles(self):
        return self.checker.obstacles

    def upto(self, t):
        """The crashes into the fixture found among the moves started by t (FixtureCrash)."""
        line = self.timeline
        result = []
        for hit, step in self.checker.upto(t):
            start = float(line.starts[hit.move])
            end = start + float(line.durations[hit.move])
            result.append(FixtureCrash(KIND + hit.obstacle, hit.move, 0.0, start, end, step, line.steps[step].line, hit.obstacle))  # fmt: skip
        return result


def merged(played_crashes, fixture_crashes):
    return sorted(list(played_crashes) + list(fixture_crashes), key=lambda c: (c.segment, c.kind))


def is_fixture(crash):
    return crash.kind.startswith(KIND)


def crash_text(crash, lines):
    block = lines[crash.line].split(" ", 1)[0] if crash.line is not None and crash.line < len(lines) else "?"
    return tr("Into {}: block {}").format(tr(crash.obstacle), block)


def draw(scene, obstacles):
    """The obstacles' edges in Play's scene; not the machine's table (the
    view fits what is drawn: the part would be small in it)."""
    lines = []
    for obstacle in obstacles:
        if obstacle.name == engine.TABLE:
            continue
        b = obstacle.bounds
        corners = [(b.x_min, b.y_min), (b.x_max, b.y_min), (b.x_max, b.y_max), (b.x_min, b.y_max), (b.x_min, b.y_min)]
        lines += [[(x, y, b.z_min) for x, y in corners], [(x, y, b.z_max) for x, y in corners]]
        lines += [[(x, y, b.z_min), (x, y, b.z_max)] for x, y in corners[:4]]
    if lines:
        scene.add_lines(lines, COLOR)
