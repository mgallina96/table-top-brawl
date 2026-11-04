"""Reading protocol v2's trees in tests (no test here): a view's screens, a node by its key, a node's words.

    top(view)                     # the top screen's root
    node(view, "home-new")        # a node of the top screen (AssertionError when there is none)
    words(node)                   # the plain words a node shows: its text, label, title, options, lines, value
    held(session)                 # the top tree the session last sent (what the client holds)
"""

from __future__ import annotations

from fights.web import tree as T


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


def ops_of(patch: dict, nid: str) -> list[dict]:
    """The ops of a patch on node `nid`."""
    return [op for op in patch.get("ops", ()) if op["id"] == nid]
