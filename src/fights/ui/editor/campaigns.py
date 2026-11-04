"""The editor's campaign area (editor.py): the form for a campaign file of `--campaigns DIR`.

`CampaignForm` (`#form-campaign`, `app.campaign_form`) edits the name, the briefing, the party's size and roster
(entries added from the editor's fighters and creatures, removed, moved), the start step, and the steps one at a
time (picked in the step list; added, removed, moved): each with its id, a scenario picked from the editor's
scenarios, its side, briefing and texts, its `deadline` (whole days; a world's arcs only), and its rows of `sets` (a
flag and a `when`), `joins` (who, and a `when`) and `next` (a result among either, win, lose and late, flags,
not_flags and a `go` among the steps and endings); then the endings (id, result, text).
A `when` is typed as written ("win", "lose", "always") or as "alive: boss", "dead: boss", "fled: boss" (a `joins`
one: "flag: name"). Its lint is balance.campaign_lint() on what the editor holds; New / Copy / Delete come through
the app's dispatch().
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, ContentSwitcher, Input, Label, OptionList, Select, Static
from textual.widgets.option_list import Option

from fights.engine import balance as B
from fights.engine import schema as S
from fights.ui.editor.dialogs import Ask, AskScreen
from fights.ui.editor.docs import CampaignDoc
from fights.ui.editor.tournaments import DimPickScreen, ParticipantPickScreen

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult

    from fights.editor import EditorApp
    from fights.ui.editor.docs import Source

TEXT_FIELDS = {"cp-name": "name", "cp-briefing": "briefing"}  # the campaign's own text fields (blank: key removed)
STEP_FIELDS = {"cp-sid": "id", "cp-side": "side", "cp-sbrief": "briefing", "cp-win": "win_text", "cp-lose": "lose_text"}
KEEP_BLANK = ("name", "id")  # fields written even when blank (the lint says what is wrong)
ANY = "any"  # a `next` row's result Select when the option takes either result
RESULT_OPTIONS = [("either", ANY), ("win", "win"), ("lose", "lose"), ("late", S.LATE)]
ENDING_RESULTS = [("win", "win"), ("lose", "lose")]
ROSTER_BUTTONS = (
    ("cp-radd", "+ fighter or creature", "Add a fighter or a creature to the roster"),
    ("cp-rremove", "remove", "Take the selected entry off the roster (none left: anyone may come)"),
    ("cp-rup", "↑", "Move the selected entry up"),
    ("cp-rdown", "↓", "Move the selected entry down"),
)
STEP_BUTTONS = (
    ("cp-sadd", "+ step", "Add a step"),
    ("cp-sremove", "remove", "Remove the step shown"),
    ("cp-sup", "↑", "Move the step shown up"),
    ("cp-sdown", "↓", "Move the step shown down"),
)
ROWS = {"sets": "cp-sets", "joins": "cp-joins", "next": "cp-next"}  # a step's row lists -> their box
WHEN_TIP = 'win, lose or always; or a preset\'s fate: "alive: boss", "dead: boss", "fled: boss"'
JOIN_TIP = 'win (the default), lose or always; or "flag: name"'


def when_text(when: object) -> str:
    """A `when` as the form shows it: "win", or "alive: boss" for {"alive": "boss"}."""
    if isinstance(when, dict) and len(when) == 1:
        ((k, v),) = when.items()
        return f"{k}: {v}"
    return "" if when is None else str(when)


def parse_when(text: str) -> object:
    """A `when` typed in the form: "alive: boss" is {"alive": "boss"}, anything else as typed."""
    key, colon, value = text.partition(":")
    if colon and key.strip() and value.strip():
        return {key.strip(): value.strip()}
    return text.strip()


def flags_text(flags: object) -> str:
    """A list of flags as the form shows it: "a, b"."""
    return ", ".join(str(f) for f in flags) if isinstance(flags, list) else ""


def parse_flags(text: str) -> list[str]:
    """Flags typed in the form: separated by commas or spaces."""
    return [f for f in text.replace(",", " ").split() if f]


def free_id(taken: set[str], base: str) -> str:
    """`base`, else `base_2`, `base_3` ...: an id none of `taken` is."""
    out, n = base, 2
    while out in taken:
        out, n = f"{base}_{n}", n + 1
    return out


class StepScenarioPickScreen(DimPickScreen):
    """A step's scenario: the editor's scenarios, the ones with lint errors dimmed and not pickable."""

    TITLE_TEXT = "The step's scenario (Enter); the dimmed ones have errors. Esc cancels"


class CampaignForm(VerticalScroll):
    """The campaign form: name, briefing, party, start, the roster, the step shown with its rows, the endings."""

    at = 0  # the step the form shows (an index into `steps`)

    @property
    def editor(self) -> EditorApp:
        """The editor app (the open campaign, its folders, the shared helpers)."""
        return self.app

    def compose(self) -> ComposeResult:
        """The fields, the roster and its buttons, the step list and the step shown, the endings."""
        for wid, label, hint in (
            ("cp-name", "name", "The campaign's name"),
            ("cp-briefing", "briefing", "What the campaign is about (the start menu and the story)"),
            ("cp-size", "party size", "How many fighters the player picks at the start (1 to 6)"),
        ):
            with Horizontal(classes="tnline"):
                yield Label(label)
                yield Input(id=wid, compact=True, tooltip=hint)
        with Horizontal(classes="tnline"):
            yield Label("start")
            yield Select([], id="cp-start", prompt="(no step)", compact=True)
        yield Label("Roster", classes="tnhead")
        yield Static("", id="cp-anyone")
        yield OptionList(id="cp-roster")
        with Horizontal(classes="cpbar"):
            for wid, label, hint in ROSTER_BUTTONS:
                yield Button(label, id=wid, compact=True, tooltip=hint)
        yield Label("Steps", classes="tnhead")
        with Horizontal(classes="cpbar"):
            yield Select([], id="cp-step", prompt="(no step)", compact=True)
            for wid, label, hint in STEP_BUTTONS:
                yield Button(label, id=wid, compact=True, tooltip=hint)
        with Vertical(id="cp-stepbox"):
            for wid, label, hint in (
                ("cp-sid", "id", "The step's id (snake_case, unique among the steps and endings)"),
                ("cp-side", "side", "The party's side in the scenario (blank: its first slot's)"),
                ("cp-sbrief", "briefing", "What the campaign screen says before the step"),
                ("cp-win", "win text", "What the story says when the party wins it"),
                ("cp-lose", "lose text", "What the story says when the party loses it"),
                ("cp-deadline", "deadline", "Days the step waits in a world's arc before it is late (blank: none)"),
            ):
                with Horizontal(classes="tnline"):
                    yield Label(label)
                    yield Input(id=wid, compact=True, tooltip=hint)
            with Horizontal(classes="tnline"):
                yield Label("scenario")
                yield Button("(pick a scenario)", id="cp-scenario", compact=True, tooltip="Pick the step's scenario")
            yield Label("Sets flags (flag, when)", classes="cphead")
            yield Vertical(id="cp-sets")
            yield Button("+ flag", id="cp-addset", compact=True, tooltip="A flag this step sets at its end")
            yield Label("Joins (who, when)", classes="cphead")
            yield Vertical(id="cp-joins")
            yield Button("+ join", id="cp-addjoin", compact=True, tooltip="A fighter who joins the party")
            yield Label("Next (result, flags, not flags, go)", classes="cphead")
            yield Vertical(id="cp-next")
            yield Button("+ way on", id="cp-addnext", compact=True, tooltip="Where the campaign goes after the step")
        yield Label("Endings (id, result, text)", classes="tnhead")
        yield Vertical(id="cp-endings")
        yield Button("+ ending", id="cp-addend", compact=True, tooltip="A way the campaign can end")

    # ------------------------------------------------------------------ what the open campaign is
    @property
    def doc(self) -> CampaignDoc:
        """The open campaign."""
        return self.editor.campaign

    @property
    def data(self) -> dict:
        """The open campaign's record."""
        return self.doc.data

    def step(self, d: dict | None = None) -> dict | None:
        """The step the form shows (in `d`, default the record), or None when there is none."""
        steps = (self.data if d is None else d).get("steps")
        if not isinstance(steps, list) or not steps:
            return None
        return steps[min(self.at, len(steps) - 1)] if isinstance(steps[min(self.at, len(steps) - 1)], dict) else None

    def ids(self) -> list[str]:
        """Every step's and ending's id, in file order (those that are strings)."""
        return [x["id"] for x in [*self.doc.steps(), *self.doc.endings()] if isinstance(x.get("id"), str)]

    # ------------------------------------------------------------------ selection and drawing
    def select_campaign(self, doc: CampaignDoc) -> None:
        """Edit a campaign in the middle panel (its first step shown)."""
        ed = self.editor
        ed.owner = ed.new_owner = None
        ed.action, ed.char, ed.map = None, None, None
        if ed.campaign is not doc:
            self.at = 0
        ed.campaign = doc
        ed.mode, ed.new_kind = "campaign", "campaign"
        ed.show_form()
        ed.records.show_matchup(on=False)
        self.refresh_form()
        ed.show_json()
        ed.set_subtitle(f"campaign: {doc.source.rel}")
        self.campaign_changed(now=True)

    def refresh_form(self) -> None:
        """Every widget from the open campaign's data (after a load, a JSON apply, an edit)."""
        data = self.data
        party = data.get("party") if isinstance(data.get("party"), dict) else {}
        self.put("#cp-name", data.get("name"))
        self.put("#cp-briefing", data.get("briefing"))
        self.put("#cp-size", party.get("size"))
        self.refresh_choices()
        self.refresh_roster()
        self.refresh_step()
        self.refresh_endings()

    def put(self, wid: str, value: object) -> None:
        """An input's text from a value (None: blank), set only when it differs."""
        text = "" if value is None else str(value)
        box = self.query_one(wid, Input)
        if box.value != text:
            box.value = text

    def refresh_choices(self) -> None:
        """The start and step lists from the steps (a start that names no step kept as an option)."""
        ids = [st.get("id") for st in self.doc.steps()]
        start = self.data.get("start")
        options = [(str(i), str(i)) for i in dict.fromkeys([*ids, *([start] if isinstance(start, str) else [])])]
        sel = self.query_one("#cp-start", Select)
        sel.set_options(options)
        if isinstance(start, str) and start:
            sel.value = start
        steps = self.query_one("#cp-step", Select)
        steps.set_options([(f"{k + 1}. {i}", str(k)) for k, i in enumerate(ids)])
        if ids:
            self.at = min(self.at, len(ids) - 1)
            steps.value = str(self.at)

    def refresh_roster(self, keep: int | None = None) -> None:
        """The roster list (keeping the highlight, or on `keep`), and whether anyone may come."""
        roster = self.doc.roster()
        ol = self.query_one("#cp-roster", OptionList)
        at = ol.highlighted if keep is None else keep
        ol.clear_options()
        ol.add_options([Option(self.person_label(i, p)) for i, p in enumerate(roster or [], 1)])
        if ol.option_count:
            ol.highlighted = min(max(at or 0, 0), ol.option_count - 1)
        anyone = "" if roster else "(no roster: any fighter of the fighters folder or common creature can come)"
        self.query_one("#cp-anyone", Static).update(Text(anyone, "dim"))
        ol.display = bool(roster)

    def person_label(self, i: int, p: dict) -> Text:
        """A roster or join entry: number, who (sheet name, or creature)."""
        t = Text(f"{i:>2}. " if i else "")
        if p.get("creature"):
            return t.append(str(p["creature"]), "bold").append("  creature", "dim")
        o = self.sheet_owner(p.get("sheet"))
        return t.append(o.label if o is not None else str(p.get("sheet")), "bold")

    def sheet_owner(self, raw: object) -> object:
        """The editor's fighter an entry's `sheet` names (resolved like a preset's), or None."""
        form = self.editor.scenario_form
        if not isinstance(raw, str):
            return None
        for base in (self.doc.source.path.parent, *form.scenario_sheet_bases()):
            if (o := form.sheet_owner_at(Path(base) / raw)) is not None:
                return o
        return None

    def refresh_step(self) -> None:
        """The step shown: its fields and its rows (none: the box hidden)."""
        st = self.step()
        box = self.query_one("#cp-stepbox", Vertical)
        box.display = st is not None
        if st is None:
            return
        for wid, key in STEP_FIELDS.items():
            self.put(f"#{wid}", st.get(key))
        self.put("#cp-deadline", st.get("deadline"))
        self.query_one("#cp-scenario", Button).label = self.scenario_name(st.get("scenario"))
        self.refresh_rows()

    def refresh_rows(self) -> None:
        """The step's sets, joins and next rows, rebuilt."""
        st = self.step() or {}
        self._rows("#cp-sets", [self.set_row(i, r) for i, r in enumerate(self.items(st, "sets"))])
        self._rows("#cp-joins", [self.join_row(i, j) for i, j in enumerate(self.items(st, "joins"))])
        self._rows("#cp-next", [self.next_row(i, o) for i, o in enumerate(self.items(st, "next"))])

    @staticmethod
    def items(st: dict, key: str) -> list[dict]:
        """A step's list `key` (entries that aren't objects shown empty)."""
        v = st.get(key)
        return [e if isinstance(e, dict) else {} for e in v] if isinstance(v, list) else []

    def _rows(self, wid: str, rows: list[Horizontal]) -> None:
        """A row box's rows, replaced."""
        box = self.query_one(wid, Vertical)
        box.remove_children()
        box.mount_all(rows)

    def set_row(self, i: int, r: dict) -> Horizontal:
        """A `sets` row: the flag, the when, an x."""
        return Horizontal(
            Input(str(r.get("flag", "")), name=f"setflag:{i}", compact=True, tooltip="The flag's name (snake_case)"),
            Input(when_text(r.get("when")), name=f"setwhen:{i}", compact=True, tooltip=WHEN_TIP),
            Button("x", name=f"drop:sets:{i}", compact=True, tooltip="Remove this flag"),
            classes="cprow cpset",
        )

    def join_row(self, i: int, j: dict) -> Horizontal:
        """A `joins` row: who, the when, an x."""
        return Horizontal(
            Label(self.person_label(0, j)),
            Input(when_text(j.get("when", "win")), name=f"joinwhen:{i}", compact=True, tooltip=JOIN_TIP),
            Button("x", name=f"drop:joins:{i}", compact=True, tooltip="Remove this join"),
            classes="cprow cpjoin",
        )

    def go_options(self, current: object) -> list[tuple[str, str]]:
        """Where a `next` row can go: every step and ending (and what it says now, known or not)."""
        known = self.ids()
        return [(i, i) for i in dict.fromkeys([*known, *([current] if isinstance(current, str) and current else [])])]

    def next_row(self, i: int, o: dict) -> Horizontal:
        """A `next` row: the result, the flags, the not_flags, the go, an up and an x."""
        result = o.get("result") if o.get("result") in S.NEXT_RESULTS else ANY
        go = o.get("go")
        value = go if isinstance(go, str) and go else Select.BLANK
        go_sel = Select(self.go_options(go), value=value, name=f"nextgo:{i}", prompt="(go)", compact=True)
        return Horizontal(
            Select(RESULT_OPTIONS, value=result, allow_blank=False, name=f"nextresult:{i}", compact=True),
            Input(flags_text(o.get("flags")), name=f"nextflags:{i}", compact=True, tooltip="Flags all set"),
            Input(flags_text(o.get("not_flags")), name=f"nextnot:{i}", compact=True, tooltip="Flags none of set"),
            go_sel,
            Button("↑", name=f"up:next:{i}", compact=True, tooltip="Try this way on earlier"),
            Button("x", name=f"drop:next:{i}", compact=True, tooltip="Remove this way on"),
            classes="cprow cpnext",
        )

    def refresh_endings(self) -> None:
        """The endings' rows, rebuilt."""
        v = self.data.get("endings")
        items = [e if isinstance(e, dict) else {} for e in v] if isinstance(v, list) else []
        rows = []
        for i, e in enumerate(items):
            result = e.get("result") if e.get("result") in ("win", "lose") else "win"
            rows.append(
                Horizontal(
                    Input(str(e.get("id", "")), name=f"endid:{i}", compact=True, tooltip="The ending's id"),
                    Select(ENDING_RESULTS, value=result, allow_blank=False, name=f"endresult:{i}", compact=True),
                    Input(str(e.get("text", "")), name=f"endtext:{i}", compact=True, tooltip="What the end says"),
                    Button("x", name=f"drop:endings:{i}", compact=True, tooltip="Remove this ending"),
                    classes="cprow cpend",
                )
            )
        self._rows("#cp-endings", rows)

    def scenario_name(self, raw: object) -> str:
        """A step's scenario by name when the editor holds it, else as written."""
        sdoc = self.scenario_doc(raw)
        if sdoc is not None:
            return sdoc.name
        return "(pick a scenario)" if not raw else repr(raw)

    def scenario_doc(self, raw: object) -> object:
        """The editor's scenario a step names: by file stem or name (any case), or by its path."""
        if not isinstance(raw, str) or not raw:
            return None
        want = raw.lower()
        for d in self.editor.scenarios:
            if want in (d.source.path.stem.lower(), d.name.lower(), d.source.rel.lower()):
                return d
        return None

    # ------------------------------------------------------------------ editing
    def edit(self, change: Callable[[dict], None], *, rows: bool = True, keep: int | None = None) -> None:
        """Apply `change` to the open campaign's data as one undo step, then redraw (`rows`: the row boxes) and lint."""
        doc = self.doc
        trial = copy.deepcopy(doc.data)
        change(trial)
        if trial == doc.data:
            return
        doc.snapshot()
        doc.restore(trial)
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        if rows:
            self.refresh_choices()
            self.refresh_roster(keep=keep)
            self.refresh_step()
            self.refresh_endings()
        self.editor.show_json()
        self.campaign_changed()

    def edit_step(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the step shown (a campaign with no step: nothing)."""

        def on_step(d: dict) -> None:
            st = self.step(d)
            if st is not None:
                change(st)

        self.edit(on_step, rows=rows)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A field or a row's text typed."""
        ev.stop()
        if self.editor.campaign is None or ev.value != ev.input.value:
            return
        wid, value = ev.input.id, ev.value
        what, _, i = (ev.input.name or "").partition(":")
        if wid in TEXT_FIELDS:
            key = TEXT_FIELDS[wid]
            self.edit(
                lambda d: d.__setitem__(key, value) if value or key in KEEP_BLANK else d.pop(key, None), rows=False
            )
        elif wid == "cp-size":
            text = value.strip()
            size: object = int(text) if text.isdigit() else text
            self.edit(lambda d: self.party(d).__setitem__("size", size), rows=False)
        elif wid in STEP_FIELDS:
            self.set_step_field(STEP_FIELDS[wid], value)
        elif wid == "cp-deadline":
            text = value.strip()
            days: object = int(text) if text.isdigit() else text
            self.edit_step(lambda s: s.__setitem__("deadline", days) if text else s.pop("deadline", None))
        elif what in ROW_TEXT:
            self.set_row_text(what, int(i), value)

    def party(self, d: dict) -> dict:
        """The record's party (made when it isn't an object)."""
        if not isinstance(d.get("party"), dict):
            d["party"] = {}
        return d["party"]

    def set_step_field(self, key: str, value: str) -> None:
        """One of the step's own fields; a new id renames what `start` and every `go` call it (when it is free)."""
        st = self.step()
        if st is None:
            return
        old = st.get("id")

        def change(s: dict) -> None:
            if value or key in KEEP_BLANK:
                s[key] = value
            else:
                s.pop(key, None)

        def rename(d: dict) -> None:
            on = self.step(d)
            change(on)
            if key != "id" or not old or value in [x for x in self.ids() if x != old]:
                return
            if d.get("start") == old:
                d["start"] = value
            for s in d.get("steps") or []:
                for o in s.get("next") or [] if isinstance(s, dict) else []:
                    if isinstance(o, dict) and o.get("go") == old:
                        o["go"] = value

        self.edit(rename, rows=False)
        if key == "id":
            self.refresh_choices()

    def set_row_text(self, what: str, i: int, value: str) -> None:
        """A row's text field: a flag, a when, a next option's flags, an ending's id or text."""
        list_key, field, parse = ROW_TEXT[what]
        convert = {"when": parse_when, "flags": parse_flags, "text": str}[parse]
        new = convert(value)

        def change(d: dict) -> None:
            items = d.get("endings") if list_key == "endings" else (self.step(d) or {}).get(list_key)
            if not isinstance(items, list) or i >= len(items) or not isinstance(items[i], dict):
                return
            if parse == "flags" and not new:
                items[i].pop(field, None)
            elif list_key == "joins" and new == "win" and field not in items[i]:
                return  # the default, as the row shows it: left unwritten
            else:
                items[i][field] = new

        self.edit(change, rows=False)

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The start, the step shown, a next row's result or go, an ending's result."""
        ev.stop()
        if self.editor.campaign is None or ev.value != ev.select.value or ev.value is Select.BLANK:
            return
        value = str(ev.value)
        what, _, i = (ev.select.name or "").partition(":")
        if ev.select.id == "cp-start":
            self.edit(lambda d: d.__setitem__("start", value), rows=False)
        elif ev.select.id == "cp-step":
            if int(value) != self.at:
                self.at = int(value)
                self.refresh_step()
        elif what == "nextresult":
            self.set_next(int(i), "result", None if value == ANY else value)
        elif what == "nextgo":
            self.set_next(int(i), "go", value)
        elif what == "endresult":
            self.set_ending(int(i), "result", value)

    def set_next(self, i: int, key: str, value: str | None) -> None:
        """A field of the step's next option `i` (None: removed)."""

        def change(st: dict) -> None:
            options = st.get("next")
            if not isinstance(options, list) or i >= len(options) or not isinstance(options[i], dict):
                return
            if value is None:
                options[i].pop(key, None)
            else:
                options[i][key] = value

        self.edit_step(change)

    def set_ending(self, i: int, key: str, value: str) -> None:
        """A field of ending `i`."""

        def change(d: dict) -> None:
            ends = d.get("endings")
            if isinstance(ends, list) and i < len(ends) and isinstance(ends[i], dict):
                ends[i][key] = value

        self.edit(change, rows=False)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """The roster's and the steps' buttons, a row's x or up, the adds."""
        ev.stop()
        if self.editor.campaign is None:
            return
        what, _, rest = (ev.button.name or "").partition(":")
        if what == "drop":
            key, _, i = rest.partition(":")
            self.drop_row(key, int(i))
        elif what == "up":
            self.up_next(int(rest.partition(":")[2]))
        elif (act := BUTTONS.get(ev.button.id or "")) is not None:
            getattr(self, act)()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """Keep the roster's highlight inside the form."""
        ev.stop()

    # ------------------------------------------------------------------ rows
    def drop_row(self, key: str, i: int) -> None:
        """A row's x: the entry leaves its list (a step's sets, joins or next; the endings)."""

        def change(d: dict) -> None:
            items = d.get("endings") if key == "endings" else (self.step(d) or {}).get(key)
            if isinstance(items, list) and i < len(items):
                items.pop(i)

        self.edit(change)

    def up_next(self, i: int) -> None:
        """A next row's ↑: tried one place earlier."""
        if i == 0:
            return

        def change(st: dict) -> None:
            options = st.get("next")
            if isinstance(options, list) and i < len(options):
                options[i - 1], options[i] = options[i], options[i - 1]

        self.edit_step(change, rows=True)

    def add_set(self) -> None:
        """+ flag: a new `sets` row (a free flag name, set on a win)."""
        taken = {r.get("flag") for st in self.doc.steps() for r in self.items(st, "sets")}
        flag = free_id(taken, "new_flag")
        self.edit_step(lambda st: st.setdefault("sets", []).append({"flag": flag, "when": "win"}), rows=True)

    def add_next(self) -> None:
        """+ way on: a new `next` row going to the first ending (else the first step)."""
        ends = [e.get("id") for e in self.doc.endings()]
        go = next((x for x in [*ends, *self.ids()] if x), "")
        self.edit_step(lambda st: st.setdefault("next", []).append({"go": go}), rows=True)

    def add_join(self) -> None:
        """+ join: pick a fighter or a creature who joins the party at the step's end (on a win)."""
        self.pick_person(lambda e: self.edit_step(lambda st: st.setdefault("joins", []).append(e), rows=True))

    def add_ending(self) -> None:
        """+ ending: a new ending (a free id, a win, no text yet)."""
        eid = free_id(set(self.ids()), "ending")
        self.edit(lambda d: d.setdefault("endings", []).append({"id": eid, "result": "win", "text": ""}))

    def pick_person(self, then: Callable[[dict], None]) -> None:
        """The editor's fighters and creatures to pick one from; `then` gets the entry ({sheet} or {creature})."""
        ed = self.editor
        opts: list[tuple[Text | str, str, bool]] = [
            (f"fighter: {o.label}", f"sheet:{o.source.path}", True) for o in ed.sheet_owners()
        ]
        opts += [
            (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}", True)
            for o in ed.creature_owners()
        ]

        def got(oid: str | None) -> None:
            if (e := self.entry_for(oid)) is not None:
                then(e)

        ed.push_screen(ParticipantPickScreen(opts), got)

    def entry_for(self, oid: str | None) -> dict | None:
        """The picker's answer as an entry: {"creature": id} or {"sheet": the path the campaign names it by}."""
        if not oid:
            return None
        what, _, rest = oid.partition(":")
        if what == "creature":
            return {"creature": rest}
        form = self.editor.scenario_form
        o = form.sheet_owner_at(rest)
        return None if o is None else {"sheet": form.sheet_ref(self.doc.source.path.parent, o)}

    # ------------------------------------------------------------------ the roster
    def roster_selected(self) -> int | None:
        """The highlighted roster entry, or None."""
        ol = self.query_one("#cp-roster", OptionList)
        return ol.highlighted if ol.option_count else None

    def add_roster(self) -> None:
        """+ fighter or creature: an entry at the end of the roster (made when there is none)."""
        n = len(self.doc.roster() or [])
        self.pick_person(lambda e: self.edit(lambda d: self.party(d).setdefault("roster", []).append(e), keep=n))

    def remove_roster(self) -> None:
        """remove: the highlighted entry off the roster; an emptied roster is removed (anyone may come)."""
        i = self.roster_selected()
        if i is None:
            return

        def change(d: dict) -> None:
            roster = self.party(d).get("roster")
            if isinstance(roster, list) and i < len(roster):
                roster.pop(i)
            if not roster:
                self.party(d).pop("roster", None)

        self.edit(change, keep=i)

    def move_roster(self, step: int) -> None:
        """The highlighted roster entry `step` places along the roster."""
        i = self.roster_selected()
        roster = self.doc.roster() or []
        if i is None or not 0 <= i + step < len(roster):
            return

        def swap(d: dict) -> None:
            lst = self.party(d)["roster"]
            lst[i], lst[i + step] = lst[i + step], lst[i]

        self.edit(swap, keep=i + step)

    def up_roster(self) -> None:
        """↑: the highlighted roster entry one place up."""
        self.move_roster(-1)

    def down_roster(self) -> None:
        """↓: the highlighted roster entry one place down."""
        self.move_roster(1)

    # ------------------------------------------------------------------ the steps
    def add_step(self) -> None:
        """+ step: a new step (a free id, no scenario yet) after the others, shown; the start when it is the first."""
        sid = free_id(set(self.ids()), "step")
        n = len(self.doc.steps())

        def change(d: dict) -> None:
            d.setdefault("steps", []).append({"id": sid, "scenario": "", "next": []})
            d.setdefault("start", sid)

        self.at = n
        self.edit(change)

    def remove_step(self) -> None:
        """remove: the step shown leaves the campaign (what goes to it is the lint's to report)."""
        if self.step() is None:
            return
        at = min(self.at, len(self.doc.steps()) - 1)
        self.edit(lambda d: d["steps"].pop(at))

    def move_step(self, step: int) -> None:
        """The step shown `step` places along the steps (it stays shown)."""
        steps = self.doc.steps()
        at = min(self.at, len(steps) - 1)
        if not steps or not 0 <= at + step < len(steps):
            return

        def swap(d: dict) -> None:
            lst = d["steps"]
            lst[at], lst[at + step] = lst[at + step], lst[at]

        self.at = at + step
        self.edit(swap)

    def up_step(self) -> None:
        """↑: the step shown one place up."""
        self.move_step(-1)

    def down_step(self) -> None:
        """↓: the step shown one place down."""
        self.move_step(1)

    def pick_scenario(self) -> None:
        """The step's scenario: the editor's scenarios (one with lint errors dimmed); written as its file stem."""
        form = self.editor.scenario_form
        rows: list[tuple[Text | str, str, bool]] = []
        for d in self.editor.scenarios:
            errors = form.scenario_problems(d)[0]
            label = Text(d.name, "dim" if errors else "bold")
            if errors:
                label.append(f"  {errors[0]}", "dim italic")
            rows.append((label, d.source.path.stem, not errors))

        def got(stem: str | None) -> None:
            if stem:
                self.edit_step(lambda st: st.__setitem__("scenario", stem), rows=True)

        self.editor.push_screen(StepScenarioPickScreen(rows), got)

    # ------------------------------------------------------------------ lint and summary
    def campaign_problems(self, doc: CampaignDoc) -> tuple[list, list]:
        """balance.campaign_lint() on what the editor holds (its sheets, creatures and scenarios)."""
        form = self.editor.scenario_form

        def sheet_for(p: str | Path) -> dict | None:
            o = form.sheet_owner_at(p)
            return o.source.data if o is not None else B.read_sheet_file(Path(p))

        def scenario_for(path: str) -> tuple[dict | None, list[str]]:
            key = Path(path).resolve()
            sdoc = next((d for d in self.editor.scenarios if d.source.path.resolve() == key), None)
            if sdoc is None:
                return B.read_scenario_file(path)
            return sdoc.data, form.scenario_problems(sdoc)[0]

        return B.campaign_lint(
            doc.data,
            doc.source.path,
            sheet_for=sheet_for,
            creatures=form.creature_templates(),
            scenarios=self.editor.scenarios_root,
            scenario_for=scenario_for,
            sheet_bases=form.scenario_sheet_bases(),
            sheet_root=self.editor.fighters_root,
        )

    def campaign_changed(self, *, now: bool = False) -> None:
        """Lint the open campaign into #problems (debounced 0.2 s after an edit) and show its summary."""
        return self.editor.debounce("_campaign_timer", self.show_campaign_problems, now=now)

    def show_campaign_problems(self) -> None:
        """Lint the open campaign into #problems and show its summary."""
        ed = self.editor
        ed.show_problems("campaign", ed.campaign, self.campaign_problems, self.show_campaign_summary)

    def show_campaign_summary(self) -> None:
        """The party, then each step with its scenario and ways on, then the endings."""
        if self.editor.mode != "campaign" or (box := self.editor.stats_box()) is None:
            return
        doc = self.doc
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        party = doc.data.get("party") if isinstance(doc.data.get("party"), dict) else {}
        roster = doc.roster()
        t.append(f"a party of {party.get('size', '?')}, " + (f"from {len(roster)}" if roster else "from anyone"))
        t.append("\n\n")
        for st in doc.steps():
            t.append(f"{st.get('id')}", "bold").append(f"  {self.scenario_name(st.get('scenario'))}\n")
            for o in self.items(st, "next"):
                cond = [o.get("result") or "either", *o.get("flags", []), *(f"not {f}" for f in o.get("not_flags", []))]
                t.append(f"  {' + '.join(cond)} → {o.get('go')}\n", "dim")
        for e in doc.endings():
            t.append(f"{e.get('id')}", "bold").append(f"  {e.get('result')}: {e.get('text', '')}\n", "dim")
        t.append(
            "\nEvery step needs a way on without flags for a win and one for a loss. Flags only accumulate: a step "
            "sets them at its end, the next options test them in order.\n",
            "dim",
        )
        box.update(t)

    # ------------------------------------------------------------------ new, copy, delete, JSON
    def name_taken(self, name: str, doc: CampaignDoc | None = None) -> bool:
        """Whether another campaign than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.editor.campaigns)

    def check_new(self, values: dict) -> str | None:
        """Why a new campaign's name won't do, or None."""
        name = values["name"]
        if not name:
            return "A campaign needs a name."
        if self.name_taken(name):
            return f"Another campaign is named {name!r}."
        if self.editor.campaigns_root is None:
            return "No campaigns folder (--campaigns)."
        return None

    def new_campaign(self) -> None:
        """New campaign: ask its name; it starts with a party of two, no step and no ending."""

        def done(r: dict | None) -> None:
            if r:
                path = self.editor.folders.new_path("campaign")  # in the folder highlighted
                self.add_campaign({"name": r["name"], "party": {"size": 2}, "steps": [], "endings": []}, path)

        self.editor.push_screen(
            AskScreen(self.check_new, [Ask("name", label="name")], heading="New campaign (written on ctrl+s)"), done
        )

    def copy_campaign(self) -> None:
        """The open campaign as "<name> copy", in a new `<uuid4>.json` next to it; written on save."""
        if self.editor.campaigns_root is None or self.editor.campaign is None:
            return self.editor.notify("Open a campaign to copy it (--campaigns)", severity="warning")
        self.editor.copy_doc(self.editor.campaign, self.name_taken, self.add_campaign)
        return None

    def add_campaign(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new campaign in the tree, unsaved (its file is written on ctrl+s), and open it."""
        self.editor.add_doc(
            "campaign",
            data,
            path,
            like=like,
            root=self.editor.campaigns_root,
            make=CampaignDoc,
            docs=self.editor.campaigns,
            select=self.select_campaign,
        )

    def apply_campaign_json(self) -> None:
        """Apply the JSON tab to the open campaign (one undo step)."""
        if (new := self.editor.json_object("a campaign")) is None:
            return None
        doc = self.doc
        if new == doc.data:
            return self.editor.notify("JSON applied (no change)")
        doc.snapshot()
        doc.restore(new)
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        self.select_campaign(doc)
        self.editor.notify("JSON applied")
        return None

    def delete_campaign(self) -> None:
        """Delete the open campaign, once confirmed (campaigns under way keep their own copy)."""
        doc = self.editor.campaign if self.editor.mode == "campaign" else None
        if doc is None:
            return self.editor.notify("Open a campaign to delete it", severity="warning")
        self.editor.confirm_delete(
            f"Delete the campaign {doc.name!r} ({doc.source.rel})? Campaigns under way keep their own copy.",
            lambda: self.editor.drop_doc(doc, self.editor.campaigns),
        )
        return None


# a row's text field (its name before the ":") -> (the list it is in, the key it writes, how the text is read)
ROW_TEXT = {
    "setflag": ("sets", "flag", "text"),
    "setwhen": ("sets", "when", "when"),
    "joinwhen": ("joins", "when", "when"),
    "nextflags": ("next", "flags", "flags"),
    "nextnot": ("next", "not_flags", "flags"),
    "endid": ("endings", "id", "text"),
    "endtext": ("endings", "text", "text"),
}
BUTTONS = {  # a button's id -> the form's method
    "cp-radd": "add_roster",
    "cp-rremove": "remove_roster",
    "cp-rup": "up_roster",
    "cp-rdown": "down_roster",
    "cp-sadd": "add_step",
    "cp-sremove": "remove_step",
    "cp-sup": "up_step",
    "cp-sdown": "down_step",
    "cp-scenario": "pick_scenario",
    "cp-addset": "add_set",
    "cp-addjoin": "add_join",
    "cp-addnext": "add_next",
    "cp-addend": "add_ending",
}


from fights.ui.editor.views import AreaView  # noqa: E402  (the native form above goes)


class CampaignFormView(AreaView):
    """The campaign form's old calls on the presenter's campaign area."""

    KIND = "campaign"
