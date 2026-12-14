# GUI test: Others > Fixture. The Others tab has Fixture; its window offers
# a vise with two jaws at first (a group per jaw with its parallel); parallels
# 8 x 40 give a vise drawn around the stock (4 boxes in the setup's node) and
# listed under the setup: "Vise, two jaws" with Fixed jaw and Moving jaw, the
# details say how much of the stock each jaw holds. A right click on the
# moving jaw: Edit jaw... (a parallel 0 thick refused in the red line), moved
# Z -2 with a parallel 30 high: only that jaw changes, one undo step (undo,
# redo). A right click on the vise: Edit vise... to one jaw across X; Delete
# takes it away (nothing drawn, not in the list), undo brings it back.
#
# Run like test_project.py (see README.md), with demo_bridge.step
# (40 x 20 x 12).
import os
import tempfile
import traceback

import FreeCAD
import FreeCADGui
import avangardecam
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ.get("AC_TEST_OUT", tempfile.gettempdir())
STEP = os.environ.get("AC_STEP") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "demo_bridge.step")
LOG = open(os.path.join(OUT, "test_fixtures.txt"), "w")
FAILURES = []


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
    QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(path)
    log("screenshot", path)


def panel():
    from avangardecam.ui.layout import LAYOUT

    return LAYOUT.panel


def cam():
    from avangardecam.engine import freecad_cam

    return freecad_cam


def engine():
    from avangardecam.engine import fixtures

    return fixtures


def model():
    from avangardecam.model import fixtures

    return fixtures


def job():
    return cam().find_job(FreeCAD.ActiveDocument)


def rows():
    return dict(panel().view.rows())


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


def ok_button(d):
    return d.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok)


def drawn():
    """The boxes drawn for the vise in the setup's node."""
    root = job().ViewObject.RootNode
    for i in range(root.getNumChildren()):
        node = root.getChild(i)
        if node.getName() == "AvangardeCamFixture":
            return node.getNumChildren() - 1  # its pick style first
    return 0


def item(kind, name):
    return panel().find_item((kind, name))


def right_click(found):
    tree = panel().tree
    tree.scrollToItem(found)
    panel()._on_menu(tree.visualItemRect(found).center())
    return panel().menu


def menu_action(menu, name):
    return next((a for a in menu.actions() if a.objectName() == name), None)


@safe
def step1():
    mw().setGeometry(0, 0, 1920, 1080)
    from avangardecam import handlers

    handlers.import_step(STEP)
    later(1500, step2)


@safe
def step2():
    from avangardecam.ui.layout import LAYOUT

    tabs = LAYOUT.ribbon.tabs
    texts = [tabs.tabText(i) for i in range(tabs.count())]
    check("Others" in texts, "an Others tab on the ribbon: {}".format(texts))
    tabs.setCurrentIndex(texts.index("Others"))
    b = LAYOUT.ribbon.findChild(QtWidgets.QToolButton, "AvangardeCam_others_fixture")
    check(b is not None and b.isVisible(), "Fixture on the Others tab")
    modal(new_vise, name="AvangardeCamViseDialog")
    b.click()
    later(800, step3)


def new_vise(d):
    check(d.windowTitle() == "Fixture", "the Fixture window opens")
    check(d.layout_choice.currentData() == 2, "two jaws at first")
    groups = [g for g in d.findChildren(QtWidgets.QGroupBox) if g.isVisible()]
    check(sorted(g.title() for g in groups) == ["Fixed jaw", "Moving jaw"], "a group per jaw: {}".format([g.title() for g in groups]))  # fmt: skip
    for _group, fields in d.parallels:
        fields.on.setChecked(True)
        fields.thickness_box.setProperty("rawValue", 8.0)
        fields.height_box.setProperty("rawValue", 40.0)
    shot("fixtures_01_window")
    ok_button(d).click()


@safe
def step3():
    vise = engine().vise_of(job())
    check(vise is not None and len(vise.jaws) == 2, "the setup has a vise with two jaws")
    check(vise.jaws[1].parallel == model().Parallel(8.0, 40.0), "the parallels as typed")
    check(drawn() == 4, "two jaws and two parallels drawn: {}".format(drawn()))
    found = item("fixture", job().Name)
    check(found is not None and found.text(0) == "Vise, two jaws", "the vise listed under the setup")
    if found is not None:
        names = [found.child(i).text(0) for i in range(found.childCount())]
        check(names == ["Fixed jaw  (parallel 8 × 40)", "Moving jaw  (parallel 8 × 40)"], "its jaws listed: {}".format(names))
        check(found.parent() is not None and found.parent().data(0, QtCore.Qt.UserRole) == "setup", "under the setup")
    r = rows()
    log("  details:", r)
    check(r.get("Moving jaw") == "holds 10.00 mm, the stock 3.00 mm above the jaw", "the details: the grip of each jaw")
    shot("fixtures_02_vise")
    # Edit jaw... on the moving jaw
    menu = right_click(item("jaw", job().Name + ":1"))
    action = menu_action(menu, "AvangardeCamEditJaw")
    check(action is not None, "a right click on a jaw: Edit jaw...")
    menu.close()
    modal(edit_jaw, name="AvangardeCamJawDialog")
    action.trigger()
    later(800, step4)


def edit_jaw(d):
    check(d.windowTitle() == "Edit jaw", "the Edit jaw window opens")
    check("holds 10.00 mm" in d.grip.text(), "it says the grip now: " + d.grip.text())
    d.parallel.thickness_box.setProperty("rawValue", 0.0)
    ok_button(d).click()
    check(d.isVisible() and "thickness" in d.message.text(), "a parallel 0 thick refused: " + d.message.text())
    d.parallel.thickness_box.setProperty("rawValue", 8.0)
    d.parallel.height_box.setProperty("rawValue", 30.0)
    d.shift[2].setProperty("rawValue", -2.0)
    shot("fixtures_03_jaw")
    ok_button(d).click()


@safe
def step4():
    vise = engine().vise_of(job())
    check(vise.jaws[1].parallel == model().Parallel(8.0, 30.0) and vise.jaws[1].shift_z_mm == -2.0, "the moving jaw changed")
    check(vise.jaws[0].parallel == model().Parallel(8.0, 40.0) and vise.jaws[0].shift_z_mm == 0.0, "the fixed jaw stayed")
    found = item("jaw", job().Name + ":1")
    check(found is not None and found.text(0) == "Moving jaw  (parallel 8 × 30)", "the list shows the new parallel")
    check(type(panel().view).__name__ == "DetailsView" and rows().get("Grip") == "holds 8.00 mm, the stock 5.00 mm above the jaw", "the jaw's details: {}".format(rows()))  # fmt: skip
    shot("fixtures_04_jaw_changed")
    FreeCAD.ActiveDocument.undo()
    check(engine().vise_of(job()).jaws[1].parallel == model().Parallel(8.0, 40.0), "undo: the jaw as before in one step")
    FreeCAD.ActiveDocument.redo()
    check(engine().vise_of(job()).jaws[1].shift_z_mm == -2.0, "redo: changed again")
    # Edit vise... to one jaw across X
    later(300, step5)


@safe
def step5():
    menu = right_click(item("fixture", job().Name))
    check(menu_action(menu, "AvangardeCamDeleteFixture") is not None, "the vise's menu has Delete")
    action = menu_action(menu, "AvangardeCamEditVise")
    menu.close()
    modal(one_jaw, name="AvangardeCamViseDialog")
    action.trigger()
    later(800, step6)


def one_jaw(d):
    check(d.layout_choice.currentData() == 2, "Edit vise starts from the vise")
    d.layout_choice.setCurrentIndex(1)
    d.along.setCurrentIndex(1)
    visible = [g.title() for g in d.findChildren(QtWidgets.QGroupBox) if g.isVisible()]
    check(visible == ["Jaw"], "one jaw: one group: {}".format(visible))
    ok_button(d).click()


@safe
def step6():
    vise = engine().vise_of(job())
    check(len(vise.jaws) == 1 and vise.along == "X", "one jaw across X")
    check(drawn() == 2, "a jaw and its parallel drawn")
    found = item("fixture", job().Name)
    check(found is not None and found.text(0) == "Vise, one jaw" and found.childCount() == 1, "the list: one jaw")
    shot("fixtures_05_one_jaw")
    menu = right_click(found)
    action = menu_action(menu, "AvangardeCamDeleteFixture")
    menu.close()
    action.trigger()
    later(500, step7)


@safe
def step7():
    check(engine().vise_of(job()) is None, "Delete: no vise")
    check(drawn() == 0 and item("fixture", job().Name) is None, "nothing drawn, not in the list")
    FreeCAD.ActiveDocument.undo()
    later(300, step8)


@safe
def step8():
    check(engine().vise_of(job()) is not None and drawn() == 2, "undo: the vise back")
    check(item("fixture", job().Name) is not None, "back in the list")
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
