# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Deburring in Verify (model.edge_breaks): the part's edges the program
breaks, and those it leaves sharp, in the report and drawn over the stock
left (green broken, yellow left sharp: to deburr by hand; one a later
setup breaks is only listed)."""

import html

from avangardecam import tr
from avangardecam.engine import edge_breaks as engine
from avangardecam.model import edge_breaks as model

GREEN = (0.1, 0.65, 0.2)
YELLOW = (1.0, 0.85, 0.0)  # to deburr by hand: on the model and in the report
_YELLOW_HTML = "#ffd800"
_NODE_NAME = "AvangardeCamVerifyEdges"


def verify_edges(job, post=None):
    """The part's sharp edges, and the later setups' (to tell which of
    those left sharp they break): reads FreeCAD, in its thread."""
    return engine.edges(job), engine.later_setups(job, post)


def verify_later(result, later):
    """Verify's result (model.verify.Result) with its edges left sharp
    that later setups (verify_edges) break; needs no FreeCAD."""
    if not later or not result.breaks:
        return result
    return result._replace(breaks=tuple(model.later(result.breaks, later)))


def _point(p):
    return "X{:+.3f} Y{:+.3f} Z{:+.3f}".format(*(round(float(v), 3) + 0.0 for v in p))


def _cut(b):
    """How long the edge is, and how much of it the setup cuts when not all."""
    if b.made_mm < 0.98 * b.length_mm:
        return tr("cut over {:.1f} mm of its {:.1f} mm").format(b.made_mm, b.length_mm)
    return tr("{:.1f} mm long").format(b.length_mm)


def verify_html(breaks):
    """The report's part on deburring, "" when the program came to no sharp edge."""
    if not breaks:
        return ""
    sharp = [b for b in breaks if b.status != model.BROKEN and not b.later]
    afterwards = [b for b in breaks if b.status != model.BROKEN and b.later]
    broken = [b for b in breaks if b.status == model.BROKEN]
    parts = []
    if sharp:
        rows = "".join(
            "<li><span style='background-color:{}'><b>&nbsp;{}&nbsp;</b></span>: {} {}, {}{}</li>".format(
                _YELLOW_HTML, html.escape(b.edge), tr("at"), _point(b.middle), _cut(b),
                "" if b.status == model.SHARP else ", " + tr("broken over {:.0%} of it, {:.2f} mm ({})").format(
                    b.broken, b.size_mm, html.escape(b.operation)),
            )
            for b in sharp
        )  # fmt: skip
        parts.append(
            "<p><span style='background-color:{};color:black'><b>&nbsp;{}&nbsp;</b></span><br>{}</p><ul>{}</ul>".format(
                _YELLOW_HTML,
                tr("Sharp edges: deburr by hand"), tr("The program cuts them and does not break them."), rows
            )
        )  # fmt: skip
    if afterwards:
        rows = "".join(
            "<li><b>{}</b>: {}</li>".format(html.escape(b.edge), html.escape(b.later)) for b in afterwards
        )  # fmt: skip
        parts.append("<p><b>{}</b></p><ul>{}</ul>".format(tr("Sharp edges broken in a later setup"), rows))
    if broken:
        rows = "".join(
            "<li><b>{}</b>: {} ({}, {})</li>".format(
                html.escape(b.edge), tr("{:.2f} mm").format(b.size_mm), html.escape(b.operation),
                tr("{:.1f} mm long").format(b.length_mm),
            )
            for b in broken
        )  # fmt: skip
        parts.append("<p><span style='color:#090'><b>{}</b></span></p><ul>{}</ul>".format(tr("Edges broken by the program"), rows))
    else:
        parts.append("<p><b>{}</b></p>".format(tr("No edge broken by the program.")))
    parts.append(
        "<p style='color:gray'>{}</p>".format(
            tr("Breaks as a 45° chamfer: 0.2 x 45° is 0.20 mm, a corner rounded R0.2 takes as much as 0.12 mm. "
               "From {:g} mm the edge counts as broken; up to {:g} mm the break is not too deep, "
               "a greater one is mostly drawn on the model.").format(model.MIN_BREAK_MM, model.MAX_BREAK_MM)
        )
    )  # fmt: skip
    return "".join(parts)


def _runs(b, want):
    """The edge's points in runs that are (want=True) or are not broken."""
    runs, run = [], []
    for point, taken in zip(b.points.tolist(), b.taken.tolist()):
        if taken == want:
            run.append(point)
        elif run:
            runs.append(run)
            run = []
    if run:
        runs.append(run)
    # a lone point as a short line along the edge's own direction is not known: doubled, drawn as a dot
    return [r if len(r) > 1 else r * 2 for r in runs]


def lines(breaks):
    """The edges as lines (coin), green where broken, yellow where left
    sharp to deburr by hand (not those a later setup breaks),
    drawn over the stock left they lie on; None without edges."""
    if not breaks:
        return None
    from pivy import coin

    from avangardecam.ui import scene

    node = coin.SoSeparator()
    node.setName(_NODE_NAME)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    node.addChild(pick)
    nearer = coin.SoDepthBuffer()
    nearer.range.setValue(*scene._NEARER_RANGE)
    node.addChild(nearer)
    style = coin.SoDrawStyle()
    style.lineWidth = 4
    style.pointSize = 6
    node.addChild(style)
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    node.addChild(light)
    # one colour each: the stock left before them has its colours by vertex
    binding = coin.SoMaterialBinding()
    binding.value = coin.SoMaterialBinding.OVERALL
    node.addChild(binding)
    for color, want in ((GREEN, True), (YELLOW, False)):
        runs = [r for b in breaks if want or not b.later for r in _runs(b, want)]
        if not runs:
            continue
        group = coin.SoSeparator()
        rgb = coin.SoBaseColor()
        rgb.rgb.setValue(*color)
        coords = coin.SoCoordinate3()
        points = [p for r in runs for p in r]
        coords.point.setValues(0, len(points), points)
        line = coin.SoLineSet()
        line.numVertices.setValues(0, len(runs), [len(r) for r in runs])
        for child in (rgb, coords, line, coin.SoPointSet()):
            group.addChild(child)
        node.addChild(group)
    return node
