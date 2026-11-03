"""The world form's roaming groups (ui/editor/worlds.py): the selected group's fields in the placer's details.

`GroupFields` is mixed into `WorldForm`: a group is made with `g` on the world placer and selected there (the form's
`selection`, `("group", id)`); its details hold its id, name, scenario (picked among the editor's scenarios), home
(typed `x1,y1,x2,y2`, picked on the map, or re-marked with `z`), `at` (typed `x,y` or picked; blank removes it),
`count`, `pace`, `sight` and `respawn` (blank: the default, unwritten), `when` (always, day or night) and `chase`.
Every change is one undo step of the world form (`on_map()`), linted live.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Input, Label, Select

from fights.ui.editor.campaigns import StepScenarioPickScreen
from fights.ui.ticks import Tick

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult

GROUP_TEXT = {"wd-gid": "id", "wd-gname": "name"}  # a group's text fields (always written)
GROUP_NUMBERS = {"wd-gcount": "count", "wd-gpace": "pace", "wd-gsight": "sight", "wd-grespawn": "respawn"}
GROUP_CELLS = {"wd-ghome": "home", "wd-gat": "at"}  # a group's cells and zones, typed (a blank `at` removed)
ALWAYS = "always"  # the `when` select's value for no `when`
GROUP_BUTTONS = {  # a button's id -> the form's method
    "wd-gscenario": "pick_group_scenario",
    "wd-pickhome": "pick_group_home",
    "wd-pickgat": "pick_group_at",
}


class GroupFields:
    """The world form's selected group.

    A mixin of WorldForm: it uses the form's `wmap()`, `on_map()`, `selection`, `put()`, `open_picker()` and `editor`.
    """

    selection: tuple | None = None  # the form's selection: ("group", id) for a group

    def compose_groups(self) -> ComposeResult:
        """The selected group's fields (shown in the placer's details)."""
        with Vertical(id="wd-groupbox"):
            yield Label(
                "Group (roaming trouble: tokens that walk their home; touching one starts its fight)", classes="cphead"
            )
            for wid, label, hint in (
                ("wd-gid", "id", "The group's id (snake_case, unique among the world's ids); tokens <id>, <id>_2"),
                ("wd-gname", "name", 'The group\'s name, as the world screen says it ("the wolves")'),
                ("wd-gcount", "count", "How many tokens (blank: 1)"),
                ("wd-gpace", "pace", "Cells a token goes in one map turn, in step costs (blank: 2)"),
                ("wd-gsight", "sight", "How far a token sees the party (blank: the map's sight)"),
                ("wd-grespawn", "respawn", "Days before a beaten token comes back (blank: never)"),
            ):
                with Horizontal(classes="tnline"):
                    yield Label(label)
                    yield Input(id=wid, compact=True, tooltip=hint)
            with Horizontal(classes="tnline"):
                yield Label("home")
                yield Input(id="wd-ghome", compact=True, tooltip="The zone its tokens never leave: x1,y1,x2,y2")
                yield Button("pick", id="wd-pickhome", compact=True, tooltip="Pick the home on the map shown")
            with Horizontal(classes="tnline"):
                yield Label("at")
                yield Input(id="wd-gat", compact=True, tooltip="The first token's start cell: x,y (blank: the home's)")
                yield Button("pick", id="wd-pickgat", compact=True, tooltip="Pick the start cell on the map shown")
            with Horizontal(classes="tnline"):
                yield Label("scenario")
                yield Button("(pick a scenario)", id="wd-gscenario", compact=True, tooltip="Pick the group's fight")
            with Horizontal(classes="tnline"):
                yield Label("when")
                yield Select(
                    [("always", ALWAYS), ("by day", "day"), ("by night", "night")],
                    id="wd-gwhen",
                    value=ALWAYS,
                    allow_blank=False,
                    compact=True,
                )
            yield Tick("chase (walks towards the party it sees)", id="wd-gchase", compact=True)

    # ------------------------------------------------------------------ what is shown
    def groups(self, m: dict | None = None) -> list[dict]:
        """The groups of map `m` (default the map shown), those that are objects."""
        m = self.wmap() if m is None else m
        v = (m or {}).get("groups")
        return [g for g in v if isinstance(g, dict)] if isinstance(v, list) else []

    def group(self, m: dict | None = None) -> dict | None:
        """The selected group (in map `m`, default the map shown), or None."""
        sel = self.selection
        if not sel or sel[0] != "group":
            return None
        return next((g for g in self.groups(m) if g.get("id") == sel[1]), None)

    def refresh_groups(self) -> None:
        """The selected group's fields (none: the box hidden)."""
        g = self.group()
        box = self.query_one("#wd-groupbox", Vertical)
        box.display = g is not None
        if g is None:
            return
        for wid, key in (*GROUP_TEXT.items(), *GROUP_NUMBERS.items()):
            self.put(f"#{wid}", g.get(key))
        for wid, key in GROUP_CELLS.items():
            v = g.get(key)
            self.put(f"#{wid}", ",".join(str(n) for n in v) if isinstance(v, list) else v)
        self.query_one("#wd-gscenario", Button).label = self.editor.campaign_form.scenario_name(g.get("scenario"))
        when = self.query_one("#wd-gwhen", Select)
        want = g.get("when") if g.get("when") in ("day", "night") else ALWAYS
        if when.value != want:
            when.value = want
        chase = self.query_one("#wd-gchase", Tick)
        if chase.value != (g.get("chase", True) is not False):
            chase.value = g.get("chase", True) is not False

    # ------------------------------------------------------------------ editing
    def on_group(self, change: Callable[[dict], None], *, rows: bool = False, gid: object = None) -> None:
        """`change` on the selected group (or on the group `gid` of the map shown)."""
        if gid is None:
            gid = self.selection[1] if self.selection and self.selection[0] == "group" else None

        def apply(m: dict) -> None:
            g = next((x for x in self.groups(m) if x.get("id") == gid), None)
            if gid is not None and g is not None:
                change(g)

        self.on_map(apply, rows=rows)

    def group_input(self, wid: str | None, value: str) -> bool:
        """A group's field typed (False: not a group's field)."""
        if wid in GROUP_TEXT:
            g = self.group()
            if g is not None:
                key, gid = GROUP_TEXT[wid], g.get("id")
                if wid == "wd-gid":
                    self.selection = ("group", value)  # the selection is by id: it follows the rename
                self.on_group(lambda x: x.__setitem__(key, value), gid=gid)
        elif wid in GROUP_NUMBERS:
            text = value.strip()
            self.on_group(_set_or_drop(GROUP_NUMBERS[wid], int(text) if text.isdigit() else text))
        elif wid in GROUP_CELLS:
            parts = [p.strip() for p in value.replace(" ", ",").split(",") if p.strip()]
            cells = [int(p) for p in parts] if parts and all(p.isdigit() for p in parts) else value.strip()
            self.on_group(_set_or_drop(GROUP_CELLS[wid], cells, keep=wid == "wd-ghome"))
        else:
            return False
        return True

    def group_select(self, sid: str | None, value: str) -> bool:
        """`when` changed (False: not a group's select)."""
        if sid == "wd-gwhen":
            self.on_group(_set_or_drop("when", "" if value == ALWAYS else value))
            return True
        return False

    def group_chase(self, on: bool) -> None:  # noqa: FBT001  a Tick's value, as the form's other ticks hand it over
        """`chase` ticked (the default, unwritten) or not (false written)."""
        g = self.group()
        if g is None or (g.get("chase", True) is not False) == on:
            return

        def change(x: dict) -> None:
            if on:
                x.pop("chase", None)
            else:
                x["chase"] = False

        self.on_group(change)

    def remove_group(self) -> None:
        """Delete on the placer: the selected group leaves the map (an emptied list is removed)."""
        g = self.group()
        if g is None:
            return
        gid = g.get("id")

        def change(m: dict) -> None:
            m["groups"] = [x for x in m.get("groups") or [] if not (isinstance(x, dict) and x.get("id") == gid)]
            if not m["groups"]:
                m.pop("groups")

        self.selection = None
        self.on_map(change, rows=True)

    def pick_group_scenario(self) -> None:
        """The group's scenario: the editor's scenarios (one with lint errors dimmed); written as its file stem."""
        form = self.editor.scenario_form
        rows: list[tuple[Text | str, str, bool]] = []
        for d in self.editor.scenarios:
            errors = form.scenario_problems(d)[0]
            label = Text(d.name, "dim" if errors else "bold")
            if errors:
                label.append(f"  {errors[0]}", "dim italic")
            rows.append((label, d.source.path.stem, not errors))

        def got(name: str | None) -> None:
            if name:
                self.on_group(lambda g: g.__setitem__("scenario", name), rows=True)

        self.editor.push_screen(StepScenarioPickScreen(rows), got)

    def pick_group_home(self) -> None:
        """The home's pick button: the picker on the map shown, a zone."""
        g = self.group() or {}
        box = self.query_one("#wd-ghome", Input)
        self.open_picker(f"{g.get('id')}: home", (self.wmap() or {}).get("id"), box, zone=True)

    def pick_group_at(self) -> None:
        """The start cell's pick button: the picker on the map shown, a cell."""
        g = self.group() or {}
        self.open_picker(
            f"{g.get('id')}: at", (self.wmap() or {}).get("id"), self.query_one("#wd-gat", Input), zone=False
        )


def _set_or_drop(key: str, value: object, *, keep: bool = False) -> Callable[[dict], None]:
    """A change writing `key`, or removing it for a blank value (unless `keep`: written as typed)."""

    def change(g: dict) -> None:
        if value not in ("", None) or keep:
            g[key] = value
        else:
            g.pop(key, None)

    return change
