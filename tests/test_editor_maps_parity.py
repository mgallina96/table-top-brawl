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
    if name.startswith("scenario:"):
        doc = next(d for d in model.scenarios if d.name == name.removeprefix("scenario:"))
        return f"scenario:{doc.source.path}"
    if name.startswith("tileset:"):
        doc = next(d for d in model.tilesets if d.name == name.removeprefix("tileset:"))
        return f"tileset:{doc.source.path}"
    doc = next(d for d in model.maps if d.name == name)
    return f"map:{doc.source.path}"


async def steady_cells(app, pilot) -> list:
    """The Textual editor's cells once two frames agree (a soft-wrapped TextArea under load wraps a frame late)."""
    cells = textual_cells(app)
    for _ in range(30):
        await pilot.pause(0.1)
        again = textual_cells(app)
        if again == cells:
            break
        cells = again
    return cells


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
            out["cells"] = await steady_cells(app, pilot)
            out["regions"] = {
                w.id: tuple(w.region) for w in app.main.query("*") if w.id and w.display and w.region.width
            }

    asyncio.run(go())
    return out


def kit_side(d, name: str, keys: list[str], size: tuple[int, int]) -> Harness:
    args, kw = folders(d)
    h = Harness(EP.EditorProgram(EditorModel(*args, **kw)), size)
    h.tree_to("tree", map_node(h.presenter.model, name))
    h.settle()  # laid out (a form that lays out by its size: the scenario's body)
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
    "the default rules open": [*WOOD_TABLE, "R", *["tab"] * 10, "enter"],  # past the nine tile fields to the section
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


# ---------------------------------------------------------------------- scenarios (web-editor-scenarios, task 8.1)

FIRST_IN = ["e", "down", "down", "down"]  # Dogs in the Alley: three presets, then the slot "First in"
OBJECTIVE = ["e", *["down"] * 8]  # Wolves in the Park: four presets, three slots, an object, then its first objective
SCN_IDS = ("form-scenario", "scn-name", "scn-tags", "scn-map", "scn-ratefor", "scn-briefing", "scn-status", "scn-body",
           "placer", "entries-box", "entries", "entry-side", "entry-buttons", "entry-fields", "entry-title")  # fmt: skip
SCN_CASES = {
    "a slot selected": ("scenario:Dogs in the Alley", FIRST_IN),
    "an objective selected": ("scenario:Wolves in the Park", OBJECTIVE),
    "a wave selected": ("scenario:Dogs in the Alley", ["e", "end", "up"]),
    "a zone being marked": ("scenario:Dogs in the Alley", [*FIRST_IN, "M", "z", "enter", "right", "down"]),
    "the preset picker": ("scenario:Dogs in the Alley", ["M", "f"]),
    "the New scenario dialog": ("scenario:Dogs in the Alley", ["ctrl+n"]),
}


@pytest.mark.tui_editor
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("case", list(SCN_CASES)[:2])
def test_the_scenario_laid_out_as_textual(data, case, size):
    """Scenario "The scenario beside or above": the scenario form's rectangles (the placer and the entry list
    beside or stacked) equal the regions the Textual editor gives the widgets of the same ids."""
    name, keys = SCN_CASES[case]
    want = textual_side(data, name, keys, size)["regions"]
    h = kit_side(data, name, keys, size)
    got = {cid: tuple(h.rect(cid)) for cid in SCN_IDS if h.layout().of(cid) is not None and h.rect(cid).width}
    assert {cid: got.get(cid) for cid in SCN_IDS} == {cid: want.get(cid) for cid in SCN_IDS}


@pytest.mark.tui_editor
@pytest.mark.parametrize("case", list(SCN_CASES))
def test_the_scenario_cell_for_cell(data, case):
    """The scenario form at 200x50 with a slot or an objective selected: every cell equal (the briefing's text
    aside, as the JSON tab's is: the client's editor draws it)."""
    name, keys = SCN_CASES[case]
    size = SIZES[0]
    cells = textual_side(data, name, keys, size)["cells"]
    h = kit_side(data, name, keys, size)
    grid, _ = drawn(h)
    assert not differences(cells, grid.cells), report(cells, grid.cells)


SHOWN = {
    "error": None,
    "party": ["Pete Rammer"],
    "level": {"level": 3, "size": 2, "low": 2, "high": 4, "rungs": {2: 0.75, 3: 0.5, 4: 0.25}},
    "difficulty": {
        "runs": 8, "score": 0.5, "won": 0.5, "drawn": 0.125, "deaths": 0.25, "down_share": 0.375, "knockdowns": 1.5,
        "hp_left": 0.4, "rounds": 7, "notes": ["the dogs flee when hurt"], "band": "even", "fighters": [
            {"name": "Pete Rammer", "party": True, "runs": 8, "down": 0.25, "dead": 0.0, "hp_left": 0.5, "dealt": 9},
            {"name": "Guard dog 1", "party": False, "runs": 6, "down": 0.5, "dead": 0.125, "hp_left": 0.3, "dealt": 4},
        ],
    },
}  # fmt: skip


def textual_difficulty(d, size: tuple[int, int]) -> list:
    """The Textual editor's cells with Dogs in the Alley open and its difficulty panel showing SHOWN."""
    args, kw = folders(d)
    app = E.EditorApp(*args, **kw)
    out = {}

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot)
            await tree_to(app, pilot, map_node(app.model, "scenario:Dogs in the Alley"))
            await settled(pilot)
            rating = app.scenario_form.rating
            rating.show(rating.gen, dict(SHOWN))
            await settled(pilot)
            out["cells"] = textual_cells(app)

    asyncio.run(go())
    return out["cells"]


@pytest.mark.tui_editor
def test_the_scenario_with_its_difficulty_cell_for_cell(data, monkeypatch):
    """The scenario form with its difficulty fixed (the worker's result set on both sides): every cell equal."""
    from fights.engine import difficulty as DF  # noqa: PLC0415

    monkeypatch.setattr(DF, "band_text", lambda d: f"an {d['band']} fight")
    size = SIZES[0]
    cells = textual_difficulty(data, size)
    h = kit_side(data, "scenario:Dogs in the Alley", [], size)
    area = h.presenter.scenario_area
    area.show(area.gen, dict(SHOWN))
    h.presenter.touch()
    grid, _ = drawn(h)
    assert not differences(cells, grid.cells), report(cells, grid.cells)
