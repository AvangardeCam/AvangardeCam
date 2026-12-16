# Pen stop GUI test (ui.pen_stop): the part laid against a pen at the start
# of a setup. Set without its window: the setup's entry in the list with an
# eye, the pen drawn, its details, the program with the pen and M0; the eye
# hides and shows it; its menu: Edit pen stop... (the window says Y+ runs
# into the jaw; X- taken), undo, Delete.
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
LOG = open(os.path.join(OUT, "test_pen_stop.txt"), "w")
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


def stop_engine():
    from avangardecam.engine import pen_stop

    return pen_stop


def pen_model():
    from avangardecam.model import pen_stop

    return pen_stop


def entry():
    return panel().find_item(("pen stop", job().Name))


def drawn():
    root = job().ViewObject.RootNode
    return any(root.getChild(i).getName() == "AvangardeCamPenStop" for i in range(root.getNumChildren()))


def right_click(found):
    tree = panel().tree
    tree.scrollToItem(found)
    panel()._on_menu(tree.visualItemRect(found).center())
    return panel().menu


def menu_action(menu, name):
    return next((a for a in menu.actions() if a.objectName() == name), None)


def modal(fn, ms=600, name=None):
    def run():
        widget = QtWidgets.QApplication.activeModalWidget()
        if widget is None or (name is not None and widget.objectName() != name):
            later(200, run)
            return
        try:
            fn(widget)
        except Exception:
            log("EXCEPTION in modal handler")
            log(traceback.format_exc())
            FAILURES.append("exception in modal handler")
            widget.reject()

    later(ms, run)


def eye_click(found):
    from PySide6 import QtTest

    tree = panel().tree
    tree.scrollToItem(found)
    at = tree.visualRect(tree.indexFromItem(found, 1)).center()
    QtTest.QTest.mouseClick(tree.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)


def step1():
    mw().setGeometry(0, 0, 1920, 1080)
    handlers().import_step(STEP)
    later(1500, step2)


@safe
def step2():
    from avangardecam.model import fixtures, stock

    cam().set_stock(job(), stock.BoxStock(0.0, 0.0, 0.0, 0.0, 0.0, 2.0))  # the sides finished, a cap on top
    doc().recompute()
    from avangardecam.engine import fixtures as engine_fixtures

    engine_fixtures.set_fixture(job(), fixtures.vises(1))
    check(handlers().pen_stop(pen_model().PenStop()), "Others > Pen stop (no window): set")
    later(600, step3)


@safe
def step3():
    found = entry()
    check(found is not None, "the setup has its entry: " + (found.text(0) if found else "none"))
    check(found is not None and found.text(0) == "Pen stop T99 at X+", "named so")
    check(found is not None and not found.icon(1).isNull(), "with an eye")
    check(drawn(), "the pen drawn in 3D")
    rows = dict(panel().view.rows())
    log("details", rows)
    check(rows.get("Wrong") == "nothing", "nothing wrong: " + str(rows.get("Wrong")))
    check("Z" in rows.get("The tip at", ""), "the tip's height said")
    pen = cam().nc_program(doc(), "Pen").setups[0].pen
    check(pen is not None and pen.number == 99, "in the program (written before the setup's operations, test_post)")
    shot("pen_stop")
    eye_click(found)
    later(400, step4)


@safe
def step4():
    check(not drawn(), "its eye: hidden in 3D")
    check(entry().icon(1).cacheKey() != 0, "the eye still there")
    eye_click(entry())
    later(400, step5)


@safe
def step5():
    check(drawn(), "the eye again: shown")
    menu = right_click(entry())
    check(menu is not None and menu.objectName() == "AvangardeCamPenMenu", "right click: its menu")
    names = [a.objectName() for a in menu.actions() if a.objectName()]
    check(names == ["AvangardeCamEditPen", "AvangardeCamDeletePen"], "Edit pen stop..., Delete: {}".format(names))
    menu.close()

    def edit(d):
        side = d.findChild(QtWidgets.QComboBox, "AvangardeCamPenSide")
        side.setCurrentIndex(side.findData("Y+"))
        QtWidgets.QApplication.processEvents()
        result = d.findChild(QtWidgets.QLabel, "AvangardeCamPenResult").text()
        log("Y+ in the window:", result)
        check("runs into" in result and "jaw" in result, "Y+ in the window: it runs into the jaw")
        shot("pen_stop_window")
        side.setCurrentIndex(side.findData("X-"))
        d.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()

    modal(edit, name="AvangardeCamPenDialog")
    menu_action(menu, "AvangardeCamEditPen").trigger()
    later(600, step6)


@safe
def step6():
    check(stop_engine().stop_of(job()).side == "X-", "changed in the window: X-")
    check(entry().text(0) == "Pen stop T99 at X−", "the list says so: " + entry().text(0))
    doc().undo()
    panel().refresh()
    check(stop_engine().stop_of(job()).side == "X+", "undo: X+ again")
    from avangardecam import tool_library_path
    from avangardecam.engine import geometry
    from avangardecam.model import library, operations

    body = cam().models(doc())[0]
    top = max(
        (f for f in body.Shape.Faces if f.findPlane() is not None and f.normalAt(0, 0).z > 0.99),
        key=lambda f: (round(f.BoundBox.ZMax, 6), f.Area),
    )
    name = "Face{}".format(next(i for i, f in enumerate(body.Shape.Faces, start=1) if f.isSame(top)))
    sketch = geometry.extract_boundary(doc(), [body], body, name)
    variant = next(e for e in library.load(tool_library_path()) if e.number == 21 and e.workpiece_material == "RVS")
    cam().add_contour(job(), sketch, operations.Contour(-1.0), cam().add_tool(job(), variant))
    doc().recompute()
    handlers().play()
    later(2500, step6b)


def play():
    from avangardecam.ui import playback

    return playback.window()


@safe
def step6b():
    from avangardecam.model import playback as model_playback

    window = play()
    check(window is not None and window.isVisible(), "Play opens")
    first = window.timeline.operations[0]
    check(first.pen and window.list.topLevelItem(0).text(0).startswith("Pen stop T99 at X+"), "the pen first in Play's list: " + window.list.topLevelItem(0).text(0))
    stop = next(s for s in window.timeline.steps if s.kind == model_playback.STOP)
    window.seek(stop.start_s + 1.0)
    QtWidgets.QApplication.processEvents()
    check(window.current_line().endswith("M0"), "standing at M0: " + window.current_line())
    check(window.tool_label.text().startswith("T99 "), "the pen in the spindle: " + window.tool_label.text())
    whole = window.material.volume()
    window.seek(first.end_s)
    check(abs(window.material.volume() - whole) < 1e-6, "the pen cut nothing")
    window.seek(stop.start_s + 1.0)
    QtWidgets.QApplication.processEvents()
    window.view.set_direction("isometric")
    QtWidgets.QApplication.processEvents()
    path = os.path.join(OUT, "pen_stop_play.png")
    window.grab().save(path)
    log("screenshot", path)
    window.seek(window.timeline.total_s)
    check(window.material.volume() < whole - 1.0, "the contour after it cuts")
    window.close()
    later(600, step6c)


@safe
def step6c():
    menu_action(right_click(entry()), "AvangardeCamDeletePen").trigger()
    later(400, step7)


@safe
def step7():
    check(stop_engine().stop_of(job()) is None and entry() is None and not drawn(), "Delete: gone")
    check(cam().nc_program(doc(), "Pen").setups[0].pen is None, "and out of the program")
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
