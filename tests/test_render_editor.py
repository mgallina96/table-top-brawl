"""The editor's components laid out and drawn without Textual (`web-editor-records`, task 1.5).

The layout engine and the renderer hold the tree, the tabs, a section, a choice closed and open, a tick box, an
integer field, a code editor and a tooltip equal to Textual's own widgets: a probe presenter is drawn by the adapter
in Textual and by the harness, and every widget's region and every cell are compared. They start an app, so they
carry `tui_fight` like the other parity tests.
"""

from __future__ import annotations

import asyncio

import pytest
from rich.text import Text

from fights.present import kit as K
from fights.present import layout as L
from fights.present import render as RD
from fights.present.presenter import Presenter, Program
from fights.ui import presenter_host as PH
from parity import differences, drawn, report, textual_cells
from present import Harness
from tui import press, settled, until

SIZE = (100, 34)
# the editor's own looks for the parts (EditorApp.CSS's Input, SelectCurrent and Tick rules)
PLACEHOLDER = {"placeholder": {"color": "$text-disabled", "text-style": "italic"}}
CHOICE = {
    "label": {"color": "$text-disabled", "text-style": "italic"},
    "label-value": {"color": "$foreground", "text-style": "none"},
}
TICK = {
    "button": {"color": "$text-muted", "background": "transparent"},
    "label": {"color": "$text-muted"},
    "button-on": {"color": "$text-success", "text-style": "bold"},
    "label-on": {"color": "$foreground", "text-style": "bold"},
}


class Probe(Presenter):
    """The editor's components in one view, as the editor lays them out (a tree on the left, tabs in the middle)."""

    def __init__(self, focus: str = "tree", values: dict[str, str] | None = None, *, compact: bool = False) -> None:
        super().__init__()
        self.compact = compact  # the fields as the editor's form builds them (compact=True)
        self.values.update(values or {})
        self.focused = focus
        self.cursors["tree"] = "owner:aida"
        self.expanded["tree"] = {"group:sheet", "owner:aida", "category:aida:strike"}

    def tree(self) -> K.Tree:
        open_nodes = self.expanded["tree"]

        def node(nid: str, label: str | Text, kids: tuple = ()) -> K.TreeNode:
            return K.TreeNode(nid, label, kids, expanded=nid in open_nodes, allow_expand=bool(kids) or None)

        strikes = tuple(
            node(f"action:aida:{n}", Text.assemble(n, (" *", "yellow")) if n == "jab" else n)
            for n in ("haymaker", "jab", "hook")
        )
        aida = node(
            "owner:aida",
            "Aida Grassi",
            (
                node("category:aida:strike", "strike (3)", strikes),
                node("category:aida:grapple", "grapple", (node("action:aida:x", "x"),)),
            ),
        )
        bob = node("owner:bob", Text("Bob (from base)", style="dim"), (node("action:bob:jab", "jab"),))
        return K.Tree(
            id="tree",
            nodes=(
                node("group:sheet", "Fighters", (aida, bob)),
                node("group:object", "Objects", (node("o", "katana"),)),
            ),
            cursor=self.cursors.get("tree"),
            style={"height": "1fr", "border": "round $primary"},
        )

    def form(self) -> K.Component:
        label = {"width": "22", "color": "$text-muted"}
        line = {"height": "auto"}
        rows = (
            K.Row(
                K.Static("name", id="l-name", style=label),
                K.Input(
                    id="name", value=self.values.get("name", "Haymaker"), compact=self.compact, style={"width": "1fr"}
                ),
                id="row-name",
                style=line,
            ),
            K.Row(
                K.Static("cost", id="l-cost", style=label),
                K.Input(
                    id="cost",
                    type=K.INTEGER,
                    value=self.values.get("cost", ""),
                    placeholder="none (e.g. 2)",
                    parts=PLACEHOLDER,
                    compact=self.compact,
                    style={"width": "12"},
                ),
                id="row-cost",
                style=line,
            ),
            K.Row(
                K.Static("stat", id="l-stat", style=label),
                K.Select(
                    id="stat",
                    options=(("STR", "STR"), ("DEX", "DEX"), ("CON", "CON")),
                    value=self.values.get("stat", K.BLANK),
                    prompt="none",
                    parts=CHOICE,
                    expanded=self.opened.get("stat", False),
                    compact=self.compact,
                    style={"width": "1fr"},
                ),
                id="row-stat",
                style=line,
            ),
            K.Row(
                K.Static("ranged", id="l-ranged", style=label),
                K.Checkbox(
                    id="ranged",
                    label="",
                    value=self.ticked("ranged"),
                    parts=TICK,
                    compact=self.compact,
                    style={"width": "6", "background": "transparent"},
                ),
                id="row-ranged",
                style=line,
            ),
            K.Grid(
                *(
                    K.Checkbox(
                        id=f"t{i}",
                        label=name,
                        value=self.ticked(f"t{i}"),
                        parts=TICK,
                        compact=self.compact,
                        style={"width": "1fr", "background": "transparent"},
                    )
                    for i, name in enumerate(("melee", "reach", "ranged", "thrown", "area"))
                ),
                id="ticks",
                style={"grid-size": "4", "grid-gutter": "0 1", "height": "auto", "width": "1fr"},
            ),
        )
        basics = K.Collapsible(
            id="sec-basics",
            title="Basics",
            collapsed=not self.opened.get("sec-basics", True),
            body=rows,
            style={"height": "auto", "padding": "0 0 0 1"},
            parts={"contents": {"padding": "0 0 0 1"}},
        )
        reasons = K.Collapsible(
            id="sec-reasons",
            title="Reasons",
            collapsed=not self.opened.get("sec-reasons", False),
            body=(K.Static("why"),),
            style={"height": "auto", "padding": "0 0 0 1"},
            parts={"contents": {"padding": "0 0 0 1"}},
        )
        return K.Pane(body=(basics, reasons), id="form", scroll=True, style={"padding": "0 1"}, classes="")

    def view(self) -> K.Root:
        tabs = ("formtab", "jsontab")
        active = tabs[self.highlighted.get("tabs") or 0]
        center = K.Tabs(
            id="tabs",
            active=active,
            style={"height": "1fr"},
            panes=(
                K.TabPane("formtab", "Form", (K.Switcher(id="forms", current="form", body=(self.form(),)),)),
                K.TabPane(
                    "jsontab",
                    "JSON",
                    (K.CodeEditor(id="json", text='{\n  "name": "Haymaker"\n}', style={"height": "1fr"}),),
                ),
            ),
        )
        tool = {"width": "100%", "min-width": "6", "content-align": "left middle", "text-align": "left"}
        tools = K.Grid(
            *(
                K.Button(
                    id=f"b-{n.lower()}",
                    label=n,
                    compact=True,
                    variant="error" if n == "Delete" else "default",
                    style=tool,
                )
                for n in ("New", "Copy", "Export", "Delete", "Folder", "Rename", "Move")
            ),
            id="tools",
            style={"height": "2", "grid-size": "4", "grid-columns": "1fr", "grid-gutter": "0 1"},
        )
        middle = K.Static("centred", id="middle", style={"height": "3", "content-align": "left middle"})
        left = K.Column(self.tree(), tools, middle, id="left", style={"width": "36"})
        help_line = K.Static("name: what the action is called", id="help", tooltip="The field's help")
        return K.Root(K.Row(left, K.Column(center, help_line, id="center", style={"width": "1fr"}), id="main"))


class One(Program):
    TITLE = "Probe"
    BINDINGS = ()
    PALETTE = False

    def __init__(self, presenter: Presenter) -> None:
        self.presenter = presenter

    def first(self) -> Presenter:
        return self.presenter


def textual_side(make, keys, *, hover: tuple[int, int] | None = None):
    """The probe under the adapter after `keys`: (its cells, each named widget's region, the presenter)."""
    app = PH.PresenterApp(One(make()))
    out: dict = {}

    async def go():
        async with app.run_test(size=SIZE, tooltips=hover is not None) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            for key in keys:
                await press(pilot, key)
            if hover is not None:
                await pilot.hover(offset=hover)
                await until(pilot, lambda: app.screen.query_one("#textual-tooltip").display, what="the tooltip")
            await settled(pilot)
            out["cells"] = textual_cells(app)
            out["regions"] = {w.id: tuple(w.region) for w in app.screen.walk_children() if w.id is not None}

    asyncio.run(go())
    return out["cells"], out["regions"]


def kit_side(make, keys, *, hover: tuple[int, int] | None = None) -> Harness:
    h = Harness(One(make()), SIZE)
    h.press(*keys)
    if hover is not None:
        h.draw_state().mouse = hover
    return h


CASES = {
    "tree focused": (lambda: Probe("tree"), ["down", "down"]),
    "tree blurred": (lambda: Probe("name"), []),
    "a section focused": (lambda: Probe("sec-basics"), []),
    "a section closed": (lambda: Probe("sec-basics"), ["enter"]),
    "an integer field": (lambda: Probe("cost"), ["4", "x", "2"]),
    "a choice focused": (lambda: Probe("stat"), []),
    "a choice open": (lambda: Probe("stat"), ["enter", "down"]),
    "a choice picked": (lambda: Probe("stat"), ["enter", "down", "down", "enter"]),
    "a text field focused: its text selected": (lambda: Probe("name"), []),
    "typing over the selected text": (lambda: Probe("name"), ["x", "y"]),
    "backspace on the selected text": (lambda: Probe("name"), ["backspace", "z"]),
    "tab into a field selects it, a refused key keeps it": (
        lambda: Probe("cost", {"cost": "12"}),
        ["shift+tab", "tab", "a", "5", "1"],
    ),
    "compact fields, a text field focused": (lambda: Probe("name", compact=True), []),
    "compact fields, an integer typed": (lambda: Probe("cost", compact=True), ["4", "2"]),
    "compact fields, a choice focused": (lambda: Probe("stat", compact=True), []),
    "compact fields, a choice open": (lambda: Probe("stat", compact=True), ["enter", "down"]),
    "compact fields, a choice picked": (lambda: Probe("stat", compact=True), ["enter", "down", "enter"]),
    "compact fields, a tick focused": (lambda: Probe("ranged", compact=True), ["space"]),
    "compact fields, a labelled tick": (lambda: Probe("t2", compact=True), ["space", "tab"]),
    "a tick": (lambda: Probe("ranged"), ["space"]),
    "a labelled tick focused": (lambda: Probe("t2"), ["space"]),
    "a labelled tick off, focused": (lambda: Probe("t1"), []),
    "nothing on the tree": (lambda: Probe("tree"), ["shift+left", "space"]),
    "a tool focused": (lambda: Probe("b-delete"), []),
    "the tab bar": (lambda: Probe("tabs"), []),
    "the json tab": (lambda: Probe("tabs"), ["right"]),
}


@pytest.mark.tui_fight
@pytest.mark.parametrize("case", list(CASES))
def test_the_editors_components_laid_out_and_drawn(case):
    make, keys = CASES[case]
    cells, regions = textual_side(make, keys)
    h = kit_side(make, keys)
    rects = {k: tuple(v) for k, v in h.layout().rects.items()}
    ids = set(K.by_id(h.presenter.view())) | {"formtab", "jsontab"}
    shown = {k: v for k, v in regions.items() if k in ids and v[2] and v[3]}  # Textual's hidden have no size
    assert {k: rects.get(k) for k in shown} == shown
    assert not {k for k in rects if k in ids} - set(shown), "laid out but hidden in Textual"
    grid, _ = drawn(h)
    assert not differences(cells, grid.cells), report(cells, grid.cells)


@pytest.mark.tui_fight
def test_a_tooltip_on_a_component():
    def make() -> Probe:
        return Probe("name")

    h = kit_side(make, [])
    help_rect = h.rect("help")
    at = (help_rect.x + 3, help_rect.y)
    cells, _ = textual_side(make, [], hover=at)
    h.draw_state().mouse = at
    grid, _ = drawn(h)
    assert any("The field's help" in row for row in grid.text())
    assert not differences(cells, grid.cells), report(cells, grid.cells)


def test_parts_outside_the_widgets_are_refused():
    with pytest.raises(ValueError, match="no such parts"):
        K.Static("x", id="x", parts={"contents": {}})
    css = PH.stylesheet(K.Root(K.Checkbox(id="t", parts=TICK)), "S")
    assert "#t.-on > .toggle--button { color: $text-success; text-style: bold; }" in css


def probe_state(p: Probe) -> tuple:
    return (
        p.cursors.get("tree"),
        sorted(p.expanded["tree"]),
        dict(p.opened),
        p.values.get("stat", K.BLANK),
        p.ticked("t1"),
        p.highlighted.get("tabs") or 0,
        p.focused,
    )


@pytest.mark.tui_fight
def test_clicks_on_the_editors_components():
    """The same clicks at the same cells (an arrow, a node, a section's title, a choice and its option, a tick box,
    a tab) leave the presenter in the same state in Textual and in the harness (its clicks through the layout)."""
    h = Harness(One(Probe("name")), SIZE)
    tree = h.layout().of("tree").content
    stat = h.rect("stat")
    title = h.rect("sec-basics")
    cells = [
        (tree.x + 4, tree.y + 7),  # Bob's arrow (the eighth line: Fighters, Aida, strike, three, grapple, Bob)
        (tree.x + 10, tree.y + 2),  # strike's label: the cursor there, and it closes
        (stat.x + 3, stat.y + 1),  # the choice opens
        (stat.x + 3, stat.y + 3 + 1 + 2),  # its third option (the prompt, STR, DEX)
        (h.rect("t1").x + 2, h.rect("t1").y + 1),
        (title.x + 3, title.y + 1),  # Basics closes
    ]
    kit = []
    for at in cells:
        h.click_at(*at)
        kit.append(probe_state(h.presenter))
    app = PH.PresenterApp(One(Probe("name")))
    textual = []

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            for at in cells:
                await pilot.click(offset=at)
                await settled(pilot)
                textual.append(probe_state(app.presenter))

    asyncio.run(go())
    assert kit == textual
    assert kit[3][3] == "DEX" and "owner:bob" in kit[0][1]


@pytest.mark.tui_fight
def test_a_field_focused_by_a_click_is_not_selected():
    """Typing into a field just clicked (past its text) adds to it in both hosts; after Tab it replaces it."""
    h = Harness(One(Probe("tree")), SIZE)
    name = h.layout().of("name").content
    at = (name.x + len("Haymaker") + 3, name.y)
    h.click_at(*at)
    h.press("x")
    kit = [h.presenter.values.get("name")]
    h.press("tab", "shift+tab", "y")
    kit.append(h.presenter.values.get("name"))
    app = PH.PresenterApp(One(Probe("tree")))
    textual: list = []

    async def go():
        async with app.run_test(size=SIZE) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            await pilot.click(offset=at)
            await settled(pilot)
            await press(pilot, "x")
            textual.append(app.presenter.values.get("name"))
            for key in ("tab", "shift+tab", "y"):
                await press(pilot, key)
            textual.append(app.presenter.values.get("name"))

    asyncio.run(go())
    assert kit == textual == ["Haymakerx", "y"]
