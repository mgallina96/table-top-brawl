"""The campaign form on the editor presenter (`web-editor-scenarios`): name, party, roster, the step shown, endings.

`CampaignArea` is the TUI's `CampaignForm` as an area of the editor presenter (`fights.present.editor.area`): it
builds the Form tab's campaign form under `form-campaign` with the widget ids the TUI's form had (a row's fields
by their old names: `cp-setflag-0`, `cp-nextgo-1`, `cp-drop-endings-0`, ...) and answers their events. It holds
the step shown (`at`); every edit is one undo step of the campaign, then the JSON, the checks and the summary
follow. The words, the rows, the lint and the summary are `fights.present.editor.campaigns`'.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import filenames as FN
from fights.engine import schema as S
from fights.present import kit as K
from fights.present.editor import campaigns as CM
from fights.present.editor import forms as FM
from fights.present.editor import records as PR
from fights.present.editor.area import FormArea
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import CampaignDoc, Source
from fights.present.editor.pick import PickPresenter
from fights.present.presenter import INFO, WARNING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

FORM_ID = "form-campaign"

# the TUI editor's CSS (the campaign form's rules and the `.tnline` / `.tnhead` ones it shares), as the components'
# styles
FORM_STYLE = {"padding": "0 1", "scrollbar-size-vertical": "2"}
LINE = {"height": "1", "margin": "0 0 1 0"}  # .tnline
LABEL = {"width": "14"}  # .tnline Label
FIELD = {"width": "1fr"}  # .tnline Input, .tnline Select
HEAD = {"text-style": "bold", "margin": "1 0 0 0"}  # .tnhead
SUBHEAD = {"color": "$text-muted", "margin": "1 0 0 0"}  # .cphead
BAR = {"height": "1"}  # .cpbar
BAR_BUTTON = {"margin": "0 1 0 0", "min-width": "4"}  # .cpbar Button
BAR_SELECT = {"width": "32", "margin": "0 1 0 0"}  # .cpbar Select
ROSTER = {"height": "auto", "max-height": "12"}  # #cp-roster
AUTO = {"height": "auto"}  # #cp-anyone, #cp-stepbox, the row boxes
ROW = {"height": "1", "layout": "grid", "grid-gutter": "0 1"}  # .cprow
GRIDS = {
    "cpset": {"grid-size": "3", "grid-columns": "1fr 1fr 3"},
    "cpjoin": {"grid-size": "3", "grid-columns": "1fr 1fr 3"},
    "cpnext": {"grid-size": "6", "grid-columns": "12 1fr 1fr 1fr 3 3"},
    "cpend": {"grid-size": "4", "grid-columns": "1fr 10 2fr 3"},
}
ROW_BUTTON = {"min-width": "3"}  # .cprow Button
ROW_FIELD = {"width": "100%"}  # .cprow Input, .cprow Select
SCENARIO = {"width": "1fr", "content-align": "left middle", "text-align": "left"}  # #cp-scenario
HIDE = {"display": "none"}

CAMPAIGN_FIELDS = (
    ("cp-name", "name", "The campaign's name"),
    ("cp-briefing", "briefing", "What the campaign is about (the start menu and the story)"),
    ("cp-size", "party size", "How many fighters the player picks at the start (1 to 6)"),
)
STEP_LINES = (
    ("cp-sid", "id", "The step's id (snake_case, unique among the steps and endings)"),
    ("cp-side", "side", "The party's side in the scenario (blank: its first slot's)"),
    ("cp-sbrief", "briefing", "What the campaign screen says before the step"),
    ("cp-win", "win text", "What the story says when the party wins it"),
    ("cp-lose", "lose text", "What the story says when the party loses it"),
    ("cp-deadline", "deadline", "Days the step waits in a world's arc before it is late (blank: none)"),
)
CHOICES = ("cp-start", "cp-step", "cp-nextresult-", "cp-nextgo-", "cp-endresult-")  # their values: the data's


class StepScenarioPickPresenter(PickPresenter):
    """A step's scenario (StepScenarioPickScreen): the editor's scenarios, the ones with lint errors dimmed."""

    TITLE_TEXT = CM.STEP_PICK


class PersonPickPresenter(PickPresenter):
    """A fighter or a creature for the roster or a join (the old ParticipantPickScreen)."""

    TITLE_TEXT = CM.PERSON_PICK


class CampaignArea(FormArea):
    """The campaign form of the editor presenter (see the module's docstring)."""

    KIND = "campaign"
    PREFIX = "cp_"
    ID_PREFIXES = ("cp-",)

    def __init__(self, ed: object) -> None:
        """The area of `ed`: the first step shown."""
        super().__init__(ed)  # type: ignore[arg-type]
        self.at = 0  # the step the form shows (an index into `steps`)

    @property
    def doc(self) -> CampaignDoc | None:
        """The open campaign (None unless the campaign form is up)."""
        m = self.model
        return m.campaign if m.mode == "campaign" else None

    @property
    def data(self) -> dict:
        """The open campaign's record."""
        doc = self.doc
        return doc.data if doc is not None else {}

    def step(self, d: dict | None = None) -> dict | None:
        """The step the form shows (in `d`, default the record), or None when there is none."""
        return CM.step_of(self.data if d is None else d, self.at)

    # ------------------------------------------------------------------ opening

    def open(self, doc: CampaignDoc) -> None:
        """Edit `doc` in the form (its first step shown: CampaignForm.select_campaign())."""
        m = self.model
        m.owner = m.new_owner = None
        m.action, m.char, m.map = None, None, None
        if m.campaign is not doc:
            self.at = 0
        m.campaign = doc
        m.mode, m.new_kind = "campaign", "campaign"
        self.ed.fields, self.ed.steps = {}, {}
        self.forget()
        self.ed.sub_title = f"campaign: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    def forget(self, prefix: str = "cp-") -> None:
        """The typed values of the form's fields forgotten (they show the data again)."""
        for table in (self.ed.values, self.ed.opened):
            for k in [k for k in table if k.startswith(prefix)]:
                del table[k]

    def refresh_step(self) -> None:
        """The step shown from the data again (another `at`)."""
        self.forget()

    # ------------------------------------------------------------------ the view

    def text(self, cid: str, value: object) -> str:
        """A field's text: the one typed, else the data's (None: blank)."""
        return self.ed.values.get(cid, "" if value is None else str(value))

    def field(self, cid: str, value: object, tip: str, style: dict) -> K.Input:
        """A compact text field."""
        return K.Input(
            id=cid, value=self.text(cid, value), compact=True, parts=FM.PLACEHOLDER, style=style, tooltip=tip
        )

    def choice(
        self,
        cid: str,
        options: list[tuple[str, str]],
        value: object,
        style: dict,
        *,
        prompt: str = "Select",
        allow_blank: bool = True,
    ) -> K.Select:
        """A compact choice of the data's value (blank when the value isn't one of the options)."""
        val = K.BLANK if value is None else str(value)
        if val not in {x for _, x in options}:
            val = K.BLANK if allow_blank else (options[0][1] if options else K.BLANK)
        return K.Select(
            id=cid,
            expanded=self.ed.opened.get(cid, False),
            options=tuple((str(a), str(b)) for a, b in options),
            value=val,
            prompt=prompt,
            allow_blank=allow_blank,
            compact=True,
            parts=FM.CHOICE,
            style=style,
        )

    @staticmethod
    def line(label: str, item: K.Component) -> K.Row:
        """A labelled line (.tnline)."""
        return K.Row(K.Static(label, style=LABEL), item, classes="tnline", style=LINE)

    @staticmethod
    def button(bid: str, label: str, tip: str, style: dict) -> K.Button:
        """A compact button."""
        return K.Button(id=bid, label=label, compact=True, style=style, tooltip=tip)

    def view(self) -> K.Pane:
        """The campaign form (CampaignForm.compose() with its refresh_*()), from the open campaign."""
        doc = self.doc
        data = self.data
        party = data.get("party") if isinstance(data.get("party"), dict) else {}
        own = {"cp-name": data.get("name"), "cp-briefing": data.get("briefing"), "cp-size": party.get("size")}
        body: list[K.Component] = [self.line(lab, self.field(c, own[c], tip, FIELD)) for c, lab, tip in CAMPAIGN_FIELDS]
        step_ids = [st.get("id") for st in doc.steps()] if doc is not None else []
        start = data.get("start")
        starts = [(str(i), str(i)) for i in dict.fromkeys([*step_ids, *([start] if isinstance(start, str) else [])])]
        first = start if isinstance(start, str) and start else None
        body.append(self.line("start", self.choice("cp-start", starts, first, FIELD, prompt="(no step)")))
        roster = doc.roster() if doc is not None else None
        anyone = "" if roster else "(no roster: any fighter of the fighters folder or common creature can come)"
        opts = tuple(
            K.Option(f"cp-roster-{i}", CM.person_label(self.model, doc, i, p))  # type: ignore[arg-type]
            for i, p in enumerate(roster or [], 1)
        )
        hl = self.ed.highlighted.get("cp-roster")
        hl = min(max(hl or 0, 0), len(opts) - 1) if opts else None
        self.ed.highlighted["cp-roster"] = hl
        steps = [(f"{k + 1}. {i}", str(k)) for k, i in enumerate(step_ids)]
        body += [
            K.Static("Roster", classes="tnhead", style=HEAD),
            K.Static(Text(anyone, "dim"), id="cp-anyone", style=AUTO),
            K.OptionList(id="cp-roster", options=opts, highlighted=hl, style=ROSTER | ({} if roster else HIDE)),
            K.Row(
                *(self.button(b, lab, tip, BAR_BUTTON) for b, lab, tip in CM.ROSTER_BUTTONS), classes="cpbar", style=BAR
            ),
            K.Static("Steps", classes="tnhead", style=HEAD),
            K.Row(
                self.choice("cp-step", steps, str(self.at) if step_ids else None, BAR_SELECT, prompt="(no step)"),
                *(self.button(b, lab, tip, BAR_BUTTON) for b, lab, tip in CM.STEP_BUTTONS),
                classes="cpbar",
                style=BAR,
            ),
            self.step_box(),
            K.Static("Endings (id, result, text)", classes="tnhead", style=HEAD),
            K.Column(*self.ending_rows(), id="cp-endings", style=AUTO),
            self.button("cp-addend", "+ ending", "A way the campaign can end", {}),
        ]
        return K.Pane(id=FORM_ID, body=tuple(body), scroll=True, classes="", style=FORM_STYLE)

    def step_box(self) -> K.Column:
        """The step shown: its fields, its scenario and its rows (none: the box hidden)."""
        st = self.step()
        s = st or {}
        own = {cid: s.get(key) for cid, key in CM.STEP_FIELDS.items()} | {"cp-deadline": s.get("deadline")}
        body: list[K.Component] = [self.line(lab, self.field(c, own[c], tip, FIELD)) for c, lab, tip in STEP_LINES]
        scenario = CM.scenario_name(self.model, s.get("scenario"))
        body += [
            self.line("scenario", self.button("cp-scenario", scenario, "Pick the step's scenario", SCENARIO)),
            K.Static("Sets flags (flag, when)", classes="cphead", style=SUBHEAD),
            K.Column(*(self.set_row(i, r) for i, r in enumerate(CM.items(s, "sets"))), id="cp-sets", style=AUTO),
            self.button("cp-addset", "+ flag", "A flag this step sets at its end", {}),
            K.Static("Joins (who, when)", classes="cphead", style=SUBHEAD),
            K.Column(*(self.join_row(i, j) for i, j in enumerate(CM.items(s, "joins"))), id="cp-joins", style=AUTO),
            self.button("cp-addjoin", "+ join", "A fighter who joins the party", {}),
            K.Static("Next (result, flags, not flags, go)", classes="cphead", style=SUBHEAD),
            K.Column(*(self.next_row(i, o) for i, o in enumerate(CM.items(s, "next"))), id="cp-next", style=AUTO),
            self.button("cp-addnext", "+ way on", "Where the campaign goes after the step", {}),
        ]
        return K.Column(*body, id="cp-stepbox", style=AUTO | ({} if st is not None else HIDE))

    @staticmethod
    def row(kind: str, i: int, *items: K.Component) -> K.Row:
        """A row of a step's or the endings' list (.cprow, a grid of its kind's columns)."""
        return K.Row(*items, id=f"cp-{kind}row-{i}", classes=f"cprow {kind}", style=ROW | GRIDS[kind])

    def set_row(self, i: int, r: dict) -> K.Row:
        """A `sets` row: the flag, the when, an x."""
        return self.row(
            "cpset",
            i,
            self.field(f"cp-setflag-{i}", r.get("flag", ""), "The flag's name (snake_case)", ROW_FIELD),
            self.field(f"cp-setwhen-{i}", CM.when_text(r.get("when")), CM.WHEN_TIP, ROW_FIELD),
            self.button(f"cp-drop-sets-{i}", "x", "Remove this flag", ROW_BUTTON),
        )

    def join_row(self, i: int, j: dict) -> K.Row:
        """A `joins` row: who, the when, an x."""
        return self.row(
            "cpjoin",
            i,
            K.Static(CM.person_label(self.model, self.doc, 0, j)),  # type: ignore[arg-type]
            self.field(f"cp-joinwhen-{i}", CM.when_text(j.get("when", "win")), CM.JOIN_TIP, ROW_FIELD),
            self.button(f"cp-drop-joins-{i}", "x", "Remove this join", ROW_BUTTON),
        )

    def next_row(self, i: int, o: dict) -> K.Row:
        """A `next` row: the result, the flags, the not_flags, the go, an up and an x."""
        result = o.get("result") if o.get("result") in S.NEXT_RESULTS else CM.ANY
        go = o.get("go")
        gos = CM.go_options(self.doc, go)  # type: ignore[arg-type]
        return self.row(
            "cpnext",
            i,
            self.choice(f"cp-nextresult-{i}", CM.RESULT_OPTIONS, result, ROW_FIELD, allow_blank=False),
            self.field(f"cp-nextflags-{i}", CM.flags_text(o.get("flags")), "Flags all set", ROW_FIELD),
            self.field(f"cp-nextnot-{i}", CM.flags_text(o.get("not_flags")), "Flags none of set", ROW_FIELD),
            self.choice(f"cp-nextgo-{i}", gos, go if isinstance(go, str) and go else None, ROW_FIELD, prompt="(go)"),
            self.button(f"cp-up-next-{i}", "↑", "Try this way on earlier", ROW_BUTTON),
            self.button(f"cp-drop-next-{i}", "x", "Remove this way on", ROW_BUTTON),
        )

    def ending_rows(self) -> list[K.Row]:
        """The endings' rows."""
        v = self.data.get("endings")
        ends = [e if isinstance(e, dict) else {} for e in v] if isinstance(v, list) else []
        out = []
        for i, e in enumerate(ends):
            result = e.get("result") if e.get("result") in ("win", "lose") else "win"
            out.append(
                self.row(
                    "cpend",
                    i,
                    self.field(f"cp-endid-{i}", e.get("id", ""), "The ending's id", ROW_FIELD),
                    self.choice(f"cp-endresult-{i}", CM.ENDING_RESULTS, result, ROW_FIELD, allow_blank=False),
                    self.field(f"cp-endtext-{i}", e.get("text", ""), "What the end says", ROW_FIELD),
                    self.button(f"cp-drop-endings-{i}", "x", "Remove this ending", ROW_BUTTON),
                )
            )
        return out

    # ------------------------------------------------------------------ the checks and the summary

    def changed(self) -> None:
        """The campaign's checks and its summary in the right column."""
        if (doc := self.doc) is None:
            return
        self.ed.problems = PR.lint_text(*CM.campaign_problems(self.model, doc))
        self.ed.stats = CM.campaign_summary(self.model, doc)

    # ------------------------------------------------------------------ editing

    def edit(self, change: Callable[[dict], None], *, rows: bool = True, keep: int | None = None) -> None:
        """`change` on the open campaign's data as one undo step; then the form (`rows`: its rows from the data
        again; `keep`: the roster's highlight there), the JSON and the lint.
        """  # noqa: D205  two lines
        doc = self.doc
        if doc is None:
            return
        trial = copy.deepcopy(doc.data)
        change(trial)
        if trial == doc.data:
            return
        doc.snapshot()
        doc.restore(trial)
        doc.source.dirty = doc.touched()
        if rows:
            self.forget()
            if n := len(doc.steps()):
                self.at = min(self.at, n - 1)
            if keep is not None:
                self.ed.highlighted["cp-roster"] = keep
        self.ed.show_json()
        self.changed()

    def edit_step(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the step shown (a campaign with no step: nothing)."""

        def on_step(d: dict) -> None:
            st = self.step(d)
            if st is not None:
                change(st)

        self.edit(on_step, rows=rows)

    @staticmethod
    def party(d: dict) -> dict:
        """The record's party (made when it isn't an object)."""
        if not isinstance(d.get("party"), dict):
            d["party"] = {}
        return d["party"]

    def on_changed(self, cid: str, value: object) -> None:  # noqa: PLR0912  one case per kind of field
        """A field typed, a choice picked (the start, the step shown, a row's result or go, an ending's result)."""
        text = str(value)
        if cid.startswith(CHOICES):
            self.ed.values.pop(cid, None)
            if value == K.BLANK:
                return
        word, _, i = cid.removeprefix("cp-").rpartition("-")
        if cid in CM.TEXT_FIELDS:
            key = CM.TEXT_FIELDS[cid]
            self.edit(
                lambda d: d.__setitem__(key, text) if text or key in CM.KEEP_BLANK else d.pop(key, None), rows=False
            )
        elif cid == "cp-size":
            raw = text.strip()
            size: object = int(raw) if raw.isdigit() else raw
            self.edit(lambda d: self.party(d).__setitem__("size", size), rows=False)
        elif cid in CM.STEP_FIELDS:
            self.set_step_field(CM.STEP_FIELDS[cid], text)
        elif cid == "cp-deadline":
            raw = text.strip()
            days: object = int(raw) if raw.isdigit() else raw
            self.edit_step(lambda s: s.__setitem__("deadline", days) if raw else s.pop("deadline", None))
        elif cid == "cp-start":
            self.edit(lambda d: d.__setitem__("start", text), rows=False)
        elif cid == "cp-step":
            if int(text) != self.at:
                self.at = int(text)
                self.refresh_step()
        elif word in CM.ROW_TEXT and i.isdigit():
            self.set_row_text(word, int(i), text)
        elif word == "nextresult" and i.isdigit():
            self.set_next(int(i), "result", None if text == CM.ANY else text)
        elif word == "nextgo" and i.isdigit():
            self.set_next(int(i), "go", text)
        elif word == "endresult" and i.isdigit():
            self.set_ending(int(i), "result", text)

    def set_step_field(self, key: str, value: str) -> None:
        """One of the step's own fields; a new id renames what `start` and every `go` call it (when it is free)."""
        st = self.step()
        if st is None or self.doc is None:
            return
        old = st.get("id")
        taken = [x for x in CM.ids(self.doc) if x != old]

        def rename(d: dict) -> None:
            on = self.step(d) or {}
            if value or key in CM.KEEP_BLANK:
                on[key] = value
            else:
                on.pop(key, None)
            if key != "id" or not old or value in taken:
                return
            if d.get("start") == old:
                d["start"] = value
            for s in d.get("steps") or []:
                for o in s.get("next") or [] if isinstance(s, dict) else []:
                    if isinstance(o, dict) and o.get("go") == old:
                        o["go"] = value

        self.edit(rename, rows=False)

    def set_row_text(self, what: str, i: int, value: str) -> None:
        """A row's text field: a flag, a when, a next option's flags, an ending's id or text."""
        list_key, key, parse = CM.ROW_TEXT[what]
        convert = {"when": CM.parse_when, "flags": CM.parse_flags, "text": str}[parse]
        new = convert(value)

        def change(d: dict) -> None:
            rows = d.get("endings") if list_key == "endings" else (self.step(d) or {}).get(list_key)
            if not isinstance(rows, list) or i >= len(rows) or not isinstance(rows[i], dict):
                return
            if parse == "flags" and not new:
                rows[i].pop(key, None)
            elif list_key == "joins" and new == "win" and key not in rows[i]:
                return  # the default, as the row shows it: left unwritten
            else:
                rows[i][key] = new

        self.edit(change, rows=False)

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

    def on_pressed(self, cid: str) -> None:
        """The roster's and the steps' buttons, a row's x or ↑, the adds."""
        if self.doc is None:
            return
        word, _, rest = cid.removeprefix("cp-").partition("-")
        key, _, i = rest.rpartition("-")
        if word == "drop" and i.isdigit():
            self.drop_row(key, int(i))
        elif word == "up" and i.isdigit():
            self.up_next(int(i))
        elif (act := CM.BUTTONS.get(cid)) is not None:
            getattr(self, act)()

    # ------------------------------------------------------------------ rows

    def drop_row(self, key: str, i: int) -> None:
        """A row's x: the entry leaves its list (a step's sets, joins or next; the endings)."""

        def change(d: dict) -> None:
            rows = d.get("endings") if key == "endings" else (self.step(d) or {}).get(key)
            if isinstance(rows, list) and i < len(rows):
                rows.pop(i)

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
        if (doc := self.doc) is None:
            return
        taken = {str(r.get("flag")) for st in doc.steps() for r in CM.items(st, "sets")}
        flag = CM.free_id(taken, "new_flag")
        self.edit_step(lambda st: st.setdefault("sets", []).append({"flag": flag, "when": "win"}), rows=True)

    def add_next(self) -> None:
        """+ way on: a new `next` row going to the first ending (else the first step)."""
        if (doc := self.doc) is None:
            return
        ends = [e.get("id") for e in doc.endings()]
        go = next((x for x in [*ends, *CM.ids(doc)] if x), "")
        self.edit_step(lambda st: st.setdefault("next", []).append({"go": go}), rows=True)

    def add_join(self) -> None:
        """+ join: pick a fighter or a creature who joins the party at the step's end (on a win)."""
        self.pick_person(lambda e: self.edit_step(lambda st: st.setdefault("joins", []).append(e), rows=True))

    def add_ending(self) -> None:
        """+ ending: a new ending (a free id, a win, no text yet)."""
        if (doc := self.doc) is None:
            return
        eid = CM.free_id(set(CM.ids(doc)), "ending")
        self.edit(lambda d: d.setdefault("endings", []).append({"id": eid, "result": "win", "text": ""}))

    def pick_person(self, then: Callable[[dict], None]) -> None:
        """The editor's fighters and creatures to pick one from; `then` gets the entry ({sheet} or {creature})."""
        doc = self.doc

        def got(oid: object) -> None:
            if doc is not None and (e := CM.entry_for(self.model, doc, oid)) is not None:
                then(e)

        self.ed.show(PersonPickPresenter(CM.person_rows(self.model)), got)

    # ------------------------------------------------------------------ the roster

    def roster_selected(self) -> int | None:
        """The highlighted roster entry, or None."""
        roster = self.doc.roster() if self.doc is not None else None
        return self.ed.highlighted.get("cp-roster") if roster else None

    def add_roster(self) -> None:
        """+ fighter or creature: an entry at the end of the roster (made when there is none)."""
        if (doc := self.doc) is None:
            return
        n = len(doc.roster() or [])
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
        roster = (self.doc.roster() if self.doc is not None else None) or []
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
        if (doc := self.doc) is None:
            return
        sid = CM.free_id(set(CM.ids(doc)), "step")
        n = len(doc.steps())

        def change(d: dict) -> None:
            d.setdefault("steps", []).append({"id": sid, "scenario": "", "next": []})
            d.setdefault("start", sid)

        self.at = n
        self.edit(change)

    def remove_step(self) -> None:
        """remove: the step shown leaves the campaign (what goes to it is the lint's to report)."""
        if self.step() is None or self.doc is None:
            return
        at = min(self.at, len(self.doc.steps()) - 1)
        self.edit(lambda d: d["steps"].pop(at))

    def move_step(self, step: int) -> None:
        """The step shown `step` places along the steps (it stays shown)."""
        steps = self.doc.steps() if self.doc is not None else []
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

        def got(stem: object) -> None:
            if isinstance(stem, str) and stem:
                self.edit_step(lambda st: st.__setitem__("scenario", stem), rows=True)

        self.ed.show(StepScenarioPickPresenter(CM.step_scenario_rows(self.model)), got)

    def scenario_name(self, raw: object) -> str:
        """A step's scenario by name when the editor holds it, else as written."""
        return CM.scenario_name(self.model, raw)

    # ------------------------------------------------------------------ New, Copy, Delete, JSON

    def new_campaign(self) -> None:
        """New campaign: ask its name; it starts with a party of two, no step and no ending."""

        def done(r: dict) -> None:
            path = self.ed.folders.new_path("campaign")  # in the folder highlighted
            self.add_campaign({"name": r["name"], "party": {"size": 2}, "steps": [], "endings": []}, path)

        self.ed.ask(
            [Ask("name", label="name")], "New campaign (written on ctrl+s)", lambda v: CM.check_new(self.model, v), done
        )

    def copy_campaign(self) -> None:
        """The open campaign as "<name> copy", in a new `<uuid4>.json` next to it; written on save."""
        m, src = self.model, self.doc
        if m.campaigns_root is None or src is None:
            self.ed.notify("Open a campaign to copy it (--campaigns)", WARNING)
            return
        base = f"{src.name} copy"
        name, n = base, 2
        while CM.name_taken(m, name):
            name, n = f"{base} {n}", n + 1
        data = copy.deepcopy(src.data)
        data["name"] = name
        self.add_campaign(data, FN.new_path(src.source.path.parent), like=src.source)

    def add_campaign(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new campaign in the tree, unsaved (its file is written on ctrl+s), opened, the tree's cursor on it."""
        root = self.model.campaigns_root
        src = Source(
            "campaign", path, data, dirty=True, trailing=True, rel=path.relative_to(root).as_posix(), layout="compact"
        )
        if like is not None:
            src.indent, src.newline, src.trailing, src.layout = like.indent, like.newline, like.trailing, like.layout
        doc = CampaignDoc(src, new=True)
        self.model.campaigns.append(doc)
        self.ed.cursor_on("campaign", doc)
        self.open(doc)

    def delete_campaign(self) -> None:
        """Delete the open campaign, once confirmed (campaigns under way keep their own copy)."""
        doc = self.doc
        if doc is None:
            self.ed.notify("Open a campaign to delete it", WARNING)
            return
        self.ed.confirm_delete(
            f"Delete the campaign {doc.name!r} ({doc.source.rel})? Campaigns under way keep their own copy.",
            lambda: self.drop(doc),
        )

    def drop(self, doc: CampaignDoc) -> None:
        """A campaign deleted: out of the tree and every list; its file goes on ctrl+s."""
        m = self.model
        if doc not in m.campaigns:
            return
        m.campaigns.remove(doc)
        doc.deleted = True
        m.trash.append(doc)
        if m.campaign is doc:
            m.campaign = None
            self.ed.clear_panel()

    def apply_json(self) -> None:
        """Apply the JSON tab to the open campaign (one undo step)."""
        doc = self.doc
        if doc is None or (new := self.ed.json_object("a campaign")) is None:
            return
        if new == doc.data:
            self.ed.notify("JSON applied (no change)")
            return
        doc.snapshot()
        doc.restore(new)
        doc.source.dirty = doc.touched()
        self.open(doc)
        self.ed.notify("JSON applied", INFO)
