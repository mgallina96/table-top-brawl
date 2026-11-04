"""The editor presenter held to the Textual editor cell for cell (`web-editor-records`, task 7.1, the record half).

The same screen reached the same way on both sides: the Textual `EditorApp` (its own widgets) and the editor
presenter on the harness (the layout engine and the renderer, what the web host sends), the same data, the same
record opened and the same keys pressed, then every cell compared. The figures and the rating are left out (their
workers don't run on either side here); the JSON tab's text area is compared by its frame (its inside is the
browser's CodeMirror). These start the Textual editor, so they carry `tui_editor`.
"""

from __future__ import annotations

import asyncio

import pytest

from fights import editor as E
from fights.present.editor import presenter as EP
from fights.present.editor.model import EditorModel
from parity import differences, drawn, report, textual_cells
from present import Harness
from test_editor import data, mirror  # noqa: F401  the fixture
from tui import press, settled, start, tree_to, until

COMPUTE_STATS = EP.EditorPresenter.compute_stats

SIZES = ((200, 50), (160, 50), (120, 40))

CASES = {
    # name: (what is opened, the keys pressed after)
    "the first action": ("", []),
    "the haymaker": ("action:haymaker", []),
    "Pete Rammer's sheet": ("owner:sheet", []),
    "a creature": ("owner:creature", []),
    "the form focused": ("action:haymaker", ["F"]),
    "a field focused": ("action:haymaker", ["F", "tab", "tab", "tab", "tab"]),
    "the roll closed": ("action:haymaker", ["F", *["tab"] * 10]),
    "out of the tree": ("action:haymaker", ["tab"]),
    "the New fighter dialog": ("owner:sheet", ["ctrl+n"]),
    "a delete's confirmation": ("action:jab", ["tab", "tab", "tab", "tab", "enter"]),
    "the JSON tab": ("action:haymaker", ["n"]),
    "the katana": ("object:katana", []),
    "the attacker choice open": ("action:haymaker", ["i", "tab", "enter"]),
}


@pytest.fixture(autouse=True)
def no_figures(monkeypatch):
    """Neither side computes the figures or the rating (their text isn't compared here)."""
    monkeypatch.setattr(EP.EditorPresenter, "compute_rating", lambda self: None)
    monkeypatch.setattr(EP.EditorPresenter, "compute_stats", lambda self: None)
    monkeypatch.setattr(EP.EditorPresenter, "compute_rating", lambda self: None)
    monkeypatch.setattr(EP.EditorPresenter, "compute_stats", lambda self: None)


def folders(d) -> tuple[list, dict]:
    args = [d / "common_actions", d / "common_creatures", d / "fighters", mirror(d), d / "maps"]
    kw = {"scenarios": d / "scenarios", "objects": d / "objects", "tilesets": d / "tiles", "logs": d / "logs",
          "tournaments": d / "tournaments", "campaigns": d / "campaigns", "worlds": d / "worlds"}  # fmt: skip
    return args, kw


def target(owners, spec: str):
    kind, _, rest = spec.partition(":")
    if kind == "owner":
        return next(o for o in owners if o.scope == rest), None
    return next((o, a) for o in owners for a in o.actions if a.get("id") == rest)


def node_of(model, spec: str) -> str:
    """The tree node a case opens: an action, an owner (the first of a scope) or an object by name."""
    kind, _, rest = spec.partition(":")
    if kind == "object":
        doc = next(d for d in model.objects if d.name == rest)
        return f"object:{doc.source.path}:{doc.name}"
    o, a = target(model.owners, spec)
    return f"action:{o.key}:{a['id']}" if a is not None else f"owner:{o.key}"


def textual_side(d, spec: str, keys: list[str], size: tuple[int, int]):
    args, kw = folders(d)
    app = E.EditorApp(*args, **kw)
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot)
            if spec:
                await tree_to(app, pilot, node_of(app.model, spec))
            await settled(pilot)
            for key in keys:
                await press(pilot, key)
            await settled(pilot)
            out["cells"] = textual_cells(app)

    asyncio.run(go())
    return out["cells"]


def kit_side(d, spec: str, keys: list[str], size: tuple[int, int]) -> Harness:
    args, kw = folders(d)
    h = Harness(EP.EditorProgram(EditorModel(*args, **kw)), size)
    if spec:
        h.tree_to("tree", node_of(h.presenter.model, spec))
    h.press(*keys)
    return h


def outside_code(h: Harness, cells: list) -> list:
    """The cells with the JSON text area's inside blanked (the browser's CodeMirror draws it)."""
    laid = h.layout().of("json")
    if laid is None or not laid.region.width:
        return cells
    c = laid.content
    inner = range(c.x, laid.region.x + laid.region.width - 1)  # the text and its scrollbar, inside the border
    return [
        [None if c.y <= y < c.y + c.height and x in inner else cell for x, cell in enumerate(row)]
        for y, row in enumerate(cells)
    ]


@pytest.mark.tui_editor
@pytest.mark.parametrize("case", list(CASES))
def test_the_record_half_cell_for_cell(data, case):
    spec, keys = CASES[case]
    size = SIZES[0]
    cells = textual_side(data, spec, keys, size)
    h = kit_side(data, spec, keys, size)
    grid, _ = drawn(h)
    want, got = outside_code(h, cells), outside_code(h, grid.cells)
    diffs = [d for d in differences(want, got) if d[2] is not None]
    assert not diffs, report(cells, grid.cells)


@pytest.mark.tui_editor
@pytest.mark.parametrize("size", SIZES[1:])
@pytest.mark.parametrize("case", ["the haymaker", "Pete Rammer's sheet", "a creature", "the katana"])
def test_the_record_half_at_smaller_sizes(data, case, size):
    spec, keys = CASES[case]
    cells = textual_side(data, spec, keys, size)
    h = kit_side(data, spec, keys, size)
    grid, _ = drawn(h)
    assert not differences(cells, grid.cells), report(cells, grid.cells)


@pytest.mark.tui_editor
def test_the_haymakers_figures_cell_for_cell(data, monkeypatch):
    """web-editor, "The haymaker cell for cell": its figures done on both sides (the same simulation, a fixed seed
    and few runs), every cell equal at 200x50."""
    from fights.engine import balance as B

    monkeypatch.setattr(B, "SIMS", 200)
    monkeypatch.setattr(B, "PEER_SIMS", 40)
    monkeypatch.setattr(EP.EditorPresenter, "compute_stats", COMPUTE_STATS)
    size = SIZES[0]
    args, kw = folders(data)
    app = E.EditorApp(*args, **kw)
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot)
            await tree_to(app, pilot, node_of(app.model, "action:haymaker"))
            await until(pilot, lambda: app.model.last_stats is not None, timeout=60, what="the figures")
            await settled(pilot)
            out["cells"] = textual_cells(app)

    asyncio.run(go())
    h = kit_side(data, "action:haymaker", [], size)
    h.advance(1)
    h.run_workers()
    assert h.presenter.model.last_stats is not None
    grid, _ = drawn(h)
    assert not differences(out["cells"], grid.cells), report(out["cells"], grid.cells)
