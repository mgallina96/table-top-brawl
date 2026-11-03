"""The editor's kit components (`web-editor-records`): their behaviour held to Textual's, scoped bindings, worker
progress, a native slot, the harness's editor helpers.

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
            K.TreeNode(g, g, tuple(K.TreeNode(f"{g}.{i}", f"leaf {i}", allow_expand=False) for i in range(n)),
                       expanded=g in self.open)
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


def drive_tree(keys: list[str]) -> tuple[list, list]:
    """The same keys on Textual's Tree and on the kit's; each one's (cursor, open nodes) after it."""
    textual = drive_textual(textual_tree(), keys, read_textual_tree)
    kit, seen = KitTree(), []
    for key in keys:
        kit.apply(BH.answer(kit.view(), key, 18) or [])  # the probe app's tree is 18 lines high (60x20, no border)
        seen.append(kit.read())
    return textual, seen


@pytest.mark.tui_fight
def test_forty_nodes_two_closed():
    keys = ["down"] * 5 + ["space"] + ["down"] * 3 + ["shift+up", "enter", "up"]
    textual, kit = drive_tree(keys)
    assert kit == textual
    assert sum(n for _, n, _ in GROUPS) + len(GROUPS) == 40


@pytest.mark.tui_fight
def test_the_trees_other_keys():
    keys = ["down", "shift+down", "shift+down", "shift+down", "shift+right", "end", "shift+left", "space",
            "pagedown", "home", "shift+space", "shift+space", "down", "space", "up", "pageup"]
    textual, kit = drive_tree(keys)
    assert kit == textual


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
def test_letters_in_a_number():
    keys = ["1", "a", "minus", "2"]
    textual = drive_textual(Input(type="integer", id="probe"), keys, lambda w: w.value)
    field, kit = K.Input(id="n", type=K.INTEGER), []
    for key in keys:
        for event in BH.answer(field, key) or []:
            field.value = event.value
        kit.append(field.value)
    assert kit == textual
    assert kit[-1] == "12"


# ---------------------------------------------------------------------- sections, tabs, choices, ticks


def test_a_section_tabs_a_choice_and_a_tick():
    assert BH.answer(K.Collapsible(id="roll", title="Roll", collapsed=False), "enter") == [
        EV.NodeToggled("roll", "", expanded=False)]
    tabs = K.Tabs(id="tabs", panes=(K.TabPane("form", "Form"), K.TabPane("json", "JSON")), active="form")
    assert BH.answer(tabs, "right") == [EV.Highlighted("tabs", "json", 1)]
    assert BH.answer(tabs, "left") == [EV.Highlighted("tabs", "json", 1)]  # wrapping
    choice = K.Select(id="stat", options=(("STR", "STR"), ("DEX", "DEX")), value="DEX", prompt="none")
    assert BH.answer(choice, "enter") == [EV.NodeToggled("stat", "", expanded=True), EV.Highlighted("stat", "DEX", 2)]
    choice.expanded = True
    assert BH.answer(choice, "up", highlighted=2) == [EV.Highlighted("stat", "STR", 1)]
    assert BH.answer(choice, "enter", highlighted=1) == [EV.Changed("stat", "STR"),
                                                         EV.NodeToggled("stat", "", expanded=False)]
    assert BH.answer(choice, "escape", highlighted=1) == [EV.NodeToggled("stat", "", expanded=False)]
    assert BH.answer(K.Checkbox(id="t", value=False), "space") == [EV.Toggled("t", "t", on=True)]


def test_only_the_shown_parts_take_the_focus():
    view = K.Root(
        K.Collapsible(id="sec", title="Basics", collapsed=True, body=(K.Input(id="name"),)),
        K.Switcher(id="forms", current="b", body=(K.Column(K.Input(id="in-a"), id="a"),
                                                  K.Column(K.Input(id="in-b"), id="b"))),
        K.Tabs(id="tabs", panes=(K.TabPane("form", "Form", (K.Button(id="go"),)),
                                 K.TabPane("json", "JSON", (K.CodeEditor(id="json"),))), active="json"),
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


# ---------------------------------------------------------------------- a native widget


class WithNative(Presenter):
    """A native slot `probe` beside a counter the presenter changes."""

    BINDINGS = (KY.Binding("plus", "count", "Count"),)

    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    def view(self) -> K.Root:
        return K.Root(K.Static(f"count {self.count}", id="count"),
                      K.Native(id="slot", name="probe", text="The probe isn't here yet"))

    def action_count(self) -> None:
        self.count += 1


class NativeApp(PH.PresenterApp):
    def __init__(self) -> None:
        class One(Program):
            def first(self) -> Presenter:
                return WithNative()

        super().__init__(One())
        self.probe = Static("native")
        self.natives["probe"] = self.probe


@pytest.mark.tui_fight
def test_a_native_widget_kept():
    app = NativeApp()

    async def go():
        async with app.run_test(size=(60, 20)) as pilot:
            await until(pilot, lambda: app.ready)
            app.probe.update("set by the app")
            await pilot.press("plus")
            await until(pilot, lambda: app.presenter.count == 1)
            await settled(pilot)
            assert app.screen.query_one("#slot") is app.probe
            assert str(app.probe.render()) == "set by the app"
            assert str(app.screen.query_one("#count", Static).render()) == "count 1"

    asyncio.run(go())


# ---------------------------------------------------------------------- the harness's helpers


class Form(Presenter):
    """A field, a choice, a tick, a tree and a code editor, their values from the presenter's state."""

    def __init__(self) -> None:
        super().__init__()
        self.focused = "tree"

    def view(self) -> K.Root:
        group = K.TreeNode("group", "Actions", (K.TreeNode("jab", "jab"),), expanded="group" in self.expanded.get(
            "tree", set()))
        return K.Root(
            K.Tree(id="tree", nodes=(group,), cursor=self.cursors.get("tree")),
            K.Input(id="cost", type=K.INTEGER, value=self.values.get("cost", "")),
            K.Select(id="stat", options=(("STR", "STR"),), value=self.values.get("stat", K.BLANK),
                     expanded=self.opened.get("stat", False)),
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
