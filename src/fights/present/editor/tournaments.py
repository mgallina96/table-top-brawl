"""The tournament form's model without Textual (`web-editor-scenarios`): its tables, its words, its lint.

The pure halves of the old `TournamentForm` (re-exported by `fights.ui.editor.tournaments`): the buttons' and
choices' tables, the rounds-needed lines, the entrants list's rows and labels, the scenario picker's rows with each
scenario's eligibility, the summary, and the lint (balance.tournament_errors() on what the editor holds).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import balance as B
from fights.engine import schema as S
from fights.present.editor import scenarios as SC
from fights.present.editor.docs import scenario_order

if TYPE_CHECKING:
    from fights.present.editor.docs import Owner, ScenarioDoc, TournamentDoc
    from fights.present.editor.model import EditorModel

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
TEXT_FIELDS = (
    ("tn-name", "name", "The tournament's name"),
    ("tn-seed", "seed", "The draws' seed (blank: a random one, recorded when the tournament starts)"),
    ("tn-limit", "round limit", "Scenario rounds per match before the referee calls it (blank: none)"),
)  # the text fields: id, label, tooltip
FORMAT_OPTIONS = [("knockout", S.KNOCKOUT), ("round robin", S.ROUND_ROBIN)]
MODE_OPTIONS = [("participants", "participants"), ("teams", "teams")]
PLAYOFF_OPTIONS = [("none", "none"), *((str(n), str(n)) for n in S.PLAYOFF_SIZES)]
ROUND_KEYS = {"round": "rounds", "playoff": "playoff_rounds"}  # a round row's kind -> its list
RISK = "risk"  # a round row's "extra turns" field (the old field's name: "risk<kind>:<i>")
RISK_TIP = "Extra turns each after the outcome: everyone fights to the death (0: a normal round)"
PARTICIPANT_PICK = "A fighter or a creature to add (Enter); the dimmed fighters are in already. Esc cancels"
ROUND_PICK = "The round's scenario (Enter); the dimmed ones can't be a round. Esc cancels"
SUMMARY_NOTE = (
    "\nEach round is a scenario with its slots on two sides (a team's size on each); every match of a round uses it. "
    "A knockout draws its pairs before each round; a round robin fixes its matchdays at the start.\n"
)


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
        return d["participants"], j  # type: ignore[return-value]
    if j is None:
        return d["teams"], t
    return d["teams"][t]["members"], j


def numbered_high_risk(data: dict) -> None:
    """Every round's `high_risk` written as true/false made its number: 1, or false the plain scenario reference."""
    for key in ROUND_KEYS.values():
        rounds = data.get(key)
        for i, r in enumerate(rounds if isinstance(rounds, list) else []):
            if isinstance(r, dict) and isinstance(r.get("high_risk"), bool):
                rounds[i] = {**r, "high_risk": 1} if r["high_risk"] else r.get("scenario", r)


# ---------------------------------------------------------------------- what the open tournament is


def fmt_of(data: dict) -> str:
    """A tournament's format as written (knockout when it isn't a known one)."""
    return S.ROUND_ROBIN if data.get("format") == S.ROUND_ROBIN else S.KNOCKOUT


def team_mode(data: dict) -> bool:
    """Whether a tournament lists teams (else participants)."""
    return data.get("teams") is not None


def team_size(doc: TournamentDoc) -> int:
    """The tournament's team size: the first team's member count (at least 2), 1 for participants."""
    teams = doc.teams()
    if teams is None:
        return 1
    members = teams[0].get("members") if teams else None
    return max(len(members) if isinstance(members, list) else 0, S.TEAM_MIN)


def playoff_of(data: dict) -> int | None:
    """A round robin's playoff size, or None."""
    v = data.get("playoff")
    return v if fmt_of(data) == S.ROUND_ROBIN and v in S.PLAYOFF_SIZES else None


def entrant_rows(doc: TournamentDoc) -> list[tuple[int | None, int | None]]:
    """The entrants list's rows: (None, i) per participant; (t, None) per team then (t, j) per member."""
    teams = doc.teams()
    if teams is None:
        return [(None, i) for i in range(len(doc.participants()))]
    out: list[tuple[int | None, int | None]] = []
    for t, team in enumerate(teams):
        out.append((t, None))
        members = team.get("members") if isinstance(team.get("members"), list) else []
        out += [(t, j) for j in range(len(members))]
    return out


def need_text(doc: TournamentDoc) -> str:
    """The rounds-needed line (and the playoff rounds' one)."""
    what = "teams" if team_mode(doc.data) else "participants"
    text = rounds_line(doc.entrant_count(), len(doc.rounds()), fmt_of(doc.data), what)
    if (size := playoff_of(doc.data)) is not None:
        text += "\n" + playoff_line(size, len(doc.rounds("playoff_rounds")))
    return text


def sheet_owner(m: EditorModel, doc: TournamentDoc, raw: object) -> Owner | None:
    """The editor's fighter a participant's `sheet` names (resolved like a preset's), or None."""
    if not isinstance(raw, str):
        return None
    for base in (doc.source.path.parent, *m.scenario_sheet_bases()):
        if (o := m.sheet_owner_at(Path(base) / raw)) is not None:
            return o
    return None


def person_label(m: EditorModel, doc: TournamentDoc, i: int, p: dict) -> Text:
    """A participant's line: number, AI or you (a fixed column), who (sheet name, or creature)."""
    t = Text(f"{i:>2}. ").append(f"{'AI' if p.get('auto') else 'you':<5}", "magenta" if p.get("auto") else "")
    if p.get("creature"):
        return t.append(str(p["creature"]), "bold").append("  creature", "dim")
    o = sheet_owner(m, doc, p.get("sheet"))
    return t.append(o.label if o is not None else str(p.get("sheet")), "bold")


def person_tip(p: object) -> str | None:
    """A participant's hover tooltip: their sheet file, or their creature id."""
    if not isinstance(p, dict):
        return None
    return f"creature: {p['creature']}" if p.get("creature") else f"sheet: {p.get('sheet')}"


def row_label(m: EditorModel, doc: TournamentDoc, i: int, row: tuple[int | None, int | None]) -> Text:
    """A row of the entrants list: a participant, a team (its name and size) or a team's member (indented)."""
    t, j = row
    if t is None:
        return person_label(m, doc, i, doc.participants()[j])  # type: ignore[index]
    team = doc.teams()[t]  # type: ignore[index]
    members = team.get("members") if isinstance(team.get("members"), list) else []
    if j is None:
        return Text(f"{team.get('name', '?')}", "bold").append(f"  team of {len(members)}", "dim")
    return Text("    ").append_text(person_label(m, doc, j + 1, members[j] if isinstance(members[j], dict) else {}))


def row_tip(doc: TournamentDoc, row: tuple[int | None, int | None]) -> str | None:
    """The hover tooltip of a row of the entrants list (a team's own row: none)."""
    t, j = row
    if t is None:
        return person_tip(doc.participants()[j])  # type: ignore[index]
    members = doc.teams()[t].get("members")  # type: ignore[index]
    return person_tip(members[j]) if j is not None and isinstance(members, list) else None


def taken_sheets(m: EditorModel, doc: TournamentDoc) -> set[int]:
    """The ids of the editor's fighters a participant or a team member already names (a fighter enters once)."""
    entries = [*doc.participants(), *(e for t in doc.teams() or [] for e in t.get("members") or [])]
    owners = (sheet_owner(m, doc, p.get("sheet")) for p in entries if isinstance(p, dict) and p.get("sheet"))
    return {id(o) for o in owners if o is not None}


def participant_rows(m: EditorModel, doc: TournamentDoc) -> list[tuple[Text | str, str, bool]]:
    """The participant picker's rows: the fighters (one in already dimmed), then the creatures."""
    taken = taken_sheets(m, doc)
    out: list[tuple[Text | str, str, bool]] = [
        (
            Text(f"fighter: {o.label}  (in already)", "dim") if id(o) in taken else f"fighter: {o.label}",
            f"sheet:{o.source.path}",
            id(o) not in taken,
        )
        for o in m.sheet_owners()
    ]
    out += [
        (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}", True)
        for o in m.creature_owners()
    ]
    return out


def scenario_doc(m: EditorModel, raw: object) -> ScenarioDoc | None:
    """The editor's scenario a round names: by file stem or name (any case), or by its path."""
    raw = S.round_scenario(raw)
    if not isinstance(raw, str):
        return None
    want = raw.lower()
    for d in m.scenarios:
        if d.source.path.stem.lower() == want or d.name.lower() == want or d.source.rel.lower() == want:
            return d
    return None


def round_name(m: EditorModel, raw: object) -> str:
    """A round's scenario by name when the editor holds it, else as written (a high-risk round: an object)."""
    sdoc = scenario_doc(m, raw)
    return sdoc.name if sdoc is not None else repr(S.round_scenario(raw))


def eligibility(m: EditorModel, sdoc: ScenarioDoc, size: int) -> list[str]:
    """Why a scenario the editor holds can't be a round for teams of `size` (its in-memory lint first)."""
    return B.scenario_tournament_problems(
        sdoc.data,
        sdoc.source.path,
        lint_errors=SC.scenario_problems(m, sdoc)[0],
        creatures=SC.creature_templates(m),
        sheet_bases=m.scenario_sheet_bases(),
        team_size=size,
        sheet_root=m.fighters_root,
    )


def round_options(m: EditorModel, doc: TournamentDoc) -> list[tuple[Text | str, str, bool]]:
    """The scenario picker's rows: the eligible scenarios first, then the others with their first problem."""
    good, bad = [], []
    size = team_size(doc)
    for d in sorted(m.scenarios, key=scenario_order):
        why = eligibility(m, d, size)
        label = Text(d.name, "bold" if not why else "dim")
        if why:
            label.append(f"  {why[0]}", "dim italic")
        (bad if why else good).append((label, d.source.path.stem, not why))
    return good + bad


def tournament_problems(m: EditorModel, doc: TournamentDoc) -> tuple[list, list]:
    """balance.tournament_errors() on what the editor holds (its sheets, creatures and scenarios); no warnings."""

    def sheet_for(p: str | Path) -> dict | None:
        o = m.sheet_owner_at(p)
        return o.source.data if o is not None else B.read_sheet_file(Path(p))

    def problems(path: str, size: int = 1) -> list[str]:
        key = Path(path).resolve()
        sdoc = next((d for d in m.scenarios if d.source.path.resolve() == key), None)
        if sdoc is None:
            return B.scenario_file_problems(path, size)
        return eligibility(m, sdoc, size)

    errors = B.tournament_errors(
        doc.data,
        doc.source.path,
        sheet_for=sheet_for,
        creatures=SC.creature_templates(m),
        scenarios=m.scenarios_root,
        problems=problems,
        sheet_bases=m.scenario_sheet_bases(),
        sheet_root=m.fighters_root,
    )
    return errors, []


def summary_text(m: EditorModel, doc: TournamentDoc) -> Text:
    """The format, the entrants, recovery, the rounds and the playoff rounds with their scenarios."""
    t = Text()
    t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
    kind = "a round robin" if fmt_of(doc.data) == S.ROUND_ROBIN else "a knockout"
    recovery = "full recovery" if doc.data.get("full_recovery") else "partial recovery"
    t.append(f"{kind}, {recovery}\n" + need_text(doc) + "\n\n")
    for key, head in (("rounds", "Rounds"), ("playoff_rounds", "Playoff rounds")):
        if doc.rounds(key):
            t.append(f"{head}\n", "bold")
            for i, raw in enumerate(doc.rounds(key), 1):
                t.append(f"  {i}. {round_name(m, raw)}" + S.high_risk_note(S.round_high_risk(raw)))
                t.append("\n")
    t.append(SUMMARY_NOTE, "dim")
    return t


def name_taken(m: EditorModel, name: str, doc: TournamentDoc | None = None) -> bool:
    """Whether another tournament than `doc` has `name` (case-insensitive)."""
    return any(d is not doc and d.name.lower() == name.lower() for d in m.tournaments)


def check_new(m: EditorModel, values: dict) -> str | None:
    """Why a new tournament's name won't do, or None."""
    name = values["name"]
    if not name:
        return "A tournament needs a name."
    if name_taken(m, name):
        return f"Another tournament is named {name!r}."
    if m.tournaments_root is None:
        return "No tournaments folder (--tournaments)."
    return None


def check_team_name(doc: TournamentDoc, values: dict, keep: int | None = None) -> str | None:
    """Why a team name won't do (empty, or another team's), or None."""
    name = values["name"]
    if not name:
        return "A team needs a name."
    teams = doc.teams() or []
    if any(t.get("name") == name for i, t in enumerate(teams) if i != keep):
        return f"Another team is named {name!r}."
    return None
