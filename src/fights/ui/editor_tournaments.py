"""The editor's tournament area (editor.py): the form for a tournament file of `--tournaments DIR`.

`TournamentForm` (`#form-tournament`, `app.tournament_form`) edits the name, the seed, the round limit, the
participants (added from the editor's fighters and creatures, removed, moved, each with whether the AI controls them
at the start) and one scenario per round, picked from the editor's scenarios (eligible ones first, the others with
their first problem, not pickable); it says how many rounds the participants need. Its lint is
balance.tournament_errors() on what the editor holds; New / Copy / Delete come through the app's dispatch().
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, ContentSwitcher, Input, Label, OptionList, Static
from textual.widgets.option_list import Option

from fights.engine import balance as B
from fights.engine import schema as S
from fights.ui.editor_dialogs import Ask, AskScreen
from fights.ui.editor_docs import TournamentDoc, slug
from fights.ui.editor_scenarios import PickScreen

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult

    from fights.editor import EditorApp
    from fights.ui.editor_docs import ScenarioDoc, Source

PEOPLE_BUTTONS = (
    ("tn-add", "+ participant", "Add a fighter or a creature"),
    ("tn-remove", "remove", "Remove the selected participant"),
    ("tn-up", "↑", "Move the selected participant up"),
    ("tn-down", "↓", "Move the selected participant down"),
    ("tn-ai", "AI / you", "Who controls the selected participant when the tournament starts"),
)
NUMBER_FIELDS = {"tn-seed": "seed", "tn-limit": "round_limit"}  # optional integers: blank removes the key


class ParticipantPickScreen(PickScreen):
    """+ participant: the editor's fighters (`sheet:<path>`) and creatures (`creature:<id>`)."""

    TITLE_TEXT = "A fighter or a creature to add (Enter), Esc cancels"


class RoundPickScreen(PickScreen):
    """A round's scenario: the eligible ones first, then each other one with its first problem, not pickable."""

    TITLE_TEXT = "The round's scenario (Enter); the dimmed ones can't be a round. Esc cancels"

    def __init__(self, options: list[tuple[Text, str, bool]]) -> None:
        """Set up the list: (label, id, pickable) triples."""
        super().__init__([(str(label), oid) for label, oid, _ in options])
        self.rows = options

    def compose(self) -> ComposeResult:
        """The title and the list, the ineligible scenarios disabled."""
        with Vertical(id="pickbox"):
            yield Static(self.TITLE_TEXT)
            yield OptionList(*(Option(label, id=oid, disabled=not ok) for label, oid, ok in self.rows), id="picklist")


def rounds_line(n: int, have: int) -> str:
    """How many rounds `n` participants need, said for the form ("4 participants: 2 rounds")."""
    if why := S.size_problem(n):
        return why.removeprefix("participants: ") + " participants: a tournament needs 2, 4, 8, 16 or 32"
    need = S.rounds_needed(n)
    text = f"{n} participants: {need} round{'s' if need != 1 else ''}"
    if have < need:
        text += f" ({need - have} to fill)"
    elif have > need:
        text += f" ({have - need} too many)"
    return text


class TournamentForm(VerticalScroll):
    """The tournament form: name, seed, round limit, the participants and their buttons, one row per round."""

    @property
    def editor(self) -> EditorApp:
        """The editor app (the open tournament, its folders, the shared helpers)."""
        return self.app

    def compose(self) -> ComposeResult:
        """The fields, the rounds-needed line, the participants and their buttons, the rounds."""
        for wid, label, hint in (
            ("tn-name", "name", "The tournament's name"),
            ("tn-seed", "seed", "The draws' seed (blank: a random one, recorded when the tournament starts)"),
            ("tn-limit", "round limit", "Scenario rounds per match before the referee calls it (blank: none)"),
        ):
            with Horizontal(classes="tnline"):
                yield Label(label)
                yield Input(id=wid, compact=True, tooltip=hint)
        yield Static("", id="tn-need")
        yield Label("Participants", classes="tnhead")
        yield OptionList(id="tn-people")
        with Horizontal(id="tn-peoplebar"):
            for wid, label, hint in PEOPLE_BUTTONS:
                yield Button(label, id=wid, compact=True, tooltip=hint)
        yield Label("Rounds", classes="tnhead")
        yield Vertical(id="tn-rounds")

    # ------------------------------------------------------------------ selection and drawing
    def select_tournament(self, doc: TournamentDoc) -> None:
        """Edit a tournament in the middle panel."""
        ed = self.editor
        ed.owner = ed.new_owner = None
        ed.action, ed.char, ed.map = None, None, None
        ed.tournament = doc
        ed.mode, ed.new_kind = "tournament", "tournament"
        ed.main.query_one("#forms", ContentSwitcher).current = "form-tournament"
        ed.records.show_matchup(on=False)
        self.refresh_form()
        ed.show_json()
        ed.sub_title = f"tournament: {doc.source.rel}"
        self.tournament_changed(now=True)

    def refresh_form(self) -> None:
        """Every widget from the open tournament's data (after a load, an undo, a JSON apply, an edit)."""
        data = self.editor.tournament.data
        for wid, key in (("tn-name", "name"), *((w, k) for w, k in NUMBER_FIELDS.items())):
            v = data.get(key)
            text = "" if v is None else str(v)
            if self.query_one(f"#{wid}", Input).value != text:
                self.query_one(f"#{wid}", Input).value = text
        self.refresh_people()
        self.refresh_rounds()

    def refresh_people(self, keep: int | None = None) -> None:
        """The participants list (keeping the highlight, or on `keep`) and the rounds-needed line."""
        doc = self.editor.tournament
        people = self.query_one("#tn-people", OptionList)
        at = people.highlighted if keep is None else keep
        people.clear_options()
        people.add_options([Option(self.person_label(i, p)) for i, p in enumerate(doc.participants(), 1)])
        if people.option_count:
            people.highlighted = min(at or 0, people.option_count - 1)
        n = len(doc.participants())
        self.query_one("#tn-need", Static).update(rounds_line(n, len(doc.rounds())))

    def person_label(self, i: int, p: dict) -> Text:
        """A participant's line: number, who (sheet name or creature), the file or id, AI or you."""
        t = Text(f"{i:>2}. ")
        if p.get("creature"):
            t.append(str(p["creature"]), "bold").append("  creature", "dim")
        else:
            o = self.sheet_owner(p.get("sheet"))
            t.append(o.label if o is not None else str(p.get("sheet")), "bold")
            t.append(f"  {p.get('sheet')}", "dim")
        t.append("  AI" if p.get("auto") else "  you", "magenta" if p.get("auto") else "")
        return t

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
        """One row per round: as many as the participants need (or as written, if more), each with its scenario."""
        doc = self.editor.tournament
        rounds = doc.rounds()
        n = len(doc.participants())
        count = max(len(rounds), S.rounds_needed(n) if S.size_problem(n) is None else 0)
        box = self.query_one("#tn-rounds", Vertical)
        box.remove_children()
        rows = []
        for i in range(count):
            raw = rounds[i] if i < len(rounds) else None
            label = f"Round {i + 1}: " + (self.round_name(raw) if raw is not None else "(pick a scenario)")
            rows.append(
                Horizontal(
                    Button(label, name=f"round:{i}", compact=True, tooltip="Pick the round's scenario"),
                    Button("x", name=f"drop:{i}", compact=True, tooltip="Remove this round"),
                    classes="tnround",
                )
            )
        box.mount_all(rows)

    def round_name(self, raw: object) -> str:
        """A round's scenario by name when the editor holds it, else as written."""
        sdoc = self.scenario_doc(raw)
        return sdoc.name if sdoc is not None else repr(raw)

    def scenario_doc(self, raw: object) -> ScenarioDoc | None:
        """The editor's scenario a round names: by file stem or name (any case), or by its path."""
        if not isinstance(raw, str):
            return None
        want = raw.lower()
        for d in self.editor.scenarios:
            if d.source.path.stem.lower() == want or d.name.lower() == want or d.source.rel.lower() == want:
                return d
        return None

    # ------------------------------------------------------------------ editing
    def edit(self, change: Callable[[dict], None], *, people: int | None = None) -> None:
        """Apply `change` to the open tournament's data as one undo step, then redraw and lint."""
        doc = self.editor.tournament
        trial = copy.deepcopy(doc.data)
        change(trial)
        if trial == doc.data:
            return
        doc.snapshot()
        doc.restore(trial)
        self.edited(people=people)

    def edited(self, *, people: int | None = None) -> None:
        """After an edit, an undo or a redo: unsaved state, the lists, the JSON tab and the lint."""
        doc = self.editor.tournament
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        self.refresh_people(keep=people)
        self.refresh_rounds()
        self.editor.show_json()
        self.tournament_changed()

    def on_input_changed(self, ev: Input.Changed) -> None:
        """The name, the seed or the round limit typed."""
        ev.stop()
        if self.editor.tournament is None or ev.value != ev.input.value:
            return
        wid, text = ev.input.id, ev.value.strip()
        if wid == "tn-name":
            self.edit(lambda d: d.__setitem__("name", ev.value))
        elif wid in NUMBER_FIELDS:
            key = NUMBER_FIELDS[wid]
            value: object = int(text) if text.lstrip("-").isdigit() else text
            self.edit(lambda d: d.__setitem__(key, value) if text else d.pop(key, None))

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """The participants' buttons and the rounds' rows."""
        ev.stop()
        what, _, i = (ev.button.name or "").partition(":")
        if what == "round":
            self.pick_round(int(i))
        elif what == "drop":
            self.drop_round(int(i))
        elif ev.button.id:
            getattr(self, ev.button.id.removeprefix("tn-") + "_participant")()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """Keep the participants list's highlight inside the form."""
        ev.stop()

    def selected(self) -> int | None:
        """The index of the highlighted participant, or None."""
        people = self.query_one("#tn-people", OptionList)
        return people.highlighted if people.option_count else None

    def add_participant(self) -> None:
        """+ participant: pick a fighter or a creature; added at the end."""
        opts = [(f"fighter: {o.label}", f"sheet:{o.source.path}") for o in self.editor.sheet_owners()]
        opts += [
            (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}")
            for o in self.editor.creature_owners()
        ]
        self.editor.push_screen(ParticipantPickScreen(opts), self.got_participant)

    def got_participant(self, oid: str | None) -> None:
        """The picker's answer: a participant entry added at the end (one undo step)."""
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
        n = len(self.editor.tournament.participants())
        self.edit(lambda d: d.setdefault("participants", []).append(entry), people=n)

    def remove_participant(self) -> None:
        """remove: the highlighted participant leaves the list."""
        if (i := self.selected()) is not None:
            self.edit(lambda d: d["participants"].pop(i), people=i)

    def up_participant(self) -> None:
        """↑: the highlighted participant one place up."""
        self.move(-1)

    def down_participant(self) -> None:
        """↓: the highlighted participant one place down."""
        self.move(1)

    def move(self, step: int) -> None:
        """The highlighted participant `step` places along the list (one undo step)."""
        i = self.selected()
        if i is None or not 0 <= i + step < len(self.editor.tournament.participants()):
            return

        def swap(d: dict) -> None:
            ps = d["participants"]
            ps[i], ps[i + step] = ps[i + step], ps[i]

        self.edit(swap, people=i + step)

    def ai_participant(self) -> None:
        """AI / you: whether the AI controls the highlighted participant when the tournament starts."""
        i = self.selected()
        if i is None:
            return

        def toggle(d: dict) -> None:
            p = d["participants"][i]
            if p.get("auto"):
                p.pop("auto")
            else:
                p["auto"] = True

        self.edit(toggle, people=i)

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

    def eligibility(self, sdoc: ScenarioDoc) -> list[str]:
        """Why a scenario the editor holds can't be a round (its in-memory lint first), empty when it can."""
        form = self.editor.scenario_form
        errors = form.scenario_problems(sdoc)[0]
        return B.scenario_tournament_problems(
            sdoc.data,
            sdoc.source.path,
            lint_errors=errors,
            creatures=form.creature_templates(),
            sheet_bases=form.scenario_sheet_bases(),
        )

    def pick_round(self, i: int) -> None:
        """A round's row: pick its scenario."""

        def got(stem: str | None) -> None:
            if not stem:
                return

            def put(d: dict) -> None:
                rounds = d.setdefault("rounds", [])
                if i < len(rounds):
                    rounds[i] = stem
                else:
                    rounds.append(stem)

            self.edit(put)

        self.editor.push_screen(RoundPickScreen(self.round_options()), got)

    def drop_round(self, i: int) -> None:
        """A round's x: the round leaves the list (a row the participants need comes back empty)."""
        if i < len(self.editor.tournament.rounds()):
            self.edit(lambda d: d["rounds"].pop(i))

    # ------------------------------------------------------------------ lint and summary
    def tournament_problems(self, doc: TournamentDoc) -> tuple[list, list]:
        """balance.tournament_errors() on what the editor holds (its sheets, creatures and scenarios); no warnings."""
        form = self.editor.scenario_form

        def sheet_for(p: str | Path) -> dict | None:
            o = form.sheet_owner_at(p)
            return o.source.data if o is not None else B.read_sheet_file(Path(p))

        def problems(path: str) -> list[str]:
            key = Path(path).resolve()
            sdoc = next((d for d in self.editor.scenarios if d.source.path.resolve() == key), None)
            return self.eligibility(sdoc) if sdoc is not None else B.scenario_file_problems(path)

        errors = B.tournament_errors(
            doc.data,
            doc.source.path,
            sheet_for=sheet_for,
            creatures=form.creature_templates(),
            scenarios=self.editor.scenarios_root,
            problems=problems,
            sheet_bases=form.scenario_sheet_bases(),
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
        """The participants, the rounds and their scenarios."""
        if self.editor.mode != "tournament" or (box := self.editor.stats_box()) is None:
            return
        doc = self.editor.tournament
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        t.append(rounds_line(len(doc.participants()), len(doc.rounds())) + "\n\n")
        t.append("Rounds\n", "bold")
        for i, raw in enumerate(doc.rounds(), 1):
            t.append(f"  {i}. {self.round_name(raw)}\n")
        t.append(
            "\nEach round is a scenario with two slots on two sides; every match of a round uses it. Pairs and slots "
            "are drawn at random from the seed before each round.\n",
            "dim",
        )
        box.update(t)

    # ------------------------------------------------------------------ new, copy, delete, JSON
    def name_taken(self, name: str, doc: TournamentDoc | None = None) -> bool:
        """Whether another tournament than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.editor.tournaments)

    def file_taken(self, path: Path) -> bool:
        """Whether a file `path` exists or a tournament the editor holds has it."""
        key = path.resolve()
        return path.exists() or any(d.source.path.resolve() == key for d in self.editor.tournaments)

    def check_new(self, values: dict) -> str | None:
        """Why a new tournament's name won't do, or None."""
        name = values["name"]
        if not name:
            return "A tournament needs a name."
        if self.name_taken(name):
            return f"Another tournament is named {name!r}."
        if self.editor.tournaments_root is None:
            return "No tournaments folder (--tournaments)."
        if self.file_taken(self.editor.tournaments_root / f"{slug(name)}.json"):
            return f"{slug(name)}.json already exists."
        return None

    def new_tournament(self) -> None:
        """New tournament: ask its name; it starts with no participants and no rounds."""

        def done(r: dict | None) -> None:
            if r:
                path = self.editor.tournaments_root / f"{slug(r['name'])}.json"
                self.add_tournament({"name": r["name"], "participants": [], "rounds": []}, path)

        self.editor.push_screen(
            AskScreen(self.check_new, [Ask("name", label="name")], heading="New tournament (written on ctrl+s)"), done
        )

    def copy_tournament(self) -> None:
        """The open tournament as "<name> copy", in a free file of the tournaments folder; written on save."""
        if self.editor.tournaments_root is None or self.editor.tournament is None:
            return self.editor.notify("Open a tournament to copy it (--tournaments)", severity="warning")
        self.editor.copy_doc(
            self.editor.tournament, self.editor.tournaments_root, self.name_taken, self.file_taken, self.add_tournament
        )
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
            node=self.editor.groups["tournament"],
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
