# List eyes GUI test: the eye in the project list's second column (ui.list_eyes).
# Real clicks on the eyes of the model, the stock, the Operations group and
# the sketch hide them in 3D ("(hidden)" in the list); the operation stays
# in the program; clicked again they are shown. Tools and the setup have no eye.
#
# Run like test_layout.py (see README.md).
import os
import tempfile
import traceback

import FreeCAD
import FreeCADGui
import avangardecam
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ.get("AC_TEST_OUT", tempfile.gettempdir())
STEP = os.environ.get("AC_STEP") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "demo_bridge.step")
LOG = open(os.path.join(OUT, "test_list_eyes.txt"), "w")
FAILURES = []
NAMES = {}  # "sketch", "op": object names (they outlive reopening)


def log(*args):
    LOG.write(" ".join(str(a) for a in args) + "\n")
    LOG.flush()


def check(condition, text):
    log(("ok    " if condition else "FAIL  ") + text)
    if not condition:
        FAILURES.append(text)


def later(ms, fn):
    QtCore.QTimer.singleShot(ms, fn)


def safe(fn):
    def wrapper():
        try:
            fn()
        except Exception:
            log("EXCEPTION in", fn.__name__)
            log(traceback.format_exc())
            FAILURES.append("exception in " + fn.__name__)
            finish()

    return wrapper


def mw():
    return FreeCADGui.getMainWindow()


def shot(name):
    path = os.path.join(OUT, name + ".png")
    mw().grab().save(path)
    log("screenshot", path)


def cam():
    from avangardecam.engine import freecad_cam

    return freecad_cam


def handlers():
    from avangardecam import handlers as h

    return h


def panel():
    from avangardecam.ui.layout import LAYOUT

    return LAYOUT.panel


def doc():
    return FreeCAD.ActiveDocument


def sketch():
    return doc().getObject(NAMES["sketch"])


def op():
    return doc().getObject(NAMES["op"])


def job():
    return cam().find_job(doc())


def model():
    return cam().models(doc())[0]


def entry(kind, name):
    return panel().find_item((kind, name))


def eye(kind, name):
    """A real click on the eye (second column) of a list entry."""
    from PySide6 import QtTest

    tree = panel().tree
    item = entry(kind, name)
    tree.scrollToItem(item)
    at = tree.visualRect(tree.indexFromItem(item, 1)).center()
    QtTest.QTest.mouseClick(tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)


def has_eye(kind, name):
    item = entry(kind, name)
    return item is not None and not item.icon(1).isNull()


def step1():
    mw().setGeometry(0, 0, 1920, 1080)
    handlers().import_step(STEP)
    later(1500, step2)


@safe
def step2():
    from avangardecam import tool_library_path
    from avangardecam.engine import geometry
    from avangardecam.model import library, operations

    body = model()
    top = max(
        (f for f in body.Shape.Faces if f.findPlane() is not None and f.normalAt(0, 0).z > 0.99),
        key=lambda f: (round(f.BoundBox.ZMax, 6), f.Area),
    )
    name = "Face{}".format(next(i for i, f in enumerate(body.Shape.Faces, start=1) if f.isSame(top)))
    made = geometry.extract_boundary(doc(), [body], body, name)
    variant = next(e for e in library.load(tool_library_path()) if e.number == 21 and e.workpiece_material == "RVS")
    NAMES["sketch"] = made.Name
    NAMES["op"] = cam().add_contour(job(), made, operations.Contour(-1.0), cam().add_tool(job(), variant)).Name
    doc().recompute()
    later(800, step3)


@safe
def step3():
    panel().refresh()
    ops = "operations:" + job().Name
    for kind, name in (("model", model().Name), ("sketch", NAMES["sketch"]), ("stock", job().Stock.Name),
                       ("operation", NAMES["op"]), ("group", "model"), ("group", "sketches"), ("group", ops)):
        check(has_eye(kind, name), "an eye beside {} {}".format(kind, name))
    check(not has_eye("group", "tools:" + job().Name), "no eye beside Tools (not drawn)")
    check(not has_eye("setup", job().Name), "no eye beside the setup")
    eye("model", model().Name)
    later(400, step4)


@safe
def step4():
    check(not model().ViewObject.Visibility, "the model's eye: the model hidden")
    check(entry("model", model().Name).text(0).endswith("(hidden)"), "the list says so: " + entry("model", model().Name).text(0))
    check(job().Stock.ViewObject.Visibility, "the stock still shown")
    eye("stock", job().Stock.Name)
    later(400, step5)


@safe
def step5():
    check(not job().Stock.ViewObject.Visibility, "the stock's eye: the stock hidden")
    check(entry("stock", job().Stock.Name).text(0).endswith("(hidden)"), "the list says so")
    eye("group", "operations:" + job().Name)
    later(400, step6)


@safe
def step6():
    check(not op().ViewObject.Visibility, "the Operations group's eye: its operations hidden")
    check(entry("operation", NAMES["op"]).text(0).endswith("(hidden)"), "the operation says hidden")
    nc = cam().nc_program(doc(), "Eyes")
    check([o.label for o in nc.setups[0].operations] == [op().Label], "and still in the program")
    eye("sketch", NAMES["sketch"])
    later(400, step7)


@safe
def step7():
    check(not sketch().ViewObject.Visibility, "the sketch's eye: the sketch hidden")
    shot("list_eyes_hidden")
    eye("group", "operations:" + job().Name)
    eye("model", model().Name)
    eye("stock", job().Stock.Name)
    eye("group", "sketches")
    later(400, step8)


@safe
def step8():
    check(op().ViewObject.Visibility, "the group's eye again: shown")
    check(model().ViewObject.Visibility and entry("model", model().Name).text(0) == model().Label, "the model shown again")
    check(job().Stock.ViewObject.Visibility, "the stock shown again")
    check(sketch().ViewObject.Visibility, "the Sketches group's eye: the sketch shown")
    shot("list_eyes_shown")
    finish()


def finish():
    log("FAILURES:", len(FAILURES))
    for text in FAILURES:
        log("  ", text)
    log("done")
    LOG.close()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(200, mw().close)


avangardecam.forget_last_values()
later(4000, step1)
