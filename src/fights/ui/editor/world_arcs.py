"""The world form's stories (arcs): the arc list and the arc shown, with one row per step of its campaign.

`ArcSection` sits at the end of the world form (ui/editor/worlds.py's `WorldForm`, its parent): a list of the world's
arcs (added, removed), the one shown with its id, its campaign (chosen among the editor's campaigns, written as the
file's stem), its start (talk, begin, a flag or a place, with the flag's name or the place's id) and its `places`: one
row per step of the campaign, each with a place chosen among the world's places. A step left without a place is the
world lint's error, live in the problems pane, and blocks the save as every error does. Every change goes through the
form's edit().
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING

from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Input, Label, Select

from fights.engine import schema as S

if TYPE_CHECKING:
    from textual.app import ComposeResult

    from fights.ui.editor.docs import CampaignDoc
    from fights.ui.editor.worlds import WorldForm

TALK, BEGIN = S.ARC_STARTS
FLAG, ENTER = "flag", "enter"  # an arc's start as a dict: {"flag": name} or {"enter": place id}
STARTS = [("talk (start_arc)", TALK), ("begin", BEGIN), ("a flag", FLAG), ("entering a place", ENTER)]
NO_PLACE = "(no place)"


def start_kind(start: object) -> str:
    """An arc's `start` as its Select's value: talk, begin, flag or enter."""
    if isinstance(start, dict) and len(start) == 1:
        return next(iter(start))
    return start if start in S.ARC_STARTS else TALK


def start_arg(start: object) -> str:
    """The flag's name or the place's id of a `start` that is a dict ("" otherwise)."""
    if isinstance(start, dict) and len(start) == 1:
        return str(next(iter(start.values())))
    return ""


class ArcSection(Vertical):
    """The world form's arcs: the list and the arc shown (its parent is the WorldForm)."""

    at_arc = 0

    @property
    def form(self) -> WorldForm:
        """The world form this section belongs to."""
        return self.parent  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        """The list and its buttons, the arc's fields, its step rows."""
        yield Label("Arcs (stories)", classes="tnhead")
        with Horizontal(classes="cpbar"):
            yield Select([], id="wd-arc", prompt="(no arc)", compact=True)
            yield Button("+ arc", id="wd-aadd", compact=True, tooltip="Add a story: a campaign at the world's places")
            yield Button("remove", id="wd-aremove", compact=True, tooltip="Remove the arc shown")
        with Vertical(id="wd-arcbox"):
            with Horizontal(classes="tnline"):
                yield Label("id")
                yield Input(id="wd-aid", compact=True, tooltip="The arc's id (snake_case): its flags' prefix")
            with Horizontal(classes="tnline"):
                yield Label("campaign")
                yield Select([], id="wd-acampaign", prompt="(pick a campaign)", compact=True)
            with Horizontal(classes="tnline"):
                yield Label("start")
                yield Select(STARTS, id="wd-astart", allow_blank=False, value=TALK, compact=True)
                yield Input(id="wd-astartarg", compact=True, tooltip="The flag's name, or the place's id")
            yield Label("Places (each step of the campaign at a place of the world)", classes="cphead")
            yield Vertical(id="wd-aplaces")

    # ------------------------------------------------------------------ what is shown
    def arcs(self, d: dict | None = None) -> list[dict]:
        """The world's arcs (those that are objects)."""
        v = (self.form.data if d is None else d).get("arcs")
        return [a for a in v if isinstance(a, dict)] if isinstance(v, list) else []

    def arc(self, d: dict | None = None) -> dict | None:
        """The arc shown (in `d`, default the record)."""
        items = self.arcs(d)
        return items[min(self.at_arc, len(items) - 1)] if items else None

    def campaign_doc(self, raw: object) -> CampaignDoc | None:
        """The editor's campaign an arc names (by file stem, file name or name), or None."""
        if not isinstance(raw, str) or not raw:
            return None
        want = raw.lower()
        for doc in self.form.editor.campaigns:
            path = doc.source.path
            if want in {path.stem.lower(), path.name.lower(), doc.name.lower()} or Path(raw).name == path.name:
                return doc
        return None

    def campaign_options(self, current: object) -> list[tuple[str, str]]:
        """The editor's campaigns as (name, file stem), and what the arc says now when it is none of them."""
        out = [(doc.name, doc.source.path.stem) for doc in self.form.editor.campaigns if not doc.deleted]
        if isinstance(current, str) and current and self.campaign_doc(current) is None:
            out.append((f"{current} (not found)", current))
        return out

    def refresh_arcs(self) -> None:
        """The list and the arc shown (none: the box hidden)."""
        self.refresh_list()
        a = self.arc()
        self.query_one("#wd-arcbox", Vertical).display = a is not None
        if a is None:
            return
        self.put("wd-aid", a.get("id"))
        doc = self.campaign_doc(a.get("campaign"))
        value = doc.source.path.stem if doc is not None else a.get("campaign")
        sel = self.query_one("#wd-acampaign", Select)
        sel.set_options(self.campaign_options(a.get("campaign")))
        if isinstance(value, str) and value:
            sel.value = value
        start = self.query_one("#wd-astart", Select)
        if start.value != start_kind(a.get("start")):
            start.value = start_kind(a.get("start"))
        self.put("wd-astartarg", start_arg(a.get("start")))
        self.refresh_places()

    def refresh_list(self) -> None:
        """The arc list's labels."""
        ids = [a.get("id") for a in self.arcs()]
        sel = self.query_one("#wd-arc", Select)
        sel.set_options([(f"{k + 1}. {i}", str(k)) for k, i in enumerate(ids)])
        if ids:
            self.at_arc = min(self.at_arc, len(ids) - 1)
            sel.value = str(self.at_arc)

    def refresh_places(self) -> None:
        """One row per step of the arc's campaign: the step's id and its place (a select among the world's)."""
        box = self.query_one("#wd-aplaces", Vertical)
        box.remove_children()
        a = self.arc()
        doc = self.campaign_doc((a or {}).get("campaign"))
        if a is None or doc is None:
            return
        places = a.get("places") if isinstance(a.get("places"), dict) else {}
        ids = [p["id"] for p in self.form.doc.places() if isinstance(p.get("id"), str)]
        rows = []
        for st in doc.steps():
            sid = st.get("id")
            if not isinstance(sid, str):
                continue
            pid = places.get(sid)
            options = [(i, i) for i in dict.fromkeys([*ids, *([pid] if isinstance(pid, str) and pid else [])])]
            given = {"value": pid} if isinstance(pid, str) and pid else {}
            rows.append(
                Horizontal(
                    Label(sid),
                    Select(options, name=f"arcplace:{sid}", prompt=NO_PLACE, compact=True, **given),
                    classes="tnline wdarcplace",
                )
            )
        box.mount_all(rows)

    def put(self, wid: str, value: object) -> None:
        """An input's text from a value (None: blank), set only when it differs."""
        text = "" if value is None else str(value)
        box = self.query_one(f"#{wid}", Input)
        if box.value != text:
            box.value = text

    # ------------------------------------------------------------------ editing
    def on_arc(self, change: object, *, rows: bool = False) -> None:
        """`change` (a callable on the arc) on the arc shown, one undo step of the form."""
        self.form.edit(lambda d: change(a) if (a := self.arc(d)) is not None else None, rows=rows)  # type: ignore[operator]

    def on_input_changed(self, ev: Input.Changed) -> None:
        """The arc's id, or the start's flag or place typed."""
        ev.stop()
        if self.form.editor.world is None or ev.value != ev.input.value or self.arc() is None:
            return
        value = ev.value.strip()
        if ev.input.id == "wd-aid":
            self.on_arc(lambda a: a.__setitem__("id", value))
            self.refresh_list()
        elif ev.input.id == "wd-astartarg":
            kind = str(self.query_one("#wd-astart", Select).value)
            if kind in (FLAG, ENTER):
                self.on_arc(lambda a: a.__setitem__("start", {kind: value}))

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The arc shown picked, its campaign, its start, a step's place."""
        ev.stop()
        if self.form.editor.world is None or ev.value != ev.select.value:
            return
        blank = ev.select.is_blank()
        value = "" if blank else str(ev.value)
        what, _, sid = (ev.select.name or "").partition(":")
        if ev.select.id == "wd-arc":
            if not blank and int(value) != self.at_arc:
                self.at_arc = int(value)
                self.refresh_arcs()
        elif self.arc() is None:
            return
        elif ev.select.id == "wd-acampaign" and value and not self.same_campaign(value, self.arc().get("campaign")):
            self.on_arc(lambda a: a.__setitem__("campaign", value))
            self.refresh_places()
        elif ev.select.id == "wd-astart":
            self.set_start(value)
        elif what == "arcplace":
            self.on_arc(lambda a: self.set_place(a, sid, value))

    def same_campaign(self, stem: str, current: object) -> bool:
        """Whether the select's `stem` is the campaign the arc names now (by stem, file name or name).

        The select shows a campaign by its file stem; an arc may name it by its name ("Night Shift"). Showing it must
        not rewrite the arc, or opening a world would mark it unsaved.
        """
        if stem == current:
            return True
        doc = self.campaign_doc(current)
        return doc is not None and doc.source.path.stem == stem

    def set_start(self, kind: str) -> None:
        """The arc's start as `kind`: talk (the default, unwritten), begin, or a flag or a place with the typed text."""
        arg = self.query_one("#wd-astartarg", Input).value.strip()
        if start_kind((self.arc() or {}).get("start")) == kind:
            return
        if kind == TALK:
            self.on_arc(lambda a: a.pop("start", None))
        elif kind == BEGIN:
            self.on_arc(lambda a: a.__setitem__("start", BEGIN))
        else:
            self.on_arc(lambda a: a.__setitem__("start", {kind: arg}))

    @staticmethod
    def set_place(a: dict, sid: str, pid: str) -> None:
        """Step `sid`'s place (blank: taken off `places`)."""
        if not isinstance(a.get("places"), dict):
            a["places"] = {}
        if pid:
            a["places"][sid] = pid
        else:
            a["places"].pop(sid, None)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """+ arc, remove."""
        ev.stop()
        if self.form.editor.world is None:
            return
        if ev.button.id == "wd-aadd":
            self.add_arc()
        elif ev.button.id == "wd-aremove" and self.arc() is not None:
            at = min(self.at_arc, len(self.arcs()) - 1)
            self.form.edit(lambda d: self.drop(d, at))
            self.refresh_arcs()

    @staticmethod
    def drop(d: dict, at: int) -> None:
        """Arc `at` off the world (an emptied list removed)."""
        d["arcs"].pop(at)
        if not d["arcs"]:
            d.pop("arcs")

    def add_arc(self) -> None:
        """+ arc: a new arc (a free id, the first campaign, no places yet), shown."""
        taken = set(self.form.ids()) | {a.get("id") for a in self.arcs()}
        k = 1
        while f"arc{k}" in taken:
            k += 1
        first = next((doc for doc in self.form.editor.campaigns if not doc.deleted), None)
        new = {"id": f"arc{k}", "campaign": first.source.path.stem if first else "", "places": {}}
        self.at_arc = len(self.arcs())
        self.form.edit(lambda d: d.setdefault("arcs", []).append(copy.deepcopy(new)))
        self.refresh_arcs()
