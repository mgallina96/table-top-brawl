"""The campaign form's model without Textual (`web-editor-scenarios`): its words, its rows, its lint and summary.

The pure halves of the old `CampaignForm` (`fights.ui.editor.campaigns` re-exports them): a `when` and flags as the
form shows and reads them, a free id, the step shown, the scenario a step names, an entry's label, and the campaign's
lint (balance.campaign_lint() on what the editor holds) and summary.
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
    from fights.present.editor.docs import CampaignDoc, Owner, ScenarioDoc
    from fights.present.editor.model import EditorModel

TEXT_FIELDS = {"cp-name": "name", "cp-briefing": "briefing"}  # the campaign's own text fields (blank: key removed)
STEP_FIELDS = {"cp-sid": "id", "cp-side": "side", "cp-sbrief": "briefing", "cp-win": "win_text", "cp-lose": "lose_text"}
KEEP_BLANK = ("name", "id")  # fields written even when blank (the lint says what is wrong)
ANY = "any"  # a `next` row's result choice when the option takes either result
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
NO_SCENARIO = "(pick a scenario)"
# a row's text field (its id's word after `cp-`) -> (the list it is in, the key it writes, how the text is read)
ROW_TEXT = {
    "setflag": ("sets", "flag", "text"),
    "setwhen": ("sets", "when", "when"),
    "joinwhen": ("joins", "when", "when"),
    "nextflags": ("next", "flags", "flags"),
    "nextnot": ("next", "not_flags", "flags"),
    "endid": ("endings", "id", "text"),
    "endtext": ("endings", "text", "text"),
}
BUTTONS = {  # a button's id -> the area's method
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
STEP_PICK = "The step's scenario (Enter); the dimmed ones have errors. Esc cancels"
PERSON_PICK = "A fighter or a creature to add (Enter); the dimmed fighters are in already. Esc cancels"
SUMMARY_NOTE = (
    "\nEvery step needs a way on without flags for a win and one for a loss. Flags only accumulate: a step "
    "sets them at its end, the next options test them in order.\n"
)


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


def step_of(data: dict, at: int) -> dict | None:
    """The step at index `at` (the last when past the end) of a campaign's record, or None when there is none."""
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        return None
    st = steps[min(at, len(steps) - 1)]
    return st if isinstance(st, dict) else None


def items(st: dict, key: str) -> list[dict]:
    """A step's list `key` (entries that aren't objects shown empty)."""
    v = st.get(key)
    return [e if isinstance(e, dict) else {} for e in v] if isinstance(v, list) else []


def ids(doc: CampaignDoc) -> list[str]:
    """Every step's and ending's id, in file order (those that are strings)."""
    return [x["id"] for x in [*doc.steps(), *doc.endings()] if isinstance(x.get("id"), str)]


def go_options(doc: CampaignDoc, current: object) -> list[tuple[str, str]]:
    """Where a `next` row can go: every step and ending (and what it says now, known or not)."""
    known = ids(doc)
    return [(i, i) for i in dict.fromkeys([*known, *([current] if isinstance(current, str) and current else [])])]


def scenario_doc(m: EditorModel, raw: object) -> ScenarioDoc | None:
    """The editor's scenario a step names: by file stem or name (any case), or by its path."""
    if not isinstance(raw, str) or not raw:
        return None
    want = raw.lower()
    for d in m.scenarios:
        if want in (d.source.path.stem.lower(), d.name.lower(), d.source.rel.lower()):
            return d
    return None


def scenario_name(m: EditorModel, raw: object) -> str:
    """A step's scenario by name when the editor holds it, else as written."""
    sdoc = scenario_doc(m, raw)
    if sdoc is not None:
        return sdoc.name
    return NO_SCENARIO if not raw else repr(raw)


def sheet_owner(m: EditorModel, doc: CampaignDoc, raw: object) -> Owner | None:
    """The editor's fighter an entry's `sheet` names (resolved like a preset's), or None."""
    if not isinstance(raw, str):
        return None
    for base in (doc.source.path.parent, *m.scenario_sheet_bases()):
        if (o := m.sheet_owner_at(Path(base) / raw)) is not None:
            return o
    return None


def person_label(m: EditorModel, doc: CampaignDoc, i: int, p: dict) -> Text:
    """A roster or join entry: number, who (sheet name, or creature)."""
    t = Text(f"{i:>2}. " if i else "")
    if p.get("creature"):
        return t.append(str(p["creature"]), "bold").append("  creature", "dim")
    o = sheet_owner(m, doc, p.get("sheet"))
    return t.append(o.label if o is not None else str(p.get("sheet")), "bold")


def person_rows(m: EditorModel) -> list[tuple[str, str, bool]]:
    """The person picker's rows: the editor's fighters (`sheet:<path>`) and creatures (`creature:<id>`)."""
    rows = [(f"fighter: {o.label}", f"sheet:{o.source.path}", True) for o in m.sheet_owners()]
    rows += [
        (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}", True)
        for o in m.creature_owners()
    ]
    return rows


def entry_for(m: EditorModel, doc: CampaignDoc, oid: object) -> dict | None:
    """The picker's answer as an entry: {"creature": id} or {"sheet": the path the campaign names it by}."""
    if not isinstance(oid, str) or not oid:
        return None
    what, _, rest = oid.partition(":")
    if what == "creature":
        return {"creature": rest}
    o = m.sheet_owner_at(rest)
    return None if o is None else {"sheet": m.sheet_ref(doc.source.path.parent, o)}


def step_scenario_rows(m: EditorModel) -> list[tuple[Text | str, str, bool]]:
    """The step scenario picker's rows: the editor's scenarios, one with lint errors dimmed and not pickable."""
    rows: list[tuple[Text | str, str, bool]] = []
    for d in sorted(m.scenarios, key=scenario_order):
        errors = SC.scenario_problems(m, d)[0]
        label = Text(d.name, "dim" if errors else "bold")
        if errors:
            label.append(f"  {errors[0]}", "dim italic")
        rows.append((label, d.source.path.stem, not errors))
    return rows


def campaign_problems(m: EditorModel, doc: CampaignDoc) -> tuple[list, list]:
    """balance.campaign_lint() on what the editor holds (its sheets, creatures and scenarios)."""

    def sheet_for(p: str | Path) -> dict | None:
        o = m.sheet_owner_at(p)
        return o.source.data if o is not None else B.read_sheet_file(Path(p))

    def scenario_for(path: str) -> tuple[dict | None, list[str]]:
        key = Path(path).resolve()
        sdoc = next((d for d in m.scenarios if d.source.path.resolve() == key), None)
        if sdoc is None:
            return B.read_scenario_file(path)
        return sdoc.data, SC.scenario_problems(m, sdoc)[0]

    return B.campaign_lint(
        doc.data,
        doc.source.path,
        sheet_for=sheet_for,
        creatures=SC.creature_templates(m),
        scenarios=m.scenarios_root,
        scenario_for=scenario_for,
        sheet_bases=m.scenario_sheet_bases(),
        sheet_root=m.fighters_root,
    )


def campaign_summary(m: EditorModel, doc: CampaignDoc) -> Text:
    """The party, then each step with its scenario and ways on, then the endings."""
    t = Text()
    t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
    party = doc.data.get("party") if isinstance(doc.data.get("party"), dict) else {}
    roster = doc.roster()
    t.append(f"a party of {party.get('size', '?')}, " + (f"from {len(roster)}" if roster else "from anyone"))
    t.append("\n\n")
    for st in doc.steps():
        t.append(f"{st.get('id')}", "bold").append(f"  {scenario_name(m, st.get('scenario'))}\n")
        for o in items(st, "next"):
            cond = [o.get("result") or "either", *o.get("flags", []), *(f"not {f}" for f in o.get("not_flags", []))]
            t.append(f"  {' + '.join(cond)} → {o.get('go')}\n", "dim")
    for e in doc.endings():
        t.append(f"{e.get('id')}", "bold").append(f"  {e.get('result')}: {e.get('text', '')}\n", "dim")
    t.append(SUMMARY_NOTE, "dim")
    return t


def name_taken(m: EditorModel, name: str, doc: CampaignDoc | None = None) -> bool:
    """Whether another campaign than `doc` has `name` (case-insensitive)."""
    return any(d is not doc and d.name.lower() == name.lower() for d in m.campaigns)


def check_new(m: EditorModel, values: dict) -> str | None:
    """Why a new campaign's name won't do, or None."""
    name = values["name"]
    if not name:
        return "A campaign needs a name."
    if name_taken(m, name):
        return f"Another campaign is named {name!r}."
    if m.campaigns_root is None:
        return "No campaigns folder (--campaigns)."
    return None
