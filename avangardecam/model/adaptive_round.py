# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Experimental clearing of round pockets. All lengths are in mm.

Use a centred helix and an outward counterclockwise spiral for a right-hand
mill. Only the complete disk swept on earlier turns counts as cleared.
This is a geometric engagement estimate for the spiral. It does not model
forces, the initial helix or the shape of the insert.
"""

import math

from avangardecam.model import clearing


def _limit(cleared, tool, step):
    """Largest centre radius for the target engagement in a circular cut.

    On a straight wall cos(angle) = 1 - step / tool. On a circular wall
    the cosine rule gives cleared² = r² + tool² + 2 r tool cos(angle).
    """
    along = tool - step
    return math.sqrt(cleared * cleared - tool * tool + along * along) - along


def plan(centre, radius, diameter, operation, tolerance):
    """Return one (helix, start, paths) or None outside the pilot range."""
    tool = diameter / 2.0
    wall = radius - operation.finish_xy_mm - tool
    if not tool * 0.5 < wall <= 3 * tool:
        return None
    step = diameter * min(operation.step_over_percent, 50.0) / 100.0
    entry = tool * 0.5
    # Reserve part of the step for the chord error of the preceding turn.
    error = min(0.005, tolerance / 2, step / 20)
    count = max(48, math.ceil(math.pi / math.acos(1.0 - error / wall)))
    inset = wall * (1 - math.cos(math.pi / count))
    x, y = centre
    start = (x + entry, y)
    points = [start]
    current = entry
    cleared = entry + tool  # clearing.moves completes a whole turn at depth
    # With a finishing profile, reserve a light cut on the wall for a
    # final spiral turn, followed by one complete turn at constant radius.
    finish = min(0.03, (wall - entry) / 4, step / 8) if operation.finishing_pass else 0.0
    while current < wall:
        # Keep half the radial budget for the following turn. Its guaranteed
        # disk starts at this turn's smallest radius, less the chord error.
        limit = _limit(cleared, tool, step)
        goal = wall - finish if current < wall - finish else wall
        target = min(goal, (current + limit) / 2)
        if target <= current or len(points) + 2 * count > 30000:
            return None
        for k in range(1, count + 1):
            t = k / count
            angle = math.tau * t
            r = current + (target - current) * (0.5 - 0.5 * math.cos(math.pi * t))
            points.append((x + r * math.cos(angle), y + r * math.sin(angle)))
        cleared = current - inset + tool
        current = target
    for k in range(1, count + 1):
        angle = math.tau * k / count
        points.append((x + wall * math.cos(angle), y + wall * math.sin(angle)))
    # clearing.moves subtracts the entry inset from the start radius.
    return centre, (x + entry + clearing.HELIX_INSET_MM, y), ((clearing.CUT, tuple(points)),)
