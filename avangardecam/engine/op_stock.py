# SPDX-License-Identifier: LGPL-2.1-or-later
# AvangardeCam - a clear CAD/CAM interface that drives FreeCAD.
"""The stock before an operation (user, 2026-12-12): what the setup's
stock is when the operations before it in the setup have run, as a stock
model (stocklab.Stock) in the setup's coordinates.

Adaptive clears what there is of it (engine.adaptive.pieces), always: on
a box stock too, once an operation before it has cut (a Facing, a
helix milling), and on the stock another setup left (engine.next_setup) with
what the setup's own operations took from it (a Facing taking the
allowance off a hole the setup before cleared: no Adaptive in its air). A
drilling takes its holes from it (its cycle, as Verify drills them); an
operation that got no path takes nothing.

The states follow each other: the stock before operation n is the one
before n-1 cut by n-1 (model.crashes.simulate, as Verify and the stock a
setup leaves cut it). Each has a key: the start (the stock's bounds, the
material it starts from, the accuracy) and the moves and tools of the
operations before it, so a state is used again as long as nothing before
it changed (a change of operation 5 keeps the states before 1 to 5) and
worked out again once something did. They are kept in memory only
(user, 2026-12-12: nothing written to disk at each change; the project
file stays small): at most MEMORY_MB of them for all open documents, the
ones used longest ago dropped first, all of a document when it closes.
After the file is opened again they are worked out at first need
(seconds: 3.9 s for a 998 x 153 x 25 plate's setup, cells of 1 mm).

An Adaptive links the operations before it (LINK_PROPERTY, a property
hidden in the editor; a hidden link would not count in FreeCAD 26.3's
recompute), so FreeCAD computes it again after any of them changed, in
one recompute and in their order (user: computed again by itself).
The links follow the setup's operations: added, removed, moved, switched
on or off (relink, from a document observer: install).

Only for a setup with one zero point (engine.op_zero.one_zero): with
operations counting from other zero points, the stock before is the
setup's start as before (next_setup.material).
"""

import collections
import datetime
import hashlib

from avangardecam.engine import ProjectError
from avangardecam.engine import freecad_cam as cam
from avangardecam.model import nc

LINK_PROPERTY = "AvangardeStockBefore"

# the most memory the states kept take, for all documents (a state of a
# plate 998 x 153 x 25: 3 to 4 MB, whatever the shape of the stock about
# as much: next_setup.cells)
MEMORY_MB = 256
# states kept: {(document Uid, setup Name, key): Stock}, the last used last
_KEPT = collections.OrderedDict()


def before(op):
    """The stock model before op (stocklab.Stock, the setup's coordinates),
    or None when the Job's stock box is the material (a box stock and
    nothing cut before op)."""
    from avangardecam.engine import next_setup, op_zero

    job = cam.setup_of(op)
    if job is None:
        return None
    if not op_zero.one_zero(job):
        return next_setup.material(job)
    earlier = _earlier(job, op)
    if not earlier:
        return next_setup.material(job)
    try:
        stock = cam.stock_bounds(job)
    except Exception:
        return next_setup.material(job)
    if stock is None:
        return None
    start = next_setup.start_mesh(job)
    resolution = next_setup.cells(job, stock, start)
    try:
        nc_ops = [cam.nc_operation(o) for o in earlier]
    except Exception:
        nc_ops = None  # an operation before without a path: as before
    if nc_ops is None:
        return next_setup.material(job)
    # one that got no path (only up to the safe height) cuts nothing: verify.plan refuses it
    nc_ops = [o for o in nc_ops if o is not None and (o.cycle is not None or any(m.kind != nc.RAPID for m in o.moves))]
    if not nc_ops:
        return next_setup.material(job)
    return _worked_out(job, stock, start, resolution, nc_ops)


def _earlier(job, op):
    """The switched on operations of job before op, in their order."""
    group = list(job.Operations.Group)
    if op not in group:
        return []
    return [o for o in group[: group.index(op)] if getattr(o, "Active", True)]


def _worked_out(job, stock, start, resolution, nc_ops):
    from avangardecam.model import nc as model_nc
    from avangardecam.model import crashes, start_stock
    from avangardecam.model import verify as model_verify
    from avangardecam.post import machines

    tools = {t.number: t.tool for t in cam.project_tools(job)}
    setup = model_nc.Setup(1, job.Label, stock, tuple(nc_ops))
    program = model_nc.Program("STOCK", "", datetime.date.today(), (setup,))
    machine = machines.able(None, program)
    try:
        planned = model_verify.plan(setup, tools, machine.retract_z_mm, machine.start_z_mm, machine.anew)
    except ValueError as e:
        raise ProjectError(str(e))
    keys = _keys(stock, start, resolution, nc_ops, tools)
    setup = (_uid(job.Document), job.Name)
    # the latest state already worked out (keys[0]: the start)
    done = max((i for i, k in enumerate(keys) if setup + (k,) in _KEPT), default=None)
    if done is None:
        if start is not None:
            material = start_stock.block(start_stock.bounds(start), start, resolution)
        else:
            material = start_stock.block(stock, None, resolution)
        _keep(setup + (keys[0],), material)
        done = 0
    else:
        _KEPT.move_to_end(setup + (keys[done],))
        material = _KEPT[setup + (keys[done],)].copy()
    for i in range(done, len(planned)):
        crashes.simulate(material, [planned[i].operation], [planned[i].shank])
        _keep(setup + (keys[i + 1],), material)
    return material


def _keep(key, material):
    """Keep a copy of a state, dropping the ones used longest ago past
    MEMORY_MB."""
    _KEPT[key] = material.copy()
    _KEPT.move_to_end(key)
    while len(_KEPT) > 1 and _megabytes() > MEMORY_MB:
        _KEPT.popitem(last=False)


def _megabytes():
    return sum(r.lo.nbytes + r.hi.nbytes for s in _KEPT.values() for r in s.rays) / 1e6


def kept(job):
    """How many states of a setup are kept."""
    setup = (_uid(job.Document), job.Name)
    return sum(1 for k in _KEPT if k[:2] == setup)


def _keys(stock, start, resolution, nc_ops, tools):
    """The key of the start ([0]) and of the state after each operation."""
    from avangardecam.model import start_stock

    h = hashlib.sha1()
    h.update(repr((tuple(round(v, 6) for v in stock), int(resolution))).encode())
    if start is not None:
        h.update(start.vertices.tobytes())
        h.update(start.triangles.tobytes())
    keys = [h.hexdigest()]
    for o in nc_ops:
        h.update(start_stock.operation_key(o, tools))
        keys.append(h.hexdigest())
    return keys


def forget(doc=None):
    """Drop the states kept (of a document, None: all)."""
    uid = None if doc is None else _uid(doc)
    for key in [k for k in _KEPT if uid is None or k[0] == uid]:
        del _KEPT[key]


def _uid(doc):
    """A document's own id (its Name comes again in a new document)."""
    return str(getattr(doc, "Uid", "") or doc.Name)


# -- the links that compute an Adaptive again after the operations before it ------------


def uses_stock(op):
    """Whether an operation is made from the stock before it (an Adaptive)."""
    return cam.adaptive_of(op) is not None


def relink(job):
    """Link each Adaptive of job to the switched on operations before it."""
    for op in list(job.Operations.Group):
        if not uses_stock(op):
            continue
        want = _earlier(job, op)
        if not hasattr(op, LINK_PROPERTY):
            op.addProperty("App::PropertyLinkList", LINK_PROPERTY, "AvangardeCam", "Operations before it: computed again after them")
            op.setEditorMode(LINK_PROPERTY, 2)
        if list(getattr(op, LINK_PROPERTY)) != want:
            setattr(op, LINK_PROPERTY, want)


class _Observer:
    """Links again when a setup's operations change (relink); drops the
    states of a document that closes."""

    busy = False

    def slotDeletedDocument(self, doc):
        forget(doc)

    def slotChangedObject(self, obj, prop):
        if _Observer.busy or prop not in ("Group", "Active"):
            return
        try:
            doc = obj.Document
            if getattr(doc, "Restoring", False):  # a file being read: its links are there
                return
            if prop == "Group":
                job = next((j for j in cam.setups(doc) if getattr(j, "Operations", None) is obj), None)
            else:
                job = cam.setup_of(obj)
                if job is not None and obj not in job.Operations.Group:
                    return
            if job is None:
                return
            _Observer.busy = True
            try:
                relink(job)
            finally:
                _Observer.busy = False
        except Exception:  # never in the way of FreeCAD's own change
            _Observer.busy = False


_observer = None


def install():
    """Watch the documents' operations (once)."""
    global _observer
    if _observer is None:
        import FreeCAD

        _observer = _Observer()
        FreeCAD.addDocumentObserver(_observer)
