# GUI test: Others > Fixture. The Others tab has Fixture; its window offers
# one vise at first with parallels 10 x 28 from the standard set on both
# jaws ("Other size" opens the size fields). The vise is drawn around the
# stock (bed, 2 rails, 2 bodies, 2 jaws, 2 parallels: 9 boxes) and listed
# under the setup: Fixtures > the vise by its kind (closed) > Fixed jaw, Moving
# jaw, Machine table; the details say
# how much of the stock each jaw holds. A right click on the moving jaw:
# Edit jaw... (a parallel 0 thick refused in the red line), parallel 10 x 18
# and moved Z -2: only that jaw changes, one undo step (undo, redo). A right
# click on the vise: Edit vise...: the stock 9 out at X- typed moves it X +50.5. On the fixture: Edit
# fixture... to two NC vises (12 boxes, Vise 1 and Vise 2 listed); Delete takes
# it away, undo brings it back. Turn off / on. The eye beside a jaw, the
# table and the whole fixture hides them in 3D, the checks keep them. Edit
# vise with Move the part with the vise: the part and that vise go X +10,
# Y -4 on the table, the other vise and the table the other way. The moving
# jaw's parallel follows the fixed one's until Custom parallel; Copy vise
# and Delete vise keep the other vises where they are.
#
# Run like test_project.py (see README.md), with demo_bridge.step
# (40 x 20 x 12).
import os
import tempfile
import traceback
from dataclasses import replace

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


def table_drawn():
    """The boxes drawn for the machine's table in the setup's node."""
    root = job().ViewObject.RootNode
    for i in range(root.getNumChildren()):
        node = root.getChild(i)
        if node.getName() == "AvangardeCamTable":
            return node.getNumChildren() - 1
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
    modal(new_fixture, name="AvangardeCamFixtureDialog")
    b.click()
    later(800, step3)


def new_fixture(d):
    check(d.windowTitle() == "Fixture", "the Fixture window opens")
    check(d.count.currentData() == 1, "one vise at first")
    check(d.kind.currentData() == "nc125" and abs(d.height_box.property("rawValue") - 39.5) < 1e-6, "the NC vise 125 at first")
    d.kind.setCurrentIndex(d.kind.findData("schematic"))
    check(abs(d.height_box.property("rawValue") - 40.0) < 1e-6, "the vise with bed and rails: its jaws 40 high")
    check(not d.table.isChecked(), "the machine's table off at first")
    d.table.setChecked(True)
    groups = sorted(g.title() for g in d.findChildren(QtWidgets.QGroupBox))
    check(groups == ["Fixed jaw", "Moving jaw", "Soft jaws cut to the part"], "a group per jaw, soft jaws: {}".format(groups))
    check(not d.soft.group.isChecked(), "no soft jaws at first")
    fields = d.parallels[1]
    check(not d.custom.isChecked() and not fields.choice.isEnabled(), "the moving jaw's parallel locked without Custom")
    d.parallels[0].select(12, 30)
    check(fields.choice.currentText() == "12 × 30 mm", "it follows the fixed jaw's: " + fields.choice.currentText())
    d.parallels[0].select(10, 28)
    d.custom.setChecked(True)
    check(fields.choice.isEnabled(), "Custom parallel: the moving jaw's own")
    check(fields.choice.currentText() == "10 × 28 mm", "the parallel 10 x 28 of the set: " + fields.choice.currentText())
    check(fields.choice.count() == 26, "no parallel, 24 of the set, other size: {}".format(fields.choice.count()))
    check(not fields.height_box.isEnabled(), "a parallel of the set: its size not typed")
    fields.choice.setCurrentIndex(fields.choice.count() - 1)
    check(fields.height_box.isEnabled(), "Other size: the size typed")
    fields.select(10, 28)
    d.custom.setChecked(False)
    shot("fixtures_01_window")
    ok_button(d).click()


@safe
def step3():
    fixture = engine().fixture_of(job())
    check(fixture is not None and len(fixture.vises) == 1, "the setup has one vise")
    check(fixture.vises[0].jaws[1].parallel == model().Parallel(10.0, 28.0, 125.0), "the parallels as chosen")
    check(drawn() == 9, "bed, rails, bodies, jaws and parallels drawn: {}".format(drawn()))
    check(table_drawn() == 7, "the machine's table under the vise: {}".format(table_drawn()))
    found = item("fixture", job().Name)
    check(found is not None and found.text(0) == "Fixtures", "the fixture listed under the setup")
    vise = item("vise", job().Name + ":0")
    title = model().vise_title(fixture, 0)
    check(vise is not None and vise.text(0) == title and vise.parent() is found, "the vise under it by its kind: " + title)
    check(vise is not None and not vise.isExpanded(), "the vise closed: its jaws when it is opened")
    names = [found.child(i).text(0) for i in range(found.childCount())] if found is not None else []
    check(names[-1:] == ["Machine table"], "the machine's table listed under the fixture: {}".format(names))
    check(vise is not None and not vise.icon(1).isNull(), "an eye beside the vise")
    if vise is not None:
        names = [vise.child(i).text(0) for i in range(vise.childCount())]
        check(names == ["Fixed jaw  (parallel 10 × 28)", "Moving jaw  (parallel 10 × 28)"], "its jaws listed: {}".format(names))  # fmt: skip
    r = rows()
    log("  details:", r)
    check(r.get("Moving jaw") == "holds 12.00 mm, the stock 1.00 mm above the jaw", "the details: the grip of each jaw")
    check(str(r.get("Preset (Bridgeport V1000)", "")).startswith("X "), "the details: the preset on the machine")
    shot("fixtures_02_one_vise")
    menu = right_click(item("jaw", job().Name + ":0:1"))
    action = menu_action(menu, "AvangardeCamEditJaw")
    check(action is not None, "a right click on a jaw: Edit jaw...")
    menu.close()
    modal(edit_jaw, name="AvangardeCamJawDialog")
    action.trigger()
    later(800, step4)


def edit_jaw(d):
    check(d.windowTitle() == "Edit jaw", "the Edit jaw window opens")
    check(d.custom is not None and not d.custom.isChecked() and not d.parallel.choice.isEnabled(), "the moving jaw: its parallel locked without Custom")  # fmt: skip
    d.custom.setChecked(True)
    check("holds 12.00 mm" in d.grip.text(), "it says the grip now: " + d.grip.text())
    d.parallel.choice.setCurrentIndex(d.parallel.choice.count() - 1)
    d.parallel.thickness_box.setProperty("rawValue", 0.0)
    ok_button(d).click()
    check(d.isVisible() and "thickness" in d.message.text(), "a parallel 0 thick refused: " + d.message.text())
    d.parallel.select(10, 18)
    d.shift[2].setProperty("rawValue", -2.0)
    shot("fixtures_03_jaw")
    ok_button(d).click()


@safe
def step4():
    vise = engine().fixture_of(job()).vises[0]
    check(vise.jaws[1].parallel == model().Parallel(10.0, 18.0) and vise.jaws[1].shift_z_mm == -2.0, "the moving jaw changed")
    check(vise.jaws[0].parallel == model().Parallel(10.0, 28.0) and vise.jaws[0].shift_z_mm == 0.0, "the fixed jaw stayed")
    found = item("jaw", job().Name + ":0:1")
    check(found is not None and found.text(0) == "Moving jaw  (parallel 10 × 18)", "the list shows the new parallel")
    check(rows().get("Grip") == "holds 10.00 mm, the stock 3.00 mm above the jaw", "the jaw's details: {}".format(rows()))
    shot("fixtures_04_jaw_changed")
    FreeCAD.ActiveDocument.undo()
    check(engine().fixture_of(job()).vises[0].jaws[1].parallel == model().Parallel(10.0, 28.0), "undo: the jaw as before in one step")
    FreeCAD.ActiveDocument.redo()
    check(engine().fixture_of(job()).vises[0].jaws[1].shift_z_mm == -2.0, "redo: changed again")
    later(300, step5)


@safe
def step5():
    menu = right_click(item("vise", job().Name + ":0"))
    action = menu_action(menu, "AvangardeCamEditVise")
    check(action is not None, "a right click on the vise: Edit vise...")
    menu.close()
    modal(move_vise, name="AvangardeCamViseDialog")
    action.trigger()
    later(800, step6)


def move_vise(d):
    outs = [f.property("rawValue") for f in d.out]
    check(all(abs(v + 41.5) < 1e-6 for v in outs), "Stock out: the jaws 41.5 past the stock 42 long on each side: {}".format(outs))  # fmt: skip
    d.out[0].setProperty("rawValue", 9.0)  # the stock 9 mm out at X-
    check(abs(d.shift[0].property("rawValue") - 50.5) < 1e-6, "typed: the vise moved X +50.5: {}".format(d.shift[0].property("rawValue")))  # fmt: skip
    check(abs(d.out[1].property("rawValue") + 92.0) < 1e-6, "the other side follows: {}".format(d.out[1].property("rawValue")))
    shot("fixtures_05_vise_out")
    ok_button(d).click()


@safe
def step6():
    vise = engine().fixture_of(job()).vises[0]
    check(abs(vise.shift_x_mm - 50.5) < 1e-6 and vise.jaws[1].shift_z_mm == -2.0, "the vise moved, its jaws kept")
    check(rows().get("Stock out") == "X− 9.00 mm   X+ -92.00 mm", "the vise's details: {}".format(rows().get("Stock out")))
    menu = right_click(item("fixture", job().Name))
    check(menu_action(menu, "AvangardeCamDeleteFixture") is not None, "the fixture's menu has Delete")
    action = menu_action(menu, "AvangardeCamEditFixture")
    menu.close()
    modal(two_vises, name="AvangardeCamFixtureDialog")
    action.trigger()
    later(800, step7)


def two_vises(d):
    check(d.count.currentData() == 1, "Edit fixture starts from the fixture")
    d.count.setCurrentIndex(1)
    d.kind.setCurrentIndex(d.kind.findData("nc125"))
    ok_button(d).click()


@safe
def step7():
    fixture = engine().fixture_of(job())
    stock = cam().stock_bounds(job())
    at = model().places(fixture, stock)
    check(len(fixture.vises) == 2 and abs(at[0] - ((stock.x_min + stock.x_max) / 2.0 + 50.5)) < 1e-6, "two vises, the first kept where it was moved: {}".format(at))  # fmt: skip
    check(drawn() == 12, "two NC vises drawn (jaws, parallels, body, spindle's end): {}".format(drawn()))
    check(all(v.kind == "nc125" for v in fixture.vises), "both vises NC vises")
    body = next(b.bounds for b in engine().blocks(job()) if b.part == "body")
    jaw = next(b.bounds for b in engine().blocks(job()) if b.part == "jaw")
    check(abs(jaw.z_max - body.z_min - 139.5) < 1e-6, "the jaws 139.5 mm over the table")
    shot("fixtures_07_nc")
    found = item("fixture", job().Name)
    names = [found.child(i).text(0) for i in range(found.childCount())] if found is not None else []
    check(found is not None and found.text(0) == "Fixtures" and names == ["NC vise 125 1", "NC vise 125 2", "Machine table"], "the list: {}".format(names))
    # each vise an object of its own: copied next to it, taken away, the others stay
    before = model().places(engine().fixture_of(job()), cam().stock_bounds(job()))
    menu = right_click(item("vise", job().Name + ":0"))
    action = menu_action(menu, "AvangardeCamCopyVise")
    check(action is not None and menu_action(menu, "AvangardeCamDeleteVise") is not None, "a vise's menu: Copy vise, Delete vise")
    menu.close()
    action.trigger()
    app_process()
    three = engine().fixture_of(job())
    now = model().places(three, cam().stock_bounds(job()))
    check(len(three.vises) == 3 and abs(now[0] - before[0]) < 1e-6 and abs(now[2] - before[1]) < 1e-6, "Copy vise: three, the others where they were")
    check(drawn() == 18 and item("vise", job().Name + ":2") is not None, "the copy drawn and listed")
    shot("fixtures_10_copied_vise")
    menu = right_click(item("vise", job().Name + ":1"))
    action = menu_action(menu, "AvangardeCamDeleteVise")
    menu.close()
    action.trigger()
    app_process()
    now = model().places(engine().fixture_of(job()), cam().stock_bounds(job()))
    check(len(now) == 2 and all(abs(a - b) < 1e-6 for a, b in zip(now, before)), "Delete vise: two again, in place")
    found = item("fixture", job().Name)
    FreeCADGui.ActiveDocument.ActiveView.fitAll()
    shot("fixtures_06_two_vises")
    menu = right_click(found)
    action = menu_action(menu, "AvangardeCamDeleteFixture")
    menu.close()
    action.trigger()
    later(500, step8)


@safe
def step8():
    check(engine().fixture_of(job()) is None, "Delete: no fixture")
    check(drawn() == 0 and item("fixture", job().Name) is None, "nothing drawn, not in the list")
    check(table_drawn() == 0, "no table without a fixture")
    FreeCAD.ActiveDocument.undo()
    later(300, step9)


@safe
def step9():
    check(engine().fixture_of(job()) is not None and drawn() == 12, "undo: the fixture back")
    check(item("fixture", job().Name) is not None, "back in the list")
    # turned off: kept, but neither drawn nor checked; on again
    found = item("fixture", job().Name)
    menu = right_click(found)
    action = menu_action(menu, "AvangardeCamTurnFixtureOff")
    menu.close()
    check(action is not None, "the fixture's menu has Turn off")
    if action is not None:
        action.trigger()
        app_process()
    found = item("fixture", job().Name)
    check(engine().fixture_of(job()).on is False and drawn() == 0 and table_drawn() == 0, "off: nothing drawn")
    check(found is not None and found.text(0).endswith("(off)"), "off: kept in the list, marked")
    from avangardecam.engine import fixture_crashes

    check(fixture_crashes.obstacles(job(), None) == [], "off: nothing to check the tool against")
    menu = right_click(item("fixture", job().Name))
    action = menu_action(menu, "AvangardeCamTurnFixtureOn")
    menu.close()
    if action is not None:
        action.trigger()
        app_process()
    check(engine().fixture_of(job()).on and drawn() == 12 and table_drawn() == 7, "on again: drawn, the table too")
    check(len(fixture_crashes.obstacles(job(), None)) == 12, "on: its boxes to check the tool against")
    later(300, step10)


def eye(kind, name):
    """A click on the eye beside an entry of the list."""
    found = item(kind, name)
    check(found is not None and not found.icon(1).isNull(), "an eye beside {} {}".format(kind, name))
    if found is not None:
        panel().tree.setCurrentItem(found)
        panel()._on_clicked(found, 1)
        app_process()


@safe
def step10():
    vise = item("vise", job().Name + ":0")
    vise.setExpanded(True)
    app_process()
    eye("jaw", job().Name + ":0:1")
    check(model().is_hidden(engine().fixture_of(job()), "0:1"), "the eye: the moving jaw hidden")
    check(drawn() == 10, "its jaw and parallel not drawn: {}".format(drawn()))
    found = item("vise", job().Name + ":0")
    check(found is not None and found.isExpanded(), "the vise stays open after the list is made anew")
    eye("table", job().Name + ":table")
    check(table_drawn() == 0, "the eye: the table hidden")
    from avangardecam.engine import fixture_crashes

    check(len(fixture_crashes.obstacles(job(), None)) == 12, "hidden parts still checked against the tool")
    shot("fixtures_08_eyes")
    eye("fixture", job().Name)
    check(drawn() == 0 and table_drawn() == 0, "the eye of the fixture: all of it hidden")
    eye("fixture", job().Name)
    check(drawn() == 10, "shown again: what was hidden on its own stays hidden")
    FreeCAD.ActiveDocument.undo()
    FreeCAD.ActiveDocument.undo()
    FreeCAD.ActiveDocument.undo()
    FreeCAD.ActiveDocument.undo()
    app_process()
    panel().refresh()
    check(drawn() == 12 and table_drawn() == 7, "undo: all of it drawn again")
    later(300, step11)


@safe
def step11():
    global BEFORE
    from avangardecam.engine import machine_table

    BEFORE = (engine().fixture_of(job()), machine_table.top(job()))
    menu = right_click(item("vise", job().Name + ":1"))
    action = menu_action(menu, "AvangardeCamEditVise")
    menu.close()
    modal(move_with_part, name="AvangardeCamViseDialog")
    action.trigger()
    later(800, step12)


def move_with_part(d):
    tick = d.findChild(QtWidgets.QCheckBox, "AvangardeCamMoveWithVise")
    check(tick is not None and not tick.isChecked(), "Edit vise: Move the part with the vise, not ticked at first")
    tick.setChecked(True)
    check(not d.shift[2].isEnabled() and not d.out[0].isEnabled(), "ticked: no Z and no overhang to type")
    outs = [f.property("rawValue") for f in d.out]
    d.shift[0].setProperty("rawValue", d.shift[0].property("rawValue") + 10.0)
    d.shift[1].setProperty("rawValue", d.shift[1].property("rawValue") - 4.0)
    check([f.property("rawValue") for f in d.out] == outs, "ticked: the overhang stays as X is typed")
    shot("fixtures_09_move_with_part")
    ok_button(d).click()


@safe
def step12():
    from avangardecam.engine import machine_table

    old, top = BEFORE
    fixture = engine().fixture_of(job())
    check(fixture.moved == (10.0, -4.0), "the part with the vise moved on the table: {}".format(fixture.moved))
    check(fixture.vises[1] == old.vises[1] and drawn() == 12, "that vise holds the part where it did")
    check(fixture.vises[0].shift[:2] == (old.vises[0].shift_x_mm - 10.0, old.vises[0].shift_y_mm + 4.0), "the other vise stays on the table")
    now = machine_table.top(job())
    check(abs(now[0] - (top[0] - 10.0)) < 1e-6 and abs(now[1] - (top[1] + 4.0)) < 1e-6, "the table under it moved the other way")
    check(table_drawn() == 7 and rows().get("Moved on the table") is None, "the table drawn")
    found = item("fixture", job().Name)
    panel().tree.setCurrentItem(found)
    app_process()
    check(rows().get("Moved on the table") == "X 10.00 mm   Y -4.00 mm", "the fixture's details: {}".format(rows().get("Moved on the table")))
    FreeCAD.ActiveDocument.undo()
    app_process()
    check(engine().fixture_of(job()) == old, "undo: back in one step")
    later(300, step13)


@safe
def step13():
    menu = right_click(item("vise", job().Name + ":0"))
    action = menu_action(menu, "AvangardeCamEditVise")
    menu.close()
    modal(soft_jaws, name="AvangardeCamViseDialog")
    action.trigger()
    later(800, step14)


def soft_jaws(d):
    check(not d.soft.group.isChecked(), "Edit vise: no soft jaws at first")
    d.soft.group.setChecked(True)
    d.soft.held_box.setProperty("rawValue", 5.0)
    ok_button(d).click()


@safe
def step14():
    vise = engine().fixture_of(job()).vises[0]
    check(vise.soft is not None and vise.soft.held_mm == 5.0, "soft jaws on the vise, the part 5 mm in them")
    parts = [b.part for b in engine().blocks(job()) if b.vise == 0]
    check("soft jaw" in parts and "parallel" not in parts, "soft jaws drawn, no parallels: {}".format(sorted(set(parts))))
    check(engine().grip(job(), 0, 0)[0] == 5.0, "the grip: 5 mm in the soft jaws")
    found = item("jaw", job().Name + ":0:0")
    check(found is not None and found.text(0) == "Fixed jaw  (soft jaw)", "the list: the jaw with a soft jaw")
    found = item("vise", job().Name + ":0")
    panel().tree.setCurrentItem(found)
    app_process()
    check(str(rows().get("Soft jaws", "")).endswith("the part 5.00 mm in them"), "the vise's details: {}".format(rows().get("Soft jaws")))
    shot("fixtures_11_soft_jaws")
    later(300, step15)


@safe
def step15():
    global BEFORE
    BEFORE = engine().fixture_of(job())
    menu = right_click(item("fixture", job().Name))
    action = menu_action(menu, "AvangardeCamMovePart")
    menu.close()
    modal(move_part, name="AvangardeCamPartDialog")
    action.trigger()
    later(800, step16)


def move_part(d):
    side = d.findChild(QtWidgets.QComboBox, "AvangardeCamPartSide")
    check(side.currentData() == 0 and not d.out.isEnabled(), "Move part: in the middle at first")
    stock = cam().stock_bounds(job())
    plus = model().part_out_at(BEFORE, stock, 1)
    d.move.setProperty("rawValue", 20.0)
    check(side.currentData() == 1 and abs(d.out.property("rawValue") - (plus + 20.0)) < 1e-6, "Move 20: sticks out 20 more at X+: {}".format(d.out.property("rawValue")))  # fmt: skip
    side.setCurrentIndex(side.findData(-1))
    d.out.setProperty("rawValue", 5.0)
    check(abs(d.move.property("rawValue") - model().part_move(replace(BEFORE, part_out=model().PartOut(-1, 5.0)), stock)) < 1e-6, "X- 5: Move follows")  # fmt: skip
    turn = d.findChild(QtWidgets.QComboBox, "AvangardeCamPartTurn")
    turn.setCurrentIndex(turn.findData(90.0))
    check("program changes" in d.note.text(), "a turn says the program changes")
    turn.setCurrentIndex(turn.findData(0.0))
    shot("fixtures_12_move_part")
    ok_button(d).click()


@safe
def step16():
    fixture = engine().fixture_of(job())
    stock = cam().stock_bounds(job())
    check(fixture.part_out == model().PartOut(-1, 5.0), "the part sticks out 5 at X-: {}".format(fixture.part_out))
    check(abs(model().part_out_at(fixture, stock, -1) - 5.0) < 1e-6, "the vises moved for it")
    panel().tree.setCurrentItem(item("fixture", job().Name))
    app_process()
    check(rows().get("The part") == "sticks out 5.00 mm at X−", "the fixture's details: {}".format(rows().get("The part")))
    FreeCAD.ActiveDocument.undo()
    app_process()
    check(engine().fixture_of(job()) == BEFORE, "undo: back in one step")
    finish()


def app_process():
    for _ in range(5):
        QtWidgets.QApplication.processEvents()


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
