"""The Textual editor draws the editor presenter (web-editor-records, the adapter's smoke tests).

The record half's tests run on the presenter harness (tests/editor_harness.py); these few prove what only Textual
shows: its own widgets under the presenter's ids (an Input, a Select, a Tick, the TextArea, the Tree), a dialog as
the editor's own screen, a native scenario form mounted once in the Form tab's switcher, and the map side drawn
from the presenter (the painter a MapView, the legend dialog, the tileset form). They start EditorApp, so they
carry `tui_editor`.
"""

from __future__ import annotations

import pytest
from textual.widgets import Checkbox, Input, Select, TextArea, Tree

from fights import editor as E
from fights.engine.steps import query as Q
from fights.present import kit as K
from fights.ui.presenter_host import PresenterMap
from test_editor import data, drive, fewer_sims, make_app, open_map, open_scenario, owner, pick  # noqa: F401  (fixtures)
from test_editor_records import obj_row, open_object
from tui import click, drag, press, settled, tree_to, until

import test_editor as _ED  # noqa: E402  the two tests at the end

pytestmark = pytest.mark.tui_editor
STEP_TITLE, STEP_DICE = "steptitle-on_hit-0", "row-on_hit-0-dice"  # the haymaker's damage step


def test_a_form_of_each_record_kind(data):
    """An action's, a sheet's, a creature's and an object's rows are Textual widgets that edit the record."""

    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        cost = app.rows["cost"].query_one(Input)
        assert isinstance(cost, Input) and cost.value == str(a["cost"])
        cost.value = "3"
        await until(pilot, lambda: a["cost"] == 3, timeout=30)  # each a form drawn anew: slow under a parallel run
        roll = app.rows["roll"].query_one(Checkbox)
        roll.value = False
        await until(pilot, lambda: "roll" not in a, timeout=30)
        app.step_lists["on_hit"].blocks[0].rows["dice"].query_one(Input).value = "1d8"
        await until(pilot, lambda: Q.damage_dice(a) == "1d8", timeout=30)
        pete = owner(app, "sheet", "Pete Rammer")
        app.select_char(pete)
        await settled(pilot)
        app.char_rows["sheet"]["stats.STR"].query_one(Input).value = "8"
        await until(pilot, lambda: pete.record()["stats"]["STR"] == 8, timeout=30)
        wolf = owner(app, "creature", "Wolf")
        app.select_char(wolf)
        await settled(pilot)
        agi = app.char_rows["creature"]["stats.AGI"].query_one(Input)
        agi.value = "9"
        await until(pilot, lambda: wolf.creature["stats"]["AGI"] == 9, timeout=30)
        doc = await open_object(app, pilot, "iron pipe")
        obj_row(app, "damage").query_one(Input).value = "1d10"
        await until(pilot, lambda: doc.obj["damage"] == "1d10", timeout=30)
        assert app.main.query_one("#forms").current == "form-object"

    drive(make_app(data), test)


def test_the_trees_cursor_follows_the_presenter(data):
    """The Textual Tree's cursor is the presenter's: opening an action moves it, a key in the tree opens the next."""

    async def test(app, pilot):
        a = await pick(app, pilot, "haymaker")
        tree = app.main.query_one(Tree)
        await until(pilot, lambda: tree.cursor_node is not None and tree.cursor_node.data.endswith(":haymaker"))
        await tree_to(app, pilot, tree.cursor_node.data)
        await press(pilot, "down")
        assert app.action is not a and tree.cursor_node.data.endswith(f":{app.action['id']}")

    drive(make_app(data), test)


def test_an_open_choice_and_the_json(data):
    """The attacker's Select opens and closes in Textual; the JSON's TextArea applied sets the record."""

    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        attacker = app.main.query_one("#attacker", Select)
        attacker.focus()
        await settled(pilot)
        await press(pilot, "enter")
        assert attacker.expanded
        await press(pilot, "escape")
        assert not attacker.expanded
        await press(pilot, "n")
        text = app.main.query_one("#json", TextArea)
        assert app.focused is text
        text.load_text(text.text.replace(f'"cost": {a["cost"]}', '"cost": 4'))
        await click(pilot, "#apply")
        assert a["cost"] == 4

    drive(make_app(data), test)


def test_a_dialog_is_the_editors_own_screen(data):
    """New with the Fighters group highlighted: the Textual NewFighterScreen; Esc cancels, the editor stays."""

    async def test(app, pilot):
        await tree_to(app, pilot, "group:sheet")
        await press(pilot, "ctrl+n")
        assert isinstance(app.screen, E.NewFighterScreen)
        await press(pilot, "escape")
        assert len(app.screen_stack) == 1 and app.is_running

    drive(make_app(data), test)


def test_no_native_form_left(data):
    """editor, "No native form left": a scenario, a tournament, a campaign and a world each open in the presenter's
    form, every widget drawn from the presenter's view (the placer a PresenterMap over its MapState); the app holds
    no native form and the presenter no slot for one."""

    async def test(app, pilot):
        assert not getattr(app, "natives", {}) and not hasattr(K, "Native")
        await open_scenario(app, pilot, "Dogs in the Alley")
        placer = app.main.query_one("#placer")
        assert isinstance(placer, PresenterMap) and placer.state is app.ed.maps["placer"]
        for kind, doc in (
            ("scenario", app.scenario),
            ("tournament", app.tournaments[0]),
            ("campaign", app.campaigns[0]),
            ("world", app.worlds[0]),
        ):
            await tree_to(app, pilot, f"{kind}:{doc.source.path}")
            await until(pilot, lambda kind=kind: app.mode == kind, timeout=30)
            await settled(pilot)
            assert app.main.query_one("#forms").current == f"form-{kind}"
            form = app.main.query_one(f"#form-{kind}")
            ids = {c.id for c in K.walk(K.find(app.ed.view(), f"form-{kind}")) if c.id}
            assert ids <= {w.id for w in form.query("*")} | {f"form-{kind}"}, kind
        await pick(app, pilot, "jab")
        assert app.main.query_one("#forms").current == "form"
        hooks = ("show_problems", "show_side", "show_help", "set_subtitle", "tree_added", "tree_removed",
                 "tree_cursor", "opened", "cleared")  # fmt: skip
        assert not [h for h in hooks if hasattr(app, h)]

    drive(make_app(data), test)


def test_a_drag_on_the_placer_in_textual(data):
    """editor, "A drag on the placer in Textual": Dogs in the Alley, "First in" selected, `z`, then the mouse down on
    the placer's (4, 1) and up on (6, 3): both slots of side players have the zone [4, 1, 6, 3]."""

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        i = next(j for j, s in enumerate(doc.data["slots"]) if s.get("label") == "First in")
        app.ed.scenario_area.entry = ("slots", i)
        placer = app.main.query_one("#placer")
        placer.focus()
        await settled(pilot)
        await press(pilot, "z")
        await drag(pilot, placer, (4, 1), (6, 3))
        players = [s for s in doc.data["slots"] if s.get("side") == "players"]
        assert len(players) == 2 and all(s["zone"] == [4, 1, 6, 3] for s in players)

    drive(make_app(data), test)


# ---------------------------------------------------------------------------- the map side (web-editor-maps)


def test_a_maps_form_in_the_shell(data):
    """editor, "A map's form in the shell": Night Alley from the tree, its painter a MapView drawn from the presenter's
    view, the checks and the summary on the right, the tree's cursor on it."""

    async def test(app, pilot):
        doc = next(d for d in app.maps if d.name == "Night Alley")
        await tree_to(app, pilot, f"map:{doc.source.path}")
        await until(pilot, lambda: app.mode == "map", timeout=30)
        painter = app.main.query_one("#painter")
        assert isinstance(painter, PresenterMap) and painter.state is app.ed.maps["painter"]
        assert app.main.query_one("#forms").current == "form-map"
        assert app.main.query_one("#map-name", Input).value == "Night Alley"
        assert "Size 32x12" in str(app.main.query_one("#stats").render())
        assert app.ed.cursors["tree"] == f"map:{doc.source.path}"
        assert app.main.query_one("#tree", Tree).cursor_node.data == f"map:{doc.source.path}"

    drive(make_app(data), test)


def test_a_map_edit_marks_the_tree(data):
    """editor, "A map edit marks the tree": a cell painted with space in Textual, Night Alley's node shows `*` and
    the title counts one unsaved file."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, "Night Alley")
        app.main.query_one("#painter").focus()
        await settled(pilot)
        app.ed.maps["painter"].cursor = (2, 2)
        app.ed.map_area.glyph = "#"
        await press(pilot, "space")
        assert doc.data["rows"][2][2] == "#"
        await until(pilot, lambda: str(doc.node.label).startswith("* "), timeout=30)
        assert "1 unsaved" in app.ed.title()

    drive(make_app(data), test)


def test_the_legend_dialog_in_textual(data):
    """The legend dialog of The Bar's pressure plate is the presenter's, drawn by the adapter; Cancel changes nothing."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, "The Bar")
        app.map_form.show_legend_entry("p")
        await settled(pilot)
        app.main.query_one("#lg-more").press()
        await until(pilot, lambda: isinstance(app.presenter, E.LegendDetail), timeout=30)
        assert app.screen.query_one("#ld-spent", Input).value == "a sprung trap"
        app.screen.query_one("#ld-cancel").press()
        await until(pilot, lambda: not isinstance(app.presenter, E.LegendDetail), timeout=30)
        assert not doc.source.dirty

    drive(make_app(data), test)


def test_a_tileset_from_the_presenter(data):
    """editor, "A tileset from the presenter": `dark` with `wood_table` selected, every widget of its form mounted
    by the adapter from the presenter's view; the scenario form opened next is the presenter's too."""

    async def test(app, pilot):
        doc = next(d for d in app.tilesets if d.name == "dark")
        await tree_to(app, pilot, f"tileset:{doc.source.path}")
        await until(pilot, lambda: app.mode == "tileset", timeout=30)
        tiles = app.main.query_one("#ts-tiles")
        tiles.focus()
        tiles.highlighted = list(doc.tiles).index("wood_table")
        await until(pilot, lambda: app.tile_sel == "wood_table", timeout=30)
        form = app.main.query_one("#form-tileset")
        ids = {c.id for c in K.walk(K.find(app.ed.view(), "form-tileset")) if c.id}
        assert ids <= {w.id for w in form.query("*")} | {"form-tileset"}
        assert app.main.query_one("#tile-glyph", Input).value == doc.tiles["wood_table"]["glyph"]
        await open_scenario(app, pilot, "Dogs in the Alley")
        await until(pilot, lambda: bool(app.main.query("#placer")), timeout=30)
        assert isinstance(app.main.query_one("#placer"), PresenterMap)

    drive(make_app(data), test)


def test_the_world_forms_scroll_to(data):
    """The world form's `scroll_to()` in Textual: Ashford opened at its place `anchor` (as `--open world:Ashford/anchor`)
    in a short terminal, the form scrolled so the place's box is at its top."""

    async def test(app, pilot):
        doc = next(d for d in app.worlds if d.name == "Ashford")
        app.world_form.select_world(doc)
        await settled(pilot)
        form = app.main.query_one("#form-world")
        assert form.scroll_y == 0
        assert app.ed.world_area.open_record("anchor") is None
        app.redraw()
        await until(pilot, lambda: form.scroll_y > 0, timeout=30)
        box = app.main.query_one("#wd-placebox")
        assert form.region.y <= box.region.y < form.region.bottom

    drive(make_app(data), test, size=(160, 30))


def test_enter_folds_a_step_in_textual(data):
    """In the Textual editor, Enter on the focused title hides the step's fields and a second Enter shows them."""

    async def test(app, pilot):
        await pick(app, pilot, "haymaker")
        title = app.main.query_one(f"#{STEP_TITLE}")
        title.focus()
        await settled(pilot)
        dice = app.main.query_one(f"#{STEP_DICE}")
        assert dice.display
        await press(pilot, "enter")
        await until(pilot, lambda: not app.main.query_one(f"#{STEP_DICE}").display)
        assert "▶" in str(app.main.query_one(f"#{STEP_TITLE}").render())
        await press(pilot, "enter")
        await until(pilot, lambda: app.main.query_one(f"#{STEP_DICE}").display)

    drive(make_app(data), test)



def test_the_tree_in_the_textual_editor(data):
    """The left column goes and comes back in Textual, the form taking its room."""

    async def test(app, pilot):
        await _ED.open_scenario(app, pilot, "Dogs in the Alley")
        left, form = app.main.query_one("#left"), app.main.query_one("#center")
        width = form.size.width
        await press(pilot, "ctrl+b")
        await until(pilot, lambda: not left.display and form.size.width > width)
        await press(pilot, "ctrl+b")
        await until(pilot, lambda: left.display and form.size.width == width)

    _ED.drive(_ED.make_app(data), test)


def test_the_field_in_the_textual_editor(data):
    """The choice is drawn and followed in Textual: switched, moved to another entry, refused."""

    async def test(app, pilot):
        doc = await _ED.open_scenario(app, pilot, "Dogs in the Alley")
        await _ED.select_entry(app, pilot, "fighters", 0)
        choice = app.main.query_one("#ent-creature", Select)
        assert choice.value == "guard_dog"
        choice.value = "wolf"
        await until(pilot, lambda: doc.data["fighters"][0]["creature"] == "wolf")
        await _ED.select_entry(app, pilot, "fighters", 1)
        await until(pilot, lambda: app.main.query_one("#ent-creature", Select).value == "guard_dog")
        assert doc.data["fighters"][0]["creature"] == "wolf"
        assert doc.data["fighters"][1]["creature"] == "guard_dog"
        app.main.query_one("#ent-creature", Select).value = "cyclops"  # on the third dog: refused, the field goes back
        await until(pilot, lambda: app.main.query_one("#ent-creature", Select).value == "guard_dog")
        assert doc.data["fighters"][1]["creature"] == "guard_dog"

    _ED.drive(_ED.make_app(data), test)
