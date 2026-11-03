"""The editor's tree computed from the model (`fights.present.editor.tree`) equals the Textual editor's own tree.

The same groups, folders, owners, categories, actions and records in the same order, each with the same label (marks,
unsaved and counts included), the same nodes open, and the same nodes able to open; the ids stay the same when the
tree is rebuilt. The editor runs headless on test_editor's copies (with every fixture sheet, one in a folder).
"""

from __future__ import annotations

import shutil

import pytest
from rich.text import Text

from fights.engine import paths
from fights.present.editor import tree as PT
from test_editor import data, drive, make_app, owner  # noqa: F401  (fixtures)
from tui import settled


def textual_lines(nodes, depth=0) -> list[tuple[int, str, bool, bool]]:
    """(depth, label, open, can open) of every node under a Textual tree's `nodes`, in order."""
    out = []
    for n in nodes:
        out.append(
            (
                depth,
                Text.from_markup(str(n.label)).plain if isinstance(n.label, str) else n.label.plain,
                n.is_expanded,
                n.allow_expand,
            )
        )
        out += textual_lines(n.children, depth + 1)
    return out


def kit_lines(nodes, depth=0) -> list[tuple[int, str, bool, bool]]:
    """The same of the kit's `TreeNode`s."""
    out = []
    for n in nodes:
        out.append((depth, Text.from_markup(n.label).plain, n.expanded, n.can_expand))
        out += kit_lines(n.children, depth + 1)
    return out


def ids(nodes) -> list[str]:
    out = []
    for n in nodes:
        out.append(n.id)
        out += ids(n.children)
    return out


@pytest.fixture
def tdata(data):
    """test_editor's copies with every fixture sheet, Pete Rammer in a folder of his own."""
    for f in (paths.DATA / "fighters").glob("*.json"):
        shutil.copy(f, data / "fighters" / f.name)
    (data / "fighters" / "act_one").mkdir()
    (data / "fighters" / "pete_rammer.json").replace(data / "fighters" / "act_one" / "pete_rammer.json")
    return data


def the_two(app) -> tuple[list, list]:
    """The Textual tree's lines and the computed tree's, with what Textual has open given to the computed one."""
    tree = app.main.query_one("#tree")
    computed = PT.tree_nodes(app.model, app.folders.dirs, set(), app.folders.marks)
    flat = []

    def pair(tnodes, knodes):
        for t, k in zip(tnodes, knodes, strict=False):
            if t.is_expanded:
                flat.append(k.id)
            pair(t.children, k.children)

    pair(tree.root.children, computed)
    computed = PT.tree_nodes(app.model, app.folders.dirs, set(flat), app.folders.marks)
    return textual_lines(tree.root.children), kit_lines(computed)


@pytest.mark.tui_editor
def test_the_computed_tree_is_the_editors(tdata):
    """Every node, in order, with its label, open or not, able to open or not; the start's open nodes by id."""

    async def test(app, pilot):
        app.show_dirty()  # every record's label as the editor relabels it (the start leaves a few unrelabelled)
        await settled(pilot)
        textual, computed = the_two(app)
        assert len(textual) > 40
        assert computed == textual
        start = set(PT.default_expanded(app.model))
        nodes = PT.tree_nodes(app.model, app.folders.dirs, start)
        first = next(o for o in app.owners if o.actions)
        cat = str(PT.sorted_actions(first.actions)[0].get("category"))
        opened = {i for i in ids(nodes) if (n := find(nodes, i)) is not None and n.expanded}
        assert opened == start
        tree = app.main.query_one("#tree")
        textual_open = {k.id for t, k in walk_pairs(tree.root.children, nodes) if t.is_expanded}
        assert textual_open == start | {f"category:{first.key}:{cat}"}

    drive(make_app(tdata), test)


@pytest.mark.tui_editor
def test_marks_unsaved_and_counts_follow(tdata):
    """A marked fighter, an unsaved one and a new folder: the computed labels are the editor's after each."""

    async def test(app, pilot):
        pete = owner(app, "sheet", "Pete Rammer")
        app.folders.marks.append(pete)
        app.mark_dirty(owner(app, "sheet", next(o.label for o in app.sheet_owners() if o is not pete)))
        app.folders.dirs["fighter"].add("act_two")
        app.folders.fill("fighter")
        app.show_dirty()
        await settled(pilot)
        textual, computed = the_two(app)
        assert computed == textual
        assert any(label.startswith("● ") for _, label, _, _ in computed)
        assert any(label.startswith("* ") for _, label, _, _ in computed)
        assert any(label == "act_two (0)" for _, label, _, _ in computed)

    drive(make_app(tdata), test)


def find(nodes, nid):
    for n in nodes:
        if n.id == nid:
            return n
        if (hit := find(n.children, nid)) is not None:
            return hit
    return None


def walk_pairs(tnodes, knodes):
    for t, k in zip(tnodes, knodes, strict=True):
        yield t, k
        yield from walk_pairs(t.children, k.children)
