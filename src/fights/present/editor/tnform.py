"""The tournament form on the editor presenter (`web-editor-scenarios`).

`TournamentArea` is the TUI's `TournamentForm` as an area of the editor presenter (`fights.present.editor.area`): it
builds the Form tab's tournament form under `form-tournament` with the widget ids it had in the TUI (`tn-name`,
`tn-people`, `tn-rounds`, ...; a round's row `tn-round-<kind>-<i>`, its extra turns `tn-risk-<kind>-<i>`, its x
`tn-drop-<kind>-<i>`, a mixed tournament's round's type `tn-type-<kind>-<i>` and team size `tn-size-<kind>-<i>`) and
answers their events: the name, the seed, the round limit, the format, full recovery, the entrants (participants or
teams, from the editor's fighters and creatures), the rounds with their extra turns, the playoff. Each edit is one
undo step of the tournament; the words, the rows and the lint are `fights.present.editor.tournaments`'.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from fights.engine import filenames as FN
from fights.engine import schema as S
from fights.present import kit as K
from fights.present.editor import forms as FM
from fights.present.editor import records as PR
from fights.present.editor import tournaments as TN
from fights.present.editor.area import FormArea
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import Source, TournamentDoc
from fights.present.editor.pick import PickPresenter

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

FORM_ID = "form-tournament"
PEOPLE = "tn-people"
ROUND, RISK, DROP = "tn-round-", "tn-risk-", "tn-drop-"  # a round row's pick button, extra turns field, x
TYPE, SIZE = "tn-type-", "tn-size-"  # ... and a mixed tournament's: its type, its team size
ADD_ROUND = "tn-addround"  # + round: a points format takes any number of rounds

# the TUI editor's CSS (its tournament rules), as the components' styles
FORM_STYLE = {"padding": "0 1", "scrollbar-size-vertical": "2"}
LINE = {"height": "1", "margin": "0 0 1 0"}  # .tnline
LABEL = {"width": "14"}  # .tnline Label
FIELD = {"width": "1fr"}  # .tnline Input, .tnline Select
NEED = {"height": "auto"}
HEAD = {"width": "auto", "text-style": "bold", "margin": "1 0 0 0"}  # .tnhead (a Label)
PEOPLE_STYLE = {"height": "auto", "max-height": "18", "border": "round $secondary"}
PEOPLE_FOCUS = {"border": "round $warning"}
BAR = {"height": "1"}
BAR_BUTTON = {"margin": "0 1 0 0", "min-width": "4"}
ROW = {"height": "1", "grid-size": "3", "grid-columns": "1fr 11 3", "grid-gutter": "0 1"}  # .tnround
MIXED_ROW = ROW | {"grid-size": "5", "grid-columns": "1fr 16 9 11 3"}  # with the type and the team size
ROW_LABEL = {"width": "auto", "color": "$text-muted"}  # .tnroundhead Label
PICK = {"min-width": "3", "width": "100%", "content-align": "left middle", "text-align": "left"}  # Button.tnpick
X = {"min-width": "3"}
RISK_STYLE = {"width": "100%"}
BOX = {"height": "auto"}  # #tn-rounds, #tn-playoffrounds
TICK = {"background": "transparent"}
HIDE = {"display": "none"}
TEXT_IDS = tuple(wid for wid, _, _ in TN.TEXT_FIELDS)
CHOICES = ("tn-format", "tn-mode", "tn-playoff")


class ParticipantPickPresenter(PickPresenter):
    """+ participant: the editor's fighters (`sheet:<path>`; one in already dimmed) and creatures (`creature:<id>`)."""

    TITLE_TEXT = TN.PARTICIPANT_PICK


class RoundPickPresenter(PickPresenter):
    """A round's scenario: the eligible ones first, then each other one with its first problem, not pickable."""

    TITLE_TEXT = TN.ROUND_PICK


class TournamentArea(FormArea):
    """The tournament form of the editor presenter (see the module's docstring)."""

    KIND = "tournament"
    PREFIX = "tn_"
    IDS = frozenset({PEOPLE, *TEXT_IDS, *CHOICES, "tn-full", ADD_ROUND, *TN.BUTTON_ACTIONS})
    ID_PREFIXES = (ROUND, RISK, DROP, TYPE, SIZE)

    @property
    def doc(self) -> TournamentDoc | None:
        """The open tournament (None unless its form is up)."""
        m = self.model
        return m.tournament if m.mode == "tournament" else None

    @property
    def data(self) -> dict:
        """The open tournament's record."""
        return self.doc.data if self.doc is not None else {}

    # ------------------------------------------------------------------ opening

    def open(self, doc: TournamentDoc) -> None:
        """Edit a tournament in the form (TournamentForm.select_tournament())."""
        m = self.model
        m.owner = m.new_owner = None
        m.action, m.char, m.map = None, None, None
        if doc is not m.tournament:
            self.ed.highlighted.pop(PEOPLE, None)
        m.tournament = doc
        m.mode, m.new_kind = "tournament", "tournament"
        self.ed.fields, self.ed.steps = {}, {}
        self.forget_values()
        self.ed.sub_title = f"tournament: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    def forget_values(self, *, risks: bool = True) -> None:
        """The typed values forgotten: the fields show the data again (`risks`: the extra turns' too)."""
        v = self.ed.values
        for k in [k for k in v if k in TEXT_IDS or k in CHOICES or (risks and k.startswith((RISK, SIZE)))]:
            v.pop(k, None)
        self.ed.selected.pop("tn-full", None)

    # ------------------------------------------------------------------ the view

    def view(self) -> K.Pane:
        """The tournament form (TournamentForm.compose()), from the open tournament."""
        data, v = self.data, self.ed.values
        doc = self.doc
        fmt = TN.fmt_of(data)
        teams, rr = TN.team_mode(data), fmt == S.ROUND_ROBIN
        body: list[K.Component] = []
        for wid, label, tip in TN.TEXT_FIELDS:
            key = "name" if wid == "tn-name" else TN.NUMBER_FIELDS[wid]
            raw = data.get(key)
            field = K.Input(id=wid, value=v.get(wid, "" if raw is None else str(raw)), compact=True,
                            parts=FM.PLACEHOLDER, style=FIELD, tooltip=tip)  # fmt: skip
            body.append(self.line(label, field))
        body.append(self.line("format", self.choice("tn-format", TN.FORMAT_OPTIONS, TN.fmt_of(data))))
        full = K.Checkbox(id="tn-full", label="every match starts everyone fresh",
                          value=bool(data.get("full_recovery")), compact=True, parts=FM.TICK, style=TICK)  # fmt: skip
        body.append(self.line("full recovery", full))
        modes = [o for o in TN.MODE_OPTIONS if teams or o[1] != "teams" or fmt not in (S.AGILITY, S.MIXED)]
        body.append(self.line("entrants", self.choice("tn-mode", modes, "teams" if teams else "participants")))
        body.append(K.Static(TN.need_text(doc) if doc is not None else "", id="tn-need", style=NEED))
        body.append(K.Static("Teams" if teams else "Participants", id="tn-peoplehead", classes="tnhead", style=HEAD))
        body.append(self.people())
        body.append(self.people_bar(teams=teams))
        body.append(K.Static("Matchdays" if rr else "Rounds", id="tn-roundshead", classes="tnhead", style=HEAD))
        body.append(self.round_box("tn-rounds", "round"))
        more = fmt in S.POINTS_FORMATS and doc is not None and len(doc.rounds()) < S.POINTS_ROUNDS_MAX
        add = K.Button(id=ADD_ROUND, label="+ round", compact=True, tooltip="Add a round at the end", style=BAR_BUTTON)
        body.append(K.Row(add, id="tn-roundsbar", style=BAR | ({} if more else HIDE)))
        size = TN.playoff_of(data)
        body.append(self.line("playoff", self.choice("tn-playoff", TN.PLAYOFF_OPTIONS, str(size or "none")),
                              lid="tn-playoffline", shown=rr))  # fmt: skip
        shown = rr and size is not None
        body.append(
            K.Static("Playoff rounds", id="tn-playoffhead", classes="tnhead", style=HEAD | ({} if shown else HIDE))
        )
        body.append(self.round_box("tn-playoffrounds", "playoff", shown=shown))
        return K.Pane(id=FORM_ID, body=tuple(body), scroll=True, classes="", style=FORM_STYLE)

    @staticmethod
    def line(label: str, field: K.Component, *, lid: str | None = None, shown: bool = True) -> K.Row:
        """A labelled line of the form (`.tnline`)."""
        return K.Row(
            K.Static(label, style=LABEL), field, id=lid, classes="tnline", style=LINE | ({} if shown else HIDE)
        )

    def choice(self, cid: str, options: list[tuple[str, str]], value: str) -> K.Select:
        """A compact choice with no blank."""
        return K.Select(id=cid, expanded=self.ed.opened.get(cid, False), options=tuple(options),
                        value=self.ed.values.get(cid, value), allow_blank=False, compact=True, parts=FM.CHOICE,
                        style=FIELD)  # fmt: skip

    def people(self) -> K.Pane:
        """The entrants list, a tooltip per row (its file or creature), the highlight kept in range."""
        doc = self.doc
        opts: list[K.Option] = []
        if doc is not None:
            opts = [
                K.Option(f"tn-p-{i}", TN.row_label(self.model, doc, i, row), tooltip=TN.row_tip(doc, row))
                for i, row in enumerate(TN.entrant_rows(doc), 1)
            ]
        hl = self.ed.highlighted.get(PEOPLE)
        hl = None if not opts else min(max(hl or 0, 0), len(opts) - 1)
        self.ed.highlighted[PEOPLE] = hl
        lst = K.OptionList(id=PEOPLE, options=tuple(opts), highlighted=hl, style=PEOPLE_STYLE,
                           focus_style=PEOPLE_FOCUS if self.ed.focused == PEOPLE else {})  # fmt: skip
        return K.Pane(title="People", key="p", body=(lst,), classes="")

    @staticmethod
    def people_bar(*, teams: bool) -> K.Row:
        """The entrants' buttons (+ team and rename with teams only)."""
        buttons = [
            K.Button(id=wid, label="+ member" if wid == "tn-add" and teams else label, compact=True, tooltip=tip,
                     style=BAR_BUTTON | ({} if teams or wid not in TN.TEAM_ONLY else HIDE))
            for wid, label, tip in TN.PEOPLE_BUTTONS
        ]  # fmt: skip
        return K.Row(*buttons, id="tn-peoplebar", style=BAR)

    def round_box(self, bid: str, kind: str, *, shown: bool = True) -> K.Column:
        """A box's rows, max(written, needed): each a pick button, the extra turns and an x.

        A mixed tournament's rounds also have their type and, random teams, their team size.
        """
        doc = self.doc
        rows: list[K.Component] = []
        mixed = kind == "round" and doc is not None and TN.fmt_of(doc.data) == S.MIXED
        row_style = MIXED_ROW if mixed else ROW
        if doc is not None:
            rounds = doc.rounds(TN.ROUND_KEYS[kind])
            if kind == "round":
                n = doc.entrant_count()
                what = "teams" if TN.team_mode(doc.data) else "participants"
                f = TN.fmt_of(doc.data)
                need = S.stages_needed(f, n) if S.entrant_problem(f, n, what) is None else 0
                unit = "Matchday" if f == S.ROUND_ROBIN else "Round"
            else:
                size = TN.playoff_of(doc.data)
                need, unit = (S.rounds_needed(size) if size else 0), "Playoff round"
            count = max(len(rounds), need)
            if count:
                words = ("", *(("type", "team size") if mixed else ()), "extra turns", "")
                heads = (K.Static(word, style=ROW_LABEL) for word in words)
                rows.append(K.Grid(*heads, classes="tnround tnroundhead", style=row_style))
            for i in range(count):
                raw = rounds[i] if i < len(rounds) else None
                label = f"{unit} {i + 1}: " + (TN.round_name(self.model, raw) if raw is not None else TN.NO_SCENARIO)
                rid = f"{RISK}{kind}-{i}"
                risk = K.Input(id=rid, value=self.ed.values.get(rid, str(S.round_high_risk(raw))), placeholder="0",
                               type=K.INTEGER, valid_range=(0, S.HIGH_RISK_MAX), compact=True, parts=FM.PLACEHOLDER,
                               style=RISK_STYLE, tooltip=TN.RISK_TIP)  # fmt: skip
                if kind == "round" and S.round_type(doc.data.get("format"), raw) == S.AGILITY:
                    risk = K.Static("", style=ROW_LABEL)  # a course is never high risk
                rows.append(
                    K.Grid(
                        K.Button(id=f"{ROUND}{kind}-{i}", label=label, compact=True, classes="tnpick", style=PICK,
                                 tooltip="Pick the round's scenario"),
                        *(self.type_fields(i, raw) if mixed else ()),
                        risk,
                        K.Button(id=f"{DROP}{kind}-{i}", label="x", compact=True, style=X, tooltip="Remove this round"),
                        classes="tnround",
                        style=row_style,
                    )
                )  # fmt: skip
        return K.Column(*rows, id=bid, style=BOX | ({} if shown else HIDE))

    def type_fields(self, i: int, raw: object) -> tuple[K.Component, K.Component]:
        """A mixed tournament's round `i`: its type, and its team size when the teams are drawn."""
        kind = S.round_type(S.MIXED, raw)
        pick = self.choice(f"{TYPE}round-{i}", TN.TYPE_OPTIONS, kind)
        if kind != S.RANDOM_TEAMS:
            return pick, K.Static("", style=ROW_LABEL)
        wid = f"{SIZE}round-{i}"
        size = raw.get("team_size") if isinstance(raw, dict) else None
        value = self.ed.values.get(wid, "" if size is None else str(size))
        most = S.POINTS_SIZES[S.MIXED][1] // S.SIDES_MIN
        field = K.Input(id=wid, value=value, type=K.INTEGER, valid_range=(S.TEAM_MIN, most), compact=True,
                        parts=FM.PLACEHOLDER, style=RISK_STYLE, tooltip=TN.SIZE_TIP)  # fmt: skip
        return pick, field

    # ------------------------------------------------------------------ the checks and the summary

    def changed(self) -> None:
        """The tournament's checks and its summary in the right column."""
        if (doc := self.doc) is None:
            return
        self.ed.problems = PR.lint_text(*TN.tournament_problems(self.model, doc))
        self.ed.stats = TN.summary_text(self.model, doc)

    # ------------------------------------------------------------------ editing

    def edit(self, change: Callable[[dict], None], *, people: tuple | None = None, rounds: bool = True) -> None:
        """Apply `change` to the open tournament's data as one undo step, then redraw and lint.

        A round's `high_risk` written as true/false by hand is written as its number (1, or the plain reference).
        `rounds`: the extra turns fields show the data again (not while one is being typed in).
        """
        doc = self.doc
        if doc is None:
            return
        trial = copy.deepcopy(doc.data)
        change(trial)
        TN.numbered_high_risk(trial)
        if trial == doc.data:
            return
        doc.snapshot()
        doc.restore(trial)
        self.edited(people=people, rounds=rounds)

    def edited(self, *, people: tuple | None = None, rounds: bool = True) -> None:
        """After an edit: unsaved unless back to what is on disk, the entrants' highlight, the JSON, the lint."""
        doc = self.doc
        if doc is None:
            return
        doc.source.dirty = doc.touched()
        if people is not None:
            rows = TN.entrant_rows(doc)
            self.ed.highlighted[PEOPLE] = rows.index(people) if people in rows else len(rows) - 1
        if rounds:
            for k in [k for k in self.ed.values if k.startswith((RISK, SIZE, TYPE))]:
                self.ed.values.pop(k, None)
        self.ed.show_json()
        self.changed()

    def on_changed(self, cid: str, value: object) -> None:
        """The name, the seed, the round limit, a round's extra turns typed; the format, mode or playoff picked."""
        if self.doc is None:
            return
        text = str(value).strip()
        if cid.startswith(RISK):
            kind, _, i = cid.removeprefix(RISK).rpartition("-")
            if kind in TN.ROUND_KEYS and (not text or K.range_valid(text, (0, S.HIGH_RISK_MAX))):
                self.set_high_risk(int(i), TN.ROUND_KEYS[kind], int(text or 0))
        elif cid.startswith(SIZE):
            if text.isdigit() and int(text) >= S.TEAM_MIN:
                i = int(cid.rpartition("-")[2])
                self.edit(
                    lambda d: d["rounds"].__setitem__(i, {**d["rounds"][i], "team_size": int(text)}), rounds=False
                )
        elif cid.startswith(TYPE):
            self.ed.values.pop(cid, None)
            self.set_type(int(cid.rpartition("-")[2]), str(value))
        elif cid == "tn-name":
            self.edit(lambda d: d.__setitem__("name", value))
        elif cid in TN.NUMBER_FIELDS:
            key = TN.NUMBER_FIELDS[cid]
            new: object = int(text) if text.lstrip("-").isdigit() else text
            self.edit(lambda d: d.__setitem__(key, new) if text else d.pop(key, None))
        elif cid in CHOICES:
            self.ed.values.pop(cid, None)
            if cid == "tn-format":
                self.set_format(str(value))
            elif cid == "tn-mode":
                self.set_mode(teams=value == "teams")
            else:
                self.set_playoff(None if value == "none" else int(str(value)))

    def on_toggled(self, cid: str, on: bool) -> None:  # noqa: FBT001  the tick's state
        """Full recovery ticked (true written) or not (the key removed)."""
        self.ed.selected.pop(cid, None)
        if cid == "tn-full":
            self.edit(lambda d: d.update(full_recovery=True) if on else d.pop("full_recovery", None))

    def on_pressed(self, cid: str) -> None:
        """The entrants' buttons and the rounds' rows."""
        if cid in TN.BUTTON_ACTIONS:
            getattr(self, TN.BUTTON_ACTIONS[cid])()
            return
        if cid == ADD_ROUND:
            self.add_round()
            return
        for prefix, act in ((ROUND, self.pick_round), (DROP, self.drop_round)):
            if cid.startswith(prefix):
                kind, _, i = cid.removeprefix(prefix).rpartition("-")
                act(int(i), TN.ROUND_KEYS[kind])

    def set_high_risk(self, i: int, key: str, extra: int) -> None:
        """Round `i` of `key` with `extra` turns each (written as an object), or 0 (the plain reference written back).

        The extra turns fields keep what is typed in them.
        """

        def change(d: dict) -> None:
            rounds = d.get(key)
            if not isinstance(rounds, list) or i >= len(rounds) or S.round_high_risk(rounds[i]) == extra:
                return
            rounds[i] = TN.round_entry(rounds[i], high_risk=extra or None)

        self.edit(change, rounds=False)

    def set_format(self, fmt: str) -> None:
        """Another format (TN.changed_format()); one for participants only drops the teams, once confirmed."""
        doc = self.doc
        if doc is None or fmt == TN.fmt_of(doc.data):
            return

        def change() -> None:
            self.edit(lambda d: TN.changed_format(d, fmt))

        if fmt in (S.AGILITY, S.MIXED) and doc.teams():
            self.ed.confirm(
                f"{S.FORMAT_NOUNS[fmt].capitalize()} takes participants only. The teams are dropped.", "Switch", change
            )
            return
        change()

    def set_type(self, i: int, kind: str) -> None:
        """A mixed tournament's round `i` made a `kind`, its scenario kept (the lint says when it no longer fits)."""
        if kind not in S.ROUND_TYPES:
            return

        def change(d: dict) -> None:
            rounds = d.setdefault("rounds", [])
            n = len(d.get("participants") or [])
            if i >= len(rounds):
                rounds.append(TN.round_of_type({}, kind, n))
            elif S.round_type(S.MIXED, rounds[i]) != kind:
                rounds[i] = TN.round_of_type(rounds[i], kind, n)

        self.edit(change)

    def set_playoff(self, size: int | None) -> None:
        """A round robin's playoff size, or none (its rounds removed with it)."""

        def change(d: dict) -> None:
            if size is None:
                d.pop("playoff", None)
                d.pop("playoff_rounds", None)
            else:
                d["playoff"] = size
                d.setdefault("playoff_rounds", [])

        if size != TN.playoff_of(self.data):
            self.edit(change)

    def set_mode(self, *, teams: bool) -> None:
        """Participants or teams; with entrants present, asks first, then drops them (one undo step)."""
        doc = self.doc
        if doc is None or teams == TN.team_mode(doc.data):
            return

        def switch(d: dict) -> None:
            d.pop("teams" if not teams else "participants", None)
            d["teams" if teams else "participants"] = []

        if not doc.entrant_count():
            self.edit(switch)
            return
        what = "participants" if teams else "teams"
        self.ed.confirm(
            f"Switch to {'teams' if teams else 'participants'}? The {what} are dropped.",
            "Switch",
            lambda: self.edit(switch),
        )

    # ------------------------------------------------------------------ the entrants

    def selected_row(self) -> tuple[int | None, int | None] | None:
        """The highlighted row ((None, i) a participant, (t, None) a team, (t, j) a member), or None."""
        if self.doc is None:
            return None
        i = self.ed.highlighted.get(PEOPLE)
        rows = TN.entrant_rows(self.doc)
        return rows[i] if i is not None and 0 <= i < len(rows) else None

    def sheet_owner(self, raw: object) -> object:
        """The editor's fighter a participant's `sheet` names, or None."""
        return TN.sheet_owner(self.model, self.doc, raw) if self.doc is not None else None

    def add_participant(self) -> None:
        """+ participant (+ member with teams): pick a fighter or a creature; added at the end of the list or team."""
        doc = self.doc
        if doc is None:
            return
        if TN.team_mode(doc.data) and not doc.teams():
            self.ed.notify("Add a team first (+ team)", "warning")
            return
        self.ed.show(ParticipantPickPresenter(TN.participant_rows(self.model, doc)), self.got_participant)

    def got_participant(self, oid: object) -> None:
        """The picker's answer: an entry at the end of the participants, or of the selected (else last) team."""
        doc = self.doc
        if not isinstance(oid, str) or not oid or doc is None:
            return
        what, _, rest = oid.partition(":")
        if what == "creature":
            entry = {"creature": rest}
        else:
            o = self.model.sheet_owner_at(rest)
            if o is None:
                return
            entry = {"sheet": self.model.sheet_ref(doc.source.path.parent, o)}
        teams = doc.teams()
        if teams is None:
            n = len(doc.participants())
            self.edit(lambda d: d.setdefault("participants", []).append(entry), people=(None, n))
            return
        row = self.selected_row()
        t = row[0] if row is not None and row[0] is not None else len(teams) - 1
        n = len(teams[t].get("members") or [])
        self.edit(lambda d: d["teams"][t].setdefault("members", []).append(entry), people=(t, n))

    def add_team(self) -> None:
        """+ team: ask its name; an empty team at the end."""
        doc = self.doc
        if doc is None:
            return
        n = len(doc.teams() or [])

        def done(r: dict) -> None:
            self.edit(lambda d: d.setdefault("teams", []).append({"name": r["name"], "members": []}), people=(n, None))

        self.ed.ask([Ask("name", label="name")], "New team", lambda v: TN.check_team_name(doc, v), done, create="Add")

    def rename_team(self) -> None:
        """rename: the selected team's (or member's team's) new name."""
        doc, row = self.doc, self.selected_row()
        if doc is None or row is None or row[0] is None:
            return
        t = row[0]
        old = doc.teams()[t].get("name", "")  # type: ignore[index]

        def done(r: dict) -> None:
            self.edit(lambda d: d["teams"][t].__setitem__("name", r["name"]), people=(t, None))

        self.ed.ask([Ask("name", label="name", default=old)], "Rename the team",
                    lambda v: TN.check_team_name(doc, v, keep=t), done, create="Rename")  # fmt: skip

    def remove_participant(self) -> None:
        """remove: the highlighted participant, member or team leaves the list."""
        row = self.selected_row()
        if row is not None:
            self.edit(lambda d: TN._target(d, row)[0].pop(TN._target(d, row)[1]), people=row)  # noqa: SLF001  the model's helper

    def up_participant(self) -> None:
        """↑: the highlighted entry one place up."""
        self.move(-1)

    def down_participant(self) -> None:
        """↓: the highlighted entry one place down."""
        self.move(1)

    def move(self, step: int) -> None:
        """The highlighted participant, member or team `step` places along its list (one undo step)."""
        row = self.selected_row()
        if row is None:
            return
        entries, i = TN._target(copy.deepcopy(self.data), row)  # noqa: SLF001  the model's helper
        if not 0 <= i + step < len(entries):
            return

        def swap(d: dict) -> None:
            lst, k = TN._target(d, row)  # noqa: SLF001  the model's helper
            lst[k], lst[k + step] = lst[k + step], lst[k]

        t, j = row
        self.edit(swap, people=(t, j + step) if j is not None else (t + step, None))  # type: ignore[operator]

    def ai_participant(self) -> None:
        """AI / you: whether the AI controls the highlighted participant or member when the tournament starts."""
        row = self.selected_row()
        if row is None or (row[0] is not None and row[1] is None):
            return

        def toggle(d: dict) -> None:
            lst, k = TN._target(d, row)  # noqa: SLF001  the model's helper
            if lst[k].get("auto"):
                lst[k].pop("auto")
            else:
                lst[k]["auto"] = True

        self.edit(toggle, people=row)

    # ------------------------------------------------------------------ the rounds

    def pick_round(self, i: int, key: str = "rounds") -> None:
        """A round's (or playoff round's) row: pick its scenario."""
        doc = self.doc
        if doc is None:
            return

        def got(stem: object) -> None:
            if not isinstance(stem, str) or not stem:
                return

            def put(d: dict) -> None:
                rounds = d.setdefault(key, [])
                mixed = key == "rounds" and TN.fmt_of(d) == S.MIXED
                if i >= len(rounds):
                    rounds.append({"scenario": stem, "type": S.DUEL} if mixed else stem)
                elif isinstance(rounds[i], dict):  # a high-risk round stays high risk, a typed one of its type
                    rounds[i] = {"scenario": stem} | {k: v for k, v in rounds[i].items() if k != "scenario"}
                else:
                    rounds[i] = stem

            self.edit(put)

        rounds = doc.rounds(key)
        raw = rounds[i] if i < len(rounds) else None
        self.ed.show(RoundPickPresenter(TN.round_options(self.model, doc, raw)), got)

    def add_round(self) -> None:
        """+ round: another one at the end: its scenario picked, or (mixed) a duel whose type and scenario follow."""
        doc = self.doc
        if doc is None or len(doc.rounds()) >= S.POINTS_ROUNDS_MAX:
            return
        if TN.fmt_of(doc.data) == S.MIXED:
            self.edit(lambda d: d.setdefault("rounds", []).append({"type": S.DUEL}))
        else:
            self.pick_round(len(doc.rounds()))

    def drop_round(self, i: int, key: str = "rounds") -> None:
        """A round's x: the round leaves its list (a row the entrants need comes back empty)."""
        doc = self.doc
        if doc is not None and i < len(doc.rounds(key)):
            self.edit(lambda d: d[key].pop(i))

    # ------------------------------------------------------------------ New, Copy, Delete, JSON

    def new_tournament(self) -> None:
        """New tournament: ask its name; it starts with no participants and no rounds."""

        def done(r: dict) -> None:
            path = self.ed.folders.new_path("tournament")  # in the folder highlighted
            self.add_tournament({"name": r["name"], "participants": [], "rounds": []}, path)

        self.ed.ask([Ask("name", label="name")], "New tournament (written on ctrl+s)",
                    lambda v: TN.check_new(self.model, v), done)  # fmt: skip

    def copy_tournament(self) -> None:
        """The open tournament as "<name> copy", in a new `<uuid4>.json` next to it; written on save."""
        src = self.doc
        if self.model.tournaments_root is None or src is None:
            self.ed.notify("Open a tournament to copy it (--tournaments)", "warning")
            return
        base = f"{src.name} copy"
        name, n = base, 2
        while TN.name_taken(self.model, name):
            name, n = f"{base} {n}", n + 1
        data = copy.deepcopy(src.data)
        data["name"] = name
        self.add_tournament(data, FN.new_path(src.source.path.parent), like=src.source)

    def add_tournament(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new tournament in the tree, unsaved (its file is written on ctrl+s), opened, the tree's cursor on it."""
        root = self.model.tournaments_root
        src = Source(
            "tournament", path, data, dirty=True, trailing=True, rel=path.relative_to(root).as_posix(), layout="compact"
        )
        if like is not None:
            src.indent, src.newline, src.trailing, src.layout = like.indent, like.newline, like.trailing, like.layout
        doc = TournamentDoc(src, new=True)
        self.model.tournaments.append(doc)
        self.open(doc)
        self.ed.cursor_on("tournament", doc)

    def delete_tournament(self) -> None:
        """Delete the open tournament, once confirmed (tournaments under way keep their own copy)."""
        doc = self.doc
        if doc is None:
            self.ed.notify("Open a tournament to delete it", "warning")
            return
        self.ed.confirm_delete(
            f"Delete the tournament {doc.name!r} ({doc.source.rel})? Tournaments under way keep their own copy.",
            lambda: self.drop(doc),
        )

    def drop(self, doc: TournamentDoc) -> None:
        """A tournament deleted: out of the tree and every list; its file goes on ctrl+s."""
        m = self.model
        if doc not in m.tournaments:
            return
        m.tournaments.remove(doc)
        doc.deleted = True
        m.trash.append(doc)
        if m.tournament is doc:
            m.tournament = None
            self.ed.clear_panel()

    def apply_json(self) -> None:
        """Apply the JSON tab to the open tournament (one undo step)."""
        doc = self.doc
        if doc is None or (new := self.ed.json_object("a tournament")) is None:
            return
        if new == doc.data:
            self.ed.notify("JSON applied (no change)")
            return
        doc.snapshot()
        doc.restore(new)
        doc.source.dirty = doc.touched()
        self.open(doc)
        self.ed.notify("JSON applied")
