"""Campaigns: a party through a branching line of scenario fights, carrying wounds, gear and deaths between them.

Engine only: the presenters (fights.present.campaign) show the campaign screen and plays each step as a
scenario fight; this module decides everything that isn't a turn.

- `load_campaign(path)`: a campaign file (schema.Campaign, linted by balance.campaign_lint()) with its scenarios and
  sheets made absolute, each step's party side settled and its scenario's name; `campaign_catalog(folder)`,
  `find_campaign()`.
- `step_result(outcome, side)`, `rule_holds()`, `join_holds()`, `next_go()`: a step's result for the party, the
  flags it sets, who joins, where it goes.
- `carry(status)`: what a fighter keeps into the next step.
- `CampaignState`: the folder's `campaign.json` (the campaign as loaded, the party and its fighters, their statuses
  between steps, who controls whom, the dead, the flags, the history, the step in progress, the next step, the
  ending).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import soil as SOIL
from fights.engine import tournament as T

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

# what each field of a campaign file does (the manual's generated field reference reads this)
FIELD_HELP = {
    "name": "The campaign's name (the campaign screen's title; --campaign finds it by name too).",
    "briefing": "What the campaign is about, shown on the start menu and above the story.",
    "party": "The party the player brings: `size` and an optional `roster`.",
    "party.size": "How many fighters the player picks at the start, 1 to 6.",
    "party.roster": "The fighters to choose from (each a `sheet` or a `creature`); without one, any sheet of the "
    "fighters folder or common creature. It needs at least `size` entries.",
    "start": "The id of the first step.",
    "steps": "The steps, each a scenario fight; the order in the file doesn't matter, `start` and `next` do.",
    "steps.id": "The step's id (snake_case): unique among the steps and the endings.",
    "steps.scenario": "The step's scenario, by file name, name or path (like --scenario). Every slot of it must be on "
    "the party's side.",
    "steps.side": "The party's side in the scenario (default: the side of its first slot).",
    "steps.briefing": "What the campaign screen says before the step.",
    "steps.win_text": "What the story says when the party wins the step (default: the outcome's own text).",
    "steps.lose_text": "What the story says when the party loses the step (default: the outcome's own text).",
    "steps.sets": 'Flags the step sets at its end: `{"flag": name, "when": ...}`, `when` being "win", "lose", '
    '"always", or a preset\'s fate `{"alive" | "dead" | "fled": preset id}` (down and out cold count as alive). '
    "Flags only accumulate.",
    "steps.joins": 'Fighters who join the party at the step\'s end: `{"sheet": ...}` or `{"creature": ...}`, with '
    '`when` "win" (the default), "lose", "always" or `{"flag": name}`. They join fresh, played by you.',
    "steps.next": 'Where the campaign goes after the step, tried in order: `{"result": "win" | "lose" | "late", '
    '"flags": [...], "not_flags": [...], "go": id}`; the first whose result (absent: win or lose) matches, whose '
    "flags are all set and whose not_flags none, goes to its step or ending. Every step needs an option without "
    "flags for a win and one for a loss. A `late` option is taken only in a world, when the step missed its "
    "`deadline`; played on its own, a campaign never takes one.",
    "steps.deadline": "Whole days (at least 1) the step waits once it is pending in a world's arc: past them it is "
    "late (its `late` option, else the built-in ending `too_late`). Played on its own, a campaign ignores it.",
    "endings": 'How the campaign can end: `{"id", "result": "win" | "lose", "text"}`. A party with nobody left '
    "alive ends at the built-in `party_lost`.",
    "endings.id": "The ending's id (snake_case): unique among the steps and the endings.",
    "endings.result": "`win` or `lose`: how the campaign screen says it ended.",
    "endings.text": "What the campaign screen says at the end.",
}
STATE_FILE = "campaign.json"  # in a campaign's folder, beside each step's fight folder
STATE_VERSION = 1
PARTY_LOST_TEXT = "No one is left to go on."
TOO_LATE_TEXT = "Too late."
WIN, LOSE = S.RESULTS


def _read(path: Path, what: str = "campaign") -> object:
    """The JSON of a campaign file, a SystemExit naming the file when it can't be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        msg = f"{path}: can't read the {what} ({e})"
        raise SystemExit(msg) from e
    except json.JSONDecodeError as e:
        msg = f"{path}: invalid JSON ({e})"
        raise SystemExit(msg) from e


def entry(raw: dict, base: Path) -> dict:
    """A roster or `joins` entry as loaded: {name (its sheet's or template's), sheet (absolute), creature}."""
    if raw.get("creature"):
        name = R.creature_template(raw["creature"])["name"]
        return {"name": name, "sheet": None, "creature": raw["creature"]}
    sheet = R.resolve_scenario_path(raw["sheet"], base, R.scenario_sheet_bases(), search=R.FIGHTERS_PATH)
    name = json.loads(Path(sheet).read_text(encoding="utf-8"))["name"]
    return {"name": name, "sheet": str(sheet), "creature": None}


def load_campaign(path: str | Path, scenarios: str | Path | None = None) -> dict:
    """A campaign file, linted, with its paths made absolute.

    {name, path, briefing, party: {size, roster: [entry()] or None}, start, steps: [{id, scenario (absolute),
    scenario_name, side, briefing, win_text, lose_text, sets, joins: [entry() + when], next}], endings}: each step's
    scenario found like --scenario (a file, relative to the campaign's folder, then by file stem or name in
    `scenarios`, default R.SCENARIOS_PATH), its `side` the file's or its first slot's. Any error of
    balance.campaign_lint() is a SystemExit naming the file.
    """
    path = Path(path).resolve()
    data = _read(path)
    folder = R.SCENARIOS_PATH if scenarios is None else scenarios
    if errors := B.campaign_errors(data, path, scenarios=folder):
        msg = f"{path}: {errors[0]}"
        raise SystemExit(msg)
    roster = data["party"].get("roster")
    steps = []
    for st in data["steps"]:
        found = R.find_scenario(st["scenario"], folder, path.parent)
        sc = _read(Path(found), "scenario")
        steps.append(
            {
                "id": st["id"],
                "scenario": found,
                "scenario_name": sc["name"],
                "side": st.get("side") or sc["slots"][0]["side"],
                "briefing": st.get("briefing"),
                "win_text": st.get("win_text"),
                "lose_text": st.get("lose_text"),
                "sets": copy.deepcopy(st.get("sets", [])),
                "joins": [entry(j, path.parent) | {"when": j.get("when", WIN)} for j in st.get("joins", [])],
                "next": copy.deepcopy(st["next"]),
                "deadline": st.get("deadline"),
            }
        )
    return {
        "name": data["name"],
        "path": str(path),
        "briefing": data.get("briefing"),
        "party": {
            "size": data["party"]["size"],
            "roster": None if roster is None else [entry(r, path.parent) for r in roster],
        },
        "start": data["start"],
        "steps": steps,
        "endings": copy.deepcopy(data.get("endings", [])),
    }


def campaign_catalog(folder: str | Path, scenarios: str | Path | None = None) -> list[dict]:
    """Every campaign file under `folder` as {path, campaign, error} (a missing folder raises SystemExit)."""
    out = []
    for f in R.data_files(folder):
        try:
            out.append({"path": str(f), "campaign": load_campaign(f, scenarios), "error": None})
        except SystemExit as e:
            out.append({"path": str(f), "campaign": None, "error": str(e)})
    return out


def find_campaign(arg: str, folder: str | Path) -> str | None:
    """--campaign PATH|NAME: a file, else a campaign of `folder` whose file stem or `name` matches (any case)."""
    found = FN.find_by_name(arg, folder)
    return None if found is None else str(found)


# ---------------------------------------------------------------------------- results, flags, the way on


def step_result(outcome: dict, side: str) -> str:
    """A step's result for the party on `side`: a win when its side wins or another side loses (a `protect`)."""
    ours = outcome.get("side") == side
    won = outcome.get("result") != LOSE
    return WIN if ours == won else LOSE


def rule_holds(when: object, result: str, fates: dict[str, str]) -> bool:
    """A `sets` rule's `when` at a step's end: the result, "always", or a preset's fate ({"alive": "boss"})."""
    if when == S.ALWAYS:
        return True
    if isinstance(when, dict):
        ((fate, pid),) = when.items()
        return fates.get(pid, "alive") == fate
    return when == result


def join_holds(when: object, result: str, flags: Iterable[str]) -> bool:
    """A `joins` entry's `when` at a step's end: the result, "always", or {"flag": name} set."""
    if when == S.ALWAYS:
        return True
    if isinstance(when, dict):
        return when.get("flag") in set(flags)
    return when == result


def next_go(options: Sequence[dict], result: str, flags: Iterable[str]) -> str | None:
    """The `go` of the first `next` option whose result (absent: either) matches, all flags set, no not_flags.

    A `late` result matches only the options that say `late` (an option with no result is for a win or a loss).
    """
    have = set(flags)
    for o in options:
        if o.get("result") != result and (result == S.LATE or o.get("result") is not None):
            continue
        if all(f in have for f in o.get("flags", [])) and not any(f in have for f in o.get("not_flags", [])):
            return o["go"]
    return None


def ending_of(record: dict, eid: str) -> dict | None:
    """Campaign `record`'s ending `eid`: its own, else the built-in `party_lost` or `too_late` (None: no ending)."""
    found = next((e for e in record["endings"] if e["id"] == eid), None)
    if found is None and eid == S.PARTY_LOST:
        return {"id": S.PARTY_LOST, "result": LOSE, "text": PARTY_LOST_TEXT}
    if found is None and eid == S.TOO_LATE:
        return {"id": S.TOO_LATE, "result": LOSE, "text": TOO_LATE_TEXT}
    return found


def carry(status: dict) -> dict:
    """A fighter's status going into the next step: tournament.recover() with what they hold and carry kept.

    Half their max HP back on top of what they ended with (at least 1, at most the max), one knockdown healed
    (`wounded` kept while any is left), full stamina, no conditions and no position; the held object, the pack and
    the worn gear as the step ended (consumables with the uses they have left). What soils them is carried too, less
    what the HP it gives back cleans (soil.clean()); only a tournament's recovery leaves no soil.
    """
    out = T.recover(status)
    if soil := SOIL.soil_of(status):
        out[SOIL.SOIL] = soil
        SOIL.clean(out, out["hp"] - status["hp"])
    out["holding"] = copy.deepcopy(status.get("holding"))
    return out


# ---------------------------------------------------------------------------- the state


class CampaignState(T.RunState):
    """A campaign in progress: its folder's `campaign.json`.

    `record` (load_campaign()'s), `people` (every fighter the campaign has had: {id, name, sheet, creature}),
    `party` (their ids in party order, the dead included), `status` ({fighter: status as carried out of their last
    step}; none: fresh), `control` ({fighter: "ai" | "player"}), `dead`, `flags` (in the order they were set),
    `history` ([{step, scenario, folder, result, text, fighters}]), `current` (the step being played: {step, folder,
    fighters}, or None), `next` (the step to play) and `ending` (an ending's id, once over).
    """

    STATE_FILE = STATE_FILE

    def __init__(self, folder: str | Path, record: dict) -> None:
        """A state in `folder` for the campaign `record`, with no party yet."""
        self.folder = Path(folder)
        self.record = record
        self.people: list[dict] = []
        self.party: list[str] = []
        self.status: dict[str, dict] = {}
        self.control: dict[str, str] = {}
        self.dead: list[str] = []
        self.flags: list[str] = []
        self.history: list[dict] = []
        self.current: dict | None = None
        self.next: str | None = record["start"]
        self.ending: str | None = None

    @classmethod
    def start(cls, folder: str | Path, record: dict, picks: Iterable[dict]) -> CampaignState:
        """A new campaign in `folder`, its party `picks` (entry()s: a sheet at most once, creatures numbered), saved."""
        state = cls(folder, record)
        for p in picks:
            state.add_fighter(p)
        state.save()
        return state

    @classmethod
    def load(cls, folder: str | Path) -> CampaignState:
        """The campaign saved in `folder` (SystemExit when there is none, it can't be read or it is newer)."""
        path = Path(folder) / STATE_FILE
        data = _read(path, "campaign's state")
        if not isinstance(data, dict) or "campaign" not in data:
            msg = f"{path}: not a campaign's state"
            raise SystemExit(msg)
        if data.get("version", STATE_VERSION) > STATE_VERSION:
            msg = f"{path}: saved by a newer version (campaign state {data['version']})"
            raise SystemExit(msg)
        data = FN.located_tree(data, folder)  # the paths as this machine finds them (save-repo: portable forms)
        state = cls(folder, data["campaign"])
        state.people = list(data.get("fighters", []))
        state.party = list(data.get("party", []))
        state.status = dict(data.get("status", {}))
        state.control = dict(data.get("control", {}))
        state.dead = list(data.get("dead", []))
        state.flags = list(data.get("flags", []))
        state.history = list(data.get("history", []))
        state.current = data.get("current")
        state.next = data.get("next")
        state.ending = data.get("ending")
        for f in state.people:
            if f.get("sheet"):
                f["sheet"] = str(FN.find_moved(f["sheet"], R.FIGHTERS_PATH) or f["sheet"])
        return state

    def to_json(self) -> dict:
        """The state as plain JSON values (load() reads it back)."""
        return {
            "version": STATE_VERSION,
            "campaign": self.record,
            "party": self.party,
            "fighters": self.people,
            "status": self.status,
            "control": self.control,
            "dead": self.dead,
            "flags": self.flags,
            "history": self.history,
            "current": self.current,
            "next": self.next,
            "ending": self.ending,
        }

    def fighter_records(self) -> list[dict]:
        """Every fighter the campaign has had."""
        return self.people

    # ------------------------------------------------------------------ the party
    def add_fighter(self, raw: dict) -> str:
        """A fighter (an entry(): {name, sheet, creature}) joins the party at its end, on the player; their id.

        Their name is numbered across the campaign ("Thug", "Thug 2").
        """
        name = B.numbered([*(f["name"] for f in self.people), raw["name"]])[-1]
        f = {"name": name, "sheet": raw.get("sheet"), "creature": raw.get("creature")}
        f["id"] = T.fighter_id(f)
        self.people.append(f)
        self.party.append(f["id"])
        self.control.setdefault(f["id"], T.PLAYER)
        return f["id"]

    def living(self) -> list[str]:
        """The party fighters still in the campaign (not dead), in party order."""
        return [fid for fid in self.party if fid not in self.dead]

    def fresh(self, fid: str) -> dict:
        """Fighter `fid`'s status going into their next step: as carried, else their sheet's starting one."""
        if fid in self.status:
            return self.status[fid]
        return R.fresh_status(json.loads(Path(self.sheet_for(fid)).read_text(encoding="utf-8")))

    # ------------------------------------------------------------------ steps and endings
    def step(self, sid: str) -> dict:
        """The step with id `sid`."""
        return next(st for st in self.record["steps"] if st["id"] == sid)

    def ending_record(self, eid: str) -> dict:
        """The ending with id `eid` (the built-in `party_lost` unless the campaign has its own)."""
        return ending_of(self.record, eid)

    @property
    def over(self) -> bool:
        """The campaign reached an ending."""
        return self.ending is not None

    def party_slots(self, sid: str | None = None) -> list[int]:
        """The indexes of the slots of step `sid`'s scenario (default: the next one's) on the party's side."""
        st = self.step(sid or self.next)
        sc = R.load_scenario(st["scenario"])
        return [k for k, s in enumerate(sc["slots"]) if s.get("side") == st["side"]]

    def open_step(self, picks: Sequence[str | None]) -> dict:
        """The next step's fight opened in its folder, the fighters `picks` (ids, slot order; None: left empty) in it.

        Each fighter joins with the status they carry (fresh when they have none); the step is the current one,
        saved. Returns {folder, session, scenario (its slots those filled, in order), names (slot order), files
        (sheet_for() each), sides ({fighter: the party's side}), auto (the fighters on the AI)}. ValueError for a
        fighter not living in the party, or picked twice.
        """
        st = self.step(self.next)
        sc = R.load_scenario(st["scenario"])
        slots = [k for k, s in enumerate(sc["slots"]) if s.get("side") == st["side"]]
        at = {k: fid for k, fid in zip(slots, picks, strict=False) if fid}
        names = [at[k] for k in sorted(at)]
        living = self.living()
        if bad := next((n for n in names if n not in living or names.count(n) > 1), None):
            msg = f"{bad} can't fill a slot (not in the living party, or picked twice)"
            raise ValueError(msg)
        folder_name = f"step{len(self.history) + 1}_{st['id']}"
        self.current = {"step": st["id"], "folder": folder_name, "fighters": names}
        folder = self.folder / folder_name
        files = [self.sheet_for(n) for n in names]
        fight = R.open_fight(folder, sheets=files)
        for n, path in zip(names, files, strict=True):
            if n in self.status and n not in fight.state.fighters:  # a new step: what they carry, as their status
                fight.join(R.load(path), self.status[n])
        self.save()
        return {
            "folder": folder,
            "session": fight,
            "scenario": sc | {"slots": [sc["slots"][k] for k in sorted(at)]},
            "names": names,
            "files": files,
            "sides": dict.fromkeys(names, st["side"]),
            "auto": {n for n in names if self.control.get(n) == T.AI},
        }

    def step_folder(self) -> Path | None:
        """The fight folder of the step in progress, or None."""
        return None if self.current is None else self.folder / self.current["folder"]

    def record_step(self, outcome: dict, statuses: dict[str, dict], fates: dict[str, str]) -> str:
        """The step in progress reached `outcome`: the party carried on, flags set, joins, the way on; saved.

        `statuses` {fighter: status at the outcome} of the step's fighters, `fates` {preset id: fate}
        (objectives.preset_fates()). A fighter dead at the outcome is out for good; the others carry() on. With no one
        left alive the campaign ends at `party_lost`; else the flags of `sets` whose `when` holds are set, the
        `joins` whose `when` holds join, and the first `next` option that matches is the next step or the ending.
        Returns the step's result ("win" or "lose").
        """
        cur = self.current
        st = self.step(cur["step"])
        result = step_result(outcome, st["side"])
        self.carry_party(cur["fighters"], statuses)
        text = st.get("win_text" if result == WIN else "lose_text") or outcome.get("text") or ""
        self.history.append(
            {
                "step": st["id"],
                "scenario": st["scenario_name"],
                "folder": cur["folder"],
                "result": result,
                "text": text,
                "fighters": list(cur["fighters"]),
            }
        )
        self.current = None
        if self.living():
            self.go_on(st, result, fates)
        else:
            self.end(S.PARTY_LOST)
        self.save()
        return result

    def carry_party(self, fighters: Iterable[str], statuses: dict[str, dict]) -> None:
        """The step's `fighters` out of it: the dead out for good, the others carry() on (no status: unchanged)."""
        for fid in fighters:
            s = statuses.get(fid)
            if s is None:
                continue
            if R.dead_status(s):
                self.status[fid] = copy.deepcopy(s)
                if fid not in self.dead:
                    self.dead.append(fid)
            else:
                self.status[fid] = carry(s)

    def go_on(self, st: dict, result: str, fates: dict[str, str]) -> None:
        """After step `st`: its flags whose `when` holds set, its joins whose `when` holds in, the way on taken."""
        for rule in st["sets"]:
            if rule["flag"] not in self.flags and rule_holds(rule["when"], result, fates):
                self.flags.append(rule["flag"])
        for j in st["joins"]:
            if join_holds(j["when"], result, self.flags):
                self.add_fighter(j)
        go = next_go(st["next"], result, self.flags)
        if go is None or self.ending_record(go) is not None:
            self.end(go or S.PARTY_LOST)
        else:
            self.next = go

    def end(self, eid: str) -> None:
        """The campaign ends at the ending `eid`: nothing more to play."""
        self.ending = eid
        self.next = None
