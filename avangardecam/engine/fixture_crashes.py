# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The tool running into the setup's fixture or the machine's table, for
Verify and Play (model.fixture_crashes): only when the fixture is turned
on, the table only when it is turned on too. What it needs from FreeCAD
is read in obstacles(); the rest takes what Verify and Play prepared."""

import bisect

from avangardecam.engine import fixtures
from avangardecam.engine import machine_table
from avangardecam.model import fixture_crashes as model
from avangardecam.model import fixtures as model_fixtures
from avangardecam.model import op_zero, tilted

TABLE = "Machine table"


def obstacle_name(fixture, block):
    """'Vise 1, fixed jaw', 'Vise, parallel of the moving jaw', 'Vise 2, body'."""
    vise = model_fixtures.vise_name(fixture, block.vise)
    if block.jaw is None:
        return "{}, {}".format(vise, block.part)
    jaw = model_fixtures.jaw_name(block.jaw).lower()
    if block.part == "jaw":
        return "{}, {}".format(vise, jaw)
    return "{}, {} of the {}".format(vise, block.part, jaw)


def obstacles(job, machine):
    """The boxes the tool must stay out of (model.fixture_crashes.Obstacle),
    in the setup's coordinates: none when the setup has no fixture turned on."""
    fixture = fixtures.fixture_of(job)
    if fixture is None or not fixture.on:
        return []
    result = [model.Obstacle(obstacle_name(fixture, b), b.bounds) for b in fixtures.blocks(job)]
    result += [model.Obstacle(TABLE, b.bounds) for b in machine_table.blocks(job, machine)]
    return result


# -- Verify -------------------------------------------------------------------------


def _planned_reach(planned):
    tool = planned.operation.tool
    radius, length = tool.radius, tool.length
    if planned.shank is not None:
        radius, length = max(radius, planned.shank.radius), max(length, planned.shank.length)
    return model.Reach(radius, length)


def _stock_points(move):
    from avangardecam import stocklab

    if isinstance(move, stocklab.Arc):
        return model.arc_points(tuple(move.start), tuple(move.end), tuple(move.center), move.ccw)
    return [tuple(move.start), tuple(move.end)]


def verify_hits(planned, found):
    """What the operations Verify prepared (model.verify.Planned, their
    moves in the setup's coordinates) run into of found (obstacles());
    (hits, labels of the operations whose tool is tilted, not checked)."""
    if not found:
        return [], []
    operations, tilted_ops = [], []
    for index, p in enumerate(planned):
        if p.operation.axis != "+Z":
            tilted_ops.append(p.label)
            continue
        moves = [(k, _stock_points(m)) for k, m in enumerate(p.operation.moves)]
        operations.append((index, _planned_reach(p), moves))
    return model.hits(operations, found), tilted_ops


# -- Play ---------------------------------------------------------------------------


def _segment_points(segment, zero):
    if segment.centre is None:
        points = [tuple(segment.start), tuple(segment.end)]
    else:
        points = model.arc_points(tuple(segment.start), tuple(segment.end), segment.centre, not segment.clockwise)
    return [tilted.point(zero, p) for p in points]


def play_hits(timeline, tools, found):
    """What the segments of Play's time line (model.playback.Timeline) run
    into of found; tools: model.tools.Tool by number. Hits by segment:
    Hit.move is the index of the segment (its first)."""
    if not found:
        return []
    operations = {}
    for step in timeline.steps:
        if not step.count:
            continue
        tool = tools.get(step.tool.number)
        entry = operations.setdefault(step.operation, [model.reach(tool) if tool else None, []])
        for i in range(step.first, step.first + step.count):
            zero = timeline.zero_of[i]
            if not op_zero.is_level(zero):
                continue
            entry[1].append((i, _segment_points(timeline.segments[i], zero)))
    return model.hits([(op, tool, moves) for op, (tool, moves) in sorted(operations.items())], found)


def step_of(timeline, segment):
    """The step (index) a segment belongs to."""
    moving = [k for k, s in enumerate(timeline.steps) if s.count]
    firsts = [timeline.steps[k].first for k in moving]
    return moving[max(bisect.bisect_right(firsts, segment) - 1, 0)]
