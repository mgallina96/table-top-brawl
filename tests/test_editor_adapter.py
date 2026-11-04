"""The Textual editor draws the editor presenter (web-editor-records, the adapter's smoke tests).

The record half's tests run on the presenter harness (tests/editor_harness.py); these few prove what only Textual
shows: its own widgets under the presenter's ids (an Input, a Select, a Tick, the TextArea, the Tree), a dialog as
the editor's own screen, a native map form mounted once in the Form tab's switcher. They start EditorApp, so they
carry `tui_editor`.
"""

from __future__ import annotations

import pytest
from textual.widgets import Checkbox, Input, Select, TextArea, Tree

from fights import editor as E
from fights.engine.steps import query as Q
from test_editor import data, drive, fewer_sims, make_app, open_map, owner, pick  # noqa: F401  (fixtures)
from test_editor_records import obj_row, open_object
from tui import click, press, settled, tree_to, until

pytestmark = pytest.mark.tui_editor


def test_a_form_of_each_record_kind(data):
    """An action's, a sheet's, a creature's and an object's rows are Textual widgets that edit the record."""

    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        cost = app.rows["cost"].query_one(Input)
        assert isinstance(cost, Input) and cost.value == str(a["cost"])
        cost.value = "3"
        await until(pilot, lambda: a["cost"] == 3)
        roll = app.rows["roll"].query_one(Checkbox)
        roll.value = False
        await until(pilot, lambda: "roll" not in a)
        app.step_lists["on_hit"].blocks[0].rows["dice"].query_one(Input).value = "1d8"
        await until(pilot, lambda: Q.damage_dice(a) == "1d8")
        pete = owner(app, "sheet", "Pete Rammer")
        app.select_char(pete)
        await settled(pilot)
        app.char_rows["sheet"]["stats.STR"].query_one(Input).value = "8"
        await until(pilot, lambda: pete.record()["stats"]["STR"] == 8)
        wolf = owner(app, "creature", "Wolf")
        app.select_char(wolf)
        await settled(pilot)
        agi = app.char_rows["creature"]["stats.AGI"].query_one(Input)
        agi.value = "9"
        await until(pilot, lambda: wolf.creature["stats"]["AGI"] == 9)
        doc = await open_object(app, pilot, "iron pipe")
        obj_row(app, "damage").query_one(Input).value = "1d10"
        await until(pilot, lambda: doc.obj["damage"] == "1d10")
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


def test_a_native_form_is_mounted_once(data):
    """A map opens in its native MapForm inside the presenter's switcher; back on an action and again, the same one."""

    async def test(app, pilot):
        await open_map(app, pilot, "Arena")
        form = app.main.query_one("#form-map")
        assert isinstance(form, E.MapForm) and app.main.query_one("#forms").current == "form-map"
        await pick(app, pilot, "jab")
        assert app.main.query_one("#forms").current == "form"
        await open_map(app, pilot, "Arena")
        assert app.main.query_one("#form-map") is form

    drive(make_app(data), test)
