# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The tool running into the setup's fixture or the machine's table, for
Verify and Play (model.fixture_crashes): only when the fixture is turned
on, the table only when it is turned on too. What it needs from FreeCAD
is read in obstacles(); the rest takes what Verify and Play prepared."""

import numpy as np

from avangardecam.engine import fixtures
from avangardecam.engine import machine_table
from avangardecam.model import crashes as model_crashes
from avangardecam.model import fixture_crashes as model
from avangardecam.model import fixtures as model_fixtures
from avangardecam.model import op_zero, tilted
from avangardecam.model import verify as model_verify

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


def tool_bands(tool):
    """The bands of a tool (model.tools.Tool) as the simulation has it, or ()."""
    if tool is None or not tool.diameter_mm:
        return ()
    return model.bands(model_verify.stock_tool(tool), model_crashes.shank_tool(tool))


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
        operations.append((index, model.bands(p.operation.tool, p.shank), moves))
    return model.hits(operations, found), tilted_ops


# -- Play ---------------------------------------------------------------------------


def _segment_points(segment, zero):
    if segment.centre is None:
        points = [tuple(segment.start), tuple(segment.end)]
    else:
        points = model.arc_points(tuple(segment.start), tuple(segment.end), segment.centre, not segment.clockwise)
    return [tilted.point(zero, p) for p in points]


class PlayChecker:
    """Play's segments (model.playback.Timeline) checked against found as
    they are played (upto), like the material it cuts: nothing worked out
    before. tools: model.tools.Tool by number."""

    def __init__(self, timeline, tools, found):
        self.timeline = timeline
        self.tools = tools
        self.checker = model.Checker(found)
        self.done = 0  # the segments checked
        self.step_of = np.zeros(len(timeline.segments), dtype=np.int64)  # the step of each segment
        for k, step in enumerate(timeline.steps):
            if step.count:
                self.step_of[step.first : step.first + step.count] = k
        self._bands = {}

    @property
    def obstacles(self):
        return self.checker.obstacles

    def _tool(self, number):
        if number not in self._bands:
            self._bands[number] = tool_bands(self.tools.get(number))
        return self._bands[number]

    def upto(self, t):
        """New hits among the segments the tool has started by time t (all
        at the end): (Hit, its step), Hit.move the segment."""
        line = self.timeline
        if not self.obstacles or self.done >= len(line.segments):
            return []
        end = len(line.segments) if t >= line.total_s - 1e-9 else int(np.searchsorted(line.starts, t, side="left"))
        result = []
        i = self.done
        while i < end:
            step = line.steps[self.step_of[i]]
            j = min(end, step.first + step.count) if step.count else i + 1
            moves = []
            for k in range(i, j):
                zero = line.zero_of[k]
                if op_zero.is_level(zero):
                    moves.append((k, _segment_points(line.segments[k], zero)))
            for hit in self.checker.check(step.operation, self._tool(step.tool.number), moves):
                result.append((hit, int(self.step_of[hit.move])))
            i = j
        self.done = max(self.done, end)
        return result
