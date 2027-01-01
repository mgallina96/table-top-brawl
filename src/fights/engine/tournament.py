"""Tournaments: files, entrants, the schedule and the table, a match's winner, recovery between rounds, the state.

Engine only: the presenters (fights.present.tournament) run the bracket and plays each match as a scenario
fight; this module decides everything that isn't a turn.

- `load_tournament(path)`: a tournament file (schema.Tournament, linted by balance.tournament_errors()) with its
  sheets and scenarios made absolute, its fighters named (two with one name are numbered: "Wolf", "Wolf 2") and its
  entrants (a participant is an entrant of one, a team an entrant of its members); `tournament_catalog(folder)`.
- `draw(names, rng)`: a knockout round's pairs; `circle(names)`: a round robin's matchdays; `bracket_order(n)`: a
  playoff's seeds in bracket order.
- The points formats (points-tournaments): `ladder()`, `pot()`, `team_shares()`, `run_places()` score a round;
  `fall_places()` places a free for all's entrants by the order they fell.
- `winner_of()`, `stalled()`, `tiebreak()`, `referee_outcome()`: how a match ends.
- `recover(status, start=)`: what a fighter keeps into their next match without full recovery.
- `TournamentState`: the folder's `tournament.json` (the tournament as loaded, the seed and how many draws were made,
  a round robin's schedule, a table's coin, every stage's matches and results, the statuses between matches, who
  controls whom, the match being played).

Every random choice comes from the tournament's seed: draw number k uses `random.Random(f"{seed}:{k}")`, so the
generator's position is just the count of draws made, and the same seed with the same results gives the same draws.
"""

from __future__ import annotations

import copy
import json
import math
import os
import random
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import settings as SET
from fights.engine import rips as RIPS
from fights.engine import soil as SOIL
from fights.engine import schema as S

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

# what each field of a tournament file does (the manual's generated field reference reads this)
FIELD_HELP = {
    "name": "The tournament's name (the bracket screen's title; --tournament finds it by name too).",
    "seed": "The draws' seed: the same seed and the same results give the same pairs and slots. Without one, a "
    "random seed is picked when the tournament starts and kept in its state.",
    "round_limit": "Scenario rounds per match: a match with no outcome when the next round would begin is decided by "
    "the referee (the larger share of max HP left, then a coin). Without one, a match goes on until its outcome.",
    "format": "`knockout` (the default: pairs drawn each round, the loser leaves), `round_robin` (everyone meets "
    "everyone once over the matchdays; a win is a point; the table decides, or its top goes to a playoff), or one in "
    "which everyone stays in and a points table decides: `free_for_all` (everyone in one fight each round, the last "
    "to fall scoring most), `agility` (each alone on a course, the fewest turns scoring most) or `mixed` (each round "
    "its own `type`).",
    "full_recovery": "true: every match starts everyone fresh, a death included (but one in a high-risk round). false "
    "(the default): half max HP back between rounds, knockdowns healing one a round, and the dead forfeit.",
    "participants": "The fighters, one entrant each (or give `teams`): a knockout has 2, 4, 8, 16 or 32 entrants, "
    "a round robin 3 to 16, a free for all or a mixed tournament 2 to 16, an agility one 2 to 32.",
    "participants.sheet": "A fighter sheet, as a path under data/: `fighters/<file>.json` (like a scenario's presets).",
    "participants.creature": "A common creature's id (`wolf`). Two with the same name are numbered: Wolf, Wolf 2.",
    "participants.auto": "true: the AI plays them when the tournament starts (default false). Never locked: A, the "
    "sides screen and the bracket screen change it.",
    "teams": "The crews, one entrant each (instead of `participants`): every team the same size, at least 2. A team "
    "match is one fight with both teams in the scenario's slots, a free for all one with every team. An agility or a "
    "mixed tournament takes participants only.",
    "teams.name": "The team's name (the bracket and the logs): unique, and not a fighter's name.",
    "teams.members": "The team's fighters, each like a participant (`sheet` or `creature`, and `auto`), in the order "
    "they take their side's slots.",
    "rounds": "One scenario per round, the first round first, by file name, name or path: a knockout has log2 of its "
    "entrants (2: 1 round, 4: 2, 8: 3, ...), a round robin one per matchday (the entrants less one when even, as "
    "many as the entrants when odd), a points format from 1 to 20. Each must have its slots on two sides, a team's "
    "size on each (a free for all: on as many sides as entrants or more; a course: a `finish` objective). An entry "
    "may be "
    '`{"scenario": ..., "high_risk": N}`: a high-risk round, where everyone fights to the death and each '
    "fighter has N more turns after the outcome (N from 1 to 10; `true` is 1, 0 a normal round); a death there "
    "sticks, full recovery or not (never on a course). In a `mixed` tournament every entry is such an object with a "
    "`type`: `duel` (pairs drawn), `free_for_all`, `agility` or `random_teams` (teams drawn for that round alone, with "
    "`team_size` fighters each).",
    "playoff": "A round robin only: 2, 4 or 8 of the table's top go into a knockout seeded by the table (1 v 4, "
    "2 v 3), whose final's winner wins the tournament. Without one, the table's top wins.",
    "playoff_rounds": "One scenario per playoff round (log2 of the playoff: 2: 1, 4: 2, 8: 3), each a string or "
    '`{"scenario": ..., "high_risk": N}` like a round.',
}
TYPE_TITLES = {  # a round's type in its title
    S.DUEL: "Duels",
    S.FREE_FOR_ALL: "Free for all",
    S.AGILITY: "Agility",
    S.RANDOM_TEAMS: "Random teams",
}
STATE_FILE = "tournament.json"  # in a tournament's folder, beside each match's fight folder
STATE_VERSION = 2  # tournament.json keyed by fighter id; a state without "version" keys fighters by name
SEED_MAX = 2**31  # a tournament without a seed gets a random one below this, recorded in its state
AI, PLAYER = "ai", "player"  # who controls a fighter (the state's `control`)
REFEREE_TEXT = "the referee calls it for them"
WALKOVER = "walkover"  # a match's `how` when one side can't field anyone
WALKOVER_TEXT = "the other side can't field anyone"
KNOCKOUT, MATCHDAY, PLAYOFF = "knockout", "matchday", "playoff"  # a stage's `kind`
ROUND = "round"  # ... of a points format: its `type` is one of S.ROUND_TYPES
RUN_LIMIT = 40  # an agility run's rounds when the tournament has no `round_limit`: an AI may never find the way
TEAM_WORDS = ("One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight")  # random teams: at most 16 in twos
STILL_UP = math.inf  # fall_places(): the turn an entrant still standing went out
TIME_UP = "time"  # a run's `how` when it reached its limit
TIME_UP_TEXT = "the time is up"
COIN = 0.5  # a fair coin: rng.random() below it
HIGH_RISK_LETHALITY = "dead"  # everyone's lethality when a high-risk match starts

numbered = B.numbered


def _read(path: Path) -> object:
    """The JSON of a tournament file, a SystemExit naming the file when it can't be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        msg = f"{path}: can't read the tournament ({e})"
        raise SystemExit(msg) from e
    except json.JSONDecodeError as e:
        msg = f"{path}: invalid JSON ({e})"
        raise SystemExit(msg) from e


def _fighter(raw: dict, path: Path) -> dict:
    """A participant or team member as loaded: {name (as its sheet or template says), sheet, creature, auto}."""
    if raw.get("creature"):
        name = R.creature_template(raw["creature"])["name"]
        return {"name": name, "sheet": None, "creature": raw["creature"], "auto": bool(raw.get("auto"))}
    sheet = R.resolve_scenario_path(raw["sheet"], path.parent, R.scenario_sheet_bases(), search=R.FIGHTERS_PATH)
    name = json.loads(Path(sheet).read_text(encoding="utf-8"))["name"]
    return {"name": name, "sheet": str(sheet), "creature": None, "auto": bool(raw.get("auto"))}


def load_tournament(path: str | Path, scenarios: str | Path | None = None) -> dict:
    """A tournament file, linted, with its paths made absolute, its fighters named and its entrants.

    {name, path, seed, round_limit, format, full_recovery, team_size, playoff, fighters: [{id, name, sheet, creature,
    auto, team}], entrants: [{name, members: [fighter ids]}], rounds, playoff_rounds, high_risk_rounds,
    high_risk_playoff_rounds (the extra turns per round, 0: not high risk)}, and for a points format round_types and
    round_team_sizes (random teams'; else None) per round: each sheet absolute (resolved
    like a scenario preset's), the fighters numbered across the whole tournament, each round's scenario found like
    --scenario (a file, then relative to the tournament's folder, then by file stem or name in `scenarios`, default
    R.SCENARIOS_PATH). Any error of balance.tournament_errors() is a SystemExit naming the file.
    """
    path = Path(path).resolve()
    data = _read(path)
    folder = R.SCENARIOS_PATH if scenarios is None else scenarios
    if errors := B.tournament_errors(data, path, scenarios=folder):
        msg = f"{path}: {errors[0]}"
        raise SystemExit(msg)
    teams = data.get("teams")
    groups = (
        [(t["name"], t["members"]) for t in teams] if teams is not None else [(None, [p]) for p in data["participants"]]
    )
    fighters = [_fighter(raw, path) | {"team": team} for team, members in groups for raw in members]
    for f, name in zip(fighters, numbered(f["name"] for f in fighters), strict=True):
        f["name"] = name
        f["id"] = fighter_id(f)
    entrants, k = [], 0
    for team, members in groups:
        mine = fighters[k : k + len(members)]
        entrants.append({"name": team or mine[0]["name"], "members": [f["id"] for f in mine]})
        k += len(members)
    return {
        "name": data["name"],
        "path": str(path),
        "seed": data.get("seed"),
        "round_limit": data.get("round_limit"),
        "format": data.get("format", S.KNOCKOUT),
        "full_recovery": bool(data.get("full_recovery")),
        "team_size": len(teams[0]["members"]) if teams else 1,
        "playoff": data.get("playoff"),
        "fighters": fighters,
        "entrants": entrants,
        "rounds": [R.find_scenario(S.round_scenario(r), folder, path.parent) for r in data["rounds"]],
        "playoff_rounds": [
            R.find_scenario(S.round_scenario(r), folder, path.parent) for r in data.get("playoff_rounds", [])
        ],
        "high_risk_rounds": [S.round_high_risk(r) for r in data["rounds"]],
        "high_risk_playoff_rounds": [S.round_high_risk(r) for r in data.get("playoff_rounds", [])],
        **(
            {
                "round_types": [S.round_type(data["format"], r) for r in data["rounds"]],
                "round_team_sizes": [S.round_team_size(r) for r in data["rounds"]],
            }
            if data.get("format") in S.POINTS_FORMATS
            else {}
        ),
    }


def fighter_id(f: dict) -> str:
    """A tournament fighter's id: the stem of the sheet file its matches load (sheet_for(), nothing written).

    Its own sheet when that sheet has the fighter's name, else its `participants/` copy (a creature, a numbered
    copy): the slug of its tournament name.
    """
    if f.get("sheet") and FN.name_of(Path(f["sheet"])) == f["name"]:
        return Path(f["sheet"]).stem
    return R.file_slug(f["name"])


def normalized(record: dict) -> dict:
    """A tournament record as load_tournament() makes it now, from one saved before formats, teams, high risk or ids.

    A record from before ids gets each fighter's `id` (fighter_id()) and its entrants' members by id.
    """
    out = dict(record)
    if "fighters" not in out:
        people = out.pop("participants", [])
        out["fighters"] = [p | {"team": None} for p in people]
        out["entrants"] = [{"name": p["name"], "members": [p["name"]]} for p in people]
    if any("id" not in f for f in out["fighters"]):
        out["fighters"] = [f if "id" in f else f | {"id": fighter_id(f)} for f in out["fighters"]]
        ids = {f["name"]: f["id"] for f in out["fighters"]}
        out["entrants"] = [e | {"members": [ids.get(n, n) for n in e["members"]]} for e in out["entrants"]]
    defaults = {"format": S.KNOCKOUT, "full_recovery": False, "team_size": 1, "playoff": None, "playoff_rounds": []}
    for key, value in defaults.items():
        out.setdefault(key, value)
    for key, rounds in (("high_risk_rounds", "rounds"), ("high_risk_playoff_rounds", "playoff_rounds")):
        out[key] = [int(n) for n in out.get(key, [0] * len(out[rounds]))]  # a bool saved by an older version: 1/0
    return out


def tournament_catalog(folder: str | Path, scenarios: str | Path | None = None) -> list[dict]:
    """Every tournament file under `folder` as {path, tournament, error} (a missing folder raises SystemExit)."""
    out = []
    for f in R.data_files(folder):
        try:
            out.append({"path": str(f), "tournament": load_tournament(f, scenarios), "error": None})
        except SystemExit as e:
            out.append({"path": str(f), "tournament": None, "error": str(e)})
    return out


def find_tournament(arg: str, folder: str | Path) -> str | None:
    """--tournament PATH|NAME: a file, else a tournament of `folder` whose file stem or `name` matches (any case)."""
    found = FN.find_by_name(arg, folder)
    return None if found is None else str(found)


def draw(names: Sequence[str], rng: random.Random) -> list[tuple[str, str]]:
    """A knockout round's pairs: `names` shuffled, then paired in order."""
    order = list(names)
    rng.shuffle(order)
    return [(order[i], order[i + 1]) for i in range(0, len(order) - 1, 2)]


def circle(names: Sequence[str]) -> list[dict]:
    """A round robin's matchdays by the circle method: [{pairs: [[a, b], ...], bye: name or None}].

    The first name stays, the others turn one place each matchday; with an odd count a missing entrant makes the
    bye (each entrant has exactly one), and every pair meets exactly once.
    """
    order: list[str | None] = list(names) + ([None] if len(names) % 2 else [])
    n = len(order)
    days = []
    for _ in range(n - 1):
        pairs = [(order[i], order[n - 1 - i]) for i in range(n // 2)]
        bye = next((a or b for a, b in pairs if a is None or b is None), None)
        days.append({"pairs": [[a, b] for a, b in pairs if a is not None and b is not None], "bye": bye})
        order = [order[0], order[-1], *order[1:-1]]
    return days


def bracket_order(n: int) -> list[int]:
    """A playoff of `n` seeds in bracket order, paired in twos: 4 -> 1, 4, 2, 3; 8 -> 1, 8, 4, 5, 2, 7, 3, 6."""
    order = [1, 2]
    while len(order) < n:
        top = len(order) * 2 + 1
        order = [x for s in order for x in (s, top - s)]
    return order[:n]


def ladder(n: int) -> list[int]:
    """The points of `n` places, the last one first: 0, 1, 2, 3, 5, 8, 13... (each the sum of the two before)."""
    out = [0, 1, 2]
    while len(out) < n:
        out.append(out[-1] + out[-2])
    return out[:n]


def pot(n: int) -> int:
    """What a round played by `n` fighters pays in all: the sum of the ladder over them."""
    return sum(ladder(n))


def team_shares(sizes: Sequence[int]) -> list[int]:
    """What each member of a random team gets, the first placed team first: `sizes`, the teams' members in that order.

    The pot over all the fighters, split between the teams in proportion to the ladder over the teams, each part
    divided among the team's members, rounded down.
    """
    steps = ladder(len(sizes))[::-1]
    whole = pot(sum(sizes))
    return [whole * step // (sum(steps) * size) for step, size in zip(steps, sizes, strict=True)]


def run_places(matches: Sequence[dict]) -> list[list[str]]:
    """An agility round's runners who finished, by their `turns`: the fewest first, equal ones in one place."""
    times = sorted({m["turns"] for m in matches if m.get("turns") is not None})
    return [[m["slots"][0] for m in matches if m.get("turns") == t] for t in times]


def run_points(matches: Sequence[dict]) -> dict[str, int]:
    """{runner: points} of an agility round played: the ladder over its runners (who didn't finish: 0)."""
    left = ladder(len(matches))
    out = dict.fromkeys((m["slots"][0] for m in matches), 0)
    for level in run_places(matches):
        out.update(dict.fromkeys(level, left[-1]))  # equal runs share the better place...
        del left[-len(level) :]  # ... and take up as many as they are
    return out


def fall_places(fallen: Sequence[dict], groups: dict[str, Sequence[dict]], rng: random.Random) -> list[str]:
    """The entrants of a free for all, the first placed first.

    `groups` {entrant: their fighters as they are now}, `fallen` the scenario state's order of falling. An entrant is
    out when their last fighter goes out, and the later the better; those who went out in the same turn, and those
    still standing, are told apart by the larger mean share of max HP (the fallen's: as they fell), then by a coin of
    `rng`.
    """
    falls = {f["id"]: f for f in fallen}

    def key(entrant: str) -> tuple[float, float]:
        mine = groups[entrant]
        out = [falls.get(R.fid(c)) for c in mine]
        turn = STILL_UP if None in out else max((f["turn"] for f in out), default=0)
        shares = [
            f["share"] if f and f["share"] is not None else OB.hp_share(c) for f, c in zip(out, mine, strict=True)
        ]
        return turn, sum(shares) / len(shares) if shares else OB.DEAD_SHARE

    order = list(groups)
    rng.shuffle(order)  # the coin: the sort keeps this order between equal ones
    return sorted(order, key=key, reverse=True)


def stage_name(i: int, n: int) -> str:
    """Bracket round `i` (from 0) of `n` in words: "Final", "Semifinal", else "Round 2 of 4"."""
    if i == n - 1:
        return "Final"
    if i == n - 2:
        return "Semifinal"
    return f"Round {i + 1} of {n}"


def winner_of(outcome: dict, sides: dict[str, str]) -> str | None:
    """The entrant a scenario outcome makes the winner.

    `sides` {entrant name: their side}: the outcome's side when its result is a win, the other side when it is a
    loss (a `protect` failed). None when the outcome names neither side.
    """
    named = [n for n, s in sides.items() if s == outcome.get("side")]
    if not named:
        return None
    if outcome.get("result") == "lose":
        return next((n for n in sides if n != named[0]), None)
    return named[0]


def could_act_again(c: dict) -> bool:
    """A fighter who acts now or may again: not dead, not fixed, HP above 0 (the unconscious come round)."""
    return not R.dead(c) and not R.fixed(c) and R.st(c)["hp"] > 0


def run_over_outcome(side: str | None) -> dict:
    """A run that reached its limit, as a scenario outcome lost by the runner's `side` (no digits in the text)."""
    who = f"{OB.side_name(side)} lose" if side else "Nobody wins"
    return {"side": side, "result": "lose", "type": TIME_UP, "text": f"{who}: {TIME_UP_TEXT}"}


def stalled(chars: Iterable[dict]) -> bool:
    """No fighter of the match can act any more, nor ever will: the tiebreak decides at once."""
    return not any(could_act_again(c) for c in chars)


def side_share(side: dict | Sequence[dict]) -> float:
    """A side's mean share of max HP across its fighters (one fighter, or a list of them), for the tiebreak."""
    fighters = list(side) if isinstance(side, list | tuple) else [side]
    if not fighters:
        return OB.DEAD_SHARE
    return sum(OB.hp_share(c) for c in fighters) / len(fighters)


def tiebreak[X: (dict, list)](a: X, b: X, rng: random.Random) -> X:
    """The referee's call between two sides (a fighter each, or their fighters), `a` or `b`.

    The larger mean share of max HP left, then a coin from `rng`.
    """
    sa, sb = side_share(a), side_share(b)
    if sa != sb:
        return a if sa > sb else b
    return a if rng.random() < COIN else b


def referee_outcome(side: str) -> dict:
    """A match decided by the tiebreak, as a scenario outcome for `side` (no digits in the text)."""
    return {
        "side": side,
        "result": "win",
        "type": "tiebreak",
        "text": f"{side[:1].upper()}{side[1:]} win: {REFEREE_TEXT}",
    }


RESET_KEYS = RS.RESET_KEYS
RECHARGED = RS.RECHARGED  # what a rest gives back: action charges, being mended again
KEPT_WOUND = RS.KEPT_WOUND  # the condition a fighter keeps while they carry knockdowns (wounds) into a match


def is_dead(status: dict | None) -> bool:
    """A fighter's tournament status says they are dead (R.dead()); no status: fresh, alive."""
    return status is not None and R.dead_status(status)


def wounds_after(start: int, end: int) -> int:
    """The knockdowns (wounds) a fighter carries on: one off the `start` they brought in, every new one kept."""
    return max(start - 1, 0) + max(end - start, 0)


def recover(status: dict, *, start: int | None = None, who: str = "") -> dict:  # noqa: ARG001  `who`: the callers name the fighter, nothing here is drawn for them any more
    """A fighter's status going into their next match, without full recovery.

    Half their max HP back (rounded down) on top of the HP they ended with, below 0 included, at least 1 and never above
    the max; all their stamina;
    no condition, held object, position or `died_at` (a status holds no grapple). Their knockdowns are
    wounds_after(`start`, their knockdowns now): `start` is what they carried into the match they just played (None:
    they played none, a bye or a walkover); `wounded` stays while any is left. Action charges come back and they can
    be mended again (RECHARGED). They are clean again (fighter-soil), in the same torn clothes (torn-clothes).
    """
    s = copy.deepcopy(status)
    s["hp"] = min(s["max_hp"], max(s["hp"] + s["max_hp"] // 2, 1))
    s.pop(SOIL.SOIL, None)
    s["stamina"] = s["max_stamina"]
    end = s.get("knockdowns", 0)
    knockdowns = wounds_after(end if start is None else start, end)
    kept = {KEPT_WOUND: s.get("conditions", {}).get(KEPT_WOUND)} if knockdowns else {}
    s.update(conditions=kept, knockdowns=knockdowns, holding=None)
    s["low_hp_checked"] = False
    for key in (*RESET_KEYS, *RECHARGED):
        s.pop(key, None)
    RIPS.lift(s)  # the tears stay, the cells they were made on don't
    return R.drop_grapple_keys(s)


def find_fighter(record: dict, arg: str) -> str | None:
    """The id of the fighter of tournament `record` a command line names (a name or an id, any case), or None."""
    want = arg.lower()
    return next((f["id"] for f in record["fighters"] if want in (f["name"].lower(), f["id"].lower())), None)


def migrate_state(data: dict) -> dict:
    """A tournament state saved with fighter names (no `version`), its fighters by id through its own records.

    The record's fighters get their `id` (normalized()); `status`, `control` and `killed`, and each match's
    `fighters`, `sides` and `start_knockdowns` are keyed by id (names are unique in a tournament: numbered()).
    """
    out = dict(data)
    out["tournament"] = record = normalized(data["tournament"])
    ids = {f["name"]: f["id"] for f in record["fighters"]}

    def keyed(d: object) -> dict:
        return {ids.get(k, k): v for k, v in d.items()} if isinstance(d, dict) else {}

    out["status"] = keyed(data.get("status"))
    out["control"] = keyed(data.get("control"))
    out["killed"] = [ids.get(n, n) for n in data.get("killed") or []]
    for stage in out.get("stages") or []:
        for m in stage.get("matches", []) if isinstance(stage, dict) else []:
            if isinstance(m.get("fighters"), dict):
                m["fighters"] = {e: [ids.get(n, n) for n in names] for e, names in m["fighters"].items()}
            for key in ("sides", "start_knockdowns"):
                if isinstance(m.get(key), dict):
                    m[key] = keyed(m[key])
    return out


def new_match(slots: Sequence[str], si: int, j: int) -> dict:
    """A match of stage `si` (from 0), number `j` (from 1): its two entrants in slot order, not yet decided."""
    return {"slots": list(slots), "winner": None, "how": None, "text": None, "folder": f"stage{si + 1}_match{j}"}


def decided(match: dict) -> bool:
    """The match is over: it has a winner, or is `done` (a match of many entrants, a lone run: neither has a winner)."""
    return bool(match["winner"] or match.get("done"))


def coin_order(pair: Sequence[str], rng: random.Random) -> list[str]:
    """A pair in the order a coin puts them on the scenario's slot sides."""
    return list(pair) if rng.random() < COIN else [pair[1], pair[0]]


class RunState:
    """What a tournament's and a campaign's state share: fighter records, their sheets, who controls them, the file.

    A subclass keeps `folder`, `control` ({fighter id: "ai" | "player"}), names its file (`STATE_FILE`) and says
    where its fighter records are (fighter_records(): each {id, name, sheet, creature}) and what it saves
    (to_json()).
    """

    STATE_FILE = STATE_FILE
    folder: Path
    control: dict[str, str]

    def fighter_records(self) -> list[dict]:
        """Every fighter record of the run ({id, name, sheet, creature, ...})."""
        raise NotImplementedError

    def to_json(self) -> dict:
        """The state as plain JSON values."""
        raise NotImplementedError

    def save(self) -> None:
        """Write the state file atomically (a temporary file in the folder, then replace)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            record = FN.portable_tree({**self.to_json(), "setting": SET.active_id()}, self.folder)
            json.dump(record, fh, indent=2, ensure_ascii=False)
        Path(tmp).replace(self.folder / self.STATE_FILE)

    def set_control(self, fid: str, who: str) -> bool:
        """Fighter `fid` is played by `who` ("ai" or "player") from now on, saved at once; True when it changed."""
        if self.control.get(fid) == who:
            return False
        self.control[fid] = who
        self.save()
        return True

    def fighter(self, fid: str) -> dict:
        """The fighter record with id `fid`."""
        return next(f for f in self.fighter_records() if f["id"] == fid)

    def name_of(self, fid: str) -> str:
        """The run's name of fighter `fid`."""
        return self.fighter(fid)["name"]

    def find(self, arg: str) -> str | None:
        """The id of the fighter a command line names (a name or an id, any case), or None."""
        return find_fighter({"fighters": self.fighter_records()}, arg)

    def sheet_for(self, fid: str) -> str:
        """The sheet file a fight loads for fighter `fid` (its stem is `fid`: fighter_id()).

        Their own sheet, unless they are a creature or a numbered copy of a sheet: then a sheet written once into
        the run's `participants/` folder under their run name (their source is never written).
        """
        p = self.fighter(fid)
        name = p["name"]
        if p["sheet"] and json.loads(Path(p["sheet"]).read_text(encoding="utf-8"))["name"] == name:
            return p["sheet"]
        out = self.folder / "participants" / f"{R.file_slug(name)}.json"
        if not out.exists():
            if p["creature"]:
                sheet = R.creature_sheet(R.creature_template(p["creature"]), name)
            else:
                sheet = json.loads(Path(p["sheet"]).read_text(encoding="utf-8")) | {"name": name}
            sheet.pop("current_status", None)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(sheet, indent=2, ensure_ascii=False), encoding="utf-8")
        return str(out)


class TournamentState(RunState):
    """A tournament in progress: its folder's `tournament.json`.

    `record` (load_tournament()'s), `seed`, `draws` (how many draws the generator made), `schedule` (a round robin's
    matchdays, circle()'s, fixed at the start), `tiebreak` (the table's coin order, drawn once when the table is
    final), `seeds` (a playoff's entrants by seed), `stages` (each {kind, scenario: the record as loaded, matches:
    [{slots: [first side's entrant, second's], winner, how, text, folder, fighters, sides, start_knockdowns}], bye}),
    `status` ({fighter: status as they left their last match, recovered between stages}), `control` ({fighter: "ai"
    | "player"}), `current` (the match being played: [stage, match], or None), `winner` (an entrant) and `killed`
    (the fighters killed in a high-risk match). A stage drawn from a high-risk round has `high_risk` its extra turns.
    A points format's stage (kind ROUND) also has its `type`, a random-teams one its `teams` (entrants of that stage
    alone), and once over its `points` ({entrant: points}) and `first` (who placed first); its matches of more or less
    than two entrants have no winner but `done`, with `entrant_sides` as drawn and `places` (lists of entrants, the best
    first) or, a run, `turns` (None: not finished).
    Every fighter is its id (fighter_id()); entrants are their names.
    """

    def __init__(self, folder: str | Path, record: dict, seed: int) -> None:
        """A state in `folder` for the tournament `record`, drawn from `seed` (no stage drawn yet)."""
        self.folder = Path(folder)
        self.record = normalized(record)
        self.seed = seed
        self.draws = 0
        self.schedule: list[dict] | None = None
        self.tiebreak: list[str] | None = None
        self.seeds: list[str] | None = None
        self.stages: list[dict] = []
        self.status: dict[str, dict] = {}
        self.control = {f["id"]: AI if f["auto"] else PLAYER for f in self.record["fighters"]}
        self.current: list[int] | None = None
        self.winner: str | None = None
        self.killed: list[str] = []  # the fighters killed in a high-risk match: they never play again

    @classmethod
    def start(
        cls, folder: str | Path, record: dict, *, seed: int | None = None, auto: Iterable[str] = ()
    ) -> TournamentState:
        """A new tournament in `folder`: its seed (`seed`, the file's, else a random one), round 1 drawn, saved.

        `auto` (--auto's fighters, by id) start on the AI, whatever their `auto` says. A round robin's whole schedule is
        fixed first: the entrants shuffled once, then circle().
        """
        if seed is None:
            seed = record["seed"] if record["seed"] is not None else random.randrange(SEED_MAX)
        state = cls(folder, record, seed)
        for fid in auto:
            state.control[fid] = AI
        if state.round_robin:
            order = state.entrant_names()
            state.rng().shuffle(order)
            state.schedule = circle(order)
        state.draw_stage()
        state.advance()
        state.save()
        return state

    @classmethod
    def load(cls, folder: str | Path) -> TournamentState:
        """The tournament saved in `folder` (SystemExit when there is none or it can't be read).

        A state saved before formats existed loads as a knockout of participants (every stage a knockout's); one
        without `version` keys its fighters by name and is translated to ids (migrate_state()).
        """
        path = Path(folder) / STATE_FILE
        data = _read(path)
        if not isinstance(data, dict) or "tournament" not in data:
            msg = f"{path}: not a tournament's state"
            raise SystemExit(msg)
        data = FN.located_tree(data, folder)  # the paths as this machine finds them (save-repo: portable forms)
        if "version" not in data:
            data = migrate_state(data)
        state = cls(folder, data["tournament"], data["seed"])
        state.draws = data.get("draws", 0)
        state.schedule = data.get("schedule")
        state.tiebreak = data.get("tiebreak")
        state.seeds = data.get("seeds")
        state.stages = data.get("stages", [])
        for stage in state.stages:
            stage.setdefault("kind", KNOCKOUT)
        state.status = {n: R.drop_grapple_keys(s) for n, s in data.get("status", {}).items()}  # older: grapple keys
        state.control.update(data.get("control", {}))
        state.current = data.get("current")
        state.winner = data.get("winner")
        state.killed = list(data.get("killed") or [])
        state.follow_moves()
        return state

    def follow_moves(self) -> None:
        """The absolute sheet and map paths the state keeps, followed to a uuid-named file's new subfolder.

        A sheet or map moved since the tournament was saved (FN.find_moved() under R.FIGHTERS_PATH / R.MAPS_PATH)
        is read from its new place; tournament.json itself is not rewritten.
        """
        for f in self.record.get("fighters", []):
            if isinstance(f, dict) and f.get("sheet"):
                f["sheet"] = str(FN.find_moved(f["sheet"], R.FIGHTERS_PATH) or f["sheet"])
        for stage in self.stages:
            sc = stage.get("scenario") if isinstance(stage, dict) else None
            if not isinstance(sc, dict):
                continue
            if sc.get("map_path"):
                sc["map_path"] = str(FN.find_moved(sc["map_path"], R.MAPS_PATH) or sc["map_path"])
            for f in [*sc.get("fighters", []), *(f for w in sc.get("waves", []) for f in w.get("fighters", []))]:
                if isinstance(f, dict) and f.get("sheet") and Path(f["sheet"]).is_absolute():
                    f["sheet"] = str(FN.find_moved(f["sheet"], R.FIGHTERS_PATH) or f["sheet"])

    def to_json(self) -> dict:
        """The state as plain JSON values (load() reads it back)."""
        return {
            "version": STATE_VERSION,
            "tournament": self.record,
            "seed": self.seed,
            "draws": self.draws,
            "schedule": self.schedule,
            "tiebreak": self.tiebreak,
            "seeds": self.seeds,
            "stages": self.stages,
            "status": self.status,
            "control": self.control,
            "current": self.current,
            "winner": self.winner,
            "killed": self.killed,
        }

    def fighter_records(self) -> list[dict]:
        """The tournament's fighters (participants and team members)."""
        return self.record["fighters"]

    # ------------------------------------------------------------------ entrants and fighters
    @property
    def round_robin(self) -> bool:
        """The tournament is a round robin (else a knockout)."""
        return self.record["format"] == S.ROUND_ROBIN

    @property
    def by_points(self) -> bool:
        """The tournament is one of the points formats: everyone stays in, a points table decides it."""
        return self.record["format"] in S.POINTS_FORMATS

    @property
    def teams(self) -> bool:
        """The entrants are teams (else participants, one fighter each)."""
        return self.record["team_size"] > 1

    def entrant_names(self) -> list[str]:
        """Every entrant, in the file's order."""
        return [e["name"] for e in self.record["entrants"]]

    def members(self, entrant: str, si: int | None = None) -> list[str]:
        """The fighters (ids) of `entrant`, in member order (a participant: themselves).

        In a match of stage `si`, whose own `teams` (drawn for that round alone) come before the tournament's entrants.
        """
        drawn = (self.stages[si].get("teams") or []) if si is not None else []
        return next(e["members"] for e in [*drawn, *self.record["entrants"]] if e["name"] == entrant)

    def team_of(self, fighter: str) -> str | None:
        """The team `fighter` plays for, or None in a tournament of participants."""
        return self.fighter(fighter).get("team")

    def fielded(self, entrant: str, si: int | None = None) -> list[str]:
        """The fighters `entrant` puts in a match (of stage `si`): the living (full recovery: all but the `killed`)."""
        names = self.members(entrant, si)
        if self.record["full_recovery"]:
            return [n for n in names if n not in self.killed]
        return [n for n in names if not is_dead(self.status.get(n))]

    def fighters_in(self) -> list[str]:
        """The fighters still in: those of the entrants still in that they can field (fielded())."""
        return [n for e in self.remaining() for n in self.fielded(e)]

    # ------------------------------------------------------------------ the draw
    def rng(self) -> random.Random:
        """The generator for the next draw (draw number `draws` of this seed), counted."""
        rng = random.Random(f"{self.seed}:{self.draws}")
        self.draws += 1
        return rng

    def remaining(self) -> list[str]:
        """The entrants still in, in the file's order (a round robin's matchdays, a points format: everyone)."""
        everyone = self.entrant_names()
        if not self.stages or self.stages[-1]["kind"] in (MATCHDAY, ROUND):
            return everyone
        last = self.stages[-1]["matches"]
        if all(decided(m) for m in last):
            winners = {m["winner"] for m in last}
            return [n for n in everyone if n in winners]
        return [n for m in last for n in m["slots"] if m["winner"] in (None, n)]  # a decided match's loser is out

    def draw_stage(self) -> dict:
        """The next stage drawn (a knockout round, a matchday or a playoff round), its walkovers decided at once."""
        i = len(self.stages)
        if self.by_points:
            stage = self._points_stage(i)
        elif not self.round_robin:
            stage = self._knockout_stage(i)
        elif i < len(self.schedule):
            stage = self._matchday_stage(i)
        else:
            stage = self._playoff_stage(i)
        self.stages.append(stage)
        self.walkovers(i)
        return stage

    def round_type(self, si: int) -> str:
        """The type of round `si` of a points format, drawn or not (S.ROUND_TYPES)."""
        return self.record["round_types"][si]

    def _points_stage(self, i: int) -> dict:
        """Round `i` of a points format: its matches by its type, among the entrants who can field anyone.

        With fewer than two of them it has no match (`skipped`).
        """
        rng = self.rng()
        kind = self.round_type(i)
        scenario = R.load_scenario(self.record["rounds"][i])
        stage = {"kind": ROUND, "type": kind, "scenario": scenario, "matches": [], "high_risk": self.round_high_risk(i)}
        people = [e for e in self.entrant_names() if self.fielded(e)]
        if len(people) < S.SIDES_MIN:
            return stage | {"skipped": True}
        sides = list(dict.fromkeys(s.get("side") for s in scenario["slots"]))
        if kind == S.DUEL:
            bye = self._bye(people, rng) if len(people) % 2 else None
            pairs = draw([e for e in people if e != bye], rng)
            stage["matches"] = [new_match(coin_order(pair, rng), i, j) for j, pair in enumerate(pairs, 1)]
            return stage | {"bye": bye}
        if kind == S.AGILITY:
            rng.shuffle(people)
            stage["matches"] = [
                new_match([e], i, j) | {"entrant_sides": {e: sides[0]}} for j, e in enumerate(people, 1)
            ]
            return stage
        if kind == S.RANDOM_TEAMS:
            stage["teams"] = self._random_teams(people, self.record["round_team_sizes"][i], rng)
            people = [t["name"] for t in stage["teams"]]
        drawn = dict(zip(people, rng.sample(sides, len(people)), strict=True))
        stage["matches"] = [new_match(people, i, 1) | {"entrant_sides": drawn}]
        return stage

    def _bye(self, people: list[str], rng: random.Random) -> str:
        """Who sits out a duel round of an odd number of `people`: one of those with the fewest byes so far."""
        had = [stage.get("bye") for stage in self.stages]
        fewest = min(had.count(e) for e in people)
        return rng.choice([e for e in people if had.count(e) == fewest])

    def _random_teams(self, people: list[str], size: int, rng: random.Random) -> list[dict]:
        """`people` dealt at random into as many teams as `size` needs to hold them (at least two).

        [{name, members: [fighter ids]}], "Team One" first.
        """
        order = list(people)
        rng.shuffle(order)
        count = max(-(-len(order) // size), S.SIDES_MIN)
        return [
            {"name": f"Team {TEAM_WORDS[k]}", "members": [n for e in order[k::count] for n in self.members(e)]}
            for k in range(count)
        ]

    def _knockout_stage(self, i: int) -> dict:
        """Knockout round `i`: the remaining entrants paired at random, each pair's sides by a coin."""
        rng = self.rng()
        pairs = draw(self.remaining(), rng)
        matches = [new_match(coin_order(pair, rng), i, j) for j, pair in enumerate(pairs, 1)]
        scenario = R.load_scenario(self.record["rounds"][i])
        return {"kind": KNOCKOUT, "scenario": scenario, "matches": matches, "high_risk": self.round_high_risk(i)}

    def _matchday_stage(self, i: int) -> dict:
        """Matchday `i` of the schedule: its pairs, each one's sides by a coin, and its bye."""
        rng = self.rng()
        day = self.schedule[i]
        matches = [new_match(coin_order(pair, rng), i, j) for j, pair in enumerate(day["pairs"], 1)]
        scenario = R.load_scenario(self.record["rounds"][i])
        high = self.round_high_risk(i)
        return {"kind": MATCHDAY, "scenario": scenario, "matches": matches, "bye": day["bye"], "high_risk": high}

    def _playoff_stage(self, i: int) -> dict:
        """Playoff round `i` (a stage number): the seeds in bracket order, then the winners of consecutive matches.

        The better seed takes the first slot side; no coin is spent.
        """
        k = i - len(self.schedule)
        if k == 0:
            self.seeds = [row["entrant"] for row in self.table()[: self.record["playoff"]]]
            order = [self.seeds[s - 1] for s in bracket_order(len(self.seeds))]
        else:
            order = [m["winner"] for m in self.stages[-1]["matches"]]
        pairs = [sorted(order[j : j + 2], key=self.seeds.index) for j in range(0, len(order), 2)]
        matches = [new_match(pair, i, j) for j, pair in enumerate(pairs, 1)]
        scenario = R.load_scenario(self.record["playoff_rounds"][k])
        return {"kind": PLAYOFF, "scenario": scenario, "matches": matches, "high_risk": self.round_high_risk(i)}

    def walkovers(self, si: int) -> None:
        """Every undecided match of stage `si` (but the one being played) where a side can field no one: a walkover.

        Won by the other entrant; when neither can field anyone, a coin picks the winner. With full recovery only an
        entrant whose fighters were all killed in high-risk matches can't field anyone. Never in a points format's round:
        it is drawn among those who can be fielded, each in one match of it.
        """
        if self.stages[si]["kind"] == ROUND:
            return
        for mi, m in enumerate(self.stages[si]["matches"]):
            if decided(m) or self.current == [si, mi]:
                continue
            a, b = m["slots"]
            can = {e: bool(self.fielded(e)) for e in (a, b)}
            if can[a] and can[b]:
                continue
            winner = (a if self.rng().random() < COIN else b) if not (can[a] or can[b]) else (a if can[a] else b)
            m.update(winner=winner, how=WALKOVER, text=f"{winner} win: {WALKOVER_TEXT}")

    # ------------------------------------------------------------------ the table
    def matchday_results(self) -> list[tuple[str, str]]:
        """Every decided matchday match as (winner, loser), walkovers included."""
        out = []
        for stage in self.stages:
            if stage["kind"] != MATCHDAY:
                continue
            for m in stage["matches"]:
                if m["winner"]:
                    out.append((m["winner"], next(n for n in m["slots"] if n != m["winner"])))
        return out

    def table(self) -> list[dict]:
        """A round robin's table in rank order: [{entrant, played, won, lost, points}].

        Points are wins (walkovers too); level on points, the wins among the tied entrants come first, then the coin
        drawn when the table is final (`tiebreak`), by name before that.
        """
        rows = {n: {"entrant": n, "played": 0, "won": 0, "lost": 0, "points": 0} for n in self.entrant_names()}
        results = self.matchday_results()
        for w, lose in results:
            rows[w]["won"] += 1
            rows[w]["points"] += 1
            rows[lose]["lost"] += 1
            for n in (w, lose):
                rows[n]["played"] += 1

        def head_to_head(n: str) -> int:
            level = {m for m, r in rows.items() if r["points"] == rows[n]["points"]}
            return sum(1 for w, lose in results if w == n and lose in level)

        def last(n: str) -> tuple:
            return (self.tiebreak.index(n),) if self.tiebreak else (n,)

        return sorted(rows.values(), key=lambda r: (-r["points"], -head_to_head(r["entrant"]), last(r["entrant"])))

    def points_table(self) -> list[dict]:
        """A points format's table in rank order: [{entrant, rounds: [points per round over], points, first}].

        A round's points are None when it was skipped. Level on points, the rounds they placed `first` in come first,
        then the coin drawn when the table is final (`tiebreak`), by name before that.
        """
        over = [stage for stage in self.stages if "points" in stage]
        rows = []
        for e in self.entrant_names():
            mine = [stage["points"].get(e) for stage in over]
            first = sum(e in stage["first"] for stage in over)
            rows.append({"entrant": e, "rounds": mine, "points": sum(p or 0 for p in mine), "first": first})

        def last(e: str) -> object:
            return self.tiebreak.index(e) if self.tiebreak else e

        return sorted(rows, key=lambda r: (-r["points"], -r["first"], last(r["entrant"])))

    def place_points(self, si: int, places: Sequence[str]) -> dict[str, int]:
        """What each entrant of stage `si`'s free for all gets for its `places` (the first placed first).

        The ladder's points over them; random teams: each of their members' share of the pot.
        """
        if self.stages[si]["type"] == S.RANDOM_TEAMS:
            shares = team_shares([len(self.members(e, si)) for e in places])
        else:
            shares = ladder(len(places))[::-1]
        return dict(zip(places, shares, strict=True))

    def _score_round(self, si: int) -> None:
        """Round `si` of a points format is over: its `points` ({entrant: points}) and who placed `first` in it."""
        stage = self.stages[si]
        matches, kind = stage["matches"], stage["type"]
        stage["points"], stage["first"] = {}, []
        if not matches:
            return
        if kind == S.DUEL:
            first = [m["winner"] for m in matches]
            got = dict.fromkeys(first, pot(sum(len(m["slots"]) for m in matches)) // len(matches))
        elif kind == S.AGILITY:
            first, got = next(iter(run_places(matches)), []), run_points(matches)
        else:
            places = [e for level in matches[0]["places"] for e in level]
            first, got = places[:1], self.place_points(si, places)
            if kind == S.RANDOM_TEAMS:  # the teams were this round's alone: their members' points
                names = {e: [self.name_of(n) for n in self.members(e, si)] for e in places}
                first, got = names[places[0]], {n: got[e] for e in places for n in names[e]}
        stage["points"] = dict.fromkeys(self.entrant_names(), 0) | got
        stage["first"] = list(first)

    def settle_table(self) -> None:
        """The table is final: the coin for the entrants still level is drawn once (kept in `tiebreak`)."""
        if self.tiebreak is None:
            order = self.entrant_names()
            self.rng().shuffle(order)
            self.tiebreak = order

    # ------------------------------------------------------------------ matches
    def next_match(self) -> tuple[int, int] | None:
        """The next match to play, (stage, match) from 0, or None when the tournament is over."""
        if self.winner or not self.stages:
            return None
        for j, m in enumerate(self.stages[-1]["matches"]):
            if not decided(m):
                return len(self.stages) - 1, j
        return None

    def match(self, si: int, mi: int) -> dict:
        """Match `mi` of stage `si`."""
        return self.stages[si]["matches"][mi]

    def match_type(self, si: int) -> str:
        """What the matches of stage `si` are: a knockout's, matchday's or playoff's a duel (of teams too)."""
        return self.stages[si].get("type") or S.DUEL

    def match_words(self, si: int, mi: int) -> str:
        """Who is in match (si, mi), in a line: "Aida Grassi vs Wolf", "free for all, 8 fighters", "Wolf runs"."""
        kind, slots = self.match_type(si), self.match(si, mi)["slots"]
        if kind == S.AGILITY:
            return f"{slots[0]} runs"
        if kind == S.DUEL:
            return " vs ".join(slots)
        what = f"{len(slots)} teams" if self.teams else f"{sum(len(self.fielded(e, si)) for e in slots)} fighters"
        return f"{S.TYPE_WORDS[kind]}, {what}"

    def match_folder(self, si: int, mi: int) -> Path:
        """The fight folder of match `mi` of stage `si`."""
        return self.folder / self.match(si, mi)["folder"]

    def begin(self, si: int, mi: int) -> None:
        """Match (si, mi) starts: it is the current one, saved."""
        self.current = [si, mi]
        self.save()

    def entrant_sides(self, si: int, mi: int) -> dict[str, str]:
        """{entrant: side} of match (si, mi): as drawn (the match's `entrant_sides`), else in slot order.

        In slot order: the first entrant on the scenario's first slot's side, the next on the next side, and so on.
        """
        m = self.match(si, mi)
        if m.get("entrant_sides"):
            return dict(m["entrant_sides"])
        sides = list(dict.fromkeys(s.get("side") for s in self.stages[si]["scenario"]["slots"]))
        return dict(zip(m["slots"], sides, strict=False))

    def line_up(self, si: int, mi: int) -> dict[int, str]:
        """{scenario slot index: fighter} of match (si, mi).

        Each entrant's fielded fighters on its side's slots, in member order (a team short of members leaves its
        side's last slots empty).
        """
        slots = self.stages[si]["scenario"]["slots"]
        out = {}
        for e, side in self.entrant_sides(si, mi).items():
            mine = [k for k, s in enumerate(slots) if s.get("side") == side]
            out.update(zip(mine, self.fielded(e, si), strict=False))
        return out

    def carried(self, fid: str, sheet: dict) -> dict | None:
        """The status fighter `fid` (their `sheet`) starts a match with: None, a fresh one.

        Without full recovery their tournament status (recovered between the stages); with it a fresh one in the clothes
        their matches left them (torn-clothes). Always clean, a state saved before recovery cleaned included.
        """
        s = self.status.get(fid)
        if s is None:
            return None
        if self.record["full_recovery"]:
            if not (rips := RIPS.rips_of(s)):
                return None
            s = R.fresh_status(sheet) | {RIPS.RIPS: rips}
        out = copy.deepcopy(s)
        out.pop(SOIL.SOIL, None)
        RIPS.lift(out)
        return out

    def open_match(self, si: int, mi: int) -> dict:
        """Match (si, mi)'s fight opened in its folder, each fielded fighter's tournament status put in its state.

        Each fighter starts from what they carry (carried()), or fresh. The match records
        its fighters ({entrant: fielded}), their sides and their knockdowns at its start (saved). Returns {folder,
        scenario (the stage's, its slots those filled, in order), names (slot order), files (sheet_for() each), sides
        ({fighter: side}), entrants, fighters, entrant_sides, auto (the fighters on the AI), high_risk, lethal
        ({fighter: "dead"} for everyone in a high-risk match, else empty)}. Every fighter is an id (`names`: the
        fighters' ids in slot order).
        """
        m = self.match(si, mi)
        sc = self.stages[si]["scenario"]
        at = self.line_up(si, mi)
        names = [at[k] for k in sorted(at)]
        sides = {at[k]: sc["slots"][k].get("side") for k in sorted(at)}
        fighters = {e: [n for n in names if n in self.members(e, si)] for e in m["slots"]}
        files = [self.sheet_for(n) for n in names]
        sheets = {n: R.load(path) for n, path in zip(names, files, strict=True)}
        carried = {n: s for n in names if (s := self.carried(n, sheets[n])) is not None}
        m.update(
            fighters=fighters, sides=sides, start_knockdowns={n: carried.get(n, {}).get("knockdowns", 0) for n in names}
        )
        folder = self.match_folder(si, mi)
        fight = R.open_fight(folder, sheets=files)
        for n, status in carried.items():
            if n not in fight.state.fighters:  # a new match: what they carry on, as their status
                fight.join(sheets[n], status)
        self.save()
        return {
            "folder": folder,
            "session": fight,
            "scenario": sc | {"slots": [sc["slots"][k] for k in sorted(at)]},
            "names": names,
            "files": files,
            "sides": sides,
            "entrants": list(m["slots"]),
            "fighters": fighters,
            "entrant_sides": self.entrant_sides(si, mi),
            "auto": {n for n in names if self.control.get(n) == AI},
            "high_risk": self.stage_high_risk(si),
            "lethal": dict.fromkeys(names, HIGH_RISK_LETHALITY) if self.stage_high_risk(si) else {},
        }

    def record_result(self, si: int, mi: int, winner: str, outcome: dict, statuses: dict[str, dict]) -> None:
        """A match's outcome: its winning entrant, how it was won and the fighters' statuses as it left them, saved.

        An entrant left with no one to field forfeits their match still to play this stage; when that ends the
        stage, the fighters still in recover and the next stage is drawn (or the tournament's winner is set). In a
        high-risk match the fighters left dead are `killed`.
        """
        self.match(si, mi)["winner"] = winner
        self._recorded(si, mi, outcome, statuses)

    def record_places(self, si: int, mi: int, places: Sequence[str], outcome: dict, statuses: dict[str, dict]) -> None:
        """A free for all's outcome: its entrants' `places`, the first placed first (no winner, `done`); saved."""
        self.match(si, mi).update(done=True, places=[[e] for e in places])
        self._recorded(si, mi, outcome, statuses)

    def record_run(self, si: int, mi: int, turns: int | None, outcome: dict, statuses: dict[str, dict]) -> None:
        """A run's outcome: the `turns` the runner took to finish, None when they didn't (no winner, `done`); saved."""
        self.match(si, mi).update(done=True, turns=turns)
        self._recorded(si, mi, outcome, statuses)

    def _recorded(self, si: int, mi: int, outcome: dict, statuses: dict[str, dict]) -> None:
        """Match (si, mi) is decided: how, the statuses, the killed; then whatever that decides in turn; saved."""
        self.match(si, mi).update(how=outcome.get("type"), text=outcome.get("text"))
        self.status.update(copy.deepcopy(statuses))
        if self.stage_high_risk(si):
            self.killed += [n for n, s in statuses.items() if is_dead(s) and n not in self.killed]
        self.current = None
        self.walkovers(len(self.stages) - 1)
        self.advance()
        self.save()

    def advance(self) -> None:
        """Every stage fully decided ends (walkovers can decide a whole stage), until a match is to play or a winner."""
        while not self.winner and self.stages and all(decided(m) for m in self.stages[-1]["matches"]):
            self.end_stage()

    def end_stage(self) -> None:
        """The last stage is decided: the fighters still in recover, then the next stage or the tournament's winner."""
        si = len(self.stages) - 1
        stage = self.stages[si]
        if stage["kind"] == ROUND:
            self._score_round(si)
        if (stage["kind"] == MATCHDAY and si == len(self.schedule) - 1) or (
            stage["kind"] == ROUND and si == self.stage_count() - 1
        ):
            self.settle_table()
        self.recover_stage(si)
        if si < self.stage_count() - 1:
            self.draw_stage()
        elif stage["kind"] == ROUND:
            self.winner = self.points_table()[0]["entrant"]
        elif stage["kind"] == MATCHDAY:
            self.winner = self.table()[0]["entrant"]
        else:
            self.winner = stage["matches"][0]["winner"]

    def stage_count(self) -> int:
        """How many stages the whole tournament has: its rounds, plus a round robin's playoff rounds."""
        return len(self.record["rounds"]) + (len(self.record["playoff_rounds"]) if self.record["playoff"] else 0)

    def recover_stage(self, si: int) -> None:
        """Stage `si` is over: without full recovery, the living fighters of the entrants still in recover().

        `start`: the knockdowns they carried into their match of this stage (a bye, a walkover or a match they didn't
        play: None, so one wound comes off).
        """
        if self.record["full_recovery"]:
            return
        start = {}
        for m in self.stages[si]["matches"]:
            fighters = m.get("fighters") or {e: self.members(e, si) for e in m["slots"]}
            if m["how"] != WALKOVER:
                start.update({n: m.get("start_knockdowns", {}).get(n, 0) for names in fighters.values() for n in names})
        for e in self.remaining():
            for n in self.members(e):
                s = self.status.get(n)
                if s is None or is_dead(s):
                    continue
                self.status[n] = recover(s, start=start.get(n), who=n)

    def stage_kind(self, si: int) -> str:
        """The kind of stage `si`, drawn or not."""
        if self.by_points:
            return ROUND
        if not self.round_robin:
            return KNOCKOUT
        return MATCHDAY if si < len(self.record["rounds"]) else PLAYOFF

    def round_high_risk(self, si: int) -> int:
        """The extra turns the file gives stage `si` (a round, matchday or playoff round, drawn or not; 0: none)."""
        days = len(self.record["rounds"])
        if si < days:
            return int(self.record["high_risk_rounds"][si])
        playoff = self.record["high_risk_playoff_rounds"]
        return int(playoff[si - days]) if si - days < len(playoff) else 0

    def stage_high_risk(self, si: int) -> int:
        """Stage `si`'s extra turns: as recorded at its draw (true from an older version: 1), else as the file says."""
        if si < len(self.stages):
            return int(self.stages[si].get("high_risk") or 0)
        return self.round_high_risk(si)

    def stage_label(self, si: int) -> str:
        """Stage `si` in words: "Semifinal", "Round 1 of 3", "Matchday 2 of 5"; a playoff round as a knockout's.

        A points format's round with its type: "Round 2 of 5 · Free for all".
        """
        kind = self.stage_kind(si)
        days = len(self.record["rounds"])
        if kind == ROUND:
            return f"Round {si + 1} of {days} · {TYPE_TITLES[self.round_type(si)]}"
        if kind == MATCHDAY:
            return f"Matchday {si + 1} of {days}"
        if kind == PLAYOFF:
            return stage_name(si - days, len(self.record["playoff_rounds"]))
        return stage_name(si, days)
