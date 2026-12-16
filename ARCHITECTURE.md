# AvangardeCam: architecture

A short map of the code. The full log of design decisions, details and FreeCAD pitfalls
(Polish) is in [docs/notes-pl.md](docs/notes-pl.md); AI assistants read it well.

## Goal

FreeCAD computes well but is hard to read. AvangardeCam is a **layer and a translator**: the
user works in a clear interface, and the program turns their decisions into FreeCAD objects
(Job, CAM operations, tool controllers). FreeCAD's own code is not touched; the module is
plain Python that works in the `Mod` folder of any FreeCAD 1.1.x.

## Three layers, dependencies only downwards

```
 ui/      windows, ribbon, project list, 3D view     (PySide, FreeCADGui)
   │
   ▼
 engine/  translator: model → FreeCAD CAM objects    (the only place that knows the CAM API)
   │
   ▼
 model/   the project and its operations             (plain Python: no FreeCAD, no Qt)

 post/    postprocessors: model/nc.py → text for one control (depends on model/ only)
```

- **model/** says *what* is to be done: stock, tools, zero point, operations and their
  parameters, machine moves, cycle time, collisions. It does not import FreeCAD, so it is
  tested with plain `python3` and FreeCAD API changes cannot break it.
- **engine/** says *how*: `freecad_cam.py` creates and updates FreeCAD CAM objects,
  `geometry.py` works on the part (flat faces, normals, zero point, sketches from faces),
  one module per operation (`contour`, `drilling`, `thread_milling`, `adaptive`, ...).
  When FreeCAD changes its API, only this layer changes.
- **ui/** shows the model and collects decisions. It never calls the CAM API directly.
- **post/** turns the control-neutral NC program (`model/nc.py`, built by the engine from the
  toolpaths) into text for one control. `post/heidenhain.py` writes Heidenhain TNC plain
  language (`.H`), checked byte for byte against real shop programs (`tests/test_post.py`).

## Rules

- **Every function in its own modules.** A new function gets `engine/<name>.py`,
  `ui/<name>.py`, `tests/test_<name>.py` and `tests_gui/test_<name>.py`; `actions.py` and
  `handlers.py` only get an entry and a thin function that delegates to it. Shared code
  (`geometry`, `freecad_cam`, `picking`, `scene`) may be called but is not reshaped for a new
  function; a function that needs something different keeps its own version. Changing
  shared code means running all tests. (A change to measuring must never break drilling.)
- **Units:** the model holds only mm, mm/min and rpm, with the unit in the field name
  (`depth_mm`, `feed_mm_min`, `spindle_rpm`). Conversions happen only in the engine, at the
  border with FreeCAD. The model validates ranges before anything reaches FreeCAD.
- **Geometry references** are `GeometryRef(object, ["Face12", "Edge3"])`, OCCT names.
- **Saved in the file:** each operation's model (JSON) is stored next to the FreeCAD CAM object
  it made, so a double click opens AvangardeCam's window. The `.FCStd` still opens in plain
  FreeCAD as an ordinary Job.
- **Texts** in the code are English and go through `avangardecam.tr` (Qt translations).

## Setups and the zero point

FreeCAD always cuts along Z from the Job's origin, so **a project is a list of setups and a
setup is one FreeCAD CAM Job**, each with its own zero point, stock, tools and operations.
The zero point is a placement in the part's coordinates (`freecad_cam.zero(job)`); FreeCAD
works on clones of the model moved by its inverse. Snap-0-Point puts Z0 on a picked face,
Rotate 0-Point turns it around Z, Next setup starts a setup from the stock the previous one
leaves. Custom stock (`engine/custom_stock.py`) makes any setup start from a model of the blank
in a file, by default moved so that the middle of its box is on the middle of the model's box
(on the setup's axes; moved, never turned; a blank the file draws around the model already
stays there; a right click on the stock moves it along the axes). The stock with allowances is
built around the models' exact box (`engine/exact_box.py` replaces FreeCAD's
`Path.Main.Stock.shapeBoundBox`: in the GUI FreeCAD takes a shape's box from the triangles
drawn, which lie inside large arcs). The 3D view shows the part as it lies in the **active setup** (a `SoTransform` on top
of the scene), so FreeCAD's NaviCube and the Top/Front views are the machine's views.

### Zero points of operations (experimental)

What a version shows is set in `avangardecam/edition.py`: `FIVE_AXES = False` on `main`
(Move 0-Point shifts only, the export window offers only machines that do not tilt), `True`
on `experimental`. The code below is the same on both branches.

A setup has a **default zero point** (the machine's preset) and an **active** one, which Move
0-Point moves away from it (onto a wall, into the middle of a circle, by a typed shift; with 5
axes it turns). **Each operation counts from the zero point it was made on and keeps it.**
FreeCAD computes a Job on one zero point, so `engine/op_zero.py` works on one at a time: the operations of another
zero point are *parked* (their zero point in `AvangardeZero`, their path kept; a guard on
FreeCAD's `ObjectOp.execute` keeps FreeCAD from computing them on the wrong zero point) and
come alive when their zero point is made the active one (`activate`: Make 0-Point active,
Reset 0-Point, or editing them). A setup whose zero point was never moved away has none of
this and works as before. Snap-0-Point and Rotate 0-Point move the setup itself (its default
zero point with what counts from it) and start from the default.

Select circle in the Move 0-Point window is its own module (`model/engine/ui circle_zero.py`):
a round edge stands for the wall of the hole or pin it bounds (the coaxial cylinder faces of
its radius that meet), and the zero point goes to the wall's mouth: the end beyond which a
tool a little thinner than the circle meets nothing of the part (a Boolean common), of two
such ends the one with less of the part around its way out (within twice the radius of the
axis), when alike within the circle's diameter the one clicked. "Z out of the model" turns Z
that way. With no free end the material just around the circle decides.

The **stock has a zero point of its own**: the one its block is a box on (the default zero
point it was made on; kept in `AvangardeStockZero`, the block in `AvangardeBlock`). On another
zero point FreeCAD's stock is the box around that block: the same block a quarter turn away, a
larger box at an odd angle, where the 3D view draws the block itself (`ui/op_zero.show_block`).
A stock typed on another zero point is the block on the default one, counted from where it was
typed (`op_zero.stock_changed`); at an odd angle the stock's windows work along the stock's own
axes and say so (`op_zero.stock_edit`, `set_stock`).

For the NC program `op_zero.setup_program` visits each zero point, reads its operations there
and comes back (a dropped transaction: no undo step). `freecad_cam.nc_program` gives each
operation its zero point from the preset (`Operation.zero`: origin and axes) and its moves
counted from it: a postprocessor shifts and tilts there, and Play, Verify, the cycle time and
the stock a setup leaves run it from there (`model/tilted.py`): the machine's moves are worked
out on the operation's own zero point (`model/machine.py`: the tool high on the preset before
the zero point is shifted; a machine that turns its head starts every operation anew), then
turned into the preset's coordinates, where the stock and the part are, with the tool axis of
that zero point. `post/machines.py` says which machine's program is run: the one chosen for
the export, or one that tilts when an operation is on a turned zero point.

### Cutting data of an operation

The spindle speed and feeds come from the tool (the tool controller, shared by the operations
with that tool); an operation may keep its own (`engine/cutting_data.py`: `AvangardeSpindle`,
`AvangardeFeedXY`, `AvangardeFeedZ`, 0 = the tool's). The paths are made with the tool's
values; `freecad_cam.nc_operation` puts the own ones on the NC operation
(`model/cutting_data.py`: the tool, the moves' feeds, a drilling cycle's Q206/Q253), so the
program, Simulate, Verify and the cycle time all run with them. The same tool with another
spindle speed is a tool call (`post/heidenhain._calls`, `model/machine.py`). The fields are in
`ui/cutting_data.py`, under the tool of `ui/tool_choice.ToolChooser`; the handlers keep them on
OK (`handlers._keep_cutting_data`), Change tool drops them.

### Editing the tool library

`model/tool_editing.py` has the fields of each tool type (named with the letters of FreeCAD's
drawings, `Mod/CAM/Tools/Shape/*.svg`), the checks before a tool is saved and the changes of
the list (ids kept: a project knows its tools by them). `engine/tool_library_file.py` writes to
the user's copy of the shipped library (`<user data>/AvangardeCam/tools.json`, made on the first
change; the `ToolLibraryFile` parameter points there) and makes a project's tools again from
an edited one (`freecad_cam.replace_tool`). The window is `ui/tool_editor.py`, opened from
`ui/tool_library.py`.

### Fixtures (experimental)

Others > Fixture gives the active setup one vise or more (up to 8) in a row (`model/engine/ui
fixtures.py`), across Y or X, of two kinds: a simplified compact NC vise 125 (the default: one body
398 long under both jaws, the parallels 100 mm over the table, the jaws 139.5, opening up to 310;
the vise's details say when the stock is wider) or the schematic vise of the synthetic examples
(bed, two rails, a body behind each jaw, jaws 125 × 40). The parallels are 125 long from a
standard set of 24, or of any size. The fixture is saved as text on the setup's Job (`AvangardeFixture`), so it has no document
objects of its own, goes with the setup and is undone with it. It is laid out anew around the stock
as it is (`model.fixtures.blocks`: the jaws at the stock's sides, the stock on the vise's highest
parallel, two vises holding a long stock near its ends), so other allowances or a moved zero point
keep it at the stock. `ui/fixtures.draw` draws it in the setup's node (unpickable boxes); the project
list shows Fixtures > each vise by its kind (closed: Fixed jaw, Moving jaw inside), Machine table
under the setup, and a right click edits the fixture, one vise (moved, its size) or one jaw (moved
with its body and parallel, its parallel). An eye in the list's second column hides a part, a vise,
a jaw, the table or all of it in 3D (`Fixture.hidden`, saved with it, one undo step); it is still
checked. Entries the user opened or closed stay so when the list is made anew. Each vise is an object of its own:
Copy vise puts one like it next to it, Delete vise takes it away, and a change of the number in the
Fixture window keeps moved vises where they stand (`model.fixtures.copied`, `without`, `resized`
through `places`/`at_places`). The machine's table stands under the fixture as first laid out
(`unmoved`), so a vise moved alone goes on the table; Edit vise > Move the part with the vise turns
that vise's X/Y move into a move of the part with it (`Fixture.moved`, `with_part_moved`): the other
vises stay on the table, the table (`engine.machine_table.top`) and the preset move the other way.
The moving jaw has the fixed jaw's parallel (`Vise.own_parallel` false, kept in `__post_init__`)
until Custom parallel is ticked. Soft jaws cut to the part (`model/engine soft_jaws.py`, `Vise.soft`) hold a part
clamped at an angle (the setup's zero point on the slanted face): two blocks a gap apart in place of
the parallels, the part cut out of them in cells of 0.5 mm up and 1 mm along the jaws (`mesh_bands`:
a V along the jaws for a bar turned about them, a pocket of the outline in the jaws' faces for a
plate turned the other way), from the stock the setup starts from (`engine.soft_jaws.material`:
`engine.next_setup.start_mesh`, or the stock's block turned with the zero point, `engine.op_zero.block_seen`;
cached), the steel jaws behind them; the vise still lays itself out around the stock.
Others > Move part (`ui/part_place.py`, `engine.fixtures.place_part`, `model.fixtures.PartOut`) puts the part
along the jaws: it sticks out past the outermost jaw at one end as far as asked, kept as asked
(`part_offset` moves all the vises and the table with them when the stock changes), or sits in the
middle; Edit vise, Copy vise and the Fixture window keep the part where it sits (`repinned` in
`engine.fixtures.set_fixture`). Turned 90°/180°/270° in the vise it turns the setup's zero point
(`cam.rotate_zero`): the program changes.
Others > Pen stop (`model/engine/ui pen_stop.py`) lays the part against a pen at the start of a setup
(`model.nc.Setup.pen`, written by `post/heidenhain.py` before the setup's operations: the pen called
without the spindle, down, M0, away sideways, up; the Soraluce post refuses it). The pen touches the
wall finished in the setup before, under the raw cap: the setup's material (`engine.soft_jaws.material`)
and its finished part (the Job's clones) as their reach outward in 0.5 mm bands in the pen's width
(`model.soft_jaws.mesh_bands`), the tip's height found under the cap (`model.pen_stop.place`), the
wall exact from the part's shape; its way checked against the fixture (`model.fixture_crashes.into`).
It counts from the zero point active when the program is made (`nc.PenStop.zero`, a datum shift like an
operation's). Play has it first as its own entry (`model.playback` `OperationSpan.pen`, standing at its
M0 for 30 s, `cycle_time.PEN_STOP_S`, which the cycle time counts too), drawn as the pen (`model.pen_stop.tool`), checked against the fixture, cutting nothing
(`model.playback_stock`).
The fixture can be turned off (kept, neither drawn nor checked) and the machine's table turned on
under it (off at first). While the fixture is on, Verify and Play check the tool against its boxes
and the table's (`model/engine/ui fixture_crashes.py`): every move, rapid or cutting, with the
simulation's own tool (`model.verify.stock_tool` and `model.crashes.shank_tool`) taken as cylinders
one above the other, each piece of its profile as wide as at its top (a rounded or pointed piece in
four), swept along the move (arcs as chords within 0.01 mm) and into a box by more than 0.01 mm; the
holder is not checked. Geometry only, no material: a move whose box misses an obstacle's is not
looked at further (200 000 moves against 12 boxes: 0.16 s). Verify checks all the moves in its own
thread and reports the first move of each operation into each part; Play checks the moves as it
plays them (`PlayChecker`), like the material it cuts, shows them as its other crashes (time bar,
blocks, crash button) and draws the vises as edges. Only for a tool along Z.
Under the fixture the machine's table is drawn (`model/engine/ui machine_table.py`, stage 1 of the
plan below): the machine is the one of the postprocessor chosen last, known by its table (size,
T-slots) and one datum, the middle of the table's top in the machine's zero (REF), measured once on
the machine. For now the table's top is laid under the vises' beds and its middle under the
fixture; the fixture's details show the preset that follows (the setup's zero in REF). Only the
Bridgeport V1000's table is known.
The next step is a machine module (a reference point, the table, fixtures placed on it, the part
clamped in them, the preset worked out from that chain, collisions in the machine's axes), kept apart
from programming the paths: see [docs/machine-plan-pl.md](docs/machine-plan-pl.md) (Polish).

## Simulation and checking

- `stocklab/`: material removal on a tri-dexel grid (numpy, no FreeCAD), used by **Play**
  (separate window, stock removed live, program line by line), **Verify** (stock against the
  model) and the stock of a next setup. The tool axis is along X, Y or Z of the stock
  (`cut.py`, `sweep.py`), or, experimental, along any direction (`oblique.py`: the tool as
  cones, what a cone takes off a ray worked out exactly; the same cut as `cut.py` makes where
  both can).
- `model/crashes.py`: rapid moves into material, holder and neck collisions.
- `model/engine/ui edge_breaks.py`: deburring in Verify. The part's convex sharp edges (two faces
  of a solid, normals 30° or more apart) are checked with Verify's exact depths at points 0.5 mm
  along them, a break measured as the 45° chamfer that takes as much off the edge (0.2 x 45°: 0.20,
  a contour rounded R0.2 at a corner: 0.12): broken from 0.04 mm, sharp where a tool cut a face of it (0.05 mm outside
  the face swept) without breaking it, not reported where no tool came. A sharp edge that a later
  setup breaks is reported as such (the same edge by its name). Points too deep within 0.35 mm of a
  broken edge, no deeper than it was cut, are its break, not too deep; an edge broken more than
  0.35 mm anywhere is left to the check for too deep (a greater chamfer is mostly drawn on the model).
  The depths are exact, not of the stock's grid: Rough finds the same as Fine. The report lists the sharp edges (deburr by hand)
  and the broken ones; the stock left shows them green, and yellow those to deburr by hand
  (the report marks these yellow too).
- `model/cycle_time.py`: cycle time from the machine's dynamics.

## Kiosk and expert mode

AvangardeCam is a FreeCAD workbench. Activated, it hides FreeCAD's menus, toolbars and panels
and shows its own layout; `File → FreeCAD (expert mode)` gives the full FreeCAD back.

## Folders

```
Init.py, InitGui.py   registration in FreeCAD
package.xml           add-on metadata
Resources/            icons, pictures of the operation windows, tool library (tools.json)
avangardecam/
  __init__.py         paths, parameters, tr()
  workbench.py        the workbench (kiosk on/off)
  profile.py          profile settings (start workbench, selection colours)
  actions.py          catalogue of functions: tabs, groups, buttons, File menu
  handlers.py         what the buttons do (thin, delegates to ui/ and engine/)
  model/              plain Python description of the project
  engine/             translator to FreeCAD CAM, part geometry, one module per operation
  ui/                 ribbon, project list and details, 3D view, operation windows, Play
  post/               postprocessors
  stocklab/           material removal simulation
  tests/              engine and model tests (FreeCADCmd: tests/run.py)
tests_gui/            GUI tests in a real FreeCAD window, models/demo_bridge.step
docs/notes-pl.md      full design notes (Polish)
```

## Adding a postprocessor

One postprocessor for each machine, each in its own file, listed in `post/machines.py` (the
export window offers them as file types): `post/heidenhain.py` for the Bridgeport V1000 (3
axes; a shifted zero point as `CYCL DEF 7`, a turned one refused) and, experimental,
`post/soraluce.py` for a machine that turns its head (`CYCL DEF 7`, `PLANE SPATIAL`, the
machine's head cycle and the labels RESET, FREE, HEAD0 around every operation).

Copy the shape of `post/heidenhain.py`: a `write(program, machine) -> str` that walks the
`Program` of `model/nc.py` (its `Setup`s, their `Operation`s with a `Tool`, the `Move`s and
`DrillCycle`s) and formats them for your control, plus `EXTENSION` and `ENCODING`. Pin it down with golden tests
in `tests/test_post.py` style: a small program in, the exact text of a trusted program out.
Then check it on the machine (simulation, dry run) before it cuts.
