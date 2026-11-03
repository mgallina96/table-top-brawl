"""The fight screen's dialogs as presenters: the target list, the scene tags, the add-object screen, the roster.

Each is the dialog FightApp's ModalScreen was (`fights.fight`'s TargetScreen, EnvScreen, SpawnScreen), with the same
ids, texts, keys and CSS, over the fight (`fight`: the FightLogic of the screen below, what the ModalScreen reached
as `self.app`). FightApp pushes them through the adapter (its TargetScreen ... are their screens) and the fight
presenter through its context, so the browser and the harness have them too.
"""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.fight.setup import sheet_files
from fights.present.fight.text import obj_details, obj_label
from fights.present.presenter import Presenter

if TYPE_CHECKING:
    from collections.abc import Iterable

    from fights.present.fight.logic import FightLogic

DIALOG = {"align": "center middle"}  # a dialog's screen: its box in the middle
LIST_FOCUS = {"border": "round $warning"}  # FightApp's `OptionList:focus` (its CSS for the fight's screens)


def box(width: str, height: str, **more: str) -> dict[str, str]:
    """A dialog's box: its size, the primary round border, the surface behind it."""
    return {
        "width": width,
        "height": height,
        **more,
        "border": "round $primary",
        "background": "$surface",
        "padding": "0 1",
    }


class TargetPick(Presenter):
    """T: the target from a list (nearest first), filtered by what is typed; Enter picks, Esc cancels."""

    HELP_GROUP = "Choose target"
    MODAL = True
    BINDINGS = (
        KY.Binding("escape", "cancel", "Cancel"),
        KY.Binding("up", "move(-1)", "Previous target", show=False),
        KY.Binding("down", "move(1)", "Next target", show=False),
        KY.Binding("enter", "pick", "Pick it", show=False),
    )
    FIELD, LIST = "tgtfilter", "tgtlist"

    def __init__(self, items: list, current: str | None) -> None:
        """The list of `items` ([(id, label)]) with `current` highlighted, the filter focused."""
        super().__init__()
        self.items, self.current = list(items), current
        self.values[self.FIELD] = ""
        self.shown: list[tuple[str, Text]] = []
        self.fill("")
        self.focused = self.FIELD

    def fill(self, text: str) -> None:
        """The list filtered by `text` (any case), keeping the current target highlighted."""
        self.shown = [(i, label) for i, label in self.items if text.lower() in label.plain.lower()]
        ids = [i for i, _ in self.shown]
        self.highlighted[self.LIST] = ids.index(self.current) if self.current in ids else 0 if ids else None

    def view(self) -> K.Root:
        """The hint, the filter field and the list."""
        return K.Root(
            K.Column(
                K.Static("Target: type to filter, Enter picks, Esc cancels"),
                K.Input(id=self.FIELD, value=self.values[self.FIELD], placeholder="name"),
                K.OptionList(
                    id=self.LIST,
                    options=tuple(K.Option(i, label) for i, label in self.shown),
                    highlighted=self.highlighted.get(self.LIST),
                    style={"height": "1fr"},
                    focus_style=LIST_FOCUS,
                ),
                id="tgtbox",
                style=box("60", "80%"),
            ),
            style=DIALOG,
        )

    def on_changed(self, event: EV.Changed) -> None:
        """The filter changed: the list follows it."""
        if event.target == self.FIELD:
            self.fill(event.value)

    def action_move(self, step: int) -> None:
        """`up` and `down` (in the filter too) move the list."""
        h = self.highlighted.get(self.LIST)
        if self.shown:
            self.highlighted[self.LIST] = max(0, min(len(self.shown) - 1, (h if h is not None else -1) + step))

    def action_pick(self) -> None:
        """Enter: the highlighted target is picked."""
        h = self.highlighted.get(self.LIST)
        if h is not None and self.ctx is not None:
            self.ctx.pop(self.shown[h][0])

    def on_selected(self, event: EV.Selected) -> None:
        """Enter or a click on a target: it is picked."""
        if event.target == self.LIST and self.ctx is not None:
            self.ctx.pop(event.option)

    def action_cancel(self) -> None:
        """`escape`: closed without a pick."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in the filter: closed without a pick (the field is all there is to leave)."""
        self.action_cancel()


class SceneTags(Presenter):
    """e: the fight's scene tags (comma-separated; the map's own come on top). Enter applies, Esc cancels."""

    HELP_GROUP = "Scene tags"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "cancel", "Cancel"), KY.Binding("enter", "apply", "Apply", show=False))
    FIELD = "envinput"

    def __init__(self, value: str, map_tags: Iterable[str]) -> None:
        """The field with `value`, the map's own tags (`map_tags`) shown under it."""
        super().__init__()
        self.values[self.FIELD] = value
        self.map_tags = list(map_tags)
        self.focused = self.FIELD

    def view(self) -> K.Root:
        """The hint, the tags field and the map's own tags."""
        return K.Root(
            K.Column(
                K.Static("Scene tags, comma-separated (wall, blinding): Enter applies, Esc cancels"),
                K.Input(id=self.FIELD, value=self.values[self.FIELD], placeholder="wall,blinding"),
                K.Static(
                    "The map's own: " + (", ".join(self.map_tags) or "none"),
                    id="envmap",
                    style={"color": "$text-muted"},
                ),
                id="envbox",
                style=box("70", "auto"),
            ),
            style=DIALOG,
        )

    def action_apply(self) -> None:
        """Enter in the field: the tags typed are applied."""
        if self.ctx is not None:
            self.ctx.pop(self.values[self.FIELD])

    def action_cancel(self) -> None:
        """`escape`: closed without a change."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in the field: closed without a change."""
        self.action_cancel()


class Spawn(Presenter):
    """n: pick a common object and drop an instance of it on the ground (the shared pool)."""

    HELP_GROUP = "Add object"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "close", "Close"),)
    LIST, FIELD = "spawnlist", "spawncell"

    def __init__(self, fight: FightLogic) -> None:
        """The add-object screen of `fight`: the object list focused, the first one highlighted."""
        super().__init__()
        self.fight = fight
        self.objects = R.common_objects()
        self.values[self.FIELD] = ""
        self.highlighted[self.LIST] = 0 if self.objects else None
        self.info: Text | str = obj_details(self.objects[0]) if self.objects else ""
        self.note: Text | str = ""
        self.focused = self.LIST

    def view(self) -> K.Root:
        """The object list beside its details, the cell field and the message line."""
        return K.Root(
            K.Column(
                K.Static("Add an object to the ground: Enter adds one, Esc closes"),
                K.Row(
                    K.OptionList(
                        id=self.LIST,
                        options=tuple(
                            K.Option(f"c{i}", Text(obj_label(o))) for i, o in enumerate(self.objects)
                        ),  # not markup
                        highlighted=self.highlighted.get(self.LIST),
                        style={"width": "1fr"},
                        focus_style=LIST_FOCUS,
                    ),
                    K.Static(self.info, id="spawninfo", style={"width": "1fr", "padding": "0 1"}),
                    id="spawnrow",
                    style={"height": "1fr"},
                ),
                K.Input(
                    id=self.FIELD,
                    value=self.values[self.FIELD],
                    placeholder="cell X,Y (blank: the free cell nearest the actor)",
                    style={"height": "3"},
                ),
                K.Static(self.note, id="spawnmsg", style={"height": "1"}),
                id="spawnbox",
                style=box("90%", "80%", **{"max-width": "110"}),
            ),
            style=DIALOG,
        )

    def on_highlighted(self, event: EV.Highlighted) -> None:
        """An object highlighted: its details are shown."""
        if event.target == self.LIST and event.option:
            self.info = obj_details(self.objects[int(event.option[1:])])

    def on_selected(self, event: EV.Selected) -> None:
        """Enter on an object: one is added on the cell typed (blank: the free cell nearest the actor)."""
        if event.target != self.LIST:
            return
        tpl = self.objects[int(event.option[1:])]
        text = self.values[self.FIELD].strip()
        at = None
        if text:  # blank: the free cell nearest the actor
            try:
                at = R.parse_cell(text)
            except SystemExit as e:
                self.note = str(e)
                return
            cell = self.fight.grid["cells"].get(at)
            if cell is None or cell["blocks"]:
                self.note = f"{R.fmt_cell(at)} isn't a floor cell of the map"
                return
        n = self.fight.spawn(tpl, at)
        self.note = (
            f"Added {tpl['name']} at {R.fmt_cell(self.fight.session.state.ground[-1]['at'])} ({n} on the ground)"
        )

    def action_close(self) -> None:
        """`escape`: closed."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in the cell field: closed, as the screen's Esc."""
        self.action_close()


ROSTER_PANELS = (KY.Panel("rosterlist", "Roster", "l"), KY.Panel("rostersummary", "Summary", "d"))
ROSTER_HINT = (
    "Enter on a fighter: they leave. Enter on a sheet: they join and roll initiative. "
    "Enter on a creature: a new one is spawned and joins. Esc leaves the path field, then closes"
)


class RosterDialog(Presenter):
    """f: add or remove fighters mid-fight.

    Enter on a fighter makes them leave, Enter on a sheet from the sheets folders (or a path typed below) brings it
    in, Enter on a creature spawns a new one that joins.
    """

    HELP_GROUP = "Roster"
    MODAL = True
    PANELS = ROSTER_PANELS
    BINDINGS = (
        KY.Binding("escape", "leave_or_close", "Close", tooltip="Leave the path field; then close"),
        KY.Binding("r", "toggle_reset", "Toggle reset"),
        KY.Binding("ctrl+r", "toggle_reset", "Toggle reset", show=False),
        KY.Binding("enter", "join_path", "Join the path", show=False),
        *KY.panel_bindings(ROSTER_PANELS),
    )
    LIST, FIELD = "rosterlist", "rosterpath"

    def __init__(self, fight: FightLogic) -> None:
        """The roster screen of `fight`: the reset line and the list, focused."""
        super().__init__()
        self.fight = fight
        self.reset = True
        self.paths: list[tuple[dict, str]] = []
        self.options: list[K.Option] = []
        self.values[self.FIELD] = ""
        self.note: Text | str = ""
        self.detail: Text | str = ""
        self.rebuild()
        self.focused = self.LIST

    # ------------------------------------------------------------------ the list
    def candidates(self) -> list[tuple[dict, str]]:
        """(sheet, path) of the sheets in the fight's folders (FightLogic.roster_dirs()) that aren't in the fight."""
        here = {os.path.abspath(c["_path"]) for c in self.fight.chars}  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        out = []
        for folder in self.fight.roster_dirs():
            # dot files skipped, as glob.glob() did; the fighters folder's subfolders read too
            for p in (str(f) for f in sheet_files(folder)):
                if p in here:
                    continue
                here.add(p)  # a subfolder's sheet is offered once (its folder may be a roster folder too)
                with contextlib.suppress(SystemExit, OSError, ValueError):  # not a character sheet: skipped
                    out.append((R.load(p), p))
        return out

    def rebuild(self) -> None:
        """The list again: who can leave, the sheets that can join, the creatures that can be spawned."""
        keep = self.highlighted.get(self.LIST) or 0
        self.paths = self.candidates()
        f = self.fight
        opts = []
        for c in f.chars:
            if R.fixed(c):  # a trap never leaves: not offered
                continue
            why = f.leave_blocker(c)
            opts.append(K.Option(f"l{R.fid(c)}", Text(f"leave: {c['name']}", style="dim" if why else "")))
        for i, (c, path) in enumerate(self.paths):
            why = f.join_blocker(c, reset=self.reset)
            label = Text(f"join:  {c['name']}  ({Path(path).name})", style="dim" if why else "")
            opts.append(K.Option(f"j{i}", label))
        for t in R.common_creatures():
            label = Text(f"spawn: {t['name']}  ({R.creature_type(t)})", style="dim" if not f.creature_dir else "")
            opts.append(K.Option(f"s{t['id']}", label))
        self.options = opts
        self.highlighted[self.LIST] = min(keep, len(opts) - 1) if opts else None
        self.show_summary()

    def show_summary(self) -> None:
        """The side panel for the highlighted row: a character summary and whether they can leave or join."""
        h = self.highlighted.get(self.LIST)
        oid = self.options[h].id if h is not None and h < len(self.options) else None
        self.detail = roster_summary(self.fight, oid, self.paths, reset=self.reset) if oid else ""

    # ------------------------------------------------------------------ the view
    def reset_line(self) -> Text:
        """The reset line with its box (a Text: "[x]" isn't markup)."""
        return Text(
            f"[{'x' if self.reset else ' '}] Reset joining fighters to their starting status"
            "  (r, or ctrl+r while typing a path; click to toggle)"
        )

    def view(self) -> K.Root:
        """The hint, the list with the summary beside it, the reset line, the path field and the message line."""
        lst, summary = ROSTER_PANELS
        return K.Root(
            K.Column(
                K.Static(ROSTER_HINT),
                K.Row(
                    K.Pane(
                        title=lst.title,
                        key=lst.key,
                        body=(
                            K.OptionList(
                                id=self.LIST,
                                options=tuple(self.options),
                                highlighted=self.highlighted.get(self.LIST),
                                style={"width": "1fr", "border": "round $secondary"},
                            ),
                        ),
                        classes="",
                    ),
                    K.Pane(
                        title=summary.title,
                        key=summary.key,
                        body=(K.Static(self.detail, id="rosterdetail"),),
                        id="rostersummary",
                        scroll=True,
                        classes="",
                        style={"width": "1fr", "padding": "0 1", "border": "round $secondary"},
                    ),
                    id="rosterrow",
                    style={"height": "1fr"},
                ),
                K.Static(self.reset_line(), id="reset"),
                K.Input(id=self.FIELD, value=self.values[self.FIELD], placeholder="or a sheet path, then Enter"),
                K.Static(self.note, id="rostermsg", style={"height": "auto"}),
                id="rosterbox",
                style=box("90%", "80%", **{"max-width": "138"}),
            ),
            style=DIALOG,
        )

    # ------------------------------------------------------------------ the keys
    def leave_field(self) -> None:
        """Esc in the path field: to the roster list."""
        self.focused = self.LIST

    def action_leave_or_close(self) -> None:
        """Esc: from the path field, to the roster list; otherwise close the dialog."""
        if self.focused == self.FIELD:
            self.leave_field()
        elif self.ctx is not None:
            self.ctx.pop(None)

    def action_toggle_reset(self) -> None:
        """`r` (or ctrl+r, or a click): toggle resetting joiners to their starting status."""
        self.reset = not self.reset
        self.rebuild()  # who can join depends on it

    def on_click(self, event: EV.Click) -> None:
        """A click on the reset line toggles it."""
        if event.target == "reset":
            self.action_toggle_reset()

    def on_highlighted(self, event: EV.Highlighted) -> None:
        """A row highlighted: the summary follows it."""
        if event.target == self.LIST:
            self.show_summary()

    def finish(self, err: str | None, ok: str) -> None:
        """The outcome of a leave or join (`err`, else `ok`), and the list again."""
        self.note = err or ok
        self.rebuild()

    def on_selected(self, event: EV.Selected) -> None:
        """Enter on a row: the fighter leaves, the sheet joins or the creature is spawned."""
        if event.target != self.LIST:
            return
        kind, rest = event.option[0], event.option[1:]
        f = self.fight
        if kind == "l":
            name = f.by_id(rest)["name"]
            self.finish(f.leave(rest), f"{name} left the fight")
        elif kind == "s":
            err, name = f.spawn_creature(rest)
            self.finish(err, f"{name} joined the fight")
        else:
            c, path = self.paths[int(rest)]
            self.finish(f.join(path, reset=self.reset), f"{c['name']} joined the fight")

    def action_join_path(self) -> None:
        """Enter in the path field: the sheet at that path joins."""
        path = self.values[self.FIELD].strip().strip('"')
        if self.focused == self.FIELD and path:
            self.finish(self.fight.join(path, reset=self.reset), f"{path} joined the fight")


def roster_summary(fight: FightLogic, oid: str, paths: list[tuple[dict, str]], *, reset: bool) -> Text:
    """The roster screen's side panel for the row `oid`: a summary and whether they can leave, join or spawn."""
    if oid[0] == "s":
        return creature_summary(fight, R.creature_template(oid[1:]))
    if oid[0] == "l":
        c = fight.by_id(oid[1:])
        why, ok, note = fight.leave_blocker(c), "Can leave the fight", None
    else:
        sheet = paths[int(oid[1:])][0]
        why, ok = fight.join_blocker(sheet, reset=reset), "Can join the fight"
        c = R.Fighter.stub(sheet, fight.joining_status(sheet, reset=reset))
        note = "(shown reset to starting status)" if reset else "(shown as saved)"
        note += "\nArrives apart from everyone and rolls initiative"
    out = Text()
    out.append(c["name"] + "\n", "bold")
    if R.creature_type(c) != "humanoid":
        out.append(f"Type: {R.creature_type(c)}\n")
    out.append("  ".join(f"{k} {v}" for k, v in c["stats"].items()) + "\n")
    out.append(f"Initiative bonus {R.initiative_of(c)}\n\n")
    b = R.band(c)
    out.append(f"HP {b['hp']}/{b['max_hp']} ({b['hp_band']})\n")
    out.append(f"Stamina {b['stamina']}/{b['max_stamina']} ({b['stamina_band']})\n")
    conds = ", ".join(b["conditions"]) or "-"
    for kind in R.STACKING:
        if b.get(f"{kind}_stacks"):
            conds += f" ({kind} x{b[f'{kind}_stacks']})"
    out.append(f"Conditions: {conds}\n")
    out.append(f"Holding: {R.held_label(R.st(c).get('holding')) or '-'}\n")
    if pack := R.pack_label(c):
        out.append(pack[0].upper() + pack[1:] + "\n")
    if worn := R.worn_label(c):
        out.append(worn[0].upper() + worn[1:] + "\n")
    if oid[0] == "l":
        near = {o["name"]: b["range"][R.fid(o)] for o in fight.chars if R.fid(o) in b["range"]}
        out.append("Range: " + (", ".join(f"{n} {r}" for n, r in near.items()) or "-") + "\n")
    out.append("\n")
    out.append(why or ok, "red" if why else "green")
    if note and not why:
        out.append("\n" + note, "dim")
    return out


def creature_summary(fight: FightLogic, tpl: dict) -> Text:
    """A creature template in words: type, description, stats, initiative, HP, stamina and its own moves."""
    sheet = R.creature_sheet(tpl, tpl["name"])
    c = R.Fighter.stub(sheet, R.fresh_status(sheet))
    out = Text()
    out.append(f"{tpl['name']} ({R.creature_type(tpl)})\n", "bold")
    if tpl.get("description"):
        out.append(tpl["description"] + "\n", "italic")
    out.append("  ".join(f"{k} {v}" for k, v in c["stats"].items()) + "\n")
    out.append(f"Initiative bonus {R.initiative_of(c)}\n")
    b = R.band(c)
    out.append(f"HP {b['max_hp']}, stamina {b['max_stamina']}\n")
    out.append("Own moves: " + (", ".join(a["name"] for a in tpl.get("actions", [])) or "-") + "\n")
    out.append(f"{len(R.all_actions(c))} actions in all (common ones its type allows)\n\n")
    if fight.creature_dir:
        out.append("Spawns a new one (its own sheet, a unique name) that joins apart from everyone", "green")
    else:
        out.append("No creature folder for this fight", "red")
    return out
