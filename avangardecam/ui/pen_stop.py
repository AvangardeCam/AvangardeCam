# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Others > Pen stop (user 2026-12-16): the part laid against a pen at the
start of the active setup (model.pen_stop). The window asks the side and
where along it, the tip's height (found: just under the cap the setup
before held in its jaws) and the pen as it is in the machine's tool
table; below it says where the pen stands, what is wrong with it and
what of the fixture it runs into, as the values are changed.

The pen is drawn in 3D where it stands, its way away and up as a line,
in the setup's node like the fixture. In the project list it is an entry
of its setup (Pen stop T99 at X+), with an eye that hides it in 3D and a
menu: Edit pen stop..., Delete. Verify says the same in its report.
The program has it at the start of the setup (post/heidenhain.py).
"""

import html

import FreeCADGui
from PySide import QtWidgets

from avangardecam import tr
from avangardecam.engine import ProjectError
from avangardecam.engine import pen_stop as engine
from avangardecam.model import pen_stop as model
from avangardecam.ui import manual, window_fit

PEN = "pen stop"  # kind of its entry in the project list
EYE_COLUMN = 1
_NODE_NAME = "AvangardeCamPenStop"
COLOR = (0.55, 0.57, 0.6)
WAY_COLOR = (0.9, 0.5, 0.0)
_hidden = set()  # (document name, Job name) of pens hidden in 3D (not saved)

MANUAL = (
    "Pen stop lays the part against a pen at the start of the active setup, for a part made in two setups: "
    "the top first, then turned over and the bottom cut off. The program calls the pen (a precise cylinder in "
    "a tool holder, without the spindle), takes it down beside where the part's wall will be and stops (M0). "
    "Lay the part in the vise, push it against the pen and press Start: the pen goes away sideways, only then "
    "up, and the setup is machined.\n\nThe pen touches the wall finished in the setup before, not the raw cap "
    "that setup held in its jaws: its wide tip goes in under the cap, its narrow shank passes it. Found: the tip "
    "just under the cap. Choose the side and where along the wall (from its middle); the pen as it is in the "
    "machine's tool table. The window says what is wrong: material sticking out at the tip, the shank too near "
    "the cap, too little of the tip on the finished wall, the fixture in its way."
)


def _machine():
    from avangardecam.ui import machine_table

    return machine_table.machine()


def problems(job, stop=None):
    """(placement, problems for the user, names of what it runs into)."""
    stop = stop if stop is not None else engine.stop_of(job)
    found = engine.placement(job, stop)
    if found is None:
        return None, [tr("The part has no wall at {} for the pen.").format(stop.side)], []
    hit = engine.crashes(job, _machine(), stop) or []
    return found, [tr(p) for p in found.problems], hit


def summary_html(job, stop=None):
    stop = stop if stop is not None else engine.stop_of(job)
    found, wrong, hit = problems(job, stop)
    parts = [html.escape(tr(model.describe(stop, found)))]
    if found is not None and stop.tip_z_mm is None and not found.problems:
        parts.append(html.escape(tr("Then it goes {:g} mm away sideways and up.").format(stop.away_mm)))
    for text in wrong:
        parts.append('<span style="color:#b9770e">{}</span>'.format(html.escape(text)))
    for name in hit:
        parts.append('<span style="color:#c0392b">{}</span>'.format(html.escape(tr("The pen runs into: {}").format(tr(name)))))
    return "<br>".join(parts)


def verify_html(job):
    """The report's part on the setup's pen stop, "" without one."""
    stop = engine.stop_of(job)
    if stop is None:
        return ""
    try:
        text = summary_html(job, stop)
    except ProjectError as exc:
        text = html.escape(str(exc))
    return "<h3>{}</h3><p>{}</p>".format(html.escape(tr("Pen stop")), text)


class PenDialog(QtWidgets.QDialog):
    """made() after exec()."""

    def __init__(self, job, stop, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        from avangardecam.ui import fixtures as ui_fixtures

        self.setObjectName("AvangardeCamPenDialog")
        self.setWindowTitle(tr("Pen stop"))
        self.job = job
        stop = stop or model.PenStop()
        box = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        box.addLayout(form)
        form.addRow(tr("Setup") + ":", QtWidgets.QLabel(job.Label))
        self.side = QtWidgets.QComboBox()
        self.side.setObjectName("AvangardeCamPenSide")
        for side in model.SIDES:
            self.side.addItem(side.replace("-", "−"), side)
        self.side.setCurrentIndex(self.side.findData(stop.side))
        self.side.setToolTip(tr("The part's side the pen touches"))
        form.addRow(tr("The pen at") + ":", self.side)
        self.along = ui_fixtures._length(stop.along_mm, -model.MAX_MM, model.MAX_MM, "AvangardeCamPenAlong")
        self.along.setToolTip(tr("Where along the wall, from its middle"))
        form.addRow(tr("Along the wall") + ":", self.along)
        self.height = QtWidgets.QComboBox()
        self.height.setObjectName("AvangardeCamPenHeight")
        self.height.addItem(tr("Just under the cap (found)"), True)
        self.height.addItem(tr("The tip at Z"), False)
        self.height.setCurrentIndex(0 if stop.tip_z_mm is None else 1)
        form.addRow(tr("Height") + ":", self.height)
        found = engine.placement(job, model.PenStop(side=stop.side))
        z = stop.tip_z_mm if stop.tip_z_mm is not None else (found.tip_z if found is not None else 0.0)
        self.tip = ui_fixtures._length(z, -model.MAX_MM, model.MAX_MM, "AvangardeCamPenTipZ")
        self.tip.setToolTip(tr("The tip's bottom, in the setup's coordinates"))
        form.addRow(tr("The tip at Z") + ":", self.tip)
        self.away = ui_fixtures._length(stop.away_mm, 0.1, model.MAX_MM, "AvangardeCamPenAway")
        self.away.setToolTip(tr("How far it goes sideways past its tip's radius before it goes up"))
        form.addRow(tr("Away before up") + ":", self.away)
        pen = stop.pen
        self.number = QtWidgets.QSpinBox()
        self.number.setObjectName("AvangardeCamPenNumber")
        self.number.setRange(1, 32767)
        self.number.setValue(pen.number)
        form.addRow(tr("Pen, tool number") + ":", self.number)
        self.tip_d = ui_fixtures._length(pen.tip_diameter_mm, 0.1, model.MAX_MM, "AvangardeCamPenTipDiameter")
        form.addRow(tr("Tip diameter") + ":", self.tip_d)
        self.tip_l = ui_fixtures._length(pen.tip_length_mm, 0.1, model.MAX_MM, "AvangardeCamPenTipLength")
        form.addRow(tr("Tip length") + ":", self.tip_l)
        self.shank_d = ui_fixtures._length(pen.shank_diameter_mm, 0.1, model.MAX_MM, "AvangardeCamPenShankDiameter")
        form.addRow(tr("Shank diameter") + ":", self.shank_d)
        self.result = QtWidgets.QLabel()
        self.result.setObjectName("AvangardeCamPenResult")
        self.result.setWordWrap(True)
        box.addWidget(self.result)
        self.message = ui_fixtures._message()
        box.addWidget(self.message)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("Pen stop"))
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        manual.add_button(buttons, tr("Pen stop"), tr(MANUAL))
        box.addWidget(buttons)
        for field in (self.along, self.tip, self.away, self.tip_d, self.tip_l, self.shank_d):
            field.valueChanged.connect(lambda *_a: self._changed())
        for combo in (self.side, self.height):
            combo.currentIndexChanged.connect(lambda *_a: self._changed())
        self.number.valueChanged.connect(lambda *_a: self._changed())
        self._changed()
        self.setMinimumWidth(480)
        window_fit.fit_contents(self)

    def made(self):
        from avangardecam.ui import fixtures as ui_fixtures

        v = ui_fixtures._value
        pen = model.Pen(self.number.value(), v(self.tip_d), v(self.tip_l), v(self.shank_d))
        tip = None if self.height.currentData() else v(self.tip)
        return model.PenStop(self.side.currentData(), v(self.along), tip, v(self.away), pen=pen)

    def _changed(self):
        self.tip.setEnabled(not self.height.currentData())
        stop = self.made()
        try:
            stop.validate()
        except model.PenError as exc:
            self.message.setText(tr(str(exc)))
            self.result.setText("")
            return
        self.message.setText("")
        self.result.setText(summary_html(self.job, stop))

    def _accept(self):
        try:
            self.made().validate()
        except model.PenError as exc:
            self.message.setText(tr(str(exc)))
            return
        self.accept()


def _change(job, step, fn):
    from avangardecam.ui import fixtures as ui_fixtures

    return ui_fixtures._change(job, step, fn)


def _select(job):
    from avangardecam import handlers

    handlers._select(PEN, job.Name)


def ask(job, stop=False):
    """Others > Pen stop: the window (a stop given: none, for tests), then the
    pen stop set on the setup."""
    if job.Stock is None:
        QtWidgets.QMessageBox.warning(FreeCADGui.getMainWindow(), tr("Pen stop"), tr("{} has no stock.").format(job.Label))
        return False
    old = engine.stop_of(job)
    if stop is False:
        dialog = PenDialog(job, old)
        if not dialog.exec():
            return False
        stop = dialog.made()
    step = tr("Pen stop") if old is None else tr("Change pen stop")
    if not _change(job, step, lambda: engine.set_stop(job, stop)):
        return False
    _select(job)
    return True


def delete(job):
    if not _change(job, tr("Delete pen stop"), lambda: engine.set_stop(job, None)):
        return False
    from avangardecam import handlers

    handlers._select("setup", job.Name)
    return True


# -- 3D ----------------------------------------------------------------------------


def hidden(job):
    return (job.Document.Name, job.Name) in _hidden


def set_hidden(job, hide):
    from avangardecam.ui import scene

    key = (job.Document.Name, job.Name)
    if hide != (key in _hidden):
        _hidden.symmetric_difference_update({key})
        scene.apply(job.Document)


def draw(job, on):
    """Draw the setup's pen where it stands (on) or take it away, in the
    setup's node (ui.scene draws it on the zero point, like the stock)."""
    vo = getattr(job, "ViewObject", None)
    if vo is None:
        return
    root = vo.RootNode
    for i in reversed(range(root.getNumChildren())):
        if root.getChild(i).getName() == _NODE_NAME:
            root.removeChild(i)
    stop = engine.stop_of(job)
    if not on or stop is None or hidden(job):
        return
    try:
        found = engine.placement(job, stop)
    except Exception:  # drawn as far as it can be: the window and Verify say what is wrong
        return
    if found is None:
        return
    from pivy import coin

    pen = stop.pen
    node = coin.SoSeparator()
    node.setName(_NODE_NAME)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    node.addChild(pick)
    node.addChild(_cylinder(coin, found.x, found.y, found.tip_z, pen.tip_length_mm, pen.tip_radius, COLOR))
    node.addChild(_cylinder(coin, found.x, found.y, found.tip_z + pen.tip_length_mm, pen.shank_length_mm, pen.shank_radius, COLOR))  # fmt: skip
    way = coin.SoSeparator()
    style = coin.SoDrawStyle()
    style.lineWidth = 2.0
    style.linePattern = 0xF0F0
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    color = coin.SoBaseColor()
    color.rgb.setValue(*WAY_COLOR)
    points = [found.away + (found.tip_z,), found.away + (found.safe_z,)]
    points.insert(0, (found.x, found.y, found.tip_z))
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), points)
    line = coin.SoLineSet()
    line.numVertices.setValue(len(points))
    for child in (style, light, color, coords, line):
        way.addChild(child)
    node.addChild(way)
    root.addChild(node)


def _cylinder(coin, x, y, z, length, radius, color):
    sep = coin.SoSeparator()
    at = coin.SoTransform()
    at.translation.setValue(x, y, z + length / 2.0)
    at.rotation.setValue(coin.SbVec3f(1, 0, 0), 1.5707963267948966)  # Coin's cylinder stands along Y
    sep.addChild(at)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*color)
    sep.addChild(material)
    cylinder = coin.SoCylinder()
    cylinder.radius = radius
    cylinder.height = length
    sep.addChild(cylinder)
    return sep


# -- the project list ----------------------------------------------------------------


def title(job, stop):
    return tr("Pen stop T{} at {}").format(stop.pen.number, stop.side.replace("-", "−"))


def add_to_list(panel, setup_item, job):
    """The setup's pen stop under the setup's entry, with its eye."""
    from avangardecam.ui import icons

    stop = engine.stop_of(job)
    if stop is None:
        return
    item = panel._add_item(setup_item, PEN, job.Name, title(job, stop))
    item.setIcon(0, icons.get("Draft_Point"))
    item.setToolTip(0, tr("Right click: Edit pen stop..., Delete"))
    is_hidden = hidden(job)
    item.setIcon(EYE_COLUMN, icons.get("AvangardeCam_EyeHidden" if is_hidden else "AvangardeCam_Eye"))
    item.setToolTip(EYE_COLUMN, tr("Hidden in 3D: click to show it") if is_hidden else tr("Click to hide it in 3D"))


def job_of(doc, kind, name):
    if doc is None or kind != PEN or not name:
        return None
    job = doc.getObject(name)
    return job if job is not None and engine.stop_of(job) is not None else None


def eye_clicked(doc, kind, name):
    job = job_of(doc, kind, name)
    if job is None:
        return False
    set_hidden(job, not hidden(job))
    _select(job)
    return True


def menu(job, parent=None):
    result = QtWidgets.QMenu(parent)
    result.setObjectName("AvangardeCamPenMenu")
    result.setToolTipsVisible(True)
    edit = result.addAction(tr("Edit pen stop..."))
    edit.setObjectName("AvangardeCamEditPen")
    edit.setToolTip(tr("Its side, height and the pen"))
    edit.triggered.connect(lambda: ask(job))
    result.addSeparator()
    gone = result.addAction(tr("Delete"))
    gone.setObjectName("AvangardeCamDeletePen")
    gone.setToolTip(tr("No pen stop: the program starts the setup with its first operation"))
    gone.triggered.connect(lambda: delete(job))
    return result


def view(job):
    from avangardecam.ui import details

    stop = engine.stop_of(job)
    result = details.DetailsView(
        title(job, stop),
        tr("At the start of the setup the pen comes down, the program stops (M0): lay the part against the pen and press Start. The pen goes away sideways, then up."),  # fmt: skip
    )
    try:
        found, wrong, hit = problems(job, stop)
    except ProjectError as exc:
        found, wrong, hit = None, [str(exc)], []
    pen = stop.pen
    result.add_row(tr("Pen"), "T{}  Ø{} × {}, {} Ø{}".format(pen.number, details.mm(pen.tip_diameter_mm), details.mm(pen.tip_length_mm), tr("shank"), details.mm(pen.shank_diameter_mm)))  # fmt: skip
    if found is not None:
        result.add_row(tr("Stands at"), "X {}   Y {}".format(details.mm(found.x), details.mm(found.y)))
        result.add_row(tr("The tip at"), "Z {}{}".format(details.mm(found.tip_z), "  " + tr("(just under the cap)") if found.auto else ""))
        result.add_row(tr("On the finished wall"), details.mm(found.contact_mm))
        result.add_row(tr("Away before up"), details.mm(stop.away_mm))
    result.add_row(tr("Wrong"), "; ".join(wrong) if wrong else tr("nothing"))
    result.add_row(tr("Runs into"), ", ".join(tr(n) for n in hit) if hit else tr("nothing (with the fixture turned on)"))
    result.add_button(tr("Edit pen stop..."), lambda: ask(job), "AvangardeCamEditPenButton")
    return result
