"""editor.py (map-levels-editor): levels in the map form (the level bar, painting a level, whole-map edits on every
level, undo, the onion skin), the legend panel's "between levels" choice, the compact writer and the scenario placer
per level. Driven headless on copies in tmp_path (test_editor's `data` fixture: the fixtures' `two_level_loft.json`
and `loft_brawl.json`)."""

from __future__ import annotations

import copy
import json

import pytest
from rich.console import Console
from textual.widgets import Input, Select

from fights import editor as E
from fights.engine import resolve as R
from fights.ui.editor import docs as ED
from fights.ui.editor import maps as EM
from fights.ui.editor.dialogs import AskScreen
from test_editor import data, drive, make_app, notes, open_map, open_scenario, select_entry, legend_panel  # noqa: F401
from tui import click, press, settled, until

LOFT = "Two Level Loft"
LOFT_FILE = "two_level_loft.json"


def loft_path(d):
    return d / "maps" / LOFT_FILE


def on_disk(path):
    return json.loads(path.read_text(encoding="utf-8"))


async def edit_level(app, pilot, z, *, name=None, move=None):
    """`level…` on level `z`: the dialog, its name and move filled in, then Apply."""
    bar = app.map_form.level_bar()
    bar.select_level(z)
    await settled(pilot)
    bar.edit_level()
    await until(pilot, lambda: isinstance(app.screen, AskScreen))
    await settled(pilot)
    if name is not None:
        app.screen.query_one("#ask-name", Input).value = name
    if move is not None:
        app.screen.query_one("#ask-move", Select).value = move
    await click(pilot, "#ask-create")


# ---------------------------------------------------------------------------- the level bar


@pytest.mark.tui_editor
def test_a_new_level(data):
    """editor, "A new level": a level on a map with no open-air entry, saved: one level the map's size, all of a new
    "open air" entry with `open: true`."""
    path = data / "maps" / "arena.json"

    async def test(app, pilot):
        doc = await open_map(app, pilot, "Arena")
        assert "levels" not in doc.data and not any(e.get("open") for e in doc.data["legend"].values())
        bar = app.map_form.level_bar()
        assert bar.names == ["the ground floor"]
        bar.add_level()
        await settled(pilot)
        assert bar.names == ["the ground floor", "Level 1"]
        assert app.map_form.painter().level == 1 and bar.level == 1
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    saved = on_disk(path)
    (lv,) = saved["levels"]
    glyphs = {g for r in lv["rows"] for g in r}
    assert len(glyphs) == 1
    (g,) = glyphs
    assert saved["legend"][g] == {"name": "open air", "tags": [], "open": True}
    assert len(lv["rows"]) == len(saved["rows"]) and {len(r) for r in lv["rows"]} == {len(saved["rows"][0])}
    assert R.grid_of(saved)["levels"] == 2


@pytest.mark.tui_editor
def test_the_keys_follow_the_bar(data):
    """`<` paints the level whose button is on the left of the highlighted one, `>` the one on the right (compared by
    the buttons' place on screen, so the test follows the bar whatever its order)."""

    async def test(app, pilot):
        await open_map(app, pilot, LOFT)
        bar, p = app.map_form.level_bar(), app.map_form.painter()
        bar.add_level()
        await settled(pilot)
        assert len(bar.picks) == 3
        bar.select_level(1)
        p.focus()
        await settled(pilot)

        def shown_x():
            (b,) = [b for b in bar.picks if b.has_class("-shown")]
            return b.region.x

        x = shown_x()
        await press(pilot, "less_than_sign")
        assert shown_x() < x and p.level == 0
        x = shown_x()
        await press(pilot, "greater_than_sign", "greater_than_sign")
        assert shown_x() > x and p.level == 2
        assert [b.region.x for b in bar.picks] == sorted(b.region.x for b in bar.picks)  # the ground is leftmost
        assert all("on the left / right" in str(b.tooltip) for b in bar.picks)
        assert "on the left / right" in EM.PAINTER_HELP or "left / right" in EM.PAINTER_HELP

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_a_second_level_reuses_open_air(data):
    """The open-air entry the map has is the new level's: no second one is made."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        before = dict(doc.data["legend"])
        app.map_form.level_bar().add_level()
        await settled(pilot)
        assert doc.data["legend"] == before
        assert doc.data["levels"][1]["rows"] == ["o" * 10] * 6

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_the_bar_and_the_painted_level(data):
    """The bar lists the levels (the ground by its `ground_name`); selecting one, or `<` / `>` on the painter, paints
    that level."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        bar, p = app.map_form.level_bar(), app.map_form.painter()
        assert bar.names == ["the bar floor", "the mezzanine"]
        assert p.level == 0 and bar.level == 0
        p.focus()
        await settled(pilot)
        await press(pilot, "greater_than_sign")
        assert p.level == 1 and bar.level == 1
        p.cursor = (2, 2 + 7)  # level 1's band starts at row h + 1
        ground = list(doc.data["rows"])
        p.glyph = "#"
        p.action_paint()
        await settled(pilot)
        assert doc.data["levels"][0]["rows"][2] == "#.#.oooo.#" and doc.data["rows"] == ground
        await press(pilot, "less_than_sign")
        assert p.level == 0 and bar.level == 0
        bar.select_level(1)
        await settled(pilot)
        assert p.level == 1

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_clicking_a_level_button_keeps_that_level(data):
    """A click on a level's button paints that level: the painter, focused again, keeps it (its cursor goes to a cell
    of the level shown, not to the ground's home cell)."""

    async def test(app, pilot):
        await open_map(app, pilot, LOFT)
        bar, p = app.map_form.level_bar(), app.map_form.painter()
        await click(pilot, bar.picks[1])
        assert p.has_focus and p.level == 1 and bar.level == 1
        assert p.cursor is not None and R.level_of(p.cursor, p.grid) == 1
        await click(pilot, bar.picks[0])
        assert p.level == 0 and R.level_of(p.cursor, p.grid) == 0

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_renaming_levels(data):
    """level… renames a level; the ground's name is `ground_name`. One undo step each."""
    path = loft_path(data)

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        await edit_level(app, pilot, 0, name="the taproom")
        assert doc.data["ground_name"] == "the taproom"
        await edit_level(app, pilot, 1, name="the gallery")
        assert doc.data["levels"][0]["name"] == "the gallery"
        assert app.map_form.level_bar().names == ["the taproom", "the gallery"]
        app.map_form.action_map_undo()
        await settled(pilot)
        assert doc.data["levels"][0]["name"] == "the mezzanine"
        app.map_form.action_map_undo()
        await settled(pilot)
        assert doc.data["ground_name"] == "the bar floor"
        app.map_form.action_map_redo()
        await settled(pilot)
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert on_disk(path)["ground_name"] == "the taproom"


@pytest.mark.tui_editor
def test_a_level_needs_a_name_and_stays_above_the_ground(data):
    """The dialog refuses an empty name, moving level 1 below the ground and the top level up; the ground can't move
    or go (its dialog has no move)."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        before = copy.deepcopy(doc.data)
        bar = app.map_form.level_bar()
        bar.select_level(0)
        bar.edit_level()
        await until(pilot, lambda: isinstance(app.screen, AskScreen))
        await settled(pilot)
        assert not app.screen.query("#ask-move")
        await press(pilot, "escape")
        for name, move, why in (("", None, "A level needs a name"), (None, "down", "ground"), (None, "up", "top")):
            await edit_level(app, pilot, 1, name=name, move=move)
            assert isinstance(app.screen, AskScreen)
            assert why in str(app.screen.query_one("#ask-error").render())
            await press(pilot, "escape")
        assert doc.data == before and not doc.source.dirty

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_moving_a_level(data):
    """A level moves up or down among the levels above the ground (one undo step); the painter follows it."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        app.map_form.level_bar().add_level()
        await settled(pilot)
        mezz = copy.deepcopy(doc.data["levels"][0])
        await edit_level(app, pilot, 1, move="up")
        assert doc.data["levels"][1] == mezz and doc.data["levels"][0]["name"] == "Level 2"
        assert app.map_form.painter().level == 2
        app.map_form.action_map_undo()
        await settled(pilot)
        assert doc.data["levels"][0] == mezz

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_undo_a_removed_level(data):
    """editor, "Undo a removed level": removed after a confirmation, the mezzanine comes back with its rows."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        mezz = copy.deepcopy(doc.data["levels"])
        await edit_level(app, pilot, 1, move="remove")
        assert isinstance(app.screen, E.ConfirmScreen) and "the mezzanine" in str(app.screen.question)
        await click(pilot, "#no")
        assert doc.data["levels"] == mezz
        await edit_level(app, pilot, 1, move="remove")
        await click(pilot, "#yes")
        assert "levels" not in doc.data and app.map_form.level_bar().names == ["the bar floor"]
        assert app.map_form.painter().level is None
        app.map_form.action_map_undo()
        await settled(pilot)
        assert doc.data["levels"] == mezz
        assert app.map_form.level_bar().names == ["the bar floor", "the mezzanine"]

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_undo_covers_dark_and_the_ground_name(data):
    """MapDoc.state(): the levels, `ground_name` and `dark` come back with an undo."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        app.main.query_one("#map-dark", E.Checkbox).value = True
        await settled(pilot)
        assert doc.data["dark"] is True
        app.map_form.action_map_undo()
        await settled(pilot)
        assert "dark" not in doc.data
        assert app.main.query_one("#map-dark", E.Checkbox).value is False

    drive(make_app(data), test)


# ---------------------------------------------------------------------------- whole-map edits


@pytest.mark.tui_editor
def test_resizing_a_leveled_map(data):
    """editor, "Resizing a leveled map": one column wider, both levels' rows are one column wider."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        w = app.main.query_one("#map-w", Input)
        w.value = "11"
        w.focus()
        await press(pilot, "enter")
        assert {len(r) for r in doc.data["rows"]} == {11}
        assert {len(r) for r in doc.data["levels"][0]["rows"]} == {11}
        assert app.map_form.painter().grid["levels"] == 2
        app.map_form.action_map_undo()
        await settled(pilot)
        assert {len(r) for r in doc.data["levels"][0]["rows"]} == {10}

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_renaming_and_removing_a_glyph_on_every_level(data):
    """A renamed glyph follows on every level; a removed entry's cells become floor on every level."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        panel = await legend_panel(app, pilot, "o")
        panel.g.value = "q"
        await settled(pilot)
        assert "q" in doc.data["legend"] and "o" not in doc.data["legend"]
        assert doc.data["levels"][0]["rows"][1] == "#...qqqq.#"
        panel = await legend_panel(app, pilot, "q")
        panel.query_one(".ldel").press()
        await settled(pilot)
        await click(pilot, "#yes")
        assert "q" not in doc.data["legend"]
        assert doc.data["levels"][0]["rows"][1] == "#........#"

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_open_air_on_the_ground_warns(data):
    """A stroke of open air on the ground level paints (as any edit) and warns."""

    async def test(app, pilot):
        seen = notes(app)
        doc = await open_map(app, pilot, LOFT)
        p = app.map_form.painter()
        p.glyph, p.cursor = "o", (2, 2)
        p.action_paint()
        await settled(pilot)
        assert doc.data["rows"][2][2] == "o"
        assert any("open air on the ground level" in m for m in seen)

    drive(make_app(data), test)


# ---------------------------------------------------------------------------- the onion skin


def cell_look(text, window, cell):
    """(the two characters, their style) map_text() drew for internal `cell` through `window`."""
    col, row = cell[0] - window.x0, cell[1] - window.y0
    lines = text.plain.split("\n")
    offset = sum(len(x) + 1 for x in lines[:row]) + 2 * col
    return lines[row][2 * col: 2 * col + 2], text.get_style_at_offset(Console(), offset)


@pytest.mark.tui_editor
def test_onion_skin(data):
    """editor, "Onion skin": painting the mezzanine, its open-air cells show the ground level's tiles, faintly."""

    async def test(app, pilot):
        await open_map(app, pilot, LOFT)
        p = app.map_form.painter()
        drawn = []
        update = p.update
        p.update = lambda t: (drawn.append(t), update(t))[1]
        p.draw()
        ground_text, ground_style = cell_look(drawn[-1], p.window, (5, 2))  # floor under the open edge
        app.map_form.level_bar().select_level(1)
        await settled(pilot)
        p.draw()
        h = p.grid["h"] + 1
        assert p.grid["cells"][(5, 2 + h)].get("open")
        text, style = cell_look(drawn[-1], p.window, (5, 2 + h))
        assert text == ground_text and "o" not in text
        assert style != ground_style  # dimmed

    drive(make_app(data, tiles="ascii"), test)


# ---------------------------------------------------------------------------- the legend's between levels


@pytest.mark.tui_editor
def test_a_stair(data):
    """editor, "A stair": "stair up" on an entry, saved: `"up": true`; back to none removes it."""
    path = loft_path(data)

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        app.map_form.add_legend()
        await settled(pilot)
        g = app.map_form.painter().glyph
        panel = await legend_panel(app, pilot, g)
        assert panel.between.value is Select.NULL
        panel.between.value = "up"
        await settled(pilot)
        assert doc.data["legend"][g]["up"] is True
        assert "stair up" in EM.terrain_words(doc.data["legend"][g])
        await press(pilot, "ctrl+s")
        assert on_disk(path)["legend"][g]["up"] is True
        panel.between.value = Select.NULL
        await settled(pilot)
        assert "up" not in doc.data["legend"][g]

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_open_air_with_cover(data):
    """editor, "Open air with cover": refused, saying open air can't give cover."""

    async def test(app, pilot):
        seen = notes(app)
        doc = await open_map(app, pilot, LOFT)
        app.map_form.add_legend()
        await settled(pilot)
        g = app.map_form.painter().glyph
        panel = await legend_panel(app, pilot, g)
        panel.cover.value = 1
        await settled(pilot)
        before = dict(doc.data["legend"][g])
        panel.between.value = "open"
        await settled(pilot)
        assert doc.data["legend"][g] == before
        assert any("open air can't give cover" in m for m in seen)
        assert panel.between.value is Select.NULL

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_a_stair_on_the_top_level_and_open_air_on_the_ground(data):
    """A stair up on the top level's cells is refused, as open air on the ground level's."""

    async def test(app, pilot):
        seen = notes(app)
        doc = await open_map(app, pilot, LOFT)
        panel = await legend_panel(app, pilot, ".")  # on both levels
        panel.between.value = "up"
        await settled(pilot)
        assert "up" not in doc.data["legend"]["."]
        assert any("top level" in m for m in seen)
        panel.between.value = "open"
        await settled(pilot)
        assert "open" not in doc.data["legend"]["."]
        assert any("ground level" in m for m in seen)

    drive(make_app(data), test)


# ---------------------------------------------------------------------------- the compact writer


def test_a_compact_leveled_map_round_trips():
    """map_json_compact() writes `levels` with their rows one per line; its text reads back to the same text."""
    data = json.loads((R.MAPS_PATH / LOFT_FILE).read_text(encoding="utf-8"))
    text = ED.map_json_compact(data)
    assert '  "levels": [\n    {\n      "name": "the mezzanine",\n      "rows": [\n        "##########",\n' in text
    assert json.loads(text) == data
    assert ED.map_json_compact(json.loads(text)) == text


@pytest.mark.tui_editor
def test_a_compact_leveled_map_saves_byte_for_byte(data):
    """A compact leveled map, edited and edited back, is saved byte for byte as it was."""
    path = loft_path(data)
    path.write_text(ED.map_json_compact(on_disk(path)) + "\n", encoding="utf-8")
    raw = path.read_bytes()

    async def test(app, pilot):
        doc = await open_map(app, pilot, LOFT)
        assert doc.source.layout == "compact"
        p = app.map_form.painter()
        app.map_form.level_bar().select_level(1)
        await settled(pilot)
        p.cursor, p.glyph = (1, 1 + 7), "#"
        p.action_paint()
        p.glyph = "."
        p.action_paint()
        await settled(pilot)
        assert doc.source.dirty
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert path.read_bytes() == raw


# ---------------------------------------------------------------------------- cells with their level


def test_cell_of_and_zone_of_with_a_level():
    """cell_of() / zone_of(): 3 / 5 numbers as engine cells on the leveled grid; as written without one."""
    grid = R.grid_of(json.loads((R.MAPS_PATH / LOFT_FILE).read_text(encoding="utf-8")))
    assert ED.cell_of({"at": [3, 2, 1]}, grid) == (3, 9)
    assert ED.cell_of({"at": [3, 2]}, grid) == (3, 2)
    assert ED.cell_of({"at": [3, 2, 1]}) == (3, 2, 1)
    assert ED.cell_of({"at": [3, 2, 2]}, grid) is None  # no level 2
    assert ED.zone_of({"zone": [3, 3, 1, 1, 1]}, grid) == (1, 8, 3, 10)
    assert ED.zone_of({"zone": [3, 3, 1, 1, 1]}) == (1, 1, 3, 3, 1)


# ---------------------------------------------------------------------------- the placer


@pytest.mark.tui_editor
def test_read_back(data):
    """editor, "Read back": the object at [2, 1, 1] shows on the mezzanine, not on the ground."""

    async def test(app, pilot):
        await open_scenario(app, pilot, "Loft Brawl")
        p = app.scenario_form.placer()
        h = p.grid["h"] + 1
        assert p.grid["levels"] == 2
        assert [o["at"] for o in p.objects] == [[2, 1 + h]]
        assert any(R.st(c)["position"] == [7, 4 + h] for c in p.stubs)
        assert {(x, y + h) for x in range(1, 4) for y in range(1, 4)} <= p.zones  # Blue's zone, upstairs
        assert not {(x, y) for x in range(1, 4) for y in range(1, 4)} & p.zones
        labels = [str(o.prompt) for o in app.main.query_one("#entries", E.OptionList).options]
        assert any("beer bottle 2,1,1" in s for s in labels)

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_a_slot_upstairs(data):
    """editor, "A slot upstairs": the placer on the mezzanine, the Red slot placed there: `at` is [x, y, 1]."""

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Loft Brawl")
        await select_entry(app, pilot, "slots", 0)
        p = app.scenario_form.placer()
        p.focus()
        await settled(pilot)
        await press(pilot, "greater_than_sign")
        assert p.level == 1
        p.cursor = (5, 4 + p.grid["h"] + 1)
        await press(pilot, "enter")
        assert doc.data["slots"][0]["at"] == [5, 4, 1]

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_a_zone_upstairs(data):
    """A zone marked on the mezzanine is written with its level as a 5th number."""

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Loft Brawl")
        await select_entry(app, pilot, "slots", 1)
        p = app.scenario_form.placer()
        p.focus()
        await settled(pilot)
        await press(pilot, "greater_than_sign")
        h = p.grid["h"] + 1
        await press(pilot, "z")
        p.cursor = (6, 3 + h)
        await press(pilot, "enter")
        p.cursor = (7, 4 + h)
        await press(pilot, "enter")
        assert doc.data["slots"][1]["zone"] == [6, 3, 7, 4, 1]

    drive(make_app(data), test)
