"""editor.py (complete-editor): tilesets in the editor (the Tilesets group, the tileset form, tiles and tilesets
new / copy / rename / delete, live drawing), driven headless on copies in tmp_path (test_editor's `data` fixture:
the tilesets are data/tiles/ copied, and --tiles names one of them)."""

from __future__ import annotations

import json

import pytest
from widget_kinds import OptionList, Tree
from widget_kinds import Input, Static

from fights.present.map import draw as PM_DRAW
from fights.engine import filenames as FN
from fights.engine import tilesets as T
from test_editor import data, drive, fewer_sims, make_app, notes  # noqa: F401  (fixtures)
from editor_harness import node_id, tree_labels, tree_to
from fight_harness import click, press, settled, until
import editor_harness as EH
from editor_harness import editor_app


def tsdoc(app, stem):
    return next(d for d in app.tilesets if d.source.path.stem == stem)


async def open_tileset(app, pilot, stem="dark"):
    doc = tsdoc(app, stem)
    app.tileset_form.select_tileset(doc)
    await settled(pilot)
    return doc


def problems_text(app) -> str:
    return str(app.main.query_one("#problems", Static).render())


async def pick_tile(app, pilot, name):
    ol = app.main.query_one("#ts-tiles", OptionList)
    ol.focus()
    ol.highlighted = [ol.get_option_at_index(i).id for i in range(ol.option_count)].index(name)
    await until(pilot, lambda: app.tile_sel == name)
    await settled(pilot)


async def ask(app, pilot, **values):
    for key, v in values.items():
        app.screen.query_one(f"#ask-{key}").value = v
    await settled(pilot)
    app.screen.query_one("#ask-create").press()
    await settled(pilot)


def test_tilesets_in_the_tree(data):
    async def test(app, pilot):
        assert tree_labels(app, "group:tileset") == ["ascii", "dark", "light"]
        assert str(app.main.query_one(Tree).root.children[-1].label) == "Tilesets"  # the last group
        await tree_to(app, pilot, node_id(app, tsdoc(app, "light")))
        await until(pilot, lambda: app.mode == "tileset" and app.tileset_doc.name == "light")
        assert app.main.query_one("#forms").current == "form-tileset"
        assert app.main.query_one("#ts-floor").value == "floor" and app.tile_sel == "floor"
        assert app.main.query_one("#tile-glyph", Input).value == "· "
        assert "no problems" in problems_text(app)
        preview = str(app.main.query_one("#ts-preview").render())
        assert "wood_table" in preview and "(floor)" in preview

    drive(editor_app(data, tiles="dark"), test)


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_tileset_round_trip(data, newline):
    for f in (data / "tiles").glob("*.json"):
        f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", newline.encode()))
    before = {f.name: f.read_bytes() for f in (data / "tiles").glob("*.json")}

    async def test(app, pilot):
        assert {d.source.layout for d in app.tilesets} == {"compact"}
        for d in app.tilesets:  # opened, every tile browsed: nothing changes
            app.tileset_form.select_tileset(d)
            await settled(pilot)
            for name in list(d.tiles)[:6]:
                await pick_tile(app, pilot, name)
        assert not app.unsaved()
        for d in app.tilesets:
            d.source.dirty = True
        await press(pilot, "ctrl+s")

    drive(editor_app(data, tiles="dark"), test)
    assert {f.name: f.read_bytes() for f in (data / "tiles").glob("*.json")} == before


def test_a_pool_table_in_both_tilesets(data):
    async def test(app, pilot):
        doc = await open_tileset(app, pilot)
        await pick_tile(app, pilot, "floor")
        assert app.target_kind() == "tile"  # the tile list in use: New makes a tile
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, EH.NewTileScreen)
        await ask(app, pilot, name="wood_table")
        assert "already has a tile 'wood_table'" in str(app.screen.query_one("#ask-error").render())
        await ask(app, pilot, name="pool_table")
        assert app.tile_sel == "pool_table" and tsdoc(app, "light").source.dirty and tsdoc(app, "ascii").source.dirty
        assert doc.tiles["pool_table"] == {"glyph": "??", "fg": "#46505a", "bg": "#15181b"}  # dark's floor colours
        app.main.query_one("#tile-glyph", Input).value = "▦▦"
        await until(pilot, lambda: doc.tiles["pool_table"]["glyph"] == "▦▦")
        await until(pilot, lambda: "pool_table" in app.tileset["tiles"])  # the drawing follows
        await press(pilot, "ctrl+s")
        assert not app.unsaved()
        bar = next(m for m in app.maps if m.name == "The Bar")
        app.map_form.select_map(bar)
        await settled(pilot)
        pal = app.main.query_one("#palette", OptionList)
        pal.highlighted = next(i for i in range(pal.option_count) if pal.get_option_at_index(i).id == "T")
        row = app.map_form.panel()
        await until(pilot, lambda: row.glyph == "T")
        assert "pool_table" in [v for _, v in row.tile._options]

    drive(editor_app(data, tiles="dark"), test)
    for stem in ("dark", "light"):
        assert "pool_table" in json.loads((data / "tiles" / f"{stem}.json").read_text(encoding="utf-8"))["tiles"]
    assert (
        json.loads((data / "tiles" / "dark.json").read_text(encoding="utf-8"))["tiles"]["pool_table"]["glyph"] == "▦▦"
    )


def test_live_preview_in_the_painter(data):
    async def test(app, pilot):
        await open_tileset(app, pilot)
        await pick_tile(app, pilot, "wood_table")
        app.main.query_one("#tile-fg", Input).value = "#ff00aa"
        await until(pilot, lambda: app.tileset["tiles"]["wood_table"]["fg"] == "#ff00aa")
        assert tsdoc(app, "dark").source.dirty and not (data / "tiles" / "dark.json").read_text(encoding="utf-8").count(
            "#ff00aa"
        )
        bar = next(m for m in app.maps if m.name == "The Bar")
        app.map_form.select_map(bar)
        await settled(pilot)
        p = app.map_form.painter()
        cell = next(c for c, e in p.grid["cells"].items() if e["name"] == "a table")
        drawn = PM_DRAW.map_text(p.grid, [], rows=bar.data["rows"], tileset=app.tileset)
        at = sum(len(line) + 1 for line in drawn.plain.split("\n")[: cell[1]]) + 2 * cell[0]
        assert any("#ff00aa" in str(s.style) for s in drawn.spans if s.start <= at < s.end)

    drive(editor_app(data, tiles="dark"), test)


def test_renaming_a_tile_maps_use(data):
    async def test(app, pilot):
        await open_tileset(app, pilot)
        await pick_tile(app, pilot, "wood_table")
        await click(pilot, "#ts-renametile")
        assert isinstance(app.screen, EH.RenameScreen)
        await ask(app, pilot, name="table")
        assert isinstance(app.screen, EH.ConfirmScreen)
        q = app.screen.question
        assert "dark, light" in q and "The Bar" in q
        await click(pilot, "#yes")
        for stem in ("dark", "light"):
            d = tsdoc(app, stem)
            assert "table" in d.tiles and "wood_table" not in d.tiles and d.source.dirty
            assert {"tags": ["table"], "tile": "table"} in d.data["defaults"]
        bar = next(m for m in app.maps if m.name == "The Bar")
        assert bar.data["legend"]["T"]["tile"] == "table" and bar.source.dirty
        assert not tsdoc(app, "ascii").source.dirty  # it has no wood_table: untouched

    drive(editor_app(data, tiles="dark"), test)


def test_a_bad_colour(data):
    before = (data / "tiles" / "dark.json").read_bytes()

    async def test(app, pilot):
        seen = notes(app)
        doc = await open_tileset(app, pilot)
        await pick_tile(app, pilot, "crate")
        app.main.query_one("#tile-fg", Input).value = "#12345"
        await until(pilot, lambda: doc.tiles["crate"]["fg"] == "#12345")
        await until(pilot, lambda: "must be a colour '#rrggbb' or 'default'" in problems_text(app))
        await press(pilot, "ctrl+s")
        assert any("must be a colour" in m for m in seen) and doc.source.dirty
        assert app.tileset["tiles"]["crate"]["fg"] != "#12345"  # the drawing keeps the last good record
        app.main.query_one("#tile-fg", Input).focus()
        await press(pilot, "ctrl+z")
        assert doc.tiles["crate"]["fg"] == "#c48a42"

    drive(editor_app(data, tiles="dark"), test)
    assert (data / "tiles" / "dark.json").read_bytes() == before


def test_tile_deletes_refused_and_done(data):
    async def test(app, pilot):
        seen = notes(app)
        doc = await open_tileset(app, pilot)
        await pick_tile(app, pilot, "floor")
        await click(pilot, "#ts-deltile")
        assert any("floor tile" in m for m in seen) and "floor" in doc.tiles
        await pick_tile(app, pilot, "wood_table")
        await click(pilot, "#ts-deltile")
        assert any("default rule 5 of dark names 'wood_table'" in m for m in seen) and "wood_table" in doc.tiles
        await pick_tile(app, pilot, "bench")
        app.action_delete()  # the tile list in use: Delete acts on the tile
        await settled(pilot)
        assert isinstance(app.screen, EH.ConfirmScreen) and "City Park names it" in app.screen.question
        await click(pilot, "#yes")
        assert "bench" not in doc.tiles and doc.source.dirty
        park = next(m for m in app.maps if m.name == "City Park")
        await until(
            pilot,
            lambda: any("tile 'bench' isn't in the dark tileset" in w for w in app.map_form.map_problems(park)[1]),
        )  # the drawing tileset, unsaved
        await pick_tile(app, pilot, "crate")
        await click(pilot, "#ts-copytile")
        assert app.tile_sel == "crate_copy" and doc.tiles["crate_copy"] == doc.tiles["crate"]
        assert list(doc.tiles).index("crate_copy") == list(doc.tiles).index("crate") + 1

    drive(editor_app(data, tiles="dark"), test)


def test_a_shipped_tileset(data):
    async def test(app, pilot):
        seen = notes(app)
        await open_tileset(app, pilot)
        await click(pilot, "#delete")
        assert any("The shipped tilesets (dark, ascii) can't be deleted" in m for m in seen)
        assert not isinstance(app.screen, EH.ConfirmScreen) and tsdoc(app, "dark") in app.tilesets

    drive(editor_app(data, tiles="dark"), test)


def test_new_copy_delete_tilesets(data):
    async def test(app, pilot):
        await open_tileset(app, pilot, "light")
        app.new_kind = "tileset"
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, EH.NewTilesetScreen)
        await ask(app, pilot, name="Dark")
        assert "Another tileset is named 'Dark'." in str(app.screen.query_one("#ask-error").render())
        await ask(app, pilot, name="Dusk")
        dusk = app.tileset_doc
        assert dusk.name == "Dusk" and FN.is_uuid_name(dusk.source.path) and dusk.new
        assert dusk.source.path.parent == data / "tiles" and dusk.label == "Dusk"
        assert dusk.tiles == tsdoc(app, "light").tiles
        await click(pilot, "#copy")
        copied = app.tileset_doc.source.path
        assert app.tileset_doc.name == "Dusk copy" and FN.is_uuid_name(copied) and copied != dusk.source.path
        await press(pilot, "ctrl+s")
        assert dusk.source.path.exists() and copied.exists()
        app.action_delete()
        await settled(pilot)
        await click(pilot, "#yes")
        await press(pilot, "ctrl+s")
        assert not copied.exists()
        made.append(dusk.source.path)

    made = []
    drive(editor_app(data, tiles="dark"), test)
    assert T.load_tileset(made[0])["name"] == "Dusk"
    assert not list((data / "tiles").glob("dusk*.json"))


def test_rules_and_colours(data):
    async def test(app, pilot):
        doc = await open_tileset(app, pilot)
        rows = [r for r in app.main.query(EH.RuleRow) if r.kind == "default"]
        assert len(rows) == len(doc.data["defaults"])
        rows[0].tags.value = "wall, brick"
        await until(pilot, lambda: doc.data["defaults"][0] == {"tags": ["wall", "brick"], "tile": "stone_wall"})
        seen = notes(app)
        last = [r for r in app.main.query(EH.RuleRow) if r.kind == "default"][-1]
        last.query_one(".rdel").press()  # (the rules' section is folded: a click wouldn't reach it)
        await settled(pilot)
        assert any("catch-all" in m for m in seen) and len(doc.data["defaults"]) == 12
        app.main.query_one("#ts-adddefault").press()
        await settled(pilot)
        assert doc.data["defaults"][-2] == {"tags": ["new_tag"], "tile": "feature"}
        await until(pilot, lambda: "no problems" in problems_text(app))
        app.main.query_one("#ts-braille").value = False
        await until(pilot, lambda: doc.data.get("braille") is False)
        app.main.query_one("#ts-ov-floor", Input).value = "#101010"
        await until(pilot, lambda: doc.data.get("overview") == {"floor": "#101010"})
        app.main.query_one("#ts-ov-floor", Input).value = ""
        await until(pilot, lambda: "overview" not in doc.data)

    drive(editor_app(data, tiles="dark"), test)
