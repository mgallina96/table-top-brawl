"""editor.py --open (dm-tools): the editor started on a world's place, entry or NPC, from the editor spec's scenarios
(straight to the bar, nothing by that name). Driven headless on copies in tmp_path (test_editor's `data` fixture: the
fixtures' worlds, maps and scenarios).
"""

from __future__ import annotations

from textual.widgets import Input

from editor_harness import editor_app as make_app
from test_editor import data, drive, notes  # noqa: F401  (fixtures)
from fight_harness import until


def opened(d, what: str):
    app = make_app(d)
    app.open_at = what
    return app


def test_straight_to_the_bar(data):
    async def test(app, pilot):
        await until(pilot, lambda: app.mode == "world" and app.world_form.opened is not None, what="the world form")
        assert app.world.name == "Ashford"
        form = app.world_form
        assert form.opened == ("place", "anchor")
        assert form.query_one("#wd-mid", Input).value == "town" and form.selection == ("entry", "bar_door")
        assert form.query_one("#wd-pid", Input).value == "anchor" and form.query_one("#wd-placebox").display
        assert form.query_one("#wd-placebox").has_class("opened")

    drive(opened(data, "world:Ashford/anchor"), test)


def test_an_entry_shows_its_map(data):
    async def test(app, pilot):
        await until(pilot, lambda: app.world_form.opened is not None, what="the world form")
        assert app.world_form.opened == ("entry", "bar_door")
        assert app.main.query_one("#wd-mid", Input).value == "town"
        assert app.world_form.query_one("#wd-eid", Input).value == "bar_door"

    drive(opened(data, "world:Ashford/bar_door"), test)


def test_nothing_by_that_name(data):
    app = opened(data, "world:Ashford/nowhere")
    seen = notes(app)

    async def test(app, pilot):
        await until(pilot, lambda: seen, what="the warning")
        assert "Ashford has no place, entry or NPC 'nowhere'" in seen
        assert app.world_form.opened is None

    drive(app, test)


def test_no_such_world(data):
    app = opened(data, "world:Atlantis")
    seen = notes(app)

    async def test(app, pilot):
        await until(pilot, lambda: seen, what="the warning")
        assert "--open: no world 'Atlantis'" in seen
        assert app.mode != "world"

    drive(app, test)
