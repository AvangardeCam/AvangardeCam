# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Others > Fixture (user 2026-12-14): one vise or more (up to 8) for the
active setup, each an object of its own (copied, moved, taken away), each with its two jaws and the parallels the user puts in (stuck to
the inside of each jaw, from a standard set or of any size). The fixture is
drawn in 3D around the stock (draw, called by ui.scene) and listed under the
setup in the project list: Fixtures > the vise by its kind (closed) > Fixed
jaw, Moving jaw, and the machine's table; an eye beside each one hides it
in 3D (only the view, model.fixtures.shown), one undo step. A right
click edits the fixture as a whole or deletes it, edits one vise (moved
along X, Y and Z, its size) or one jaw alone (moved along X, Y and Z, its
parallel and the parallel's height; the moving jaw has the fixed jaw's
parallel until Custom parallel). Every change is one undo step.

While the fixture is on, Verify and Play check the tool against it
(engine.fixture_crashes); turned off it is kept, but neither drawn nor checked.
"""

from dataclasses import replace

import FreeCADGui

from PySide import QtCore, QtWidgets

from avangardecam import tr
from avangardecam.engine import ProjectError
from avangardecam.engine import fixtures as engine
from avangardecam.model import fixtures as model
from avangardecam.model import soft_jaws as model_soft
from avangardecam.ui import manual, window_fit

_NODE_NAME = "AvangardeCamFixture"
COLORS = {
    "bed": (0.17, 0.28, 0.40),
    "rail": (0.53, 0.64, 0.72),
    "body": (0.23, 0.39, 0.54),
    "jaw": (0.53, 0.64, 0.72),
    "parallel": (0.94, 0.63, 0.18),
    "soft jaw": (0.80, 0.81, 0.79),  # aluminium
    "spindle": (0.17, 0.28, 0.40),
}

FIXTURE = "fixture"  # kinds of the project list's entries: the fixture's name is its Job's,
VISE = "vise"  # a vise's "<Job name>:<vise>",
JAW = "jaw"  # a jaw's "<Job name>:<vise>:<jaw>"
TABLE = "table"  # the machine's table: "<Job name>:table"

MANUAL = (
    "One vise or more (up to 8) for the setup, of two kinds: an NC vise 125 (one long body under both jaws, the "
    "parallels 100 mm over the table, the jaws 139.5 mm, opening up to 310 mm) or a vise with a bed and rails (a "
    "body behind each jaw). The jaws stand at the sides of the stock across the clamping axis, with a parallel stuck "
    "to the inside of each jaw, from the standard set (thickness × height, 125 mm long) or of any size. The moving "
    "jaw has the fixed jaw's parallel, locked, until Custom parallel is ticked for it. Parallel in from the jaw "
    "moves a parallel in under the part, e.g. under the edge of the face it lies on when a step beside it would "
    "hang over a parallel at the jaw; Verify and Play check the tools against it there. The machine's table is drawn "
    "under the vises, and the fixture's details give the preset that follows on the machine. The stock rests on the "
    "highest parallel of the vise; the other parallel stands on the same seat, so a lower one leaves a gap. More "
    "vises stand in a row along the jaws, the outer ones holding a long stock near its ends. The fixture follows "
    "the stock: other allowances or a moved zero point keep the jaws at its sides.\n\nSoft jaws cut to the part hold a "
    "part at an angle: put the setup's zero point on the slanted face (Snap-0-Point or Next setup), so that the "
    "part lies turned, and tick Soft jaws (Fixture or Edit vise). Two aluminium jaws a gap apart take the place of "
    "the parallels, the part sinks into them as far as asked (0: a third of its height) and its shape is cut into "
    "them: a V along the jaws for a bar turned about them, a pocket in the jaws' faces for a plate turned the other "
    "way; they are made thicker or higher when the part needs it. The stock is cut in as it lies: the one another "
    "setup left, a blank from a file, or the stock's block turned with the zero point.\n\nOthers > Move part (or a "
    "right click on Fixtures) puts the part along the jaws: how far it sticks out past the outermost jaw at one end, "
    "or in the middle; all the vises go with it. It can turn the part 90° or 180° in the vise too, which changes the "
    "program.\n\nIn the project list the "
    "fixture is under its setup: Fixtures, each vise by its kind (open it for its jaws), the machine's table. The "
    "eye beside each one hides it in 3D or shows it again; only the view: Verify and Play still check it. A right "
    "click on Fixtures: Edit fixture... (how many vises, the parallels of all, the machine's table), Turn off / "
    "Turn on, Delete. Each vise is an object of its own. A right click on it: Edit vise... moves it along the "
    "setup's X, Y and Z on the table, or sets how far the stock sticks out past the jaws on either side (the vise "
    "moved to give it), and changes its size; with Move the part with the vise ticked, the part goes along with "
    "this vise, the other vises stay where they are on the table. Copy vise puts another one like it next to it "
    "(to move where you want it: four in a square, six), Delete vise takes it away; the others stay where they "
    "are. On a jaw: Edit jaw... moves that jaw alone (its body and parallel go with it) and changes its parallel."
    "\n\nWhile the fixture is on, Verify and Play check the tool against it, and against the machine's table when "
    "that is on too: every move, rapid or cutting, with the tool as the simulation has it, up to its length (its "
    "holder is not checked). Play finds them as it plays, like its other crashes. A tool turned off the Z axis is "
    "not checked."
)


# -- drawing ---------------------------------------------------------------------------


def draw(job, on):
    """Draw the setup's fixture (on) or take it away, in the setup's node
    (which ui.scene draws on the zero point, like the stock)."""
    vo = getattr(job, "ViewObject", None)
    if vo is None:
        return
    root = vo.RootNode
    for i in reversed(range(root.getNumChildren())):
        if root.getChild(i).getName() == _NODE_NAME:
            root.removeChild(i)
    from avangardecam.ui import machine_table

    fixture = engine.fixture_of(job)
    machine_table.draw(job, on and (fixture is None or model.table_shown(fixture)))  # the machine's table under it
    found = model.shown(fixture, engine.blocks(job)) if on and fixture is not None else []
    if not found:
        return
    from pivy import coin

    node = coin.SoSeparator()
    node.setName(_NODE_NAME)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE  # clicks go to the part and the stock
    node.addChild(pick)
    for block in found:  # the soft jaws' bands without their edges: they would look hatched
        node.addChild(_box(coin, block.bounds, COLORS[block.part], edges=block.part != "soft jaw"))
    root.addChild(node)


def _box(coin, bounds, color, edges=True):
    sep = coin.SoSeparator()
    at = coin.SoTranslation()
    at.translation.setValue(
        (bounds.x_min + bounds.x_max) / 2.0, (bounds.y_min + bounds.y_max) / 2.0, (bounds.z_min + bounds.z_max) / 2.0
    )
    sep.addChild(at)
    cube = coin.SoCube()
    cube.width, cube.height, cube.depth = bounds.size
    if not edges:
        material = coin.SoMaterial()
        material.diffuseColor.setValue(*color)
        sep.addChild(material)
        sep.addChild(cube)
        return sep
    edges = coin.SoSeparator()
    style = coin.SoDrawStyle()
    style.style = coin.SoDrawStyle.LINES
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    black = coin.SoBaseColor()
    black.rgb.setValue(0.07, 0.13, 0.19)
    for child in (style, light, black, cube):
        edges.addChild(child)
    sep.addChild(edges)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*color)  # opaque: Coin sorts see-through boxes badly, a part below showed on top
    sep.addChild(material)
    sep.addChild(cube)
    return sep


# -- texts --------------------------------------------------------------------------------


def parallel_text(parallel):
    if parallel is None:
        return tr("no parallel")
    text = "{} {:g} × {:g}".format(tr("parallel"), parallel.thickness_mm, parallel.height_mm)
    return text + (", {} {:g} mm".format(tr("in"), parallel.in_mm) if parallel.in_mm else "")


def jaw_text(jaw, index, soft=False):
    return "{}  ({})".format(tr(model.jaw_name(index)), tr("soft jaw") if soft else parallel_text(jaw.parallel))


def grip_text(job, vise, index):
    from avangardecam.ui import details

    found = engine.grip(job, vise, index)
    if found is None:
        return details.NONE
    held, above = found
    if held <= 0.0:
        return tr("does not reach the stock")
    if above > 1e-6:
        return tr("holds {}, the stock {} above the jaw").format(details.mm(held), details.mm(above))
    if above < -1e-6:
        return tr("holds {}, the stock {} below the top of the jaw").format(details.mm(held), details.mm(-above))
    return tr("holds {}, the top of the stock level with the jaw").format(details.mm(held))


def _shift_text(shift):
    return "X {:+.2f}  Y {:+.2f}  Z {:+.2f} mm".format(*(round(v, 2) + 0.0 for v in shift))


# -- fields -----------------------------------------------------------------------------------


def _length(value, minimum=0.0, maximum=model.MAX_MM, name=""):
    from avangardecam.ui import details

    box = details.length_box(value, minimum, maximum)
    if name:
        box.setObjectName(name)
    return box


def _value(box):
    return float(box.property("rawValue"))


def _key(thickness, height):
    """A parallel of the set as the data of its line in the list (Qt finds
    texts, not Python tuples)."""
    return "{:g}x{:g}".format(float(thickness), float(height))


def _size(key):
    if not isinstance(key, str) or "x" not in key:
        return None
    thickness, height = key.split("x")
    return float(thickness), float(height)


class ParallelFields:
    """A parallel stuck to a jaw: none, one of the standard set or of any size."""

    NONE, OTHER = "none", "other"

    def __init__(self, form, parallel, name):
        self.choice = QtWidgets.QComboBox()
        self.choice.setObjectName(name + "Choice")
        self.choice.setToolTip(tr("The parallel on the inside of the jaw, under the stock: thickness × height"))
        self.choice.addItem(tr("No parallel"), self.NONE)
        for thickness, heights in model.PARALLEL_SET.items():
            for height in heights:
                self.choice.addItem("{:g} × {:g} mm".format(thickness, height), _key(thickness, height))
        self.choice.addItem(tr("Other size"), self.OTHER)
        shown = parallel or model.Parallel()
        self.thickness_box = _length(shown.thickness_mm, 0.0, model.MAX_MM, name + "Thickness")
        self.thickness_box.setToolTip(tr("Across the jaw"))
        self.height_box = _length(shown.height_mm, 0.0, model.MAX_MM, name + "Height")
        self.height_box.setToolTip(tr("From the vise's seat; the higher the parallel, the more of the stock stands above the jaw"))  # fmt: skip
        self.length_box = _length(shown.length_mm, 0.0, model.MAX_MM, name + "Length")
        self.length_box.setToolTip(tr("Along the jaw"))
        self.in_box = _length(shown.in_mm, 0.0, model.MAX_SHIFT_MM, name + "In")
        self.in_box.setToolTip(tr("Moved from the jaw in under the part: under the edge of the face it lies on (a step beside it hangs); 0: at the jaw"))  # fmt: skip
        form.addRow(tr("Parallel") + ":", self.choice)
        form.addRow(tr("Parallel thickness") + ":", self.thickness_box)
        form.addRow(tr("Parallel height") + ":", self.height_box)
        form.addRow(tr("Parallel length") + ":", self.length_box)
        form.addRow(tr("Parallel in from the jaw") + ":", self.in_box)
        if parallel is None:
            self.choice.setCurrentIndex(0)
        elif parallel.standard:
            self.choice.setCurrentIndex(self.choice.findData(_key(parallel.thickness_mm, parallel.height_mm)))
        else:
            self.choice.setCurrentIndex(self.choice.count() - 1)
        self.choice.currentIndexChanged.connect(self._chosen)
        self._chosen()

    def select(self, thickness, height):
        """Choose a parallel of the set (tests)."""
        self.choice.setCurrentIndex(self.choice.findData(_key(thickness, height)))

    def show(self, parallel):
        """Show this parallel (none, of the set or of any size)."""
        if parallel is None:
            self.choice.setCurrentIndex(0)
            return
        if parallel.standard:
            self.choice.setCurrentIndex(self.choice.findData(_key(parallel.thickness_mm, parallel.height_mm)))
        else:
            self.choice.setCurrentIndex(self.choice.count() - 1)
            self.thickness_box.setProperty("rawValue", parallel.thickness_mm)
            self.height_box.setProperty("rawValue", parallel.height_mm)
        self.length_box.setProperty("rawValue", parallel.length_mm)
        self.in_box.setProperty("rawValue", parallel.in_mm)

    def lock(self, locked):
        """Locked: shown, not to be changed (the moving jaw without Custom)."""
        self.locked = locked
        self.choice.setEnabled(not locked)
        self._chosen()

    def changed(self, slot):
        """Call slot when the parallel is changed in any of the fields."""
        self.choice.currentIndexChanged.connect(lambda *_args: slot())
        for box in (self.thickness_box, self.height_box, self.length_box, self.in_box):
            box.valueChanged.connect(lambda *_args: slot())

    def _chosen(self, *_args):
        data = self.choice.currentData()
        size = _size(data)
        if size is not None:
            self.thickness_box.setProperty("rawValue", size[0])
            self.height_box.setProperty("rawValue", size[1])
        other = data == self.OTHER and not getattr(self, "locked", False)
        self.thickness_box.setEnabled(other)
        self.height_box.setEnabled(other)
        self.length_box.setEnabled(data != self.NONE and not getattr(self, "locked", False))
        self.in_box.setEnabled(data != self.NONE and not getattr(self, "locked", False))

    def parallel(self):
        if self.choice.currentData() == self.NONE:
            return None
        return model.Parallel(_value(self.thickness_box), _value(self.height_box), _value(self.length_box), _value(self.in_box))


class SoftJawFields:
    """Soft jaws cut to the part, ticked or not, and their size."""

    def __init__(self, box, soft, name):
        self.group = QtWidgets.QGroupBox(tr("Soft jaws cut to the part"))
        self.group.setObjectName(name)
        self.group.setCheckable(True)
        self.group.setChecked(soft is not None)
        self.group.setToolTip(tr("For a part clamped at an angle (Snap-0-Point on the slanted face): two aluminium jaws with the part's shape cut into them, instead of the parallels"))  # fmt: skip
        form = QtWidgets.QFormLayout(self.group)
        shown = soft or model_soft.SoftJaws()
        self.thickness_box = _length(shown.thickness_mm, 0.0, model_soft.MAX_MM, name + "Thickness")
        self.thickness_box.setToolTip(tr("Each soft jaw across the jaws; made thicker when the part needs it"))
        self.height_box = _length(shown.height_mm, 0.0, model_soft.MAX_MM, name + "Height")
        self.height_box.setToolTip(tr("From the vise's seat; made higher when the part sits deeper"))
        self.gap_box = _length(shown.gap_mm, 0.0, model_soft.MAX_MM, name + "Gap")
        self.gap_box.setToolTip(tr("Between the two soft jaws as they clamp the part"))
        self.held_box = _length(shown.held_mm, 0.0, model_soft.MAX_MM, name + "Held")
        self.held_box.setToolTip(tr("How far the part sits in the soft jaws from its lowest point; 0: a third of its height"))
        form.addRow(tr("Soft jaw thickness") + ":", self.thickness_box)
        form.addRow(tr("Soft jaw height") + ":", self.height_box)
        form.addRow(tr("Gap between them") + ":", self.gap_box)
        form.addRow(tr("Part in the jaws") + ":", self.held_box)
        box.addWidget(self.group)

    def soft(self):
        if not self.group.isChecked():
            return None
        return model_soft.SoftJaws(_value(self.thickness_box), _value(self.height_box), _value(self.gap_box), _value(self.held_box))


def soft_text(job, fixture, index):
    """The soft jaws of a vise as laid out: size, gap, how far the part sits in them."""
    from avangardecam.ui import details
    from avangardecam.engine import freecad_cam as cam

    vise = fixture.vises[index]
    if vise.soft is None or job.Stock is None:
        return None
    found = model.soft_layout(fixture, index, cam.stock_bounds(job), engine.section(job, fixture))
    thickness, height, held = model_soft.describe(found)
    text = tr("{} × {}, gap {}, the part {} in them").format(details.mm(thickness), details.mm(height), details.mm(vise.soft.gap_mm), details.mm(held))  # fmt: skip
    if model_soft.wider(vise.soft, found):
        text += "  " + tr("(made bigger for the part)")
    return text


def _custom_tick(name, own):
    tick = QtWidgets.QCheckBox(tr("Custom parallel"))
    tick.setObjectName(name)
    tick.setToolTip(tr("Not ticked: the same parallel as the fixed jaw, locked here"))
    tick.setChecked(own)
    return tick


def _buttons(dialog, ok_text):
    buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(ok_text)
    buttons.accepted.connect(dialog._accept)
    buttons.rejected.connect(dialog.reject)
    manual.add_button(buttons, tr("Fixture"), tr(MANUAL))
    return buttons


def _message():
    label = QtWidgets.QLabel()
    label.setObjectName("AvangardeCamFixtureMessage")
    label.setWordWrap(True)
    label.setStyleSheet("color: #c0392b;")
    return label


def _shift_fields(form, shift, name, tip):
    fields = []
    for axis, value in zip("XYZ", shift):
        field = _length(value, -model.MAX_SHIFT_MM, model.MAX_SHIFT_MM, name + axis)
        field.setToolTip(tip.format(axis))
        form.addRow(tr("Move {}").format(axis) + ":", field)
        fields.append(field)
    return fields


class _Dialog(QtWidgets.QDialog):
    def _accept(self):
        try:
            self.made().validate()
        except model.FixtureError as exc:
            self.message.setText(tr(str(exc)))
            return
        self.accept()


# -- windows ---------------------------------------------------------------------------------


def _kind_vise(kind):
    return model.nc_vise() if kind == model.NC else model.Vise()


class FixtureDialog(_Dialog):
    """A new fixture, or the fixture of a setup changed as a whole: one vise
    or two, across X or Y, the jaws' size and the parallels of the jaws
    (alike in every vise). made() after exec()."""

    def __init__(self, job, fixture=None, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setObjectName("AvangardeCamFixtureDialog")
        self.setWindowTitle(tr("Fixture"))
        self.old = fixture
        self.job = job
        start = fixture or model.vises(1, vise=model.nc_vise())
        first = start.vises[0]
        box = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        box.addLayout(form)
        form.addRow(tr("Setup") + ":", QtWidgets.QLabel(job.Label))
        self.count = QtWidgets.QComboBox()
        self.count.setObjectName("AvangardeCamFixtureCount")
        self.count.addItem(tr("One vise"), 1)
        for n in range(2, model.MAX_VISES + 1):
            self.count.addItem(tr("{} vises in a row").format(n), n)
        self.count.setCurrentIndex(len(start.vises) - 1)
        self.count.setToolTip(tr("Each vise can be moved, copied or taken away later: a right click on it in the project list"))  # fmt: skip
        form.addRow(tr("Fixture") + ":", self.count)
        self.along = QtWidgets.QComboBox()
        self.along.setObjectName("AvangardeCamFixtureAlong")
        self.along.addItem(tr("Across Y (the stock held at its Y sides)"), model.ALONG_Y)
        self.along.addItem(tr("Across X (the stock held at its X sides)"), model.ALONG_X)
        self.along.setCurrentIndex(0 if start.along == model.ALONG_Y else 1)
        form.addRow(tr("Jaws") + ":", self.along)
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("AvangardeCamFixtureKind")
        for kind in model.VISE_KINDS:
            self.kind.addItem(tr(model.kind_name(kind)), kind)
        self.kind.setCurrentIndex(model.VISE_KINDS.index(first.kind))
        form.addRow(tr("Vise") + ":", self.kind)
        self.width_box = _length(first.jaw_width_mm, 0.0, model.MAX_MM, "AvangardeCamFixtureJawWidth")
        self.width_box.setToolTip(tr("Along the jaw"))
        self.height_box = _length(first.jaw_height_mm, 0.0, model.MAX_MM, "AvangardeCamFixtureJawHeight")
        self.height_box.setToolTip(tr("From the vise's seat"))
        form.addRow(tr("Jaw width") + ":", self.width_box)
        form.addRow(tr("Jaw height") + ":", self.height_box)
        self.table = QtWidgets.QCheckBox(tr("The machine's table under the vises"))
        self.table.setObjectName("AvangardeCamFixtureTable")
        self.table.setToolTip(tr("Drawn, and Verify and Play check the tool against it too"))
        self.table.setChecked(start.table)
        form.addRow("", self.table)
        self.parallels = []
        for index, name in ((model.FIXED, "Fixed"), (model.MOVING, "Moving")):
            group = QtWidgets.QGroupBox(tr(model.jaw_name(index)))
            group.setObjectName("AvangardeCamFixture{}Group".format(name))
            inner = QtWidgets.QFormLayout(group)
            if index == model.MOVING:
                self.custom = _custom_tick("AvangardeCamFixtureMovingCustom", first.own_parallel)
                inner.addRow("", self.custom)
            self.parallels.append(ParallelFields(inner, first.jaws[index].parallel, "AvangardeCamFixture{}Parallel".format(name)))  # fmt: skip
            box.addWidget(group)
        self.soft = SoftJawFields(box, first.soft, "AvangardeCamFixtureSoft")
        self.soft.group.toggled.connect(self._soft_toggled)
        self.parallels[model.FIXED].changed(self._follow)
        self.custom.toggled.connect(lambda *_args: self._follow())
        self._follow()
        self._soft_toggled(self.soft.group.isChecked())
        note = QtWidgets.QLabel(
            tr("The parallels are given to the jaws of every vise. Each vise and each jaw can be changed on its own later: a right click on it in the project list.")  # fmt: skip
        )
        note.setWordWrap(True)
        box.addWidget(note)
        self.message = _message()
        box.addWidget(self.message)
        box.addWidget(_buttons(self, tr("Add fixture") if fixture is None else tr("Change fixture")))
        self.kind.currentIndexChanged.connect(self._kind_chosen)
        self.setMinimumWidth(480)
        window_fit.fit_contents(self)

    def _soft_toggled(self, on):
        """Soft jaws: no parallels."""
        for group in self.findChildren(QtWidgets.QGroupBox):
            if group.objectName() in ("AvangardeCamFixtureFixedGroup", "AvangardeCamFixtureMovingGroup"):
                group.setEnabled(not on)

    def _follow(self):
        """Without Custom the moving jaw's parallel is the fixed jaw's, locked."""
        moving = self.parallels[model.MOVING]
        own = self.custom.isChecked()
        if not own:
            moving.show(self.parallels[model.FIXED].parallel())
        moving.lock(not own)

    def _kind_chosen(self, *_args):
        """Another kind of vise: its own jaws."""
        vise = _kind_vise(self.kind.currentData())
        self.width_box.setProperty("rawValue", vise.jaw_width_mm)
        self.height_box.setProperty("rawValue", vise.jaw_height_mm)

    def made(self):
        parallels = [fields.parallel() for fields in self.parallels]
        own = self.custom.isChecked()
        if not own:
            parallels[model.MOVING] = parallels[model.FIXED]
        kind = self.kind.currentData()
        found = []
        for index in range(int(self.count.currentData())):
            if self.old is not None and index < len(self.old.vises):
                old = self.old.vises[index]
            else:
                old = _kind_vise(kind)
            if old.kind != kind:  # the thickness of the other kind's jaws, where it stood
                old = replace(_kind_vise(kind), shift_x_mm=old.shift_x_mm, shift_y_mm=old.shift_y_mm, shift_z_mm=old.shift_z_mm, jaws=old.jaws)  # fmt: skip
            jaws = tuple(model.Jaw(*old.jaws[j].shift, parallel=parallels[j]) for j in (model.FIXED, model.MOVING))
            found.append(model.Vise(_value(self.width_box), _value(self.height_box), old.jaw_thickness_mm, old.body_thickness_mm, *old.shift, jaws=jaws, kind=kind, own_parallel=own, soft=self.soft.soft()))  # fmt: skip
        on = self.old.on if self.old is not None else True
        hidden = self.old.hidden if self.old is not None else ()
        moved = self.old.moved if self.old is not None else (0.0, 0.0)
        out = self.old.part_out if self.old is not None else None
        made = model.Fixture(tuple(found), self.along.currentData(), on, self.table.isChecked(), hidden, *moved, out)
        if self.job.Stock is None:
            return made
        from avangardecam.engine import freecad_cam as cam

        return model.resized(self.old, made, cam.stock_bounds(self.job))  # vises moved stay where they are




class ViseDialog(_Dialog):
    """One vise: moved along the setup's axes and its size. made() after exec()."""

    def __init__(self, job, fixture, index, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setObjectName("AvangardeCamViseDialog")
        self.setWindowTitle(tr("Edit vise"))
        self.vise = vise = fixture.vises[index]
        box = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        box.addLayout(form)
        form.addRow(tr("Setup") + ":", QtWidgets.QLabel(job.Label))
        form.addRow(tr("Vise") + ":", QtWidgets.QLabel(tr(model.vise_name(fixture, index))))
        self.job, self.fixture, self.index = job, fixture, index
        self.shift = _shift_fields(form, vise.shift, "AvangardeCamViseShift", tr("How far the whole vise is moved along the setup's {} axis; minus: the other way"))  # fmt: skip
        axis = "X" if fixture.along == model.ALONG_Y else "Y"
        self.out = []
        for side, sign in ((-1, "−"), (1, "+")):
            field = _length(0.0, -model.MAX_SHIFT_MM, model.MAX_SHIFT_MM, "AvangardeCamViseOut" + ("Minus" if side < 0 else "Plus"))  # fmt: skip
            field.setToolTip(tr("How far the stock sticks out past the jaws on the {} side; minus: the jaws reach past the stock. Typing it moves the vise along the jaws").format(axis + sign))  # fmt: skip
            form.addRow(tr("Stock out at {}").format(axis + sign) + ":", field)
            self.out.append(field)
        self._along_field = self.shift[0 if fixture.along == model.ALONG_Y else 1]
        self.with_part = QtWidgets.QCheckBox(tr("Move the part with the vise"))
        self.with_part.setObjectName("AvangardeCamMoveWithVise")
        self.with_part.setToolTip(tr("The part (with all the vises, they hold the same part) goes as far along X and Y on the machine's table; the stock stays where the vise holds it. Changes the preset and the table under it"))  # fmt: skip
        self.with_part.setChecked(False)  # each time: a tick left on looked like a vise that would not move
        self.with_part.toggled.connect(self._with_part_toggled)
        form.addRow("", self.with_part)
        self._syncing = False
        self.width_box = _length(vise.jaw_width_mm, 0.0, model.MAX_MM, "AvangardeCamViseJawWidth")
        self.height_box = _length(vise.jaw_height_mm, 0.0, model.MAX_MM, "AvangardeCamViseJawHeight")
        self.thickness_box = _length(vise.jaw_thickness_mm, 0.0, model.MAX_MM, "AvangardeCamViseJawThickness")
        self.body_box = _length(vise.body_thickness_mm, 0.0, model.MAX_MM, "AvangardeCamViseBody")
        form.addRow(tr("Jaw width") + ":", self.width_box)
        form.addRow(tr("Jaw height") + ":", self.height_box)
        form.addRow(tr("Jaw thickness") + ":", self.thickness_box)
        form.addRow(tr("Body behind a jaw") + ":", self.body_box)
        if vise.kind == model.NC:
            self.body_box.setEnabled(False)
            self.body_box.setToolTip(tr("The NC vise has one body under both jaws"))
        self.soft = SoftJawFields(box, vise.soft, "AvangardeCamViseSoft")
        self.message = _message()
        box.addWidget(self.message)
        box.addWidget(_buttons(self, tr("Change vise")))
        self._show_out()  # once the size fields are there
        for field in self.shift + [self.width_box]:
            field.valueChanged.connect(lambda *_args: self._show_out())
        for side, field in zip((-1, 1), self.out):
            field.valueChanged.connect(lambda *_args, side=side, field=field: self._out_typed(side, field))
        self._with_part_toggled(self.with_part.isChecked())
        self.setMinimumWidth(420)
        window_fit.fit_contents(self)

    def _with_part_toggled(self, on):
        """With the part: no Z (the vise stands on the table) and no
        overhang (the part keeps its place in the vise)."""
        if on:
            self.shift[2].setProperty("rawValue", self.vise.shift_z_mm)
            self._show_out()
        for field in [self.shift[2]] + self.out:
            field.setEnabled(not on)

    def made_fixture(self):
        """The fixture with the vise as typed (the part moved with it when ticked)."""
        vise = self.made()
        if self.with_part.isChecked():
            return self.fixture.with_part_moved(self.index, vise)
        return self.fixture.with_vise(self.index, vise)

    def made(self):
        x, y, z = (_value(f) for f in self.shift)
        return model.Vise(
            _value(self.width_box), _value(self.height_box), _value(self.thickness_box), _value(self.body_box),
            x, y, z, jaws=self.vise.jaws, kind=self.vise.kind, own_parallel=self.vise.own_parallel, soft=self.soft.soft(),
        )  # fmt: skip

    def _trial(self):
        """The fixture with this vise as typed, and the stock, or None."""
        from avangardecam.engine import freecad_cam as cam

        if self.job.Stock is None:
            return None
        try:
            return self.made_fixture(), cam.stock_bounds(self.job)  # with the part: the overhang kept
        except Exception:
            return None

    def _show_out(self, *_args, keep=None):
        """The stock's overhang past the jaws, as the vise is moved now (not
        in the field keep, being typed in)."""
        if self._syncing:
            return
        trial = self._trial()
        if trial is None:
            return
        self._syncing = True
        try:
            for field, value in zip(self.out, model.overhang(trial[0], self.index, trial[1])):
                if field is not keep:
                    field.setProperty("rawValue", round(value, 4))
        finally:
            self._syncing = False

    def _out_typed(self, side, field):
        """An overhang typed: the vise moved along the jaws to give it."""
        if self._syncing:
            return
        trial = self._trial()
        if trial is None:
            return
        fixture, stock = trial
        value = model.shift_for_overhang(fixture, self.index, stock, side, _value(field))
        self._syncing = True
        try:
            self._along_field.setProperty("rawValue", round(value, 4))
        finally:
            self._syncing = False
        self._show_out(keep=field)


class JawDialog(_Dialog):
    """One jaw: moved along the setup's axes and its parallel. made() after exec()."""

    def __init__(self, job, fixture, vise, index, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setObjectName("AvangardeCamJawDialog")
        self.setWindowTitle(tr("Edit jaw"))
        jaw = fixture.vises[vise].jaws[index]
        box = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        box.addLayout(form)
        form.addRow(tr("Setup") + ":", QtWidgets.QLabel(job.Label))
        where = "{}, {}".format(tr(model.vise_name(fixture, vise)), tr(model.jaw_name(index)))
        form.addRow(tr("Jaw") + ":", QtWidgets.QLabel(where))
        self.shift = _shift_fields(form, jaw.shift, "AvangardeCamJawShift", tr("How far the jaw (with its body and parallel) is moved along the setup's {} axis from where it holds the stock; minus: the other way"))  # fmt: skip
        self.fixed_parallel = fixture.vises[vise].jaws[model.FIXED].parallel
        self.custom = None
        if index == model.MOVING:
            self.custom = _custom_tick("AvangardeCamJawCustom", fixture.vises[vise].own_parallel)
            form.addRow("", self.custom)
        self.parallel = ParallelFields(form, jaw.parallel, "AvangardeCamJawParallel")
        if self.custom is not None:
            self.custom.toggled.connect(self._follow)
            self._follow(self.custom.isChecked())
        else:
            self.parallel.choice.setToolTip(tr("The moving jaw takes this parallel too, unless it has Custom ticked"))
        self.grip = QtWidgets.QLabel(grip_text(job, vise, index))
        self.grip.setObjectName("AvangardeCamJawGrip")
        self.grip.setWordWrap(True)
        form.addRow(tr("Grip now") + ":", self.grip)
        self.message = _message()
        box.addWidget(self.message)
        box.addWidget(_buttons(self, tr("Change jaw")))
        self.setMinimumWidth(420)
        window_fit.fit_contents(self)

    def _follow(self, own):
        if not own:
            self.parallel.show(self.fixed_parallel)
        self.parallel.lock(not own)

    def own(self):
        """The moving jaw's own parallel (Custom), None for the fixed jaw."""
        return None if self.custom is None else self.custom.isChecked()

    def made(self):
        x, y, z = (_value(f) for f in self.shift)
        parallel = self.parallel.parallel() if self.own() is not False else self.fixed_parallel
        return model.Jaw(x, y, z, parallel)


# -- changing the project (one undo step each) ---------------------------------------------


def _warn(text):
    QtWidgets.QMessageBox.warning(FreeCADGui.getMainWindow(), tr("Fixture"), text)


def _change(job, step, fn):
    doc = job.Document
    doc.openTransaction(step)
    try:
        fn()
    except ProjectError as exc:
        doc.abortTransaction()
        _warn(str(exc))
        return False
    doc.commitTransaction()  # no recompute: nothing of FreeCAD's depends on the fixture; the list is refreshed below
    return True


def _select(kind, name):
    from avangardecam import handlers

    handlers._select(kind, name)


def ask(job, fixture=None):
    """Others > Fixture: the window (a fixture given: none, for tests), then
    the fixture set on the setup. A setup with a fixture already: it is changed."""
    old = engine.fixture_of(job)
    if fixture is None:
        dialog = FixtureDialog(job, old)
        if not dialog.exec():
            return False
        fixture = dialog.made()
    step = tr("Fixture") if old is None else tr("Change fixture")
    if not _change(job, step, lambda: engine.set_fixture(job, fixture)):
        return False
    _select(FIXTURE, job.Name)
    return True


def edit_vise(job, index, vise=None, with_part=False):
    """A right click on a vise > Edit vise... (a vise given: no window, for
    tests; with_part: the part moved with it as with the tick)."""
    fixture = engine.fixture_of(job)
    if fixture is None or index >= len(fixture.vises):
        return False
    if vise is None:
        dialog = ViseDialog(job, fixture, index)
        if not dialog.exec():
            return False
        changed = dialog.made_fixture()
    else:
        changed = fixture.with_part_moved(index, vise) if with_part else fixture.with_vise(index, vise)
    if not _change(job, tr("Edit vise"), lambda: engine.set_fixture(job, changed)):
        return False
    _select(VISE, vise_key(job, index))
    return True


def edit_jaw(job, vise, index, jaw=None, own=None):
    """A right click on a jaw > Edit jaw... (a jaw given: no window, for
    tests; own: the moving jaw's own parallel, None: when it differs)."""
    fixture = engine.fixture_of(job)
    if fixture is None or vise >= len(fixture.vises):
        return False
    if jaw is None:
        dialog = JawDialog(job, fixture, vise, index)
        if not dialog.exec():
            return False
        jaw, own = dialog.made(), dialog.own()
    if not _change(job, tr("Edit jaw"), lambda: engine.set_jaw(job, vise, index, jaw, own)):
        return False
    _select(JAW, jaw_key(job, vise, index))
    return True


def copy_vise(job, index):
    """A right click on a vise > Copy vise: a copy next to it, selected."""
    if not _change(job, tr("Copy vise"), lambda: engine.copy_vise(job, index)):
        return False
    _select(VISE, vise_key(job, index + 1))
    return True


def delete_vise(job, index):
    """A right click on a vise > Delete vise (not the last one)."""
    if not _change(job, tr("Delete vise"), lambda: engine.remove_vise(job, index)):
        return False
    _select(FIXTURE, job.Name)
    return True


def turn(job, on):
    """A right click on the fixture > Turn off / Turn on: kept, but neither
    drawn nor checked against while off."""
    fixture = engine.fixture_of(job)
    if fixture is None or fixture.on == on:
        return False
    step = tr("Turn fixture on") if on else tr("Turn fixture off")
    if not _change(job, step, lambda: engine.set_fixture(job, replace(fixture, on=on))):
        return False
    _select(FIXTURE, job.Name)
    return True


def delete(job):
    if engine.fixture_of(job) is None:
        return False
    if not _change(job, tr("Delete fixture"), lambda: engine.remove(job)):
        return False
    _select("setup", job.Name)
    return True


# -- the project list ------------------------------------------------------------------------


def vise_key(job, vise):
    return "{}:{}".format(job.Name, vise)


def jaw_key(job, vise, index):
    return "{}:{}:{}".format(job.Name, vise, index)


EYE_ROLE = QtCore.Qt.UserRole + 7  # the view_key of a part, in the eye's column
EYE_COLUMN = 1


def table_key(job):
    return "{}:{}".format(job.Name, model.TABLE)


def _eye(item, fixture, key):
    """The eye in the second column: click it to hide the part in 3D or show it again."""
    from avangardecam.ui import icons

    hidden = model.is_hidden(fixture, key)
    item.setIcon(EYE_COLUMN, icons.get("AvangardeCam_EyeHidden" if hidden else "AvangardeCam_Eye"))
    item.setData(EYE_COLUMN, EYE_ROLE, key)
    tip = tr("Hidden in 3D: click to show it") if hidden else tr("Click to hide it in 3D")
    item.setToolTip(EYE_COLUMN, tip + ". " + tr("Only the view: Verify and Play still check it (Turn off stops that)"))


def add_to_list(panel, setup_item, job):
    """The setup's fixture under the setup's entry (called after the stock
    is added): Fixtures > each vise by its kind (closed: its jaws inside),
    the machine's table; an eye beside each one hides it in 3D."""
    fixture = engine.fixture_of(job)
    if fixture is None:
        return
    name = tr("Fixtures")
    if not fixture.on:
        name = "{}  ({})".format(name, tr("off"))
    item = panel._add_item(setup_item, FIXTURE, job.Name, name)
    item.setToolTip(0, tr("Right click: Edit fixture..., Turn off, Delete"))
    _eye(item, fixture, model.view_key())
    for v, vise in enumerate(fixture.vises):
        child = panel._add_item(item, VISE, vise_key(job, v), tr(model.vise_title(fixture, v)))
        child.setToolTip(0, tr("Right click: Edit vise... (move it, its size). Open it for its jaws"))
        _eye(child, fixture, model.view_key(v))
        for j, jaw in enumerate(vise.jaws):
            leaf = panel._add_item(child, JAW, jaw_key(job, v, j), jaw_text(jaw, j, vise.soft is not None))
            leaf.setToolTip(0, tr("Right click: Edit jaw... (move it, its parallel)"))
            _eye(leaf, fixture, model.view_key(v, j))
        child.setExpanded(False)  # its jaws when the user opens it
    if fixture.table:
        leaf = panel._add_item(item, TABLE, table_key(job), tr("Machine table"))
        leaf.setToolTip(0, tr("Shown and checked while the fixture's window has Machine table ticked"))
        _eye(leaf, fixture, model.TABLE)
    item.setExpanded(True)


def eye_clicked(doc, kind, name, key):
    """A click on the eye of a list entry (kind, name) of the fixture, its
    EYE_ROLE key: the part hidden in 3D or shown again (one undo step).
    False: no eye there."""
    found = entry(doc, kind, name) if key else None
    if found is None:
        return False
    job = found[0]
    return hide(job, key, not model.is_hidden(engine.fixture_of(job), key), (kind, name))


def hide(job, key, hidden, select=None):
    """Hide a part of the fixture in 3D (model.view_key or model.TABLE) or show it again."""
    fixture = engine.fixture_of(job)
    if fixture is None or model.is_hidden(fixture, key) == hidden:
        return False
    step = tr("Hide in 3D") if hidden else tr("Show in 3D")
    if not _change(job, step, lambda: engine.set_fixture(job, fixture.with_hidden(key, hidden))):
        return False
    _select(*(select or (FIXTURE, job.Name)))
    return True


def entry(doc, kind, name):
    """(job, vise index or None, jaw index or None) of a FIXTURE, VISE or JAW
    entry, (job, model.TABLE, None) of the TABLE entry, or None."""
    if doc is None or kind not in (FIXTURE, VISE, JAW, TABLE) or not name:
        return None
    parts = name.split(":")
    job = doc.getObject(parts[0])
    fixture = engine.fixture_of(job) if job is not None else None
    if fixture is None:
        return None
    if kind == TABLE:
        return (job, model.TABLE, None) if fixture.table else None
    try:
        numbers = [int(p) for p in parts[1:]]
    except ValueError:
        return None
    if len(numbers) != {FIXTURE: 0, VISE: 1, JAW: 2}[kind]:
        return None
    if numbers and numbers[0] >= len(fixture.vises):
        return None
    vise = numbers[0] if numbers else None
    jaw = numbers[1] if len(numbers) > 1 else None
    return job, vise, jaw


def menu(job, vise, jaw, parent=None):
    """The menu of a right click on the fixture, a vise or a jaw."""
    result = QtWidgets.QMenu(parent)
    result.setObjectName("AvangardeCamFixtureMenu")
    result.setToolTipsVisible(True)

    def add(text, name, tip, slot):
        action = result.addAction(text)
        action.setObjectName(name)
        action.setToolTip(tip)
        action.triggered.connect(slot)

    if vise == model.TABLE:
        add(tr("Edit fixture..."), "AvangardeCamEditFixture", tr("Untick Machine table there to take the table away"), lambda: ask(job))  # fmt: skip
    elif vise is None:
        add(tr("Edit fixture..."), "AvangardeCamEditFixture", tr("How many vises, across X or Y, the parallels of all the jaws"), lambda: ask(job))  # fmt: skip
        add(tr("Move part..."), "AvangardeCamMovePart", tr("Where the part sticks out along the jaws, or turn it in the vise"), lambda: _move_part(job))  # fmt: skip
        add(tr("Pen stop..."), "AvangardeCamPenStop", tr("Lay the part against a pen at the start of the setup"), lambda: _pen_stop(job))  # fmt: skip
        if engine.fixture_of(job).on:
            add(tr("Turn off"), "AvangardeCamTurnFixtureOff", tr("Keep the fixture, but neither draw it nor check the tool against it"), lambda: turn(job, False))  # fmt: skip
        else:
            add(tr("Turn on"), "AvangardeCamTurnFixtureOn", tr("Draw the fixture and check the tool against it in Verify and Play"), lambda: turn(job, True))  # fmt: skip
        result.addSeparator()
        add(tr("Delete"), "AvangardeCamDeleteFixture", tr("Take the fixture away from the setup"), lambda: delete(job))
    elif jaw is None:
        add(tr("Edit vise..."), "AvangardeCamEditVise", tr("Move this vise along X, Y and Z, change its size"), lambda: edit_vise(job, vise))  # fmt: skip
        count = len(engine.fixture_of(job).vises)
        if count < model.MAX_VISES:
            add(tr("Copy vise"), "AvangardeCamCopyVise", tr("Another vise like this one next to it along the jaws; move it where you want it"), lambda: copy_vise(job, vise))  # fmt: skip
        if count > 1:
            result.addSeparator()
            add(tr("Delete vise"), "AvangardeCamDeleteVise", tr("Take this vise away; the others stay where they are"), lambda: delete_vise(job, vise))  # fmt: skip
    else:
        add(tr("Edit jaw..."), "AvangardeCamEditJaw", tr("Move this jaw along X, Y and Z, change its parallel and the parallel's height"), lambda: edit_jaw(job, vise, jaw))  # fmt: skip
    return result


def _pen_stop(job):
    from avangardecam.ui import pen_stop

    return pen_stop.ask(job)


def _move_part(job):
    from avangardecam.ui import part_place

    return part_place.ask(job)


def view(job, vise, jaw):
    """The details of the fixture, a vise or a jaw."""
    from avangardecam.ui import details

    fixture = engine.fixture_of(job)
    note = tr("Right click on it in the list to change it or turn it off. Verify and Play check the tool against it while it is on (the tool up to its length, without its holder). The eye beside it in the list hides it in 3D, but it is still checked.")  # fmt: skip
    if vise == model.TABLE:
        from avangardecam.ui import machine_table

        result = details.DetailsView(tr("Machine table"), note)
        found = machine_table.machine()
        result.add_row(tr("Machine"), found.name if found is not None else tr("not known"))
        result.add_row(tr("Shown"), tr("no: hidden in 3D") if not model.table_shown(fixture) else tr("yes"))
        row = machine_table.preset_row(job)
        if row is not None:
            result.add_row(*row)
        result.add_button(tr("Edit fixture..."), lambda: ask(job), "AvangardeCamEditFixtureButton")
        return result
    if vise is None:
        result = details.DetailsView(tr("Fixtures"), note)
        result.add_row(tr("Setup"), job.Label)
        result.add_row(tr("Vises"), ", ".join(tr(model.kind_name(v.kind)) for v in fixture.vises))
        result.add_row(tr("Checked"), tr("in Verify and Play") if fixture.on else tr("no: turned off"))
        result.add_row(tr("Machine table"), tr("drawn and checked") if fixture.table else tr("not shown"))
        if any(fixture.moved):
            result.add_row(tr("Moved on the table"), "X {}   Y {}".format(*(details.mm(v) for v in fixture.moved)))
        from avangardecam.ui import part_place

        result.add_row(tr("The part"), part_place.text(fixture))
        result.add_row(tr("Jaws"), tr("across Y") if fixture.along == model.ALONG_Y else tr("across X"))
        for v in range(len(fixture.vises)):
            for j in (model.FIXED, model.MOVING):
                label = tr(model.jaw_name(j))
                if len(fixture.vises) > 1:
                    label = "{}, {}".format(tr(model.vise_name(fixture, v)), label.lower())
                result.add_row(label, grip_text(job, v, j))
        from avangardecam.ui import machine_table

        row = machine_table.preset_row(job)
        if row is not None:
            result.add_row(*row)
        result.add_button(tr("Edit fixture..."), lambda: ask(job), "AvangardeCamEditFixtureButton")
        return result
    v = fixture.vises[vise]
    if jaw is None:
        result = details.DetailsView(tr(model.vise_title(fixture, vise)), note)
        result.add_row(tr("Kind"), tr(model.kind_name(v.kind)))
        result.add_row(tr("Jaws"), "{} × {}".format(details.mm(v.jaw_width_mm), details.mm(v.jaw_height_mm)))
        result.add_row(tr("Moved"), _shift_text(v.shift))
        if job.Stock is not None:
            from avangardecam.engine import freecad_cam as cam

            axis = "X" if fixture.along == model.ALONG_Y else "Y"
            neg, pos = model.overhang(fixture, vise, cam.stock_bounds(job))
            result.add_row(tr("Stock out"), "{}− {}   {}+ {}".format(axis, details.mm(neg), axis, details.mm(pos)))
            if v.kind == model.NC:
                stock = cam.stock_bounds(job)
                bands = engine.section(job, fixture)
                text = details.mm(model.opening(fixture, vise, stock, bands))
                if not model.opens_enough(fixture, vise, stock, bands):
                    text += "  " + tr("more than the vise opens ({})").format(details.mm(model.NC_OPENING_MM))
                result.add_row(tr("Opening"), text)
        soft = soft_text(job, fixture, vise)
        if soft is not None:
            result.add_row(tr("Soft jaws"), soft)
        else:
            for j in (model.FIXED, model.MOVING):
                result.add_row(tr(model.jaw_name(j)), parallel_text(v.jaws[j].parallel))
        result.add_button(tr("Edit vise..."), lambda: edit_vise(job, vise), "AvangardeCamEditViseButton")
        return result
    found = v.jaws[jaw]
    title = "{}, {}".format(tr(model.vise_title(fixture, vise)), tr(model.jaw_name(jaw)).lower())
    result = details.DetailsView(title, note)
    result.add_row(tr("Moved"), _shift_text(found.shift))
    p = found.parallel
    result.add_row(tr("Parallel"), tr("none") if p is None else "{} × {} × {}".format(details.mm(p.thickness_mm), details.mm(p.height_mm), details.mm(p.length_mm)) + (", {} {}".format(tr("in from the jaw"), details.mm(p.in_mm)) if p.in_mm else ""))  # fmt: skip
    result.add_row(tr("Grip"), grip_text(job, vise, jaw))
    result.add_button(tr("Edit jaw..."), lambda: edit_jaw(job, vise, jaw), "AvangardeCamEditJawButton")
    return result
