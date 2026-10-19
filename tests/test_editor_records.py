"""editor.py (complete-editor): New / Copy / Delete for every record kind, driven headless on copies in tmp_path.

The dispatch and the matchup keys, characters (fighters and creatures), common objects, and deleting maps and
scenarios. Nothing here writes the real data folders: every path the app saves to is under tmp_path (test_editor's
`data` fixture).
"""

from __future__ import annotations

import json

from textual.widgets import Input, Select, Static, Tree

from engine import balance as B
from engine import resolve as R
import editor as E
from test_editor import data, drive, fewer_sims, make_app, mirror, notes, owner  # noqa: F401  (fixtures)
from tui import click, press, settled, until


async def tree_to(app, pilot, node):
    """The tree focused and its cursor on `node` (its parents expanded, laid out first): what the user does with
    the arrows."""
    tree = app.main.query_one(Tree)
    parent = node.parent
    while parent is not None:
        parent.expand()
        parent = parent.parent
    tree.focus()
    await settled(pilot)
    tree.move_cursor(node)
    return tree


def problems_text(app) -> str:
    return str(app.main.query_one("#problems", Static).render())


# --------------------------------------------------------------------------- the dispatch


def test_new_copy_delete_follow_the_highlight(data):
    """target_kind(): the node last highlighted (a group too), else the open form."""

    async def test(app, pilot):
        assert app.target_kind() == "action"  # the start-up cursor is on an action
        wolf = owner(app, "creature", "Wolf")
        for node, kind in ((app.groups["sheet"], "fighter"), (app.groups["creature"], "creature"),
                           (app.creature_files[wolf.source.path], "creature"), (app.maps_node, "map"),
                           (app.scenarios_node, "scenario"), (wolf.nodes["owner"], "creature"),
                           (next(iter(wolf.nodes["owner"].children)), "action")):
            await tree_to(app, pilot, node)
            await until(pilot, lambda: app.target_kind() == kind, what=f"{kind} for {node.label}")
        app.select_char(owner(app, "sheet", "Pete Rammer"))
        await settled(pilot)
        assert app.target_kind() == "fighter"

    drive(make_app(data), test)


def test_an_owner_without_actions_has_a_place_for_new(data):
    """A character with no own actions still shows a node New can add an action from."""

    async def test(app, pilot):
        wolf = owner(app, "creature", "Wolf")
        wolf.actions.clear()
        app.fill_owner(wolf)
        await settled(pilot)
        (leaf,) = wolf.nodes["owner"].children
        assert "no own actions" in str(leaf.label)
        await tree_to(app, pilot, leaf)
        await until(pilot, lambda: app.new_owner is wolf and app.target_kind() == "action")
        await press(pilot, "ctrl+n")
        assert app.action in wolf.actions and app.action["id"] == "new_action"

    drive(make_app(data), test)


# --------------------------------------------------------------------------- matchup keys


def test_matchup_keys_are_stable(data):
    async def test(app, pilot):
        wolf = owner(app, "creature", "Wolf")
        pete = owner(app, "sheet", "Pete Rammer")
        keys = [v for _, v in app.matchup_options(False)]
        assert f"sheet:{pete.source.path}" in keys and f"creature:{wolf.source.path}#wolf" in keys
        defender = app.main.query_one("#defender", Select)
        defender.value = wolf.key
        app.select_char(wolf)
        await settled(pilot)
        app.char_rows["creature"]["id"].query_one(Input).value = "grey_wolf"
        await until(pilot, lambda: wolf.creature["id"] == "grey_wolf")
        await settled(pilot)
        assert defender.value == f"creature:{wolf.source.path}#grey_wolf"  # still the same creature
        assert app.fighter_for(defender.value)["name"] == "Wolf"

    drive(make_app(data), test)
