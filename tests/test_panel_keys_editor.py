"""The editor's panel keys (ui-keyboard-polish): every record kind's panels have a key on their border (or tab), the key
works whenever no text field has the focus, and Esc leaves a field to its panel first. On copies in tmp_path
(test_editor's `data` fixture): the record kinds on the presenter harness (tests/editor_harness.py, its own
`problems()`), the map side's kinds, the table seen whole and the tool buttons' alignment in Textual (`tui_editor`)."""

from __future__ import annotations

import pytest
from textual.widgets import Input, Select, TabbedContent, TextArea

from fights import editor as E
from fights.present.editor import presenter as PE
from fights.ui.editor import panes as EP
import panel_check as PC
from panel_check import ids_of
from test_editor import data, drive, fewer_sims, make_app, open_map, open_scenario, pick  # noqa: F401
from test_editor_records import open_object
from test_editor_tilesets import open_tileset
from test_editor_tournaments import open_cup
from fight_harness import press, settled
import editor_harness as EH
from editor_harness import editor_app


SEEN: set[str] = set()  # the table's ids that had a widget in some run (checked by the last test)
RECORD_KINDS = ("action", "sheet", "creature", "object", "map", "tileset")  # on the harness; the rest: Textual


def problems(app) -> list[str]:
    return EH.problems(app) if EH.is_harness(app) else PC.problems(app)


def shown_rows(app) -> list:
    return EH.shown_rows(app) if EH.is_harness(app) else PC.shown_rows(app)


def title_of(app, panel) -> str:
    return EH.title_of(app, panel) if EH.is_harness(app) else PC.title_of(app, panel)


def in_field(app) -> bool:
    """A text field has the focus."""
    f = app.focused
    return isinstance(f.comp, EH.K.Input) if EH.is_harness(app) and f is not None else isinstance(f, Input)


def active_tab(app) -> str:
    return app.main.query_one("#tabs", TabbedContent).active


async def open_kind(app, pilot, kind: str) -> None:
    """Open a record of `kind` in the middle panel."""
    if kind == "action":
        await pick(app, pilot, "jab")
    elif kind in ("sheet", "creature"):
        app.select_char(next(o for o in app.owners if o.scope == kind))
        await settled(pilot)
    elif kind == "object":
        await open_object(app, pilot, app.objects[0].name)
    elif kind == "map":
        await open_map(app, pilot, "Arena")
    elif kind == "scenario":
        await open_scenario(app, pilot)
    elif kind == "tileset":
        await open_tileset(app, pilot)
    else:
        await open_cup(app, pilot)


def first_field(app) -> Input:
    """The first displayed input of the open form."""
    form = app.main.query_one("#forms").visible_content
    return next(w for w in form.query(Input) if w.display and w.region.height)


def focused_in(app, panel) -> bool:
    """The focus is where the panel's key should have put it."""
    f = app.focused
    if panel.title == "Form":
        return active_tab(app) == "formtab" and f is not None and "forms" in {a.id for a in f.ancestors_with_self}
    if panel.title == "JSON":
        return active_tab(app) == "jsontab" and f.id == "json"
    return f is not None and f.id in ids_of(panel)


KINDS = ["action", "sheet", "creature", "object", "map", "scenario", "tileset", "tournament"]


@pytest.mark.parametrize(
    "kind", [k if k in RECORD_KINDS else pytest.param(k, marks=pytest.mark.tui_editor) for k in KINDS]
)
def test_esc_then_every_key(data, kind):
    async def t(app, pilot):
        await open_kind(app, pilot, kind)
        assert problems(app) == [], kind
        rows = shown_rows(app)
        assert {"tree", "json", "right"} <= {p.id for p in rows} and "Form" in {p.title for p in rows}
        SEEN.update(p.id for p in rows)
        for p in rows:
            app.main.query_one("#tabs", TabbedContent).active = "formtab"
            await settled(pilot)
            field = first_field(app)
            field.focus()
            await settled(pilot)
            text = field.value
            await press(pilot, "escape")  # leaves the field, to its panel
            assert not in_field(app) and field.value == text
            await press(pilot, p.key)
            assert focused_in(app, p), f"{kind}: {p.key} -> {app.focused}"

    drive(editor_app(data) if kind in RECORD_KINDS else make_app(data), t)


@pytest.mark.tui_editor
def test_every_row_was_seen(data):
    """Across the kinds above, no row of the editor's tables is stale (it had a widget in some run): the presenter's
    PANELS, and panes.py's rows of the native forms."""
    async def t(app, pilot):
        for kind in KINDS:
            await open_kind(app, pilot, kind)
            SEEN.update(p.id for p in shown_rows(app))
            SEEN.update(p.id for p in EP.EDITOR_PANELS if PC.widget_of(app, p) is not None or p in EP.TABBED)

    drive(make_app(data), t)
    assert SEEN == {p.id for p in (*PE.EDITOR_PANELS, *EP.EDITOR_PANELS)}


def test_esc_from_a_field_lands_on_the_form_then_the_tree(data):
    async def t(app, pilot):
        await open_kind(app, pilot, "action")
        name = app.main.query_one("#form").query(Input).first()
        name.focus()
        await settled(pilot)
        before = name.value
        await press(pilot, "escape", "t")
        assert app.focused is app.main.query_one("#tree") and name.value == before
        assert app.main.query_one("#tree").border_title == "Records (t)"
        name.focus()
        await press(pilot, "escape")
        assert app.focused is app.main.query_one("#form")

    drive(editor_app(data), t)


def test_typing_is_not_stolen(data):
    async def t(app, pilot):
        await open_kind(app, pilot, "action")
        name = app.main.query_one("#form").query(Input).first()
        name.focus()
        await settled(pilot)
        name.value = ""
        await press(pilot, *"bite")
        assert name.value == "bite" and app.focused is name

    drive(editor_app(data), t)


def test_the_json_tab(data):
    async def t(app, pilot):
        await open_kind(app, pilot, "action")
        tabs = app.main.query_one("#tabs", TabbedContent)
        assert str(tabs.get_tab("formtab").label) == "Form (F)" and str(tabs.get_tab("jsontab").label) == "JSON (n)"
        app.main.query_one("#tree").focus()
        await press(pilot, "n")
        assert active_tab(app) == "jsontab" and app.focused is app.main.query_one("#json", TextArea)
        assert problems(app) == []
        await press(pilot, "escape")  # the text holds no panel: the tree
        assert app.focused is app.main.query_one("#tree")
        await press(pilot, "F")
        assert active_tab(app) == "formtab" and app.focused is app.main.query_one("#form")

    drive(editor_app(data), t)


def test_the_painter_after_a_field(data):
    async def t(app, pilot):
        await open_kind(app, pilot, "map")
        first_field(app).focus()
        await settled(pilot)
        await press(pilot, "escape", "M")
        painter = app.main.query_one("#painter")
        assert app.focused is painter and painter.border_title == "Map (M)"
        await press(pilot, "space")  # nothing to drop here: Esc keeps the painter's focus
        await press(pilot, "escape")
        assert app.focused is painter

    drive(editor_app(data), t)


def test_a_panel_that_is_not_there(data):
    async def t(app, pilot):
        await open_kind(app, pilot, "action")
        seen = []
        app.notify = lambda message, **kw: seen.append(message)
        app.main.query_one("#tree").focus()
        await press(pilot, "M")
        assert app.focused is app.main.query_one("#tree")
        assert seen and "map" in seen[-1]

    drive(editor_app(data), t)


def test_an_open_choice_closes_first(data):
    async def t(app, pilot):
        await open_kind(app, pilot, "action")
        attacker = app.main.query_one("#attacker", Select)
        attacker.focus()
        await settled(pilot)
        await press(pilot, "enter")
        assert attacker.expanded
        await press(pilot, "escape")
        assert not attacker.expanded and app.focused.id != "json"
        await press(pilot, "escape")
        assert app.focused is app.main.query_one("#right")

    drive(editor_app(data), t)


def test_esc_in_a_dialog_still_cancels(data):
    async def t(app, pilot):
        await open_kind(app, pilot, "action")
        app.rows["cost"].query_one(Input).value = "2"
        await settled(pilot)
        app.rows["cost"].query_one(Input).focus()
        await press(pilot, "ctrl+q")  # unsaved: asks first
        assert isinstance(app.screen, EH.ConfirmScreen)
        await press(pilot, "escape")  # the dialog's own Esc: cancel, the editor stays
        assert len(app.screen_stack) == 1 and app.is_running

    drive(editor_app(data), t)


@pytest.mark.tui_editor
def test_the_tree_buttons_line_up(data):
    """Only Textual shows it: each tool button's label starts at the same cell (Button's own rendering)."""

    async def t(app, pilot):
        buttons = {b.id: b for b in app.main.query("#tools Button")}
        assert len(buttons) == 7
        for b in buttons.values():
            assert str(b.styles.text_align) == "left"
        # each label starts at the same cell offset in its button, whatever its length and column
        from textual.geometry import Region

        def offset(b):
            lines = [s.text for s in b.render_lines(Region(0, 0, b.size.width, b.size.height))]
            return next(t.index(str(b.label).strip()) for t in lines if str(b.label).strip() in t)

        start = {i: offset(b) for i, b in buttons.items()}
        assert len(set(start.values())) == 1, start

    drive(make_app(data), t, size=(160, 50))
