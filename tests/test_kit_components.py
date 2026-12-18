"""The editor's kit components (`web-editor-records`): their behaviour held to Textual's, scoped bindings, worker
progress, no native slot, the harness's editor helpers.

The parity tests drive Textual's widget and `fights.present.behave` with the same keys and compare after each one;
they start an app, so they carry `tui_fight` like the adapter's tests. The rest run on the harness, no marker.
"""

from __future__ import annotations

import asyncio

import pytest
from textual.widgets import Input, Static, Tree

from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter, Program
import frozen as FZ
from fights.ui import presenter_host as PH
from present import Harness
from test_presenters import drive_textual
from tui import settled, until

# ---------------------------------------------------------------------- the tree


GROUPS = (("g0", 12, True), ("g1", 14, False), ("g2", 11, True))  # three groups, the second closed: forty nodes


class KitTree:
    """A kit tree with its state (cursor, open nodes) applied from its events, as a presenter keeps it."""

    def __init__(self) -> None:
        self.cursor: str | None = None
        self.open = {g for g, _, opened in GROUPS if opened}

    def view(self) -> K.Tree:
        nodes = tuple(
            K.TreeNode(
                g,
                g,
                tuple(K.TreeNode(f"{g}.{i}", f"leaf {i}", allow_expand=False) for i in range(n)),
                expanded=g in self.open,
            )
            for g, n, _ in GROUPS
        )
        return K.Tree(id="tree", nodes=nodes, cursor=self.cursor)

    def apply(self, events: list) -> None:
        for e in events:
            if isinstance(e, EV.NodeHighlighted):
                self.cursor = e.node
            elif isinstance(e, EV.NodeToggled):
                (self.open.add if e.expanded else self.open.discard)(e.node)

    def read(self) -> tuple:
        return self.cursor, sorted(self.open)


def textual_tree() -> Tree:
    tree = Tree("root", id="probe")
    tree.show_root = False
    tree.root.expand()
    for g, n, opened in GROUPS:
        node = tree.root.add(g, data=g, expand=opened)
        for i in range(n):
            node.add_leaf(f"leaf {i}", data=f"{g}.{i}")
    return tree


def read_textual_tree(w: Tree) -> tuple:
    cursor = w.cursor_node.data if w.cursor_node is not None else None
    opened = sorted(n.data for n in w.root.children if n.is_expanded)
    return cursor, opened


def drive_tree(keys: list[str]) -> list:
    """The keys on the kit's tree; each one's (cursor, open nodes) after it."""
    kit, seen = KitTree(), []
    for key in keys:
        kit.apply(BH.answer(kit.view(), key, 18) or [])  # the probe app's tree is 18 lines high (60x20, no border)
        seen.append(kit.read())
    return seen


@pytest.mark.tui_fight
def test_forty_nodes_two_closed(snapshot):
    keys = ["down"] * 5 + ["space"] + ["down"] * 3 + ["shift+up", "enter", "up"]
    FZ.check(snapshot, keys, drive_tree(keys), lambda: drive_textual(textual_tree(), keys, read_textual_tree))
    assert sum(n for _, n, _ in GROUPS) + len(GROUPS) == 40


@pytest.mark.tui_fight
def test_the_trees_other_keys(snapshot):
    keys = [
        "down",
        "shift+down",
        "shift+down",
        "shift+down",
        "shift+right",
        "end",
        "shift+left",
        "space",
        "pagedown",
        "home",
        "shift+space",
        "shift+space",
        "down",
        "space",
        "up",
        "pageup",
    ]
    FZ.check(snapshot, keys, drive_tree(keys), lambda: drive_textual(textual_tree(), keys, read_textual_tree))


def test_a_click_on_a_node_and_on_its_arrow():
    tree = KitTree()
    tree.apply(BH.click(tree.view(), "g0.3"))
    assert tree.cursor == "g0.3"
    tree.apply(BH.click(tree.view(), ">g1"))
    assert tree.cursor == "g0.3" and "g1" in tree.open
    tree.apply(BH.click(tree.view(), "g2"))  # on the label: the cursor there, selected, toggled (auto_expand)
    assert tree.cursor == "g2" and "g2" not in tree.open


# ---------------------------------------------------------------------- an integer field


@pytest.mark.tui_fight
def test_letters_in_a_number(snapshot):
    keys = ["1", "a", "minus", "2"]
    field, kit = K.Input(id="n", type=K.INTEGER), []
    for key in keys:
        for event in BH.answer(field, key) or []:
            field.value = event.value
        kit.append(field.value)
    FZ.check(snapshot, keys, kit, lambda: drive_textual(Input(type="integer", id="probe"), keys, lambda w: w.value))
    assert kit[-1] == "12"


# ---------------------------------------------------------------------- sections, tabs, choices, ticks


def test_a_section_tabs_a_choice_and_a_tick():
    assert BH.answer(K.Collapsible(id="roll", title="Roll", collapsed=False), "enter") == [
        EV.NodeToggled("roll", "", expanded=False)
    ]
    tabs = K.Tabs(id="tabs", panes=(K.TabPane("form", "Form"), K.TabPane("json", "JSON")), active="form")
    assert BH.answer(tabs, "right") == [EV.Highlighted("tabs", "json", 1)]
    assert BH.answer(tabs, "left") == [EV.Highlighted("tabs", "json", 1)]  # wrapping
    choice = K.Select(id="stat", options=(("STR", "STR"), ("DEX", "DEX")), value="DEX", prompt="none")
    assert BH.answer(choice, "enter") == [EV.NodeToggled("stat", "", expanded=True), EV.Highlighted("stat", "DEX", 2)]
    choice.expanded = True
    assert BH.answer(choice, "up", highlighted=2) == [EV.Highlighted("stat", "STR", 1)]
    assert BH.answer(choice, "enter", highlighted=1) == [
        EV.Changed("stat", "STR"),
        EV.NodeToggled("stat", "", expanded=False),
    ]
    assert BH.answer(choice, "escape", highlighted=1) == [EV.NodeToggled("stat", "", expanded=False)]
    assert BH.answer(K.Checkbox(id="t", value=False), "space") == [EV.Toggled("t", "t", on=True)]


def test_only_the_shown_parts_take_the_focus():
    view = K.Root(
        K.Collapsible(id="sec", title="Basics", collapsed=True, body=(K.Input(id="name"),)),
        K.Switcher(
            id="forms", current="b", body=(K.Column(K.Input(id="in-a"), id="a"), K.Column(K.Input(id="in-b"), id="b"))
        ),
        K.Tabs(
            id="tabs",
            panes=(
                K.TabPane("form", "Form", (K.Button(id="go"),)),
                K.TabPane("json", "JSON", (K.CodeEditor(id="json"),)),
            ),
            active="json",
        ),
    )
    ids = [c.id for c in K.shown_walk(view) if c.focusable]
    assert ids == ["sec", "in-b", "tabs", "json"]


# ---------------------------------------------------------------------- scoped bindings, progress


class Scoped(Presenter):
    """A tree in a pane whose `m` marks, beside a code editor: the pane's binding acts only inside it."""

    def __init__(self) -> None:
        super().__init__()
        self.focused = "tree"
        self.marks: list[str | None] = []
        self.text = ""

    def view(self) -> K.Root:
        tree = K.Tree(id="tree", nodes=(K.TreeNode("pete", "Pete Rammer"),), cursor=self.cursors.get("tree", "pete"))
        pane = K.Pane(title="Records", key="t", body=(tree,), id="left", bindings=(KY.Binding("m", "mark"),))
        return K.Root(pane, K.CodeEditor(id="json", text=self.values.get("json", "")))

    def action_mark(self) -> None:
        self.marks.append(self.cursors.get("tree", "pete"))


def test_a_binding_scoped_to_a_pane():
    h = Harness(Scoped(), size=(80, 20))
    h.press("m")
    assert h.presenter.marks == ["pete"]
    h.presenter.focused = "json"
    h.press("m")
    assert h.presenter.marks == ["pete"]
    assert h.find("json").text == "m"


class Ladder(Presenter):
    """A worker run with progress: what reaches the presenter, in order."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list = []

    def view(self) -> K.Root:
        return K.Root(K.Static("ladder", id="s"))

    def mounted(self) -> None:
        def climb(post) -> int:
            post(1)
            post(2)
            return 3

        self.ctx.run_worker(climb, "ladder", progress=True)

    def on_worker_progress(self, event: EV.WorkerProgress) -> None:
        self.seen.append(("progress", event.value))

    def on_worker_done(self, event: EV.WorkerDone) -> None:
        self.seen.append(("done", event.result))


EXPECTED = [("progress", 1), ("progress", 2), ("done", 3)]


def test_progress_before_the_result():
    h = Harness(Ladder())
    assert h.run_workers() == 1
    assert h.presenter.seen == EXPECTED


def test_progress_before_the_result_on_the_web_host():
    from fights.web import host as WH

    class One(Program):
        def first(self) -> Presenter:
            return Ladder()

    async def go() -> list:
        session = WH.Session(One(), (80, 20))
        while len(session.presenter.seen) < len(EXPECTED):
            await asyncio.sleep(0.01)
        return session.presenter.seen

    assert asyncio.run(asyncio.wait_for(go(), 5)) == EXPECTED


class LadderApp(PH.PresenterApp):
    def __init__(self) -> None:
        class One(Program):
            def first(self) -> Presenter:
                return Ladder()

        super().__init__(One())


@pytest.mark.tui_fight
def test_progress_before_the_result_in_textual():
    app = LadderApp()

    async def go():
        async with app.run_test(size=(60, 20)) as pilot:
            await until(pilot, lambda: app.ready)
            await until(pilot, lambda: len(app.presenter.seen) == len(EXPECTED))
            assert app.presenter.seen == EXPECTED

    asyncio.run(go())


# ---------------------------------------------------------------------- no native slot


def test_no_native_slot():
    """ui-presenters, "No native slot" (web-editor-scenarios): the kit has no Native component and the adapter fills
    no slot with an app's widget."""
    assert not hasattr(K, "Native")
    assert not hasattr(PH.PresenterScreen, "native") and not hasattr(PH.PresenterScreen, "native_widgets")


# ---------------------------------------------------------------------- the harness's helpers


class Form(Presenter):
    """A field, a choice, a tick, a tree and a code editor, their values from the presenter's state."""

    def __init__(self) -> None:
        super().__init__()
        self.focused = "tree"

    def view(self) -> K.Root:
        group = K.TreeNode(
            "group", "Actions", (K.TreeNode("jab", "jab"),), expanded="group" in self.expanded.get("tree", set())
        )
        return K.Root(
            K.Tree(id="tree", nodes=(group,), cursor=self.cursors.get("tree")),
            K.Input(id="cost", type=K.INTEGER, value=self.values.get("cost", "")),
            K.Select(
                id="stat",
                options=(("STR", "STR"),),
                value=self.values.get("stat", K.BLANK),
                expanded=self.opened.get("stat", False),
            ),
            K.Checkbox(id="tick", value=self.ticked("tick")),
            K.CodeEditor(id="json", text=self.values.get("json", '{"cost": 1}')),
        )


def test_the_harness_drives_the_editors_components():
    h = Harness(Form(), size=(80, 20))
    h.tree_to("tree", "jab")
    assert h.find("tree").cursor == "jab" and "group" in h.presenter.expanded["tree"]
    h.set_field("cost", "4")
    h.pick("stat", "STR")
    h.tick("tick")
    h.edit_code("json", 9, 10, "2")
    assert (h.find("cost").value, h.find("stat").value, h.find("tick").value) == ("4", "STR", True)
    assert h.find("json").text == '{"cost": 2}'
    h.click("stat")
    assert h.presenter.opened["stat"] is True
    h.click("stat", K.BLANK)
    assert h.presenter.values["stat"] == K.BLANK and h.presenter.opened["stat"] is False


# ---------------------------------------------------------------------- the adapter draws them


class EditorKit(Presenter):
    """Every editor component in one view, their state kept as a presenter keeps it (the adapter's probe)."""

    def __init__(self) -> None:
        super().__init__()
        self.focused = "tree"
        self.marks: list[str | None] = []
        self.picked: list[str] = []
        self.version = 1
        self.extra: tuple = ()

    def view(self) -> K.Root:
        open_nodes = self.expanded.setdefault("tree", {"g0"})
        nodes = (
            tuple(
                K.TreeNode(
                    g,
                    g,
                    tuple(K.TreeNode(f"{g}.{i}", f"leaf {i}", allow_expand=False) for i in range(3)),
                    expanded=g in open_nodes,
                )
                for g in ("g0", "g1")
            )
            + self.extra
        )
        tree = K.Tree(id="tree", nodes=nodes, cursor=self.cursors.get("tree"), style={"height": "10"})
        left = K.Pane(
            title="Records",
            key="t",
            body=(tree,),
            id="left",
            bindings=(KY.Binding("m", "mark"),),
            style={"width": "30"},
        )
        section = K.Collapsible(
            id="sec",
            title="Basics",
            collapsed=not self.opened.get("sec", True),
            body=(
                K.Checkbox(id="tick", label="ranged", value=self.ticked("tick")),
                K.Select(
                    id="stat",
                    options=(("STR", "STR"), ("DEX", "DEX")),
                    value=self.values.get("stat", K.BLANK),
                    prompt="none",
                    expanded=self.opened.get("stat", False),
                ),
                K.Input(id="cost", type=K.INTEGER, value=self.values.get("cost", "")),
            ),
        )
        tabs = ("formtab", "jsontab")
        active = tabs[self.highlighted.get("tabs") or 0]
        center = K.Tabs(
            id="tabs",
            active=active,
            panes=(
                K.TabPane(
                    "formtab", "Form", (K.Switcher(id="forms", current="fa", body=(K.Column(section, id="fa"),)),)
                ),
                K.TabPane(
                    "jsontab",
                    "JSON",
                    (K.CodeEditor(id="json", text=self.values.get("json", "{}"), version=self.version),),
                ),
            ),
        )
        grid = K.Grid(
            K.Button(id="new", label="New"),
            K.Button(id="copy", label="Copy"),
            id="tools",
            style={"grid-size": "2", "height": "3"},
        )
        return K.Root(K.Row(left, K.Column(center, grid, id="center"), id="main"))

    def action_mark(self) -> None:
        self.marks.append(self.cursors.get("tree"))

    def on_pressed(self, event: EV.Pressed) -> None:
        self.picked.append(event.target)

    def state(self) -> tuple:
        return (
            self.cursors.get("tree"),
            sorted(self.expanded.get("tree", ())),
            self.opened.get("sec", True),
            self.highlighted.get("tabs") or 0,
            self.ticked("tick"),
            self.values.get("stat", K.BLANK),
            self.values.get("cost", ""),
            list(self.marks),
            list(self.picked),
        )


class KitApp(PH.PresenterApp):
    def __init__(self) -> None:
        class One(Program):
            def first(self) -> Presenter:
                return EditorKit()

        super().__init__(One())


# (focus, keys): the same in Textual's widgets and the kit's behaviours
STEPS = [
    ("tree", ["down", "down", "m", "enter", "down", "m"]),
    ("sec", ["enter", "enter"]),
    ("tick", ["space"]),
    ("cost", ["1", "a", "2"]),
    ("stat", ["enter", "down", "down", "enter"]),
    ("new", ["enter"]),
    ("tabs", ["right"]),
]


@pytest.mark.tui_fight
def test_the_adapter_draws_the_editors_components(snapshot):
    """The same keys on the editor's components leave the presenter in the state Textual's widgets left it in."""
    h = Harness(EditorKit(), size=(100, 30))
    seen_kit = []
    for focus, keys in STEPS:
        h.presenter.focused = focus
        h.press(*keys)
        seen_kit.append(h.presenter.state())
    FZ.check(snapshot, [f"{focus} {' '.join(keys)}" for focus, keys in STEPS], seen_kit, lambda: textual_states())
    assert seen_kit[-1][7] == ["g0.0", "g0.1"] and seen_kit[-1][3] == 1 and seen_kit[-1][5] == "DEX"


def textual_states() -> list:
    """STEPS in the adapter's app: each component is its Textual widget (by id); the presenter's state after each."""
    from textual.containers import Grid
    from textual.widgets import Collapsible, ContentSwitcher, Select, TabbedContent, TextArea

    from fights.ui.ticks import Tick

    app = KitApp()
    seen_textual = []

    async def go():
        async with app.run_test(size=(100, 30)) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            kinds = {
                "tree": Tree,
                "sec": Collapsible,
                "tick": Tick,
                "stat": Select,
                "cost": Input,
                "tabs": TabbedContent,
                "forms": ContentSwitcher,
                "json": TextArea,
                "tools": Grid,
            }
            for cid, kind in kinds.items():
                assert isinstance(app.screen.query_one(f"#{cid}"), kind), cid
            for focus, keys in STEPS:
                app.presenter.focused = focus
                app.screen.redraw()
                await settled(pilot)
                for key in keys:
                    await pilot.press(key)
                    await settled(pilot)
                seen_textual.append(app.presenter.state())

    asyncio.run(go())
    return seen_textual


@pytest.mark.tui_fight
def test_the_view_drives_the_widgets():
    """A state the presenter sets is the widgets': the cursor, an opened node, a section, a tick, a choice, a tab,
    a new text (its version up); then a tree with a new node rebuilt in the same widget, the cursor on it."""
    from textual.widgets import Collapsible, Select, TabbedContent, TextArea

    from fights.ui.ticks import Tick

    app = KitApp()

    async def go():
        async with app.run_test(size=(100, 30)) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            p = app.presenter
            p.cursors["tree"] = "g0.2"
            p.expanded["tree"] = {"g0", "g1"}
            p.opened["sec"] = False
            p.selected["tick"] = ["tick"]
            p.values["stat"] = "DEX"
            p.values["json"] = '{"cost": 4}'
            p.version = 2
            p.highlighted["tabs"] = 1
            app.screen.redraw()
            await settled(pilot)
            tree = app.screen.query_one("#tree", Tree)
            assert tree.cursor_node.data == "g0.2"
            assert [n.is_expanded for n in tree.root.children] == [True, True]
            assert app.screen.query_one("#sec", Collapsible).collapsed
            assert app.screen.query_one("#tick", Tick).value is True
            assert app.screen.query_one("#stat", Select).value == "DEX"
            assert app.screen.query_one("#tabs", TabbedContent).active == "jsontab"
            assert app.screen.query_one("#json", TextArea).text == '{"cost": 4}'
            state = p.state()
            assert state[4] is True and state[5] == "DEX" and state[3] == 1  # no echo changed them back
            p.extra = (K.TreeNode("g2", "g2 (new)", allow_expand=False),)
            p.cursors["tree"] = "g2"
            app.screen.redraw()
            await settled(pilot)
            assert [str(n.label) for n in tree.root.children] == ["g0", "g1", "g2 (new)"]
            assert tree.cursor_node.data == "g2"
            assert app.screen.query_one("#tree", Tree) is tree

    asyncio.run(go())


@pytest.mark.tui_fight
def test_a_focused_field_has_its_text_selected(snapshot):
    """Focused, a field's text is selected (Textual's select_on_focus): a refused key keeps it, a digit replaces it,
    then typing adds; backspace on a selected text empties it."""
    keys = ["a", "7", "1", "backspace"]

    def refocus(w: Input) -> None:  # the value in, then the focus in again (Textual selects on that focus)
        w.value = "34"
        w.screen.set_focus(None)
        w.focus()

    field, kit, selected = K.Input(id="n", type=K.INTEGER, value="34"), [], True
    for key in keys:
        for event in BH.answer(field, key, selected=selected) or []:
            field.value, selected = event.value, False
        kit.append(field.value)
    FZ.check(
        snapshot, keys, kit, lambda: drive_textual(Input(type="integer", id="probe"), keys, lambda w: w.value, refocus)
    )
    assert kit == ["34", "7", "71", "7"]
    assert BH.answer(K.Input(id="t", value="jab"), "backspace", selected=True) == [EV.Changed("t", "")]
