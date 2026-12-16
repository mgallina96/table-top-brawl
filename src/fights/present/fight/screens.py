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

from fights.engine import ai as AI
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine.fightfiles import map_file
from fights.engine.state import copy_status
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.fight.setup import file_note, map_preview, sheet_files
from fights.present.fight.text import obj_details, obj_label
from fights.present.map.draw import Viewport, label_of, legend_text, map_text, offscreen, offscreen_text
from fights.present.map.state import MapState
from fights.present.presenter import WARNING, KeysPresenter, Presenter

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from fights.present.fight.logic import FightLogic

SCREEN = (160, 45)  # a dialog's screen until the host says (Resized)
DIALOG = {"align": "center middle"}  # a dialog's screen: its box in the middle
LIST_FOCUS = {"border": "round $warning"}  # FightApp's `OptionList:focus` (its CSS for the fight's screens)


KEYS = KY.Binding("question_mark", "keys", "Keys", show=False)  # a dialog's ?: its keys, then the fight's


class FightDialog(Presenter):
    """A dialog over the fight (`fight`, its FightLogic): `?` shows its keys first, then the fight's (FightApp's).

    In Textual the app's own `?` answers first (a priority binding); in a text field `?` is typed.
    """

    MODAL = True
    fight: FightLogic

    def action_keys(self) -> None:
        """`?`: the keys screen, this dialog's keys first, then the fight screen's groups."""
        own = [b for b in self.BINDINGS if b is not KEYS]
        groups = [(self.HELP_GROUP or "", KY.binding_rows(own))]
        rows = getattr(self.fight, "key_rows", None)
        if callable(rows):
            groups += rows()
        if self.ctx is not None:
            self.ctx.push(KeysPresenter(groups))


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
    WIDTH = "60"

    TITLE = "Target: type to filter, Enter picks, Esc cancels"

    def __init__(self, items: list, current: str | None, title: str = TITLE) -> None:
        """The list of `items` ([(id, label)]) with `current` highlighted, the filter focused, `title` above it (the
        same list serves any pick: the narrator's finishers too).
        """  # noqa: D205  the summary is one sentence over two lines
        super().__init__()
        self.items, self.current, self.title = list(items), current, title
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
                K.Static(self.title),
                K.Input(id=self.FIELD, value=self.values[self.FIELD], placeholder="name"),
                K.OptionList(
                    id=self.LIST,
                    options=tuple(K.Option(i, label) for i, label in self.shown),
                    highlighted=self.highlighted.get(self.LIST),
                    style={"height": "1fr"},
                    focus_style=LIST_FOCUS,
                ),
                *self.extras(),
                id="tgtbox",
                style=box(self.WIDTH, "80%"),
            ),
            style=DIALOG,
        )

    def extras(self) -> tuple[K.Component, ...]:
        """What a kind of this dialog shows under the list."""
        return ()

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


class TurnPick(TargetPick):
    """L: the turns the narrator tells, from a list filtered by what is typed; gives the option's id, None for Esc."""

    HELP_GROUP = "Choose turn"
    WIDTH = "100"


class FinisherPick(TargetPick):
    """L: a kill's finisher from a list, with a tick for an aftermath and one for an autopsy.

    The aftermath's shows a field for a suggestion; any option may have an autopsy, no finisher too.

    Picked, it gives (the id, the aftermath: None unticked, else the suggestion, "" for none; the autopsy: ticked).
    """

    HELP_GROUP = "Choose finisher"
    WIDTH = "80"
    TICK, NOTE = "aftertick", "aftertext"
    LABEL = "Aftermath: go on after the death (needs a finisher)"
    HINT = "optional: what happens after the death"
    AUTOPSY = "autopsytick"
    AUTOPSY_LABEL = "Autopsy: end on how the body looks, wound by wound"

    def __init__(
        self, items: list, title: str, none: str, aftermath: str | None, text: str, *, autopsy: bool = False
    ) -> None:
        """The list of `items` under `title`; `none` is the id of no finisher, which has no aftermath.

        `aftermath` not None: ticked; `text`: what the field holds; `autopsy`: ticked.
        """
        super().__init__(items, None, title)
        self.none = none
        self.selected[self.TICK] = [self.TICK] if aftermath is not None else []
        self.selected[self.AUTOPSY] = [self.AUTOPSY] if autopsy else []
        self.values[self.NOTE] = text

    @property
    def examined(self) -> bool:
        """Whether an autopsy is asked for."""
        return bool(self.selected.get(self.AUTOPSY))

    @property
    def ticked(self) -> bool:
        """Whether an aftermath is asked for."""
        return bool(self.selected.get(self.TICK))

    def extras(self) -> tuple[K.Component, ...]:
        """The aftermath's tick and its field (always there, hidden until ticked), and the autopsy's tick."""
        return (
            K.Checkbox(id=self.TICK, label=self.LABEL, value=self.ticked, compact=True),
            K.Input(
                id=self.NOTE,
                value=self.values[self.NOTE],
                placeholder=self.HINT,
                style={"display": "block" if self.ticked else "none"},
            ),
            K.Checkbox(id=self.AUTOPSY, label=self.AUTOPSY_LABEL, value=self.examined, compact=True),
        )

    def on_toggled(self, event: EV.Toggled) -> None:
        """The aftermath ticked: its field takes the focus, and a highlighted "no finisher" gives way to the next
        option. The autopsy ticked or not: the filter takes the focus back, for Enter to pick.
        """  # noqa: D205  the summary is one sentence over two lines
        if event.target == self.AUTOPSY:
            self.focused = self.FIELD
            return
        if event.target != self.TICK or not event.on:
            return
        self.focused = self.NOTE
        h = self.highlighted.get(self.LIST)
        if h is not None and self.shown[h][0] == self.none:
            self.action_move(1)

    def finish(self, option: str) -> None:
        """Closed with `option`, the aftermath and the autopsy."""
        if self.ctx is not None:
            self.ctx.pop((option, self.values[self.NOTE].strip() if self.ticked else None, self.examined))

    def action_pick(self) -> None:
        """Enter (in either field too): the highlighted finisher is picked."""
        h = self.highlighted.get(self.LIST)
        if h is not None:
            self.finish(self.shown[h][0])

    def on_selected(self, event: EV.Selected) -> None:
        """Enter or a click on a finisher: it is picked."""
        if event.target == self.LIST:
            self.finish(event.option)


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


class TextAsk(Presenter):
    """One line of text asked for (a finisher of the player's own): Enter takes it, Esc cancels."""

    HELP_GROUP = "Write a line"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "cancel", "Cancel"), KY.Binding("enter", "apply", "Take it", show=False))
    FIELD = "asktext"

    def __init__(self, title: str, value: str = "", placeholder: str = "") -> None:
        """The field with `value` under `title`, `placeholder` shown while it is empty."""
        super().__init__()
        self.title, self.placeholder = title, placeholder
        self.values[self.FIELD] = value
        self.focused = self.FIELD

    def view(self) -> K.Root:
        """The title and the field."""
        return K.Root(
            K.Column(
                K.Static(self.title),
                K.Input(id=self.FIELD, value=self.values[self.FIELD], placeholder=self.placeholder),
                id="askbox",
                style=box("80", "auto"),
            ),
            style=DIALOG,
        )

    def action_apply(self) -> None:
        """Enter in the field: the text typed."""
        if self.ctx is not None:
            self.ctx.pop(self.values[self.FIELD].strip())

    def action_cancel(self) -> None:
        """`escape`: closed without a text."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in the field: closed without a text."""
        self.action_cancel()


class Spawn(FightDialog):
    """n: pick a common object and drop an instance of it on the ground (the shared pool)."""

    HELP_GROUP = "Add object"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "close", "Close"), KEYS)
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


class RosterDialog(FightDialog):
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
        KEYS,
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
    for t in tpl.get("traits") or ():
        out.append(f"Trait: {t['name']}: {t['description']}\n")
    out.append(f"{len(R.all_actions(c))} actions in all (common ones its type allows)\n\n")
    if fight.creature_dir:
        out.append("Spawns a new one (its own sheet, a unique name) that joins apart from everyone", "green")
    else:
        out.append("No creature folder for this fight", "red")
    return out


# ---------------------------------------------------------------------------- the map picker

PREVIEW = "pickpreview"  # the preview pane, which reports its size
PREVIEW_COLS = 4 + 40 + 4  # the box's border and padding, the list, the pane's border and padding (preview_size())
PREVIEW_ROWS = 2 + 1 + 1 + 2  # the box's border, the hint, the message line, the pane's border
PICK_HINT = "Pick the room: Enter starts on the highlighted map, Esc on the default one"


class MapPick(FightDialog):
    """The room for a fresh fight: the maps of the folder with a preview of the highlighted one.

    The maps of the folder (a catalog, R.map_catalog()) listed with their size and file, a preview of the highlighted
    one (map_preview()), the default arena preselected. Enter (or a click) on a usable map closes with its path; on a
    broken one it says why and stays. Esc closes with the preselected map. ctrl+q (the app's) quits.
    """

    HELP_GROUP = "Map pick"
    MODAL = True
    SIZED = True  # the preview pane reports its size
    BINDINGS = (KY.Binding("escape", "default", "Take the default map"), KEYS)
    LIST = "picklist"

    def __init__(self, fight: FightLogic, maps: list[dict], folder: str | Path | None = None) -> None:
        """The picker over the catalog `maps` of `fight`, files shown relative to `folder`."""
        super().__init__()
        self.fight = fight
        self.catalog = list(maps)  # not `maps`: a presenter's maps are its MapStates
        self.folder = folder
        default = str(R.default_map_path().resolve())
        usable = [i for i, m in enumerate(self.catalog) if m.get("grid") is not None]
        self.default = next(
            (i for i in usable if str(Path(self.catalog[i]["path"]).resolve()) == default),
            usable[0] if usable else None,
        )
        self.highlighted[self.LIST] = self.default
        self.message = ""  # the status line (a broken map's "can't use")
        self.preview_text: Text | None = None  # the preview as last drawn
        self.drawn: tuple | None = None  # (index, columns, rows) the preview was drawn for
        self.focused = self.LIST

    def label(self, m: dict) -> Text:
        """A map's line in the list: name, size and file (not a uuid one; a broken one: unusable)."""
        file = map_file(m["path"], self.folder)
        if m.get("grid") is None:
            return Text(f"{file}  unusable", style="dim")
        g = m["grid"]
        return Text(f"{g['name']}  {g['w']}x{g['h']}{file_note(m['path'], self.folder)}")

    @property
    def current(self) -> dict | None:
        """The highlighted catalog entry, or None."""
        i = self.highlighted.get(self.LIST)
        return self.catalog[i] if i is not None and 0 <= i < len(self.catalog) else None

    def preview_size(self) -> tuple[int, int]:
        """The preview pane's size in characters (columns, rows): as its host reported it (`Sized`), else a guess.

        The guess (before a host measured it) is the box's arithmetic at the screen's size: 95% by 90% less its
        border and padding, the list's 40 columns, the hint's and the message's lines and the pane's own border.
        """
        if (got := self.laid_sizes.get(PREVIEW)) is not None:
            return max(1, got[0]), max(1, got[1])
        cols, rows = self.size or SCREEN
        return max(1, cols * 95 // 100 - PREVIEW_COLS), max(1, rows * 90 // 100 - PREVIEW_ROWS)

    def preview(self) -> Text:
        """The highlighted map's preview at the pane's size (drawn again only when either changed)."""
        i = self.highlighted.get(self.LIST)
        cols, rows = self.preview_size()
        if self.drawn != (i, cols, rows):
            m = self.current
            self.drawn = (i, cols, rows)
            self.preview_text = (
                None
                if m is None
                else map_preview(m, self.fight.chars, cols, rows, self.folder, tileset=self.fight.tileset)
            )
        return self.preview_text or Text("")

    @property
    def shown(self) -> Text | None:
        """The preview of the highlighted map, as drawn (None: none highlighted)."""
        self.preview()
        return self.preview_text

    def view(self) -> K.Root:
        """The hint, the list beside the preview, and the message line."""
        return self.frame(self.preview())

    def frame(self, preview: Text) -> K.Root:
        """The screen with `preview` in the preview pane."""
        return K.Root(
            K.Column(
                K.Static(PICK_HINT, id="pickhead", style={"height": "1", "color": "$text-muted"}),
                K.Row(
                    K.OptionList(
                        id=self.LIST,
                        options=tuple(K.Option(f"m{i}", self.label(m)) for i, m in enumerate(self.catalog)),
                        highlighted=self.highlighted.get(self.LIST),
                        style={"width": "40", "border": "round $secondary"},  # an OptionList's height: auto
                        focus_style=LIST_FOCUS,
                    ),
                    K.Static(
                        preview,
                        id=PREVIEW,
                        style={"width": "1fr", "height": "1fr", "border": "round $secondary", "padding": "0 1"},
                        report_size=True,  # its size is the preview's (preview_size())
                    ),
                    id="pickpanes",
                    style={"height": "1fr"},
                ),
                K.Static(self.message, id="pickmsg", style={"height": "auto", "color": "$warning"}),
                id="pickbox",
                style=box("95%", "90%"),
            ),
            style=DIALOG,
        )

    def say(self, text: str) -> None:
        """Show `text` on the message line."""
        self.message = text

    def on_highlighted(self, event: EV.Highlighted) -> None:
        """A map highlighted: the message line cleared (its preview follows)."""
        if event.target == self.LIST:
            self.say("")

    def on_selected(self, event: EV.Selected) -> None:
        """Enter on a map: closed with its path (a broken one says why)."""
        if event.target != self.LIST or not event.option:
            return
        m = self.catalog[int(event.option[1:])]
        if m.get("grid") is None:
            self.say(f"can't use {map_file(m['path'], self.folder)}: {m['error']}")
            return
        if self.ctx is not None:
            self.ctx.pop(m["path"])

    def action_default(self) -> None:
        """`escape`: closed with the preselected map."""
        if self.ctx is not None:
            self.ctx.pop(self.catalog[self.default]["path"] if self.default is not None else None)


# ---------------------------------------------------------------------------- placement

MIN_CELLS = 10  # the placement screen's map window is never smaller than this many cells either way
FOOT_MARK = "▒▒"  # the placement screen: a big fighter's footprint under the cursor (its cells but the cursor's)
PLACE_MAP = "placemap"


class Placement(FightDialog):
    """Put fighters on the map one by one, or a side at once in a deploy zone.

    The cursor moves over the free cells, Enter (or a click) places the current one, `a` auto-places the rest, `u`
    undoes the last one, Esc auto-places the rest. `z` starts a deploy zone: Enter on one corner and on the opposite
    one places every unplaced fighter of the current one's side in that rectangle (the fight keeps it as the side's
    zone; both corners on one level), `u` undoes the group, Esc cancels the zone. The map is a window like the fight
    screen's (one level of a map with levels: `<` / `>`, its title naming it). `entry`: joiners, the cursor starts by
    an exit (or in their side's zone). Closed with the ids placed by hand.
    """

    HELP_GROUP = "Placing"
    MODAL = True
    BINDINGS = (
        KY.Binding("a", "auto", "Auto-place the rest"),
        KY.Binding("u", "undo", "Undo"),
        KY.Binding("z", "zone", "Zone for the side"),
        KY.Binding("escape", "escape", "Auto-place the rest", show=False),
        KEYS,
    )

    def __init__(self, fight: FightLogic, names: list[str], *, entry: bool = False) -> None:
        """The screen of `fight` for the fighters `names` (their ids); `entry`: they are joiners."""
        super().__init__()
        self.fight = fight
        self.names = list(names)
        self.entry = entry
        # (ids placed, everyone's status before, the zones before), for undo: one fighter, or a zone's group
        self.done: list[tuple[list, dict, dict]] = []
        self.zone_mode = False  # z: the cursor marks a zone's corners
        self.corner: tuple | None = None  # the zone's first corner, once marked
        self.note: Text | str = ""
        self.closed = False
        self.map = self.add_map(PLACE_MAP, MapState(PLACE_MAP))
        self.map.on_z = self.action_zone
        self.map.grid = fight.grid
        self.map.window = Viewport.whole(fight.grid)
        self.map.fighters = []

    def placed(self) -> set:
        """The ids placed so far (by hand or in a zone)."""
        return {n for d in self.done for n in d[0]}

    @property
    def current(self) -> dict | None:
        """The next fighter to place, or None when everyone is placed."""
        left = [n for n in self.names if n not in self.placed()]
        return self.fight.by_id(left[0]) if left else None

    def mounted(self) -> None:
        """The window fitted, the first fighter to place, the map focused."""
        self.fit_window()
        self.start()
        if not self.closed:
            self.focused = PLACE_MAP

    def handle(self, event: EV.Event) -> bool:
        """The base's handling; a new size fits the window again."""
        taken = super().handle(event)
        if isinstance(event, EV.Resized):
            self.fit_window()
        return taken

    def fit_window(self) -> None:
        """The window for the screen: the box takes up to 90% of the width; the header, messages and legend the rest."""
        w, h = self.size or (0, 0)
        if w and h and self.map.window is not None:
            self.map.window.fit(self.fight.grid, max(MIN_CELLS, (w * 9 // 10 - 8) // 2), max(MIN_CELLS, h - 14))

    def free(self, c: dict) -> set:
        """The cells `c` can be placed on (the top-left of their footprint)."""
        f = self.fight
        return {x for x in f.grid["cells"] if not R.place_problem(c, x, f.chars, f.grid)}

    def reachable_cells(self, c: dict) -> set:
        """The cells the cursor may go to: where `c` fits; for a big fighter every free cell (a refusal is said)."""
        if R.foot(c) == 1:
            return self.free(c)
        grid = self.fight.grid
        return {x for x, e in grid["cells"].items() if not e["blocks"] and not R.occupant(x, self.fight.chars, c)}

    def footprint(self, c: dict) -> dict:
        """The marks of a big fighter's footprint under the cursor: green where it fits, red where it is refused."""
        view = self.map
        if R.foot(c) == 1 or view.cursor is None or self.zone_mode:
            return {}
        ok = not R.place_problem(c, view.cursor, self.fight.chars, self.fight.grid)
        style = "bold green" if ok else "bold red"
        return {x: (FOOT_MARK, style) for x in R.square(tuple(view.cursor), R.foot(c)) if x != tuple(view.cursor)}

    def finish(self) -> None:
        """Closed with the ids placed by hand (the fight auto-places whoever is left)."""
        if self.closed:
            return
        self.closed = True
        if self.ctx is not None:
            self.ctx.pop(sorted(self.placed(), key=self.names.index))

    def start(self) -> None:
        """The map set up for the next fighter to place; everyone placed: done."""
        c = self.current
        if c is None:
            self.finish()
            return
        view = self.map
        self.zone_mode, self.corner = False, None
        view.shade = self.reachable_cells(c)
        fits = self.free(c)
        view.cursor = view.home = self.fight.entry_cell(c, fits) if self.entry else self.fight.suggest_cell(c)
        view.reveal(view.cursor)

    def zone_shown(self, c: dict) -> set:
        """The cells drawn as a zone: the rectangle being marked, else the current fighter's side's zone."""
        view, f = self.map, self.fight
        if self.zone_mode and self.corner is not None and view.cursor is not None:
            if R.level_of(self.corner, f.grid) != R.level_of(view.cursor, f.grid):
                return {self.corner}  # a zone stays on one level: the corner alone
            rect = PO.zone_rect(self.corner, view.cursor)
        else:
            side = AI.side_of(c, f.sides)
            rect = f.zones.get(side) if side is not None else None
        if rect is None:
            return set()
        return {(x, y) for y in range(rect[1], rect[3] + 1) for x in range(rect[0], rect[2] + 1)}

    def head(self, c: dict) -> str:
        """The header line: whom to place and the keys (in zone mode: the corner to mark)."""
        f = self.fight
        if self.zone_mode:
            head = (
                f"Zone for {f.side_label(c)}: Enter on {'the opposite corner' if self.corner else 'one corner'}"
                f"{f' (from {R.fmt_cell(self.corner)})' if self.corner else ''}, Esc cancels"
            )
        else:
            n, i = len(self.names), len(self.placed()) + 1
            head = (
                f"Place {c['name']} ({f.side_label(c)}){f', {i} of {n}' if n > 1 else ''}: arrows/hjkl move, "
                "Enter or a click places, z zone for the side, a auto-places the rest, u undoes the last one, "
                "Esc = auto-place the rest"
            )
        if R.leveled(f.grid):
            head += ", < / > the level on the left / right"
        return head

    def drawn(self, c: dict) -> tuple[Text, Text]:
        """The map's cells and what goes under them (the legend, the off-screen line)."""
        f, view = self.fight, self.map
        win = view.window  # (z is the zone here, not the overview)
        with R.seen_traps(f.traps):
            cells = map_text(
                f.grid,
                f.chars,
                sides=f.sides,
                colors=f.side_colors,
                auto=f.auto,
                shade=view.shade,
                cursor=view.cursor,
                ghost=None if self.zone_mode else label_of(c["name"], [x["name"] for x in f.chars]),
                objects=f.session.state.ground,
                window=win,
                zone=self.zone_shown(c),
                tileset=f.tileset,
                marks=self.footprint(c),
                ground_marks=() if f.board.layers() else f.session.state.marks,
                fog=None if f.board.layers() else f.board.map_fog(),
                fog_phase=view.fog_phase,
                floor_flag=f.board.layers(),
            )
            foot = legend_text(
                f.grid,
                f.chars,
                f.sides,
                f.side_colors,
                max(2 * win.cols, 24),
                objects=f.session.state.ground,
                tileset=f.tileset,
                level=view.level,
            )
        if counts := offscreen(win, f.chars, f.sides):
            foot.append("\n")
            foot.append_text(offscreen_text(counts, f.side_colors))
        return cells, foot

    def map_title(self) -> str:
        """The map pane's title: the map's name (and level) and the cursor's cell."""
        cursor = self.map.cursor
        return self.fight.board.map_title(self.map) + (f"  {R.fmt_cell(cursor, self.fight.grid)}" if cursor else "")

    def view(self) -> K.Root:
        """The header, the map (its cells over the legend) and the message line."""
        c = self.current
        layers = None
        if c is None:
            cells, foot, head = Text(""), Text(""), ""
        else:
            cells, foot = self.drawn(c)
            head = self.head(c)
            layers = self.fight.board.map_layers(self.map, self.fight.chars)
        return K.Root(
            K.Column(
                K.Static(Text(head), id="placehead", style={"width": "auto", "max-width": "70"}),
                K.Pane(
                    title=self.map_title() if c is not None else "",
                    body=(
                        K.Map(text=cells, id=PLACE_MAP, style={"width": "auto", "height": "auto"}, **(layers or {})),
                        K.Static(foot, id="placefoot", style={"width": "auto", "height": "auto"}),
                    ),
                    id="placepane",
                    style={"width": "auto", "height": "auto"},
                ),
                K.Static(self.note, id="placemsg"),
                id="placebox",
                style=box("auto", "auto", **{"max-width": "90%"}),
            ),
            style=DIALOG,
        )

    def say(self, text: str = "", style: str = "red") -> None:
        """Show `text` on the message line (empty: clear it)."""
        self.note = Text(text, style=style) if text else ""

    def on_map(self, event: EV.MapEvent) -> None:
        """Enter or a click on a cell: placed there; Esc on the map: as the screen's Esc."""
        match event:
            case EV.MapPicked(_, cell):
                self.place(cell)
            case EV.MapCleared():
                self.action_escape()
            case EV.ZoneMarked(_, a, b):
                for corner in (a, b):  # both corners picked, as Enter on each
                    self.map.cursor = corner
                    self.place(corner)

    def place(self, cell: tuple[int, int]) -> None:
        """Enter or a click on `cell`: the current fighter goes there (in zone mode: a corner is marked)."""
        c, f = self.current, self.fight
        if c is None:
            return
        if self.zone_mode:
            self.mark_corner(tuple(cell))
            return
        snap = {R.fid(x): copy_status(R.st(x)) for x in f.chars}
        try:
            f.session.place(c, cell)
        except ValueError as e:
            self.say(str(e))
            return
        self.done.append(([R.fid(c)], snap, dict(f.zones)))
        f.log_line(f"{c['name']} placed at {R.fmt_cell(cell)}")
        f.refresh_status()  # the fight screen behind shows them on the map
        self.say()
        self.start()

    def action_zone(self) -> None:
        """z: mark a deploy zone for the current fighter's side (z again, or Esc, cancels)."""
        c = self.current
        if c is None:
            return
        if self.zone_mode:
            self.action_escape()
            return
        if AI.side_of(c, self.fight.sides) is None:
            self.say(f"{c['name']} is on their own: zones are for a side (g sets sides)")
            return
        self.zone_mode, self.corner = True, None
        self.map.shade = {x for x, cell in self.fight.grid["cells"].items() if not cell["blocks"]}
        self.say("")

    def mark_corner(self, cell: tuple[int, int]) -> None:
        """A zone corner on `cell`: the first one is kept, the second places the side's unplaced fighters."""
        if self.corner is None:
            self.corner = cell
            return
        c, f = self.current, self.fight
        if R.level_of(cell, f.grid) != R.level_of(self.corner, f.grid):
            first = R.level_name(R.level_of(self.corner, f.grid), f.grid)
            self.say(f"a zone stays on one level: its first corner is on {first}")
            return
        side = AI.side_of(c, f.sides)
        rect = PO.zone_rect(self.corner, cell)
        group = [n for n in self.names if n not in self.placed() and AI.side_of(f.by_id(n), f.sides) == side]
        room = [x for x in PO.zone_cells(rect, f.grid) if not any(R.position(o) == x for o in f.chars if R.on_grid(o))]
        if len(room) < len(group):
            self.corner = None
            self.say(f"the zone holds {len(room)} free cells for {len(group)} fighters: mark a bigger one")
            return
        snap = {R.fid(x): copy_status(R.st(x)) for x in f.chars}
        zones_before = dict(f.zones)
        f.zones[side] = rect
        for n in group:
            f.place_fighter(f.by_id(n))
        self.done.append((group, snap, zones_before))
        f.log_line(
            f"{side} zone {R.fmt_cell(rect[:2])} to {R.fmt_cell(rect[2:])}: "
            + ", ".join(f"{f.by_id(n)['name']} at {R.fmt_cell(R.position(f.by_id(n)))}" for n in group)
        )
        f.refresh_status()
        self.say()
        self.start()

    def action_undo(self) -> None:
        """`u`: undo the last placement (one fighter, or a zone's group)."""
        if self.zone_mode:
            self.action_escape()
            return
        if not self.done:
            self.say("nothing to undo")
            return
        f = self.fight
        ids, snap, zones = self.done.pop()
        for x in f.chars:  # back as they were, the ranges the placement changed included
            if R.fid(x) in snap and R.st(x) != snap[R.fid(x)]:
                f.session.set_status(x, snap[R.fid(x)])
        f.zones.clear()
        f.zones.update(zones)
        f.log_line(f"{', '.join(f.by_id(i)['name'] for i in ids)} taken off the map again")
        f.refresh_status()
        self.start()

    def action_escape(self) -> None:
        """Esc: cancel the zone being marked, else auto-place the rest."""
        if self.zone_mode:
            self.zone_mode, self.corner = False, None
            c = self.current
            if c is not None:
                self.map.shade = self.free(c)
            self.say("zone cancelled", style="")
            return
        self.action_auto()

    def action_auto(self) -> None:
        """`a`: closed; the fight auto-places whoever is left."""
        self.finish()


# ---------------------------------------------------------------------------- the sides

SIDES_HELP = (
    "Sides: same name = allies; empty = on their own. Lethality: how far the AI takes an "
    "enemy (unconscious, down, dead). Attitude: how the AI plays them (aggressive, defensive, passive, "
    "avoiding, follow). AI: the AI plays their turns. Esc closes."
)


class Sides(FightDialog):
    """Who is on which side in this fight, how far and how the AI plays each one (lethality, attitude), and who.

    Starts from the sheets' `side` / `lethality` / `attitude`; changes last for this fight only. `locked`: the
    fighters whose side can't change (a match's participants, a step's party: their side), refused with
    `locked_note`; `on_ai()`: called after an AI box is toggled (the tournament or campaign saves who plays whom).
    """

    HELP_GROUP = "Sides"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "close", "Close"), KEYS)

    def __init__(
        self,
        fight: FightLogic,
        *,
        locked: dict[str, str] | None = None,
        locked_note: str = "",
        on_ai: Callable[[], None] | None = None,
    ) -> None:
        """The sides screen of `fight`: a row per fighter, the first side field focused."""
        super().__init__()
        self.fight = fight
        self.locked = dict(locked or {})
        self.locked_note = locked_note
        self.on_ai = on_ai
        self.ids = [R.fid(c) for c in fight.chars]
        for i, c in enumerate(fight.chars):
            self.values[f"side{i}"] = AI.side_of(c, fight.sides) or ""
        self.focused = "side0" if self.ids else None

    def row(self, i: int, c: dict) -> K.Row:
        """Fighter `c`'s row (the `i`th): their name, side, lethality, attitude and AI box."""
        f = self.fight
        return K.Row(
            K.Static(c["name"], id=f"name{i}", style={"width": "28"}),
            K.Input(
                id=f"side{i}",
                value=self.values[f"side{i}"],
                placeholder="on their own",
                compact=True,
                style={"width": "1fr"},
            ),
            K.Select(
                id=f"leth{i}",
                options=tuple((x, x) for x in AI.LETHALITY),
                value=AI.lethality_of(c, f.lethal),
                allow_blank=False,
                compact=True,
                expanded=self.opened.get(f"leth{i}", False),
                style={"width": "18"},
            ),
            K.Select(
                id=f"att{i}",
                options=tuple((x, x) for x in AI.ATTITUDES),
                value=AI.attitude_of(c, f.attitudes),
                allow_blank=False,
                compact=True,
                expanded=self.opened.get(f"att{i}", False),
                style={"width": "18"},
            ),
            K.Checkbox(id=f"ai{i}", label="AI", value=R.fid(c) in f.auto, compact=True, style={"width": "10"}),
            id=f"siderow{i}",
            style={"height": "1", "margin": "0 0 1 0"},
        )

    def view(self) -> K.Root:
        """The help line and one row per fighter: side, lethality, attitude and AI."""
        return K.Root(
            K.Pane(
                body=(
                    K.Static(SIDES_HELP, id="sideshelp", style={"color": "$text-muted", "margin": "0 0 1 0"}),
                    *(self.row(i, c) for i, c in enumerate(self.fight.chars)),
                ),
                id="sides",
                scroll=True,
                classes="",
                style={
                    "width": "110",
                    "height": "auto",
                    "max-height": "90%",
                    "border": "thick $primary",
                    "background": "$surface",
                    "padding": "0 1",
                },
            ),
            style=DIALOG,
        )

    def fid_of(self, cid: str, prefix: str) -> str | None:
        """The fighter id of component `cid` of a row (`prefix` its kind: side, leth, att, ai), else None."""
        rest = cid[len(prefix) :]
        if not cid.startswith(prefix) or not rest.isdigit():
            return None
        i = int(rest)
        return self.ids[i] if i < len(self.ids) else None

    def on_changed(self, event: EV.Changed) -> None:
        """A side typed (refused for a locked one), a lethality or an attitude picked: kept for this fight."""
        f = self.fight
        if (fid := self.fid_of(event.target, "side")) is not None:
            side = self.locked.get(fid)
            if side is not None and event.value.strip() != side:
                self.values[event.target] = side
                self.notify(self.locked_note, WARNING)
                return
            f.set_side(fid, event.value.strip())
        elif (fid := self.fid_of(event.target, "att")) is not None:
            if event.value == AI.attitude_of(f.by_id(fid), {}):  # the sheet's own is no override: kept out
                f.attitudes.pop(fid, None)
            else:
                f.attitudes[fid] = event.value
        elif (fid := self.fid_of(event.target, "leth")) is not None:
            f.lethal[fid] = event.value

    def on_toggled(self, event: EV.Toggled) -> None:
        """The AI box toggled: the AI plays the fighter or not."""
        if (fid := self.fid_of(event.target, "ai")) is None:
            return
        if event.on:
            self.fight.auto.add(fid)
        else:
            self.fight.auto.discard(fid)
        if self.on_ai is not None:
            self.on_ai()

    def action_close(self) -> None:
        """`escape`: closed."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in a side field: closed, as the screen's Esc (the field isn't in a pane to go back to)."""
        self.action_close()
