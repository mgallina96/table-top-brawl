"""Reading protocol v2's trees in tests (no test here): a view's screens, a node by its key, a node's words.

    top(view)                     # the top screen's root
    node(view, "home-new")        # a node of the top screen (AssertionError when there is none)
    words(node)                   # the plain words a node shows: its text, label, title, options, lines, value
    held(session)                 # the top tree the session last sent (what the client holds)
    page_key(session, "m")        # a key of the page's: a switch of the fight's told, any other sent
    level(map_node, 1)            # what a map draws of a level: its node on a map with levels, the map's on another
"""

from __future__ import annotations

from fights.web import tree as T
from present import page_says


def top(view: dict) -> dict:
    """The top screen's root of a `view`."""
    return view["screens"][-1]["root"]


def node(view_or_tree: dict, nid: str) -> dict:
    """The node keyed `nid` in a view's top screen (or in a tree)."""
    tree = top(view_or_tree) if "screens" in view_or_tree else view_or_tree
    found = T.find(tree, nid)
    assert found is not None, f"no node {nid!r} in the tree"
    return found


def has(view_or_tree: dict, nid: str) -> bool:
    """Whether the top screen (or the tree) holds a node keyed `nid`."""
    tree = top(view_or_tree) if "screens" in view_or_tree else view_or_tree
    return T.find(tree, nid) is not None


def words(n: dict) -> str:
    """What a node shows in words: its title, label, text, options, lines, value (and its children's)."""
    out = []
    for key in ("title", "sub", "label", "value", "prompt"):
        if isinstance(n.get(key), str):
            out.append(n[key])
    if "text" in n and isinstance(n["text"], list):
        out.append(T.plain(n["text"]))
    if "lines" in n:
        out.append(T.plain(n["lines"]))
    for o in n.get("options", ()):
        out.append(T.plain(o[1]) if isinstance(o[1], list) else str(o[0]))
    stack = list(n.get("nodes", ()))
    while stack:  # a tree's nodes, each label once
        tn = stack.pop(0)
        out.append(T.plain(tn[1]))
        stack[:0] = tn[2]
    for k in n.get("keys", ()):
        out.append(f"{k[0]} {k[1]}")
    for c in n.get("c", ()):
        out.append(words(c))
    return "\n".join(w for w in out if w)


def held(session: object) -> dict:
    """The top screen's tree a session last sent (what its client holds)."""
    return session.sent.screens[-1]  # type: ignore[attr-defined]


def page_key(session: object, name: str) -> dict:
    """`name` pressed on the page: a switch of the fight screen's told as the client tells it, another key sent."""
    p = session.presenter  # type: ignore[attr-defined]
    said = page_says(p, p.view(), name)
    answer: dict = {}
    if said is not None:
        ends, focus, whole, hidden = said
        n = session.focus_n + 1  # type: ignore[attr-defined]
        answer = session.handle({"type": "focus", "id": focus, "n": n, "whole": whole, "hidden": hidden})  # type: ignore[attr-defined]
        if ends:
            return answer
    return session.handle({"type": "key", "key": name})  # type: ignore[attr-defined]


def level(n: dict, z: int = 0) -> dict:
    """What map node `n` draws of level `z`: the level's own node, the map's on a map without levels."""
    return next((c for c in n.get("c", ()) if c["z"] == z), n)


def ops_of(patch: dict, nid: str) -> list[dict]:
    """The ops of a patch on node `nid`."""
    return [op for op in patch.get("ops", ()) if op["id"] == nid]
