"""The editor presenter's map side held to the Textual editor cell for cell (`web-editor-maps`, task 7.1).

The same screen reached the same way on both sides: the Textual `EditorApp` (the adapter drawing the map and tileset
forms; before the switch, its native forms gave the same cells) and the editor presenter on the harness (the layout engine and the renderer, what the web host sends), the same data, the same map
opened and the same keys pressed, then every cell compared. These start the Textual editor, so they carry
`tui_editor`.
"""

from __future__ import annotations

import asyncio

import pytest

from fights import editor as E
from fights.present.editor import presenter as EP
from fights.present.editor.model import EditorModel
from parity import differences, drawn, report, textual_cells
from present import Harness
from test_editor import data  # noqa: F401  the fixture
from test_editor_parity import folders
from tui import press, settled, start, tree_to

SIZES = ((200, 50), (160, 50), (120, 40))


@pytest.fixture(autouse=True)
def no_figures(monkeypatch):
    monkeypatch.setattr(EP.EditorPresenter, "compute_rating", lambda self: None)
    monkeypatch.setattr(EP.EditorPresenter, "compute_stats", lambda self: None)


def map_node(model, name: str) -> str:
    """The tree's node of the map `name`, or of the tileset `tileset:<name>`."""
    if name.startswith("tileset:"):
        doc = next(d for d in model.tilesets if d.name == name.removeprefix("tileset:"))
        return f"tileset:{doc.source.path}"
    doc = next(d for d in model.maps if d.name == name)
    return f"map:{doc.source.path}"


def textual_side(d, name: str, keys: list[str], size: tuple[int, int]) -> dict:
    args, kw = folders(d)
    app = E.EditorApp(*args, **kw)
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot)
            await tree_to(app, pilot, map_node(app.model, name))
            await settled(pilot)
            for key in keys:
                await press(pilot, key)
            await settled(pilot)
            out["cells"] = textual_cells(app)
            out["regions"] = {
                w.id: tuple(w.region) for w in app.main.query("*") if w.id and w.display and w.region.width
            }

    asyncio.run(go())
    return out


def kit_side(d, name: str, keys: list[str], size: tuple[int, int]) -> Harness:
    args, kw = folders(d)
    h = Harness(EP.EditorProgram(EditorModel(*args, **kw)), size)
    h.tree_to("tree", map_node(h.presenter.model, name))
    h.press(*keys)
    return h


MAP_IDS = ("form-map", "map-name", "map-tags", "map-w", "map-h", "map-status", "map-body", "paint-col", "layer-bar",
           "level-bar", "painter", "palette-box", "palette", "legend-entry", "legend-add")  # fmt: skip


@pytest.mark.tui_editor
@pytest.mark.parametrize("size", SIZES)
def test_night_alley_laid_out_as_textual(data, size):
    """The map form's rectangles equal the regions the Textual editor gives the widgets of the same ids."""
    want = textual_side(data, "Night Alley", [], size)["regions"]
    h = kit_side(data, "Night Alley", [], size)
    got = {cid: tuple(h.rect(cid)) for cid in MAP_IDS if h.layout().of(cid) is not None}
    assert {cid: got.get(cid) for cid in MAP_IDS} == {cid: want.get(cid) for cid in MAP_IDS}


@pytest.mark.tui_editor
def test_night_alley_cell_for_cell(data):
    """Scenario "Night Alley cell for cell": opened at 200x50, every cell equal."""
    size = SIZES[0]
    cells = textual_side(data, "Night Alley", [], size)["cells"]
    h = kit_side(data, "Night Alley", [], size)
    grid, _ = drawn(h)
    assert not differences(cells, grid.cells), report(cells, grid.cells)


OUTLINE = ["g", "down", "M", "right", "right", "down", "down", "o", "right", "right", "down", "down"]
CASES = {
    # name: (the map, the keys pressed after it is open)
    "the outline's anchor on Night Alley": ("Night Alley", OUTLINE),
    "the loft's mezzanine": ("Two Level Loft", ["M", "greater_than_sign"]),
    "the pressure plate's dialog": ("The Bar", ["g", "end", *["tab"] * 12, "enter"]),  # `p` is the last entry
    "the New map dialog": ("Night Alley", ["ctrl+n"]),
    "a field focused": ("Night Alley", ["g", "down", "tab", "tab"]),
}


@pytest.mark.tui_editor
@pytest.mark.parametrize("case", list(CASES))
def test_the_map_side_cell_for_cell(data, case):
    """The map form in its states (an outline's anchor, a level, a field), the legend dialog and New map: every cell."""
    name, keys = CASES[case]
    size = SIZES[0]
    cells = textual_side(data, name, keys, size)["cells"]
    h = kit_side(data, name, keys, size)
    grid, _ = drawn(h)
    assert not differences(cells, grid.cells), report(cells, grid.cells)


WOOD_TABLE = ["T", *["down"] * 5]  # dark's tile list: wood_table is the sixth tile
TILESET_IDS = ("form-tileset", "ts-name", "ts-floor", "ts-sample", "ts-braille", "ts-preview", "ts-body",
               "ts-tiles-box", "ts-tiles", "ts-tile-buttons", "ts-newtile", "ts-deltile", "ts-right", "ts-tile-title",
               "tile-glyph", "tile-fg", "tile-fg-swatch", "tile-lines", "tile-light", "tile-light_color",
               "ts-defaults-box", "ts-objects-box", "ts-colours-box")  # fmt: skip


@pytest.mark.tui_editor
@pytest.mark.parametrize("size", SIZES)
def test_the_tileset_at_three_sizes(data, size):
    """Scenario "The tileset at three sizes": `dark` with `wood_table` selected, every rectangle as Textual's (a
    region Textual gives no width is left out, as the Textual side leaves it out)."""
    want = textual_side(data, "tileset:dark", WOOD_TABLE, size)["regions"]
    h = kit_side(data, "tileset:dark", WOOD_TABLE, size)
    assert h.presenter.model.tile_sel == "wood_table"
    got = {cid: tuple(h.rect(cid)) for cid in TILESET_IDS if h.layout().of(cid) is not None and h.rect(cid).width}
    assert {cid: got.get(cid) for cid in TILESET_IDS} == {cid: want.get(cid) for cid in TILESET_IDS}


TILESET_CASES = {
    "wood_table selected": WOOD_TABLE,
    "the default rules open": [*WOOD_TABLE, "R", "tab", "tab", "tab", "tab", "tab", "tab", "tab", "tab", "tab",
                               "enter"],
    "the rename dialog": [*WOOD_TABLE, "tab", "tab", "tab", "enter"],
}  # fmt: skip


@pytest.mark.tui_editor
@pytest.mark.parametrize("case", list(TILESET_CASES))
def test_the_tileset_cell_for_cell(data, case):
    """The tileset form (a tile selected, a section open, a dialog of its own): every cell at 200x50."""
    keys = TILESET_CASES[case]
    cells = textual_side(data, "tileset:dark", keys, SIZES[0])["cells"]
    h = kit_side(data, "tileset:dark", keys, SIZES[0])
    grid, _ = drawn(h)
    assert not differences(cells, grid.cells), report(cells, grid.cells)
