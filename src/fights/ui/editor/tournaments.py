"""The editor's tournament area (editor.py): the form for a tournament file of `--tournaments DIR`.

`TournamentForm` (`#form-tournament`, `app.tournament_form`) edits the name, the seed, the round limit, the format
(knockout or round robin), full recovery, the entrants (participants, or teams of members: added from the editor's
fighters and creatures, removed, moved, each with whether the AI controls them at the start), one scenario per round
(or matchday), each with a "high risk" switch, and, for a round robin, the playoff size and one scenario per playoff
round (with the same switch), picked from the editor's
scenarios (eligible ones for the team size first, the others with their first problem, not pickable); it says how
many rounds the entrants and the playoff need. Its lint is balance.tournament_errors() on what the editor holds; New
/ Copy / Delete come through the app's dispatch().
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.validation import Integer
from textual.widgets import Button, ContentSwitcher, Input, Label, OptionList, Select, Static
from textual.widgets.option_list import Option

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import schema as S
from fights.ui.editor.dialogs import Ask, AskScreen, Tick
from fights.ui.editor.docs import ConfirmScreen, TournamentDoc, slug
from fights.ui.editor.dialogs import PickScreen

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult

    from fights.editor import EditorApp
    from fights.ui.editor.docs import ScenarioDoc, Source

PEOPLE_BUTTONS = (
    ("tn-add", "+ participant", "Add a fighter or a creature (to the selected team, with teams)"),
    ("tn-team", "+ team", "Add a team"),
    ("tn-rename", "rename", "Rename the selected team"),
    ("tn-remove", "remove", "Remove the selected participant, member or team"),
    ("tn-up", "↑", "Move the selected entry up"),
    ("tn-down", "↓", "Move the selected entry down"),
    ("tn-ai", "AI / you", "Who controls the selected fighter when the tournament starts"),
)
BUTTON_ACTIONS = {
    "tn-add": "add_participant",
    "tn-team": "add_team",
    "tn-rename": "rename_team",
    "tn-remove": "remove_participant",
    "tn-up": "up_participant",
    "tn-down": "down_participant",
    "tn-ai": "ai_participant",
}
TEAM_ONLY = ("tn-team", "tn-rename")  # the buttons shown with teams only
NUMBER_FIELDS = {"tn-seed": "seed", "tn-limit": "round_limit"}  # optional integers: blank removes the key
FORMAT_OPTIONS = [("knockout", S.KNOCKOUT), ("round robin", S.ROUND_ROBIN)]
MODE_OPTIONS = [("participants", "participants"), ("teams", "teams")]
PLAYOFF_OPTIONS = [("none", "none"), *((str(n), str(n)) for n in S.PLAYOFF_SIZES)]
ROUND_KEYS = {"round": "rounds", "playoff": "playoff_rounds"}  # a round row's button name -> its list
RISK = "risk"  # a round row's "extra turns" field: its name is "risk<kind>:<i>"
RISK_TIP = "Extra turns each after the outcome: everyone fights to the death (0: a normal round)"


class PeopleList(OptionList):
    """The entrants list: the row under the mouse shows its file (or creature id) as the tooltip."""

    def __init__(self, *args: object, **kw: object) -> None:
        """An OptionList with one tooltip per row in `tips` (None: no tooltip)."""
        super().__init__(*args, **kw)
        self.tips: list[str | None] = []

    def watch__mouse_hovering_over(self, index: int | None) -> None:
        """The hovered row's tooltip, none off the rows."""
        self.tooltip = self.tips[index] if index is not None and index < len(self.tips) else None


class _OldDimPickScreen(PickScreen):
    """A PickScreen whose options can be shown dimmed and not pickable."""

    def __init__(self, options: list[tuple[Text | str, str, bool]]) -> None:
        """Set up the list: (label, id, pickable) triples."""
        super().__init__([(str(label), oid) for label, oid, _ in options])
        self.rows = options

    def compose(self) -> ComposeResult:
        """The title and the list, the options that can't be picked disabled."""
        with Vertical(id="pickbox"):
            yield Static(self.TITLE_TEXT)
            yield OptionList(*(Option(label, id=oid, disabled=not ok) for label, oid, ok in self.rows), id="picklist")


from fights.ui.editor.dialogs import DimPickScreen  # noqa: E402


class ParticipantPickScreen(DimPickScreen):
    """+ participant: the editor's fighters (`sheet:<path>`; one in already dimmed) and creatures (`creature:<id>`)."""

    TITLE_TEXT = "A fighter or a creature to add (Enter); the dimmed fighters are in already. Esc cancels"


class RoundPickScreen(DimPickScreen):
    """A round's scenario: the eligible ones first, then each other one with its first problem, not pickable."""

    TITLE_TEXT = "The round's scenario (Enter); the dimmed ones can't be a round. Esc cancels"


def _left(need: int, have: int) -> str:
    """The rounds still to fill (" (2 to fill)") or too many (" (1 too many)") against the `need`ed ones."""
    if have < need:
        return f" ({need - have} to fill)"
    if have > need:
        return f" ({have - need} too many)"
    return ""


def rounds_line(n: int, have: int, fmt: str = S.KNOCKOUT, what: str = "participants") -> str:
    """How many rounds `n` entrants need in format `fmt`, said for the form ("4 participants: 2 rounds")."""
    if why := S.entrant_problem(fmt, n, what):
        if fmt == S.ROUND_ROBIN:
            return f"{n} {what}: a round robin needs {S.ROUND_ROBIN_MIN} to {S.ROUND_ROBIN_MAX}"
        return why.removeprefix(f"{what}: ") + f" {what}: a tournament needs {S.SIZES_TEXT}"
    need = S.stages_needed(fmt, n)
    unit = "matchday" if fmt == S.ROUND_ROBIN else "round"
    return f"{n} {what}: {need} {unit}{'s' if need != 1 else ''}" + _left(need, have)


def playoff_line(size: int, have: int) -> str:
    """How many playoff rounds a playoff of `size` needs ("playoff of 4: 2 rounds")."""
    need = S.rounds_needed(size)
    return f"playoff of {size}: {need} round{'s' if need != 1 else ''}" + _left(need, have)


def _target(d: dict, row: tuple[int | None, int | None]) -> tuple[list, int]:
    """The list holding a row's entry and its index: a participant, a team's member, or a team."""
    t, j = row
    if t is None:
        return d["participants"], j
    if j is None:
        return d["teams"], t
    return d["teams"][t]["members"], j


class TournamentForm(VerticalScroll):
    """The tournament form: name, seed, round limit, format, recovery, the entrants and their buttons, the rounds."""

    @property
    def editor(self) -> EditorApp:
        """The editor app (the open tournament, its folders, the shared helpers)."""
        return self.app

    def compose(self) -> ComposeResult:
        """The fields, the rounds-needed line, the entrants and their buttons, the rounds, the playoff."""
        for wid, label, hint in (
            ("tn-name", "name", "The tournament's name"),
            ("tn-seed", "seed", "The draws' seed (blank: a random one, recorded when the tournament starts)"),
            ("tn-limit", "round limit", "Scenario rounds per match before the referee calls it (blank: none)"),
        ):
            with Horizontal(classes="tnline"):
                yield Label(label)
                yield Input(id=wid, compact=True, tooltip=hint)
        with Horizontal(classes="tnline"):
            yield Label("format")
            yield Select(FORMAT_OPTIONS, id="tn-format", allow_blank=False, compact=True)
        with Horizontal(classes="tnline"):
            yield Label("full recovery")
            yield Tick("every match starts everyone fresh", id="tn-full", compact=True)
        with Horizontal(classes="tnline"):
            yield Label("entrants")
            yield Select(MODE_OPTIONS, id="tn-mode", allow_blank=False, compact=True)
        yield Static("", id="tn-need")
        yield Label("Participants", id="tn-peoplehead", classes="tnhead")
        yield PeopleList(id="tn-people")
        with Horizontal(id="tn-peoplebar"):
            for wid, label, hint in PEOPLE_BUTTONS:
                yield Button(label, id=wid, compact=True, tooltip=hint)
        yield Label("Rounds", id="tn-roundshead", classes="tnhead")
        yield Vertical(id="tn-rounds")
        with Horizontal(id="tn-playoffline", classes="tnline"):
            yield Label("playoff")
            yield Select(PLAYOFF_OPTIONS, id="tn-playoff", allow_blank=False, compact=True)
        yield Label("Playoff rounds", id="tn-playoffhead", classes="tnhead")
        yield Vertical(id="tn-playoffrounds")

    # ------------------------------------------------------------------ what the open tournament is
    @property
    def data(self) -> dict:
        """The open tournament's record."""
        return self.editor.tournament.data

    def fmt(self) -> str:
        """The open tournament's format as written (knockout when it isn't a known one)."""
        return S.ROUND_ROBIN if self.data.get("format") == S.ROUND_ROBIN else S.KNOCKOUT

    def team_mode(self) -> bool:
        """The open tournament lists teams (else participants)."""
        return self.data.get("teams") is not None

    def team_size(self) -> int:
        """The tournament's team size: the first team's member count (at least 2), 1 for participants."""
        teams = self.editor.tournament.teams()
        if teams is None:
            return 1
        members = teams[0].get("members") if teams else None
        return max(len(members) if isinstance(members, list) else 0, S.TEAM_MIN)

    def playoff(self) -> int | None:
        """The round robin's playoff size, or None."""
        v = self.data.get("playoff")
        return v if self.fmt() == S.ROUND_ROBIN and v in S.PLAYOFF_SIZES else None

    def rows(self) -> list[tuple[int | None, int | None]]:
        """The entrants list's rows: (None, i) per participant; (t, None) per team then (t, j) per member."""
        teams = self.editor.tournament.teams()
        if teams is None:
            return [(None, i) for i in range(len(self.editor.tournament.participants()))]
        out: list[tuple[int | None, int | None]] = []
        for t, team in enumerate(teams):
            out.append((t, None))
            members = team.get("members") if isinstance(team.get("members"), list) else []
            out += [(t, j) for j in range(len(members))]
        return out

    # ------------------------------------------------------------------ selection and drawing
    def select_tournament(self, doc: TournamentDoc) -> None:
        """Edit a tournament in the middle panel."""
        ed = self.editor
        ed.owner = ed.new_owner = None
        ed.action, ed.char, ed.map = None, None, None
        ed.tournament = doc
        ed.mode, ed.new_kind = "tournament", "tournament"
        ed.show_form()
        ed.records.show_matchup(on=False)
        self.refresh_form()
        ed.show_json()
        ed.set_subtitle(f"tournament: {doc.source.rel}")
        self.tournament_changed(now=True)

    def refresh_form(self) -> None:
        """Every widget from the open tournament's data (after a load, an undo, a JSON apply, an edit)."""
        data = self.data
        for wid, key in (("tn-name", "name"), *((w, k) for w, k in NUMBER_FIELDS.items())):
            v = data.get(key)
            text = "" if v is None else str(v)
            if self.query_one(f"#{wid}", Input).value != text:
                self.query_one(f"#{wid}", Input).value = text
        self.refresh_choices()
        self.refresh_people()
        self.refresh_rounds()

    def refresh_choices(self) -> None:
        """The format, recovery, entrants mode and playoff widgets from the data (the playoff: a round robin's)."""
        values = {
            "#tn-format": self.fmt(),
            "#tn-mode": "teams" if self.team_mode() else "participants",
            "#tn-playoff": str(self.playoff() or "none"),
        }
        for wid, value in values.items():
            sel = self.query_one(wid, Select)
            if sel.value != value:
                sel.value = value
        tick = self.query_one("#tn-full", Tick)
        if tick.value != bool(self.data.get("full_recovery")):
            tick.value = bool(self.data.get("full_recovery"))
        rr = self.fmt() == S.ROUND_ROBIN
        for wid in ("#tn-playoffline", "#tn-playoffhead", "#tn-playoffrounds"):
            self.query_one(wid).display = rr if wid == "#tn-playoffline" else rr and self.playoff() is not None
        for wid in TEAM_ONLY:
            self.query_one(f"#{wid}").display = self.team_mode()
        self.query_one("#tn-add", Button).label = "+ member" if self.team_mode() else "+ participant"
        self.query_one("#tn-peoplehead", Label).update("Teams" if self.team_mode() else "Participants")
        self.query_one("#tn-roundshead", Label).update("Matchdays" if rr else "Rounds")

    def need_text(self) -> str:
        """The rounds-needed line (and the playoff rounds' one)."""
        doc = self.editor.tournament
        what = "teams" if self.team_mode() else "participants"
        text = rounds_line(doc.entrant_count(), len(doc.rounds()), self.fmt(), what)
        if (size := self.playoff()) is not None:
            text += "\n" + playoff_line(size, len(doc.rounds("playoff_rounds")))
        return text

    def refresh_people(self, keep: tuple | None = None) -> None:
        """The entrants list (keeping the highlight, or on the row `keep`) and the rounds-needed line."""
        people = self.query_one("#tn-people", PeopleList)
        rows = self.rows()
        at = people.highlighted if keep is None else (rows.index(keep) if keep in rows else len(rows) - 1)
        people.clear_options()
        people.add_options([Option(self.row_label(i, row)) for i, row in enumerate(rows, 1)])
        people.tips = [self.row_tip(row) for row in rows]
        if people.option_count:
            people.highlighted = min(max(at or 0, 0), people.option_count - 1)
        self.query_one("#tn-need", Static).update(self.need_text())

    def row_label(self, i: int, row: tuple[int | None, int | None]) -> Text:
        """A row of the entrants list: a participant, a team (its name and size) or a team's member (indented)."""
        t, j = row
        if t is None:
            return self.person_label(i, self.editor.tournament.participants()[j])
        team = self.editor.tournament.teams()[t]
        members = team.get("members") if isinstance(team.get("members"), list) else []
        if j is None:
            return Text(f"{team.get('name', '?')}", "bold").append(f"  team of {len(members)}", "dim")
        return Text("    ").append_text(self.person_label(j + 1, members[j] if isinstance(members[j], dict) else {}))

    def person_label(self, i: int, p: dict) -> Text:
        """A participant's line: number, AI or you (a fixed column), who (sheet name, or creature)."""
        t = Text(f"{i:>2}. ").append(f"{'AI' if p.get('auto') else 'you':<5}", "magenta" if p.get("auto") else "")
        if p.get("creature"):
            return t.append(str(p["creature"]), "bold").append("  creature", "dim")
        o = self.sheet_owner(p.get("sheet"))
        return t.append(o.label if o is not None else str(p.get("sheet")), "bold")

    @staticmethod
    def person_tip(p: object) -> str | None:
        """A participant's hover tooltip: their sheet file, or their creature id."""
        if not isinstance(p, dict):
            return None
        return f"creature: {p['creature']}" if p.get("creature") else f"sheet: {p.get('sheet')}"

    def row_tip(self, row: tuple[int | None, int | None]) -> str | None:
        """The hover tooltip of a row of the entrants list (a team's own row: none)."""
        t, j = row
        if t is None:
            return self.person_tip(self.editor.tournament.participants()[j])
        members = self.editor.tournament.teams()[t].get("members")
        return self.person_tip(members[j]) if j is not None and isinstance(members, list) else None

    def sheet_owner(self, raw: object) -> object:
        """The editor's fighter a participant's `sheet` names (resolved like a preset's), or None."""
        doc, form = self.editor.tournament, self.editor.scenario_form
        if not isinstance(raw, str):
            return None
        for base in (doc.source.path.parent, *form.scenario_sheet_bases()):
            if (o := form.sheet_owner_at(Path(base) / raw)) is not None:
                return o
        return None

    def refresh_rounds(self) -> None:
        """One row per round (as many as the entrants need, or as written if more), then per playoff round."""
        doc = self.editor.tournament
        n = doc.entrant_count()
        what = "teams" if self.team_mode() else "participants"
        need = S.stages_needed(self.fmt(), n) if S.entrant_problem(self.fmt(), n, what) is None else 0
        unit = "Matchday" if self.fmt() == S.ROUND_ROBIN else "Round"
        self._round_rows("#tn-rounds", "round", doc.rounds(), need, unit)
        size = self.playoff()
        self._round_rows(
            "#tn-playoffrounds",
            "playoff",
            doc.rounds("playoff_rounds"),
            S.rounds_needed(size) if size else 0,
            "Playoff round",
        )

    def _round_rows(self, box_id: str, kind: str, rounds: list, need: int, unit: str) -> None:
        """refresh_rounds(): a box's rows, max(written, needed), each a pick button, the extra turns and an x."""
        box = self.query_one(box_id, Vertical)
        box.remove_children()
        head = Horizontal(Label(""), Label("extra turns"), Label(""), classes="tnround tnroundhead")
        rows = [head] if max(len(rounds), need) else []
        for i in range(max(len(rounds), need)):
            raw = rounds[i] if i < len(rounds) else None
            label = f"{unit} {i + 1}: " + (self.round_name(raw) if raw is not None else "(pick a scenario)")
            risk = Input(
                str(S.round_high_risk(raw)),
                placeholder="0",
                type="integer",
                validators=[Integer(0, S.HIGH_RISK_MAX)],
                name=f"{RISK}{kind}:{i}",
                compact=True,
                tooltip=RISK_TIP,
                disabled=raw is None,
            )
            rows.append(
                Horizontal(
                    Button(
                        label, name=f"{kind}:{i}", compact=True, tooltip="Pick the round's scenario", classes="tnpick"
                    ),
                    risk,
                    Button("x", name=f"drop{kind}:{i}", compact=True, tooltip="Remove this round"),
                    classes="tnround",
                )
            )
        box.mount_all(rows)

    def round_name(self, raw: object) -> str:
        """A round's scenario by name when the editor holds it, else as written (a high-risk round: an object)."""
        sdoc = self.scenario_doc(raw)
        return sdoc.name if sdoc is not None else repr(S.round_scenario(raw))

    def scenario_doc(self, raw: object) -> ScenarioDoc | None:
        """The editor's scenario a round names: by file stem or name (any case), or by its path."""
        raw = S.round_scenario(raw)
        if not isinstance(raw, str):
            return None
        want = raw.lower()
        for d in self.editor.scenarios:
            if d.source.path.stem.lower() == want or d.name.lower() == want or d.source.rel.lower() == want:
                return d
        return None

    # ------------------------------------------------------------------ editing
    def edit(self, change: Callable[[dict], None], *, people: tuple | None = None, rounds: bool = True) -> None:
        """Apply `change` to the open tournament's data as one undo step, then redraw and lint.

        A round's `high_risk` written as true/false by hand is written as its number (1, or the plain reference).
        `rounds`: redraw the round rows (not while their extra turns field is being typed in).
        """
        doc = self.editor.tournament
        trial = copy.deepcopy(doc.data)
        change(trial)
        numbered_high_risk(trial)
        if trial == doc.data:
            return
        doc.snapshot()
        doc.restore(trial)
        self.edited(people=people, rounds=rounds)

    def edited(self, *, people: tuple | None = None, rounds: bool = True) -> None:
        """After an edit, an undo or a redo: unsaved state, the widgets, the JSON tab and the lint."""
        doc = self.editor.tournament
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        self.refresh_choices()
        self.refresh_people(keep=people)
        if rounds:
            self.refresh_rounds()
        self.editor.show_json()
        self.tournament_changed()

    def on_input_changed(self, ev: Input.Changed) -> None:
        """The name, the seed, the round limit or a round's extra turns typed."""
        ev.stop()
        if self.editor.tournament is None or ev.value != ev.input.value:
            return
        wid, text = ev.input.id, ev.value.strip()
        what, _, i = (ev.input.name or "").partition(":")
        if what.startswith(RISK) and what.removeprefix(RISK) in ROUND_KEYS:
            if ev.validation_result is None or ev.validation_result.is_valid or not text:
                self.set_high_risk(int(i), ROUND_KEYS[what.removeprefix(RISK)], int(text or 0))
        elif wid == "tn-name":
            self.edit(lambda d: d.__setitem__("name", ev.value))
        elif wid in NUMBER_FIELDS:
            key = NUMBER_FIELDS[wid]
            value: object = int(text) if text.lstrip("-").isdigit() else text
            self.edit(lambda d: d.__setitem__(key, value) if text else d.pop(key, None))

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The format, the entrants mode or the playoff picked (a value the data already has does nothing)."""
        ev.stop()
        if self.editor.tournament is None or ev.value != ev.select.value:
            return
        if ev.select.id == "tn-format":
            self.set_format(str(ev.value))
        elif ev.select.id == "tn-mode":
            self.set_mode(teams=ev.value == "teams")
        elif ev.select.id == "tn-playoff":
            self.set_playoff(None if ev.value == "none" else int(ev.value))

    def on_checkbox_changed(self, ev: Tick.Changed) -> None:
        """Full recovery ticked (true written) or not (the key removed)."""
        ev.stop()
        if self.editor.tournament is None or ev.value != ev.checkbox.value:
            return
        on = bool(ev.value)
        self.edit(lambda d: d.update(full_recovery=True) if on else d.pop("full_recovery", None))

    def set_high_risk(self, i: int, key: str, extra: int) -> None:
        """Round `i` of `key` with `extra` turns each (written as an object), or 0 (the plain reference written back).

        The round rows aren't redrawn: the field being typed in keeps its focus.
        """

        def change(d: dict) -> None:
            rounds = d.get(key)
            if not isinstance(rounds, list) or i >= len(rounds) or S.round_high_risk(rounds[i]) == extra:
                return
            scenario = S.round_scenario(rounds[i])
            rounds[i] = {"scenario": scenario, "high_risk": extra} if extra else scenario

        self.edit(change, rounds=False)

    def set_format(self, fmt: str) -> None:
        """A knockout (the key removed, the playoff with it) or a round robin."""

        def change(d: dict) -> None:
            if fmt == S.ROUND_ROBIN:
                d["format"] = fmt
                return
            for key in ("format", "playoff", "playoff_rounds"):
                d.pop(key, None)

        if fmt != self.fmt():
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

        if size != self.playoff():
            self.edit(change)

    def set_mode(self, *, teams: bool) -> None:
        """Participants or teams; with entrants present, asks first, then drops them (one undo step)."""
        if teams == self.team_mode():
            return

        def switch(d: dict) -> None:
            d.pop("teams" if not teams else "participants", None)
            d["teams" if teams else "participants"] = []

        if not self.editor.tournament.entrant_count():
            self.edit(switch)
            return
        what = "participants" if teams else "teams"

        def answer(yes: bool | None) -> None:  # noqa: FBT001  ConfirmScreen's dismiss callback takes it positionally
            if yes:
                self.edit(switch)
            else:
                self.refresh_choices()

        self.editor.push_screen(
            ConfirmScreen(f"Switch to {'teams' if teams else 'participants'}? The {what} are dropped.", "Switch"),
            answer,
        )

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """The entrants' buttons and the rounds' rows."""
        ev.stop()
        what, _, i = (ev.button.name or "").partition(":")
        if what in ROUND_KEYS:
            self.pick_round(int(i), ROUND_KEYS[what])
        elif what.startswith("drop") and what.removeprefix("drop") in ROUND_KEYS:
            self.drop_round(int(i), ROUND_KEYS[what.removeprefix("drop")])
        elif ev.button.id in BUTTON_ACTIONS:
            getattr(self, BUTTON_ACTIONS[ev.button.id])()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """Keep the entrants list's highlight inside the form."""
        ev.stop()

    def selected(self) -> int | None:
        """The index of the highlighted row, or None."""
        people = self.query_one("#tn-people", OptionList)
        return people.highlighted if people.option_count else None

    def selected_row(self) -> tuple[int | None, int | None] | None:
        """The highlighted row ((None, i) a participant, (t, None) a team, (t, j) a member), or None."""
        i = self.selected()
        rows = self.rows()
        return rows[i] if i is not None and i < len(rows) else None

    def add_participant(self) -> None:
        """+ participant (+ member with teams): pick a fighter or a creature; added at the end of the list or team."""
        if self.team_mode() and not self.editor.tournament.teams():
            self.editor.notify("Add a team first (+ team)", severity="warning")
            return
        taken = self.taken_sheets()
        opts: list[tuple[Text | str, str, bool]] = [
            (
                Text(f"fighter: {o.label}  (in already)", "dim") if id(o) in taken else f"fighter: {o.label}",
                f"sheet:{o.source.path}",
                id(o) not in taken,
            )
            for o in self.editor.sheet_owners()
        ]
        opts += [
            (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}", True)
            for o in self.editor.creature_owners()
        ]
        self.editor.push_screen(ParticipantPickScreen(opts), self.got_participant)

    def taken_sheets(self) -> set[int]:
        """The ids of the editor's fighters a participant or a team member already names (a fighter enters once)."""
        doc = self.editor.tournament
        entries = [*doc.participants(), *(m for t in doc.teams() or [] for m in t.get("members") or [])]
        owners = (self.sheet_owner(p.get("sheet")) for p in entries if isinstance(p, dict) and p.get("sheet"))
        return {id(o) for o in owners if o is not None}

    def got_participant(self, oid: str | None) -> None:
        """The picker's answer: an entry at the end of the participants, or of the selected (else last) team."""
        if not oid:
            return
        what, _, rest = oid.partition(":")
        if what == "creature":
            entry = {"creature": rest}
        else:
            o = self.editor.scenario_form.sheet_owner_at(rest)
            if o is None:
                return
            entry = {"sheet": self.editor.scenario_form.sheet_ref(self.editor.tournament.source.path.parent, o)}
        teams = self.editor.tournament.teams()
        if teams is None:
            n = len(self.editor.tournament.participants())
            self.edit(lambda d: d.setdefault("participants", []).append(entry), people=(None, n))
            return
        row = self.selected_row()
        t = row[0] if row is not None else len(teams) - 1
        n = len(teams[t].get("members") or [])
        self.edit(lambda d: d["teams"][t].setdefault("members", []).append(entry), people=(t, n))

    def add_team(self) -> None:
        """+ team: ask its name; an empty team at the end."""
        n = len(self.editor.tournament.teams() or [])

        def done(r: dict | None) -> None:
            if r:
                self.edit(
                    lambda d: d.setdefault("teams", []).append({"name": r["name"], "members": []}), people=(n, None)
                )

        self.editor.push_screen(
            AskScreen(self.check_team_name, [Ask("name", label="name")], heading="New team", create="Add"), done
        )

    def check_team_name(self, values: dict, keep: int | None = None) -> str | None:
        """Why a team name won't do (empty, or another team's), or None."""
        name = values["name"]
        if not name:
            return "A team needs a name."
        teams = self.editor.tournament.teams() or []
        if any(t.get("name") == name for i, t in enumerate(teams) if i != keep):
            return f"Another team is named {name!r}."
        return None

    def rename_team(self) -> None:
        """rename: the selected team's (or member's team's) new name."""
        row = self.selected_row()
        if row is None or row[0] is None:
            return
        t = row[0]
        old = self.editor.tournament.teams()[t].get("name", "")

        def done(r: dict | None) -> None:
            if r:
                self.edit(lambda d: d["teams"][t].__setitem__("name", r["name"]), people=(t, None))

        self.editor.push_screen(
            AskScreen(
                lambda v: self.check_team_name(v, keep=t),
                [Ask("name", label="name", default=old)],
                heading="Rename the team",
                create="Rename",
            ),
            done,
        )

    def remove_participant(self) -> None:
        """remove: the highlighted participant, member or team leaves the list."""
        row = self.selected_row()
        if row is not None:
            self.edit(lambda d: _target(d, row)[0].pop(_target(d, row)[1]), people=row)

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
        entries, i = _target(copy.deepcopy(self.data), row)
        if not 0 <= i + step < len(entries):
            return

        def swap(d: dict) -> None:
            lst, k = _target(d, row)
            lst[k], lst[k + step] = lst[k + step], lst[k]

        t, j = row
        self.edit(swap, people=(t, j + step) if j is not None else (t + step, None))

    def ai_participant(self) -> None:
        """AI / you: whether the AI controls the highlighted participant or member when the tournament starts."""
        row = self.selected_row()
        if row is None or (row[0] is not None and row[1] is None):
            return

        def toggle(d: dict) -> None:
            lst, k = _target(d, row)
            if lst[k].get("auto"):
                lst[k].pop("auto")
            else:
                lst[k]["auto"] = True

        self.edit(toggle, people=row)

    def round_options(self) -> list[tuple[Text, str, bool]]:
        """The scenario picker's rows: the eligible scenarios first, then the others with their first problem."""
        good, bad = [], []
        for d in self.editor.scenarios:
            why = self.eligibility(d)
            label = Text(d.name, "bold" if not why else "dim")
            if why:
                label.append(f"  {why[0]}", "dim italic")
            (bad if why else good).append((label, d.source.path.stem, not why))
        return good + bad

    def eligibility(self, sdoc: ScenarioDoc, team_size: int | None = None) -> list[str]:
        """Why a scenario the editor holds can't be a round for the team size (its in-memory lint first)."""
        form = self.editor.scenario_form
        errors = form.scenario_problems(sdoc)[0]
        return B.scenario_tournament_problems(
            sdoc.data,
            sdoc.source.path,
            lint_errors=errors,
            creatures=form.creature_templates(),
            sheet_bases=form.scenario_sheet_bases(),
            team_size=self.team_size() if team_size is None else team_size,
            sheet_root=self.editor.fighters_root,
        )

    def pick_round(self, i: int, key: str = "rounds") -> None:
        """A round's (or playoff round's) row: pick its scenario."""

        def got(stem: str | None) -> None:
            if not stem:
                return

            def put(d: dict) -> None:
                rounds = d.setdefault(key, [])
                if i >= len(rounds):
                    rounds.append(stem)
                elif isinstance(rounds[i], dict):  # a high-risk round stays high risk
                    rounds[i] = {**rounds[i], "scenario": stem}
                else:
                    rounds[i] = stem

            self.edit(put)

        self.editor.push_screen(RoundPickScreen(self.round_options()), got)

    def drop_round(self, i: int, key: str = "rounds") -> None:
        """A round's x: the round leaves its list (a row the entrants need comes back empty)."""
        if i < len(self.editor.tournament.rounds(key)):
            self.edit(lambda d: d[key].pop(i))

    # ------------------------------------------------------------------ lint and summary
    def tournament_problems(self, doc: TournamentDoc) -> tuple[list, list]:
        """balance.tournament_errors() on what the editor holds (its sheets, creatures and scenarios); no warnings."""
        form = self.editor.scenario_form

        def sheet_for(p: str | Path) -> dict | None:
            o = form.sheet_owner_at(p)
            return o.source.data if o is not None else B.read_sheet_file(Path(p))

        def problems(path: str, team_size: int = 1) -> list[str]:
            key = Path(path).resolve()
            sdoc = next((d for d in self.editor.scenarios if d.source.path.resolve() == key), None)
            if sdoc is None:
                return B.scenario_file_problems(path, team_size)
            return self.eligibility(sdoc, team_size)

        errors = B.tournament_errors(
            doc.data,
            doc.source.path,
            sheet_for=sheet_for,
            creatures=form.creature_templates(),
            scenarios=self.editor.scenarios_root,
            problems=problems,
            sheet_bases=form.scenario_sheet_bases(),
            sheet_root=self.editor.fighters_root,
        )
        return errors, []

    def tournament_changed(self, *, now: bool = False) -> None:
        """Lint the open tournament into #problems (debounced 0.2 s after an edit) and show its summary."""
        return self.editor.debounce("_tournament_timer", self.show_tournament_problems, now=now)

    def show_tournament_problems(self) -> None:
        """Lint the open tournament into #problems and show its summary."""
        ed = self.editor
        ed.show_problems("tournament", ed.tournament, self.tournament_problems, self.show_tournament_summary)

    def show_tournament_summary(self) -> None:
        """The format, the entrants, recovery, the rounds and the playoff rounds with their scenarios."""
        if self.editor.mode != "tournament" or (box := self.editor.stats_box()) is None:
            return
        doc = self.editor.tournament
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        fmt = "a round robin" if self.fmt() == S.ROUND_ROBIN else "a knockout"
        recovery = "full recovery" if doc.data.get("full_recovery") else "partial recovery"
        t.append(f"{fmt}, {recovery}\n" + self.need_text() + "\n\n")
        for key, head in (("rounds", "Rounds"), ("playoff_rounds", "Playoff rounds")):
            if doc.rounds(key):
                t.append(f"{head}\n", "bold")
                for i, raw in enumerate(doc.rounds(key), 1):
                    t.append(f"  {i}. {self.round_name(raw)}" + S.high_risk_note(S.round_high_risk(raw)))
                    t.append("\n")
        t.append(
            "\nEach round is a scenario with its slots on two sides (a team's size on each); every match of a round "
            "uses it. A knockout draws its pairs before each round; a round robin fixes its matchdays at the start.\n",
            "dim",
        )
        box.update(t)

    # ------------------------------------------------------------------ new, copy, delete, JSON
    def name_taken(self, name: str, doc: TournamentDoc | None = None) -> bool:
        """Whether another tournament than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.editor.tournaments)

    def check_new(self, values: dict) -> str | None:
        """Why a new tournament's name won't do, or None."""
        name = values["name"]
        if not name:
            return "A tournament needs a name."
        if self.name_taken(name):
            return f"Another tournament is named {name!r}."
        if self.editor.tournaments_root is None:
            return "No tournaments folder (--tournaments)."
        return None

    def new_tournament(self) -> None:
        """New tournament: ask its name; it starts with no participants and no rounds."""

        def done(r: dict | None) -> None:
            if r:
                path = self.editor.folders.new_path("tournament")  # in the folder highlighted
                self.add_tournament({"name": r["name"], "participants": [], "rounds": []}, path)

        self.editor.push_screen(
            AskScreen(self.check_new, [Ask("name", label="name")], heading="New tournament (written on ctrl+s)"), done
        )

    def copy_tournament(self) -> None:
        """The open tournament as "<name> copy", in a new `<uuid4>.json` next to it; written on save."""
        if self.editor.tournaments_root is None or self.editor.tournament is None:
            return self.editor.notify("Open a tournament to copy it (--tournaments)", severity="warning")
        self.editor.copy_doc(self.editor.tournament, self.name_taken, self.add_tournament)
        return None

    def add_tournament(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new tournament in the tree, unsaved (its file is written on ctrl+s), and open it."""
        self.editor.add_doc(
            "tournament",
            data,
            path,
            like=like,
            root=self.editor.tournaments_root,
            make=TournamentDoc,
            docs=self.editor.tournaments,
            select=self.select_tournament,
        )

    def apply_tournament_json(self) -> None:
        """Apply the JSON tab to the open tournament (one undo step)."""
        if (new := self.editor.json_object("a tournament")) is None:
            return None
        doc = self.editor.tournament
        if new == doc.data:
            return self.editor.notify("JSON applied (no change)")
        doc.snapshot()
        doc.restore(new)
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        self.select_tournament(doc)
        self.editor.notify("JSON applied")
        return None

    def delete_tournament(self) -> None:
        """Delete the open tournament, once confirmed (tournaments under way keep their own copy)."""
        doc = self.editor.tournament if self.editor.mode == "tournament" else None
        if doc is None:
            return self.editor.notify("Open a tournament to delete it", severity="warning")
        self.editor.confirm_delete(
            f"Delete the tournament {doc.name!r} ({doc.source.rel})? Tournaments under way keep their own copy.",
            lambda: self.editor.drop_doc(doc, self.editor.tournaments),
        )
        return None


def numbered_high_risk(data: dict) -> None:
    """Every round's `high_risk` written as true/false made its number: 1, or false the plain scenario reference."""
    for key in ROUND_KEYS.values():
        rounds = data.get(key)
        for i, r in enumerate(rounds if isinstance(rounds, list) else []):
            if isinstance(r, dict) and isinstance(r.get("high_risk"), bool):
                rounds[i] = {**r, "high_risk": 1} if r["high_risk"] else r.get("scenario", r)


from fights.ui.editor.views import AreaView  # noqa: E402  (the native form above goes)


class TournamentFormView(AreaView):
    """The tournament form's old calls on the presenter's tournament area."""

    KIND = "tournament"
