# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The places where FreeCAD versions differ, in one module, so the engine
works on FreeCAD 1.1 and on 26.3 (Flatpak updated to 26.3 on 2026-12-10).

FreeCAD 26.3 renamed or dropped properties of its CAM operations:
- Facing (MillFace): ZigZagAngle is Angle;
- Adaptive: HelixAngle is HelixMaxRampAngle, UseHelixArcs is gone (its
  helices are arcs anyway); libarea's Adaptive2d has helixRampTargetDiameter
  and helixRampMinDiameter instead of helixRampDiameter;
- Adaptive: StepOver is StepOverPercent; Adaptive2d.Execute takes the
  area already cleared (rest machining) before the progress function;
- Helix: StartRadius, StartSide and OffsetExtra are gone (AvangardeCam makes the moves
  itself, the properties were only shown in expert mode);
- Drilling: RetractHeight is PeckRetract, RetractMode is gone, and
  chipBreakEnabled / feedRetractEnabled are ChipBreakEnabled /
  FeedRetractEnabled.
"""


def has(obj, name):
    return name in getattr(obj, "PropertiesList", ())


def first(obj, *names):
    """The first of names obj has as a property, or None."""
    return next((name for name in names if has(obj, name)), None)


def set_property(obj, names, value):
    """Set the first property of names (one name or several, oldest first)
    obj has; True when one was set. A property no FreeCAD version of obj
    has is left: it is only shown in expert mode."""
    name = first(obj, *((names,) if isinstance(names, str) else names))
    if name is None:
        return False
    setattr(obj, name, value)
    return True


def get_property(obj, names, default=None):
    name = first(obj, *((names,) if isinstance(names, str) else names))
    return getattr(obj, name) if name is not None else default


def clear_expression(obj, names):
    """setExpression(name, None) on the first of names obj has."""
    name = first(obj, *((names,) if isinstance(names, str) else names))
    if name is not None:
        obj.setExpression(name, None)


def adaptive_helix(a2d, diameter_mm, tool_diameter_mm):
    """The helix libarea's Adaptive2d goes down on: diameter_mm (0: the
    tool's diameter), not smaller (FreeCAD 1.1's one value)."""
    if hasattr(a2d, "helixRampDiameter"):
        a2d.helixRampDiameter = diameter_mm
        return
    target = diameter_mm or tool_diameter_mm
    a2d.helixRampTargetDiameter = target
    a2d.helixRampMinDiameter = target


def adaptive_execute(a2d, stock2d, path2d, progress):
    """libarea's Adaptive2d on the area: FreeCAD 26.3 also takes the area
    already cleared (rest machining); AvangardeCam gives it none, as 1.1."""
    try:
        return a2d.Execute(stock2d, path2d, [], progress)
    except TypeError:
        return a2d.Execute(stock2d, path2d, progress)


# drilling
RETRACT_HEIGHT = ("RetractHeight", "PeckRetract")
CHIP_BREAK = ("chipBreakEnabled", "ChipBreakEnabled")
FEED_RETRACT = ("feedRetractEnabled", "FeedRetractEnabled")
# facing
ZIGZAG_ANGLE = ("ZigZagAngle", "Angle")
# adaptive
HELIX_ANGLE = ("HelixAngle", "HelixMaxRampAngle")
STEP_OVER = ("StepOver", "StepOverPercent")
