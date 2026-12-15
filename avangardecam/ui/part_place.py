# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""Others > Move part (user 2026-12-14, docs/machine-plan-pl.md stage 3):
the part in the fixture's vises. Along the jaws it is free: it sticks out
past the outermost jaw at one end as far as asked (kept as asked:
model.fixtures.PartOut), or sits in the middle; Move along the jaws is the
same thing as a distance. Turned in the vise it goes 90°, 180° or 270°
about Z, which turns the setup's zero point with it (Rotate 0-Point): the
program changes, and the window says so. Across the jaws and up it is not
moved: the fixed jaw and the parallel hold it.
"""

import FreeCADGui
from PySide import QtWidgets

from avangardecam import tr
from avangardecam.engine import fixtures as engine
from avangardecam.engine import freecad_cam as cam
from avangardecam.model import fixtures as model
from avangardecam.ui import details
from avangardecam.ui import fixtures as ui_fixtures
from avangardecam.ui import manual, window_fit

MANUAL = (
    "Move part puts the part where it sits in the fixture's vises. Along the jaws it is free: choose the end where "
    "it sticks out past the outermost jaw and how far (minus: its end is inside the jaw), or In the middle; Move "
    "along the jaws gives the same as a distance from the middle. It is kept as asked: when the stock changes "
    "(other allowances, the stock another setup left), the part still sticks out as far. All the vises go along "
    "with the machine's table, the program does not change.\n\nTurn the part in the vise turns it 90°, 180° or 270° "
    "about Z. That turns the setup's zero point with it, as Rotate 0-Point does: the operations are worked out "
    "again and the program changes. Across the jaws and up the part is not moved here: the fixed jaw and the "
    "parallel hold it (Edit jaw changes the parallel)."
)

TURNS = ((0.0, "No turn"), (90.0, "90°"), (180.0, "180°"), (-90.0, "270°"))


def _mm(value):
    return round(value, 4) + 0.0  # no "-0.00"


class PartDialog(QtWidgets.QDialog):
    """made() (a PartOut or None) and degrees() after exec()."""

    def __init__(self, job, fixture, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setObjectName("AvangardeCamPartDialog")
        self.setWindowTitle(tr("Move part"))
        self.job, self.fixture = job, fixture
        self.stock = cam.stock_bounds(job)
        self.axis = "X" if fixture.along == model.ALONG_Y else "Y"
        box = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        box.addLayout(form)
        form.addRow(tr("Setup") + ":", QtWidgets.QLabel(job.Label))
        self.now = QtWidgets.QLabel()
        self.now.setObjectName("AvangardeCamPartNow")
        form.addRow(tr("Sticks out now") + ":", self.now)
        self.side = QtWidgets.QComboBox()
        self.side.setObjectName("AvangardeCamPartSide")
        self.side.addItem(tr("In the middle"), 0)
        self.side.addItem(self.axis + "−", -1)
        self.side.addItem(self.axis + "+", 1)
        self.side.setToolTip(tr("The end of the jaws where the part sticks out past the outermost jaw"))
        form.addRow(tr("The part sticks out at") + ":", self.side)
        self.out = ui_fixtures._length(0.0, -model.MAX_SHIFT_MM, model.MAX_SHIFT_MM, "AvangardeCamPartOut")
        self.out.setToolTip(tr("How far the part sticks out past the outermost jaw there; minus: its end is inside the jaw"))
        form.addRow(tr("By") + ":", self.out)
        self.move = ui_fixtures._length(0.0, -model.MAX_SHIFT_MM, model.MAX_SHIFT_MM, "AvangardeCamPartMove")
        self.move.setToolTip(tr("How far the part is moved along the jaws from the middle; the vises go the other way"))
        form.addRow(tr("Move along {}").format(self.axis) + ":", self.move)
        self.turn = QtWidgets.QComboBox()
        self.turn.setObjectName("AvangardeCamPartTurn")
        for degrees, text in TURNS:
            self.turn.addItem(tr(text), degrees)
        self.turn.setToolTip(tr("Turn the part about Z in the vise, counter-clockwise seen from the tool"))
        form.addRow(tr("Turn the part in the vise") + ":", self.turn)
        self.note = QtWidgets.QLabel()
        self.note.setObjectName("AvangardeCamPartNote")
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        self.message = ui_fixtures._message()
        box.addWidget(self.message)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("Move part"))
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        manual.add_button(buttons, tr("Move part"), tr(MANUAL))
        box.addWidget(buttons)
        self._syncing = False
        out = fixture.part_out
        self._show_now()
        self._set(lambda: (self.side.setCurrentIndex(self.side.findData(0 if out is None else out.side)),
                           self.out.setProperty("rawValue", 0.0 if out is None else out.mm),
                           self.move.setProperty("rawValue", _mm(model.part_move(fixture, self.stock)))))  # fmt: skip
        self.side.currentIndexChanged.connect(lambda *_a: self._side_changed())
        self.out.valueChanged.connect(lambda *_a: self._out_typed())
        self.move.valueChanged.connect(lambda *_a: self._move_typed())
        self.turn.currentIndexChanged.connect(lambda *_a: self._turned())
        self._side_changed(sync=False)
        self._turned()
        self.setMinimumWidth(440)
        window_fit.fit_contents(self)

    def _set(self, fn):
        self._syncing = True
        try:
            fn()
        finally:
            self._syncing = False

    def _show_now(self):
        low, high = (model.part_out_at(self.fixture, self.stock, s) for s in (-1, 1))
        self.now.setText("{}− {}   {}+ {}".format(self.axis, details.mm(low), self.axis, details.mm(high)))

    def _side_changed(self, sync=True):
        side = self.side.currentData()
        self.out.setEnabled(side != 0)
        if not sync or self._syncing:
            return
        if side == 0:
            self._set(lambda: self.move.setProperty("rawValue", 0.0))
        else:  # as the part sits now (the move kept), at the end chosen
            value = model.part_out_at(self.fixture, self.stock, side, -ui_fixtures._value(self.move))
            self._set(lambda: self.out.setProperty("rawValue", _mm(value)))

    def _out_typed(self):
        if self._syncing or self.side.currentData() == 0:
            return
        out = self.made()
        trial = model.Fixture(self.fixture.vises, self.fixture.along, part_out=out)
        self._set(lambda: self.move.setProperty("rawValue", _mm(model.part_move(trial, self.stock))))

    def _move_typed(self):
        if self._syncing:
            return
        out = model.out_for_move(self.fixture, self.stock, ui_fixtures._value(self.move))
        if self.side.currentData() not in (0, out.side) and self.side.currentData() is not None:
            value = model.part_out_at(self.fixture, self.stock, self.side.currentData(), -ui_fixtures._value(self.move))
            out = model.PartOut(self.side.currentData(), round(value, 6))
        self._set(lambda: (self.side.setCurrentIndex(self.side.findData(out.side)), self.out.setProperty("rawValue", _mm(out.mm)),
                           self.out.setEnabled(True)))  # fmt: skip

    def _turned(self):
        if self.degrees():
            self.note.setText(tr("Turning the part turns the setup's zero point with it (as Rotate 0-Point): the operations are worked out again and the program changes. Where it sticks out is taken after the turn."))  # fmt: skip
            self.note.setStyleSheet("color: #b9770e;")
        else:
            self.note.setText(tr("Moving the part along the jaws moves the vises and the table under it; the program does not change."))  # fmt: skip
            self.note.setStyleSheet("")

    def made(self):
        """The PartOut asked for, None: in the middle."""
        side = self.side.currentData()
        if side == 0:
            return None
        return model.PartOut(side, ui_fixtures._value(self.out))

    def degrees(self):
        return float(self.turn.currentData())

    def _accept(self):
        out = self.made()
        try:
            if out is not None:
                out.validate()
        except model.FixtureError as exc:
            self.message.setText(tr(str(exc)))
            return
        self.accept()


def ask(job, out=False, degrees=0.0):
    """Others > Move part (out given, a PartOut or None: no window, for tests)."""
    fixture = engine.fixture_of(job)
    if fixture is None:
        ui_fixtures._warn(tr("{} has no fixture: Others > Fixture first.").format(job.Label))
        return False
    if job.Stock is None:
        ui_fixtures._warn(tr("{} has no stock.").format(job.Label))
        return False
    if out is False:
        dialog = PartDialog(job, fixture)
        if not dialog.exec():
            return False
        out, degrees = dialog.made(), dialog.degrees()
    if not ui_fixtures._change(job, tr("Move part"), lambda: engine.place_part(job, out, degrees)):
        return False
    ui_fixtures._select(ui_fixtures.FIXTURE, job.Name)
    return True


def text(fixture):
    """Where the part sits along the jaws, for the fixture's details."""
    out = fixture.part_out
    if out is None:
        return tr("in the middle")
    axis = "X" if fixture.along == model.ALONG_Y else "Y"
    return tr("sticks out {} at {}").format(details.mm(out.mm), axis + ("−" if out.side < 0 else "+"))
