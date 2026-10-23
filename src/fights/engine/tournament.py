"""Knockout tournaments: files, eligible rounds, the draw, a match's winner, recovery between rounds, the state.

Engine only (no Textual): the fight screen (fight_tournament.py) runs the bracket and plays each match as a scenario
fight; this module decides everything that isn't a turn.

- `load_tournament(path)`: a tournament file (schema.Tournament, linted by balance.tournament_errors()) with its
  sheets and scenarios made absolute and every participant named (two with one name are numbered: "Wolf", "Wolf 2");
  `tournament_catalog(folder)`.
- `draw(names, rng)`: the round's pairs (shuffled, paired in order); `TournamentState.draw_stage()` also tosses a
  coin per pair for who takes the scenario's first slot.
- `winner_of()`, `stalled()`, `tiebreak()`, `referee_outcome()`: how a match ends.
- `recover(status)`: what a winner keeps into the next round.
- `TournamentState`: the folder's `tournament.json` (the tournament as loaded, the seed and how many draws were made,
  every stage's matches and results, the statuses between rounds, who controls whom, the match being played).

Every random choice comes from the tournament's seed: draw number k uses `random.Random(f"{seed}:{k}")`, so the
generator's position is just the count of draws made, and the same seed with the same results gives the same draws.
"""

from __future__ import annotations

import copy
import json
import os
import random
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import balance as B
from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

# what each field of a tournament file does (the manual's generated field reference reads this)
FIELD_HELP = {
    "name": "The tournament's name (the bracket screen's title; --tournament finds it by name too).",
    "seed": "The draws' seed: the same seed and the same results give the same pairs and slots. Without one, a "
    "random seed is picked when the tournament starts and kept in its state.",
    "round_limit": "Scenario rounds per match: a match with no outcome when the next round would begin is decided by "
    "the referee (the larger share of max HP left, then a coin). Without one, a match goes on until its outcome.",
    "participants": "The fighters: 2, 4, 8, 16 or 32 entries, each a sheet or a creature.",
    "participants.sheet": "A fighter sheet, as a path: `fighters/aida_grassi.json` (like a scenario's presets).",
    "participants.creature": "A common creature's id (`wolf`). Two with the same name are numbered: Wolf, Wolf 2.",
    "participants.auto": "true: the AI plays them when the tournament starts (default false). Never locked: A, the "
    "sides screen and the bracket screen change it.",
    "rounds": "One scenario per knockout round, the first round first (2 participants: 1 round, 4: 2, 8: 3, ...), "
    "by file name, name or path. Each must have two slots on two different sides.",
}
STATE_FILE = "tournament.json"  # in a tournament's folder, beside each match's fight folder
SEED_MAX = 2**31  # a tournament without a seed gets a random one below this, recorded in its state
AI, PLAYER = "ai", "player"  # who controls a participant (the state's `control`)
REFEREE_TEXT = "the referee calls it for them"
DEAD_SHARE = -1.0  # a dead participant's share of max HP in the tiebreak: below anyone alive


def numbered(names: Iterable[str]) -> list[str]:
    """`names` with the second and later copies of a name numbered ("Wolf", "Wolf 2", "Wolf 3")."""
    out: list[str] = []
    for name in names:
        n, label = 1, name
        while label in out:
            n += 1
            label = f"{name} {n}"
        out.append(label)
    return out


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


def load_tournament(path: str | Path, scenarios: str | Path | None = None) -> dict:
    """A tournament file, linted, with its paths made absolute and its participants named.

    {name, path, seed, round_limit, participants: [{name, sheet, creature, auto}], rounds: [scenario paths]}: each
    sheet absolute (resolved like a scenario preset's), each round's scenario found like --scenario (a file, then
    relative to the tournament's folder, then by file stem or name in `scenarios`, default R.SCENARIOS_PATH). Any
    error of balance.tournament_errors() is a SystemExit naming the file.
    """
    path = Path(path).resolve()
    data = _read(path)
    folder = R.SCENARIOS_PATH if scenarios is None else scenarios
    if errors := B.tournament_errors(data, path, scenarios=folder):
        msg = f"{path}: {errors[0]}"
        raise SystemExit(msg)
    people = []
    for p in data["participants"]:
        if p.get("creature"):
            people.append({"name": R.creature_template(p["creature"])["name"], "creature": p["creature"]})
            continue
        sheet = R.resolve_scenario_path(p["sheet"], path.parent, R.scenario_sheet_bases())
        name = json.loads(Path(sheet).read_text(encoding="utf-8"))["name"]
        people.append({"name": name, "sheet": str(sheet)})
    for p, raw, name in zip(people, data["participants"], numbered(p["name"] for p in people), strict=True):
        p.update(name=name, auto=bool(raw.get("auto")))
        p.setdefault("sheet", None)
        p.setdefault("creature", None)
    return {
        "name": data["name"],
        "path": str(path),
        "seed": data.get("seed"),
        "round_limit": data.get("round_limit"),
        "participants": people,
        "rounds": [R.find_scenario(r, folder, path.parent) for r in data["rounds"]],
    }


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
    if Path(arg).is_file():
        return str(Path(arg).resolve())
    try:
        files = R.data_files(folder)
    except SystemExit:
        return None
    want = arg.lower()
    for f in files:
        try:
            name = str(json.loads(f.read_text(encoding="utf-8")).get("name", ""))
        except OSError, ValueError, AttributeError:
            name = ""
        if f.stem.lower() == want or name.lower() == want:
            return str(f.resolve())
    return None


def draw(names: Sequence[str], rng: random.Random) -> list[tuple[str, str]]:
    """A knockout round's pairs: `names` shuffled, then paired in order."""
    order = list(names)
    rng.shuffle(order)
    return [(order[i], order[i + 1]) for i in range(0, len(order) - 1, 2)]


def stage_name(i: int, n: int) -> str:
    """Bracket round `i` (from 0) of `n` in words: "Final", "Semifinal", else "Round 2 of 4"."""
    if i == n - 1:
        return "Final"
    if i == n - 2:
        return "Semifinal"
    return f"Round {i + 1} of {n}"


def winner_of(outcome: dict, sides: dict[str, str]) -> str | None:
    """The participant a scenario outcome makes the winner.

    `sides` {participant name: their slot's side}: the outcome's side when its result is a win, the other side when
    it is a loss (a `protect` failed). None when the outcome names neither side.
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


def stalled(chars: Iterable[dict]) -> bool:
    """No fighter of the match can act any more, nor ever will: the tiebreak decides at once."""
    return not any(could_act_again(c) for c in chars)


def hp_share(c: dict) -> float:
    """A participant's HP as a share of their max (dead: below anyone alive), for the tiebreak."""
    if R.dead(c):
        return DEAD_SHARE
    s = R.st(c)
    return s["hp"] / max(s["max_hp"], 1)


def tiebreak(a: dict, b: dict, rng: random.Random) -> dict:
    """The referee's call between two participants: the larger share of max HP left, then a coin from `rng`."""
    sa, sb = hp_share(a), hp_share(b)
    if sa != sb:
        return a if sa > sb else b
    return a if rng.random() < 0.5 else b  # noqa: PLR2004  a fair coin


def referee_outcome(side: str) -> dict:
    """A match decided by the tiebreak, as a scenario outcome for `side` (no digits in the text)."""
    return {
        "side": side,
        "result": "win",
        "type": "tiebreak",
        "text": f"{side[:1].upper()}{side[1:]} win: {REFEREE_TEXT}",
    }


RESET_KEYS = ("submission_hold", "submission_by", "compelled", "let_go", "position", "died_at")


def recover(status: dict) -> dict:
    """A winner's status going into the next round.

    Half their max HP back (rounded down), counting from 0 when below it, never above the max; all their stamina;
    no condition, knockdown, hold, pin, submission progress, held object, range, position or `died_at`.
    """
    s = copy.deepcopy(status)
    s["hp"] = min(s["max_hp"], max(s["hp"], 0) + s["max_hp"] // 2)
    s["stamina"] = s["max_stamina"]
    s.update(conditions={}, knockdowns=0, holding=None, pinned_by=None, submission_progress=0, range={})
    s["low_hp_checked"] = False
    for key in RESET_KEYS:
        s.pop(key, None)
    return s


class TournamentState:
    """A tournament in progress: its folder's `tournament.json`.

    `record` (load_tournament()'s), `seed`, `draws` (how many draws the generator made), `stages` (each {scenario:
    the record as loaded, matches: [{slots: [first slot's name, second's], winner, how, text, folder}]}), `status`
    ({name: status going into their next match}), `control` ({name: "ai" | "player"}), `current` (the match being
    played: [stage, match], or None) and `winner`.
    """

    def __init__(self, folder: str | Path, record: dict, seed: int) -> None:
        """A state in `folder` for the tournament `record`, drawn from `seed` (no stage drawn yet)."""
        self.folder = Path(folder)
        self.record = record
        self.seed = seed
        self.draws = 0
        self.stages: list[dict] = []
        self.status: dict[str, dict] = {}
        self.control = {p["name"]: AI if p["auto"] else PLAYER for p in record["participants"]}
        self.current: list[int] | None = None
        self.winner: str | None = None

    @classmethod
    def start(
        cls, folder: str | Path, record: dict, *, seed: int | None = None, auto: Iterable[str] = ()
    ) -> TournamentState:
        """A new tournament in `folder`: its seed (`seed`, the file's, else a random one), round 1 drawn, saved.

        `auto` (--auto's names) start on the AI, whatever their `auto` says.
        """
        if seed is None:
            seed = record["seed"] if record["seed"] is not None else random.randrange(SEED_MAX)
        state = cls(folder, record, seed)
        for name in auto:
            state.control[name] = AI
        state.draw_stage()
        state.save()
        return state

    @classmethod
    def load(cls, folder: str | Path) -> TournamentState:
        """The tournament saved in `folder` (SystemExit when there is none or it can't be read)."""
        path = Path(folder) / STATE_FILE
        data = _read(path)
        if not isinstance(data, dict) or "tournament" not in data:
            msg = f"{path}: not a tournament's state"
            raise SystemExit(msg)
        state = cls(folder, data["tournament"], data["seed"])
        state.draws = data.get("draws", 0)
        state.stages = data.get("stages", [])
        state.status = data.get("status", {})
        state.control.update(data.get("control", {}))
        state.current = data.get("current")
        state.winner = data.get("winner")
        return state

    def to_json(self) -> dict:
        """The state as plain JSON values (load() reads it back)."""
        return {
            "tournament": self.record,
            "seed": self.seed,
            "draws": self.draws,
            "stages": self.stages,
            "status": self.status,
            "control": self.control,
            "current": self.current,
            "winner": self.winner,
        }

    def save(self) -> None:
        """Write `tournament.json` atomically (a temporary file in the folder, then replace)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self.to_json(), fh, indent=2, ensure_ascii=False)
        Path(tmp).replace(self.folder / STATE_FILE)

    # ------------------------------------------------------------------ the draw
    def rng(self) -> random.Random:
        """The generator for the next draw (draw number `draws` of this seed), counted."""
        rng = random.Random(f"{self.seed}:{self.draws}")
        self.draws += 1
        return rng

    def remaining(self) -> list[str]:
        """The participants still in, in the file's order."""
        if not self.stages:
            return [p["name"] for p in self.record["participants"]]
        last = self.stages[-1]["matches"]
        if all(m["winner"] for m in last):
            winners = {m["winner"] for m in last}
            return [p["name"] for p in self.record["participants"] if p["name"] in winners]
        return [n for m in last for n in m["slots"] if m["winner"] in (None, n)]  # a decided match's loser is out

    def draw_stage(self) -> dict:
        """The next stage: its scenario loaded, the remaining participants paired and each pair's slots tossed."""
        i = len(self.stages)
        names = self.remaining()
        rng = self.rng()
        matches = []
        for j, pair in enumerate(draw(names, rng), 1):
            slots = list(pair) if rng.random() < 0.5 else [pair[1], pair[0]]  # noqa: PLR2004  a fair coin
            matches.append(
                {"slots": slots, "winner": None, "how": None, "text": None, "folder": f"stage{i + 1}_match{j}"}
            )
        stage = {"scenario": R.load_scenario(self.record["rounds"][i]), "matches": matches}
        self.stages.append(stage)
        return stage

    # ------------------------------------------------------------------ matches
    def next_match(self) -> tuple[int, int] | None:
        """The next match to play, (stage, match) from 0, or None when the tournament is over."""
        if self.winner or not self.stages:
            return None
        for j, m in enumerate(self.stages[-1]["matches"]):
            if not m["winner"]:
                return len(self.stages) - 1, j
        return None

    def match(self, si: int, mi: int) -> dict:
        """Match `mi` of stage `si`."""
        return self.stages[si]["matches"][mi]

    def match_folder(self, si: int, mi: int) -> Path:
        """The fight folder of match `mi` of stage `si`."""
        return self.folder / self.match(si, mi)["folder"]

    def begin(self, si: int, mi: int) -> None:
        """Match (si, mi) starts: it is the current one, saved."""
        self.current = [si, mi]
        self.save()

    def open_match(self, si: int, mi: int) -> dict:
        """Match (si, mi)'s fight opened in its folder, each participant's tournament status put in its state.

        Returns {folder, scenario (the stage's, as loaded), names (in slot order), files (sheet_for() each), sides
        ({name: their slot's side}), auto (the participants on the AI)}: what a scenario fight of the match needs.
        """
        folder = self.match_folder(si, mi)
        fight = R.open_fight(folder)
        sc = self.stages[si]["scenario"]
        names = list(self.match(si, mi)["slots"])
        for n in names:
            if n in self.status and n not in fight["status"]:
                fight["status"][n] = copy.deepcopy(self.status[n])
        return {
            "folder": folder,
            "scenario": sc,
            "names": names,
            "files": [self.sheet_for(n) for n in names],
            "sides": {n: sc["slots"][k]["side"] for k, n in enumerate(names)},
            "auto": {n for n in names if self.control.get(n) == AI},
        }

    def record_result(self, si: int, mi: int, winner: str, outcome: dict, statuses: dict[str, dict]) -> None:
        """A match's outcome: its winner, how it was won and the two statuses as it left them, saved.

        When that ends the stage, the winners recover and the next stage is drawn (or the last winner is the
        tournament's).
        """
        m = self.match(si, mi)
        m.update(winner=winner, how=outcome.get("type"), text=outcome.get("text"))
        self.status.update(copy.deepcopy(statuses))
        self.current = None
        last = self.stages[-1]["matches"]
        if si == len(self.stages) - 1 and all(x["winner"] for x in last):
            winners = [x["winner"] for x in last]
            for name in winners:
                if name in self.status:
                    self.status[name] = recover(self.status[name])
            if len(winners) == 1:
                self.winner = winners[0]
            else:
                self.draw_stage()
        self.save()

    def set_control(self, name: str, who: str) -> bool:
        """`name` is played by `who` ("ai" or "player") from now on, saved at once; True when it changed."""
        if self.control.get(name) == who:
            return False
        self.control[name] = who
        self.save()
        return True

    def participant(self, name: str) -> dict:
        """The participant record named `name`."""
        return next(p for p in self.record["participants"] if p["name"] == name)

    def sheet_for(self, name: str) -> str:
        """The sheet file a match loads for participant `name`.

        Their own sheet, unless they are a creature or a numbered copy of a sheet: then a sheet written once into
        the tournament's `participants/` folder under their tournament name (their source is never written).
        """
        p = self.participant(name)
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

    def stage_label(self, si: int) -> str:
        """Stage `si` in words (stage_name() of the tournament's rounds)."""
        return stage_name(si, len(self.record["rounds"]))
