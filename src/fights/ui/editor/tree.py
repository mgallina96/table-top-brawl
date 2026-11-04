"""The editor's tree's tables in Textual (editor.py): which kind each group and record node stands for.

The tree itself, its nodes, its keys (`m`, Esc) and the tool buttons under it are the editor presenter's
(`fights.present.editor.tree`, `fights.present.editor.presenter`), drawn by the adapter.
"""

from __future__ import annotations


# a record node's data key (its kind) -> the app's attribute holding the open record of that kind
DOC_NODES = {
    "scenario": "scenario",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
    "map": "map",
    "object": "object",
    "tileset": "tileset_doc",
}
GROUP_NODES = {"scenarios": "scenario", "maps": "map"}  # group nodes marked by a data key -> what New makes there
GROUP_KIND = {
    "common": "action",
    "creature": "creature",
    "sheet": "fighter",
    "object": "object",
    "tileset": "tileset",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
}  # a tree group node -> what New / Copy / Delete act on

KIND_OF_SCOPE = {"common": "action", "creature": "creature", "sheet": "fighter"}
