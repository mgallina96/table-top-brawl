"""The start menu's data: what can be started and resumed, and the lines and summaries the menu shows for each.

Pure functions over the folders (the logs, the tournaments, campaigns and worlds) and the `Choice` the menu ends
with; the presenters (`fights.present.start.screens`) call them.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

from rich.text import Text

from fights.engine import fightfiles as F
from fights.engine import campaign as C
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import settings as SET
from fights.engine import tournament as T
from fights.engine import world as W

RESUME, FIGHT, SCENARIO, TOURNAMENT, CAMPAIGN = "resume", "fight", "scenario", "tournament", "campaign"  # Choices
WORLD, CHRONICLE = "world", "chronicle"  # a world's Choice; a saved chronicle's kind
NEW_MENU, RESUME_MENU = "new", "resume"  # the home's two lists (MenuScreen)
TITLE_ART = "\n".join(  # the home's title, "TTBrawl"
    (
        r" _____ _____ ____                     _",
        r"|_   _|_   _| __ ) _ __ __ ___      _| |",
        r"  | |   | | |  _ \| '__/ _` \ \ /\ / / |",
        r"  | |   | | | |_) | | | (_| |\ V  V /| |",
        r"  |_|   |_| |____/|_|  \__,_| \_/\_/ |_|",
    )
)
CLI_FOLDER = "cli"  # the fights-resolve CLI's fight in the logs folder: never listed
STAMP = "%Y-%m-%d_%H%M%S"  # how a fight's or tournament's folder name starts
STAMP_LEN = 17  # the characters of STAMP's output
NEW = {  # the menu's first entries: id -> (label, the line under it, what the detail pane says)
    "new_fight": (
        "New fight",
        "pick fighters and creatures",
        (
            "Pick two or more fighters from the fighters folder and any common creatures, then the map, the sides "
            "and the placement."
        ),
    ),
    "new_scenario": (
        "New scenario",
        "a scenario and its slots",
        "Pick a scenario of the scenarios folder, then a fighter for each of its slots.",
    ),
    "new_tournament": (
        "New tournament",
        "a cup of the tournaments folder",
        "Pick a tournament of the tournaments folder: its bracket opens, auto-play paused.",
    ),
    "new_campaign": (
        "New campaign",
        "a party through a string of scenarios",
        "Pick a campaign of the campaigns folder, then its party: the campaign screen opens on its first step.",
    ),
    "new_world": (
        "New world",
        "a party walks a world",
        "Pick a world of the worlds folder, then its party: the world screen opens at its start, on the first day.",
    ),
}


@dataclass
class Choice:
    """What the start menu hands main(): `kind` (RESUME, FIGHT, SCENARIO, TOURNAMENT, CAMPAIGN or WORLD).

    `path`: the folder to resume, or the tournament, campaign or world file; `sheets` and `creatures` (ids, one per
    creature): a fight's.
    """

    kind: str
    path: str | None = None
    sheets: list[str] = field(default_factory=list)
    creatures: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------- settings


def known_settings() -> dict[str, SET.Setting]:
    """Every setting of the data root ({} when one can't be read: the menu goes on in the active one)."""
    try:
        return SET.read_settings()
    except SystemExit:
        return {}


def chain_text(setting: SET.Setting, known: dict[str, SET.Setting]) -> str:
    """What a setting extends, for its line in the settings list: "extends Base" ("" for none)."""
    try:
        line = SET.chain(setting, known)[1:]
    except SystemExit as e:
        return str(e)
    return ("extends " + " > ".join(s.name for s in line)) if line else ""


def setting_name(setting_id: str | None, known: dict[str, SET.Setting]) -> str:
    """A setting's display name by id (None: the default one's), else the id itself."""
    if setting_id is None:
        try:
            return SET.choose(env=False).name
        except SystemExit:
            return ""
    return known[setting_id].name if setting_id in known else setting_id


# ---------------------------------------------------------------------------- what can be resumed


def started_text(folder_name: str) -> str:
    """When a run started, from its folder's name: "27 Oct 09:52" ("" when the name isn't a date and time)."""
    try:
        when = dt.datetime.strptime(folder_name[:STAMP_LEN], STAMP)  # noqa: DTZ007  a local time, shown as one
    except ValueError:
        return ""
    return f"{when.day} {when:%b %H:%M}"


def _run(folder: Path, kind: str, name: str, **rest: object) -> dict:
    """A saved run's entry: {path, kind, name, setting, started, progress, fighters, map, error}."""
    entry = {"path": str(folder), "kind": kind, "name": name, "started": started_text(folder.name)}
    return entry | {"setting": "", "progress": "", "fighters": [], "map": None, "error": None} | rest


def with_setting(run: dict, known: dict[str, SET.Setting]) -> dict:
    """A saved run's entry with its setting's name; a setting that doesn't exist makes it unusable."""
    try:
        saved = SET.run_setting(run["path"])
    except SystemExit as e:
        return run if run["error"] else {**run, "error": str(e)}
    if saved is not None and known and saved not in known:
        return {**run, "setting": saved, "error": f"unknown setting {saved!r}"}
    return {**run, "setting": setting_name(saved, known)}


def tournament_run(folder: Path) -> dict:
    """The tournament saved in `folder` as a saved run (progress: its next match, or its winner)."""
    try:
        state = T.TournamentState.load(folder)
        nxt = state.next_match()
        if state.winner:
            progress = f"won by {state.winner}"
        elif nxt is not None:
            progress = f"next: {state.match_words(*nxt)} ({state.stage_label(nxt[0])})"
        else:
            progress = "not drawn yet"
        return _run(folder, TOURNAMENT, state.record["name"], progress=progress, fighters=state.entrant_names())
    except (SystemExit, KeyError, TypeError, ValueError, AttributeError, IndexError, StopIteration) as e:
        return _run(folder, TOURNAMENT, folder.name, error=str(e) or type(e).__name__)


def campaign_run(folder: Path) -> dict:
    """The campaign saved in `folder` as a saved run (progress: its next step's scenario, or how it ended)."""
    try:
        state = C.CampaignState.load(folder)
        if state.over:
            won = state.ending_record(state.ending)["result"] == "win"
            progress = "the end: " + ("a win" if won else "a loss")
        else:
            progress = f"next: {state.step(state.next)['scenario_name']}"
        return _run(
            folder,
            CAMPAIGN,
            state.record["name"],
            progress=progress,
            fighters=[state.name_of(n) + (" (dead)" if n in state.dead else "") for n in state.party],
        )
    except (SystemExit, KeyError, TypeError, ValueError, AttributeError, IndexError, StopIteration) as e:
        return _run(folder, CAMPAIGN, folder.name, error=str(e) or type(e).__name__)


def chronicle_run(folder: Path) -> dict:
    """The chronicle saved in `folder` as a saved run (progress: the party's map and the clock, or "over").

    Only the log's header and the state file are read (and the world, for its map's name): nothing is written.
    """
    try:
        header, _ = W.read_log(folder)
        state = json.loads((folder / W.STATE_FILE).read_text(encoding="utf-8"))
        names = {f["id"]: f["name"] for f in state["fighters"]}
        fighters = [names[n] + (" (dead)" if n in state["dead"] else "") for n in state["party"]]
        if state.get("over"):
            progress = "over"
        else:
            where = state["at"]["map"]
            with contextlib.suppress(SystemExit, KeyError, OSError, ValueError):
                where = W.map_name(W.load_world(W.world_file(header)), where)
            clock = W.clock_text(state["clock"])
            progress = f"{where}, {clock[:1].lower()}{clock[1:]}"
        return _run(folder, CHRONICLE, header.get("world_name", folder.name), progress=progress, fighters=fighters)
    except (SystemExit, KeyError, TypeError, ValueError, AttributeError, IndexError, OSError) as e:
        return _run(folder, CHRONICLE, folder.name, error=str(e) or type(e).__name__)


def fight_run(folder: Path) -> dict:
    """The fight saved in `folder` as a saved run (a scenario's, or one of sheets; progress: its round)."""
    try:
        saved = F.load_settings(folder)
    except (SystemExit, AttributeError, TypeError, ValueError) as e:
        return _run(folder, FIGHT, folder.name, error=str(e) or type(e).__name__)
    names = [F.sheet_name(s) or Path(s).stem for s in saved["sheets"]]
    state = saved["scenario_state"] or {}
    round_no = state.get("round") if isinstance(state.get("round"), int) else saved["round"]
    kind = SCENARIO if saved["scenario"] else FIGHT
    name = saved["scenario_name"] or ", ".join(names) or folder.name
    where = _file_name(saved["map"] or str(R.default_map_path()))  # the map's name
    return _run(folder, kind, name, progress=f"round {round_no}", fighters=names, map=where)


def saved_runs(logs: str | Path) -> list[dict]:
    """The runs of the logs folder that can be resumed, newest first (by folder name).

    Each top-level folder holding a chronicle (W.STATE_FILE), a campaign (C.STATE_FILE), a tournament (T.STATE_FILE)
    or a fight (F.SETTINGS), the CLI's `cli` folder left out: {path, kind (CHRONICLE, CAMPAIGN, TOURNAMENT, SCENARIO
    or FIGHT), name, started,
    progress, fighters, map, error (why it can't be read, else None)}. Only the small settings and state files are read.
    """
    root = Path(logs)
    if not root.is_dir():
        return []
    known = known_settings()
    out = []
    for folder in sorted((d for d in root.iterdir() if d.is_dir() and d.name != CLI_FOLDER), reverse=True):
        if (folder / W.STATE_FILE).is_file():
            out.append(chronicle_run(folder))
        elif (folder / C.STATE_FILE).is_file():
            out.append(campaign_run(folder))
        elif (folder / T.STATE_FILE).is_file():
            out.append(tournament_run(folder))
        elif (folder / F.SETTINGS).is_file():
            out.append(fight_run(folder))
        else:
            continue
        out[-1] = with_setting(out[-1], known)
    return out


def run_label(run: dict) -> Text:
    """A saved run's two lines in the menu: its name, then its kind, start and progress (a broken one dimmed)."""
    if run["error"]:
        return Text(f"{run['name']}\nunusable · {run['started']}", style="dim")
    out = Text(run["name"], style="bold")
    line = (run["kind"], run["setting"], run["started"], run["progress"])
    out.append("\n" + " · ".join(x for x in line if x), style="dim")
    return out


def run_detail(run: dict) -> Text:
    """The detail pane for a saved run: what it is, who is in it, where, how far it got."""
    out = Text(run["name"], style="bold")
    if run["error"]:
        out.append(f"\n\ncan't read {Path(run['path']).name}\n{run['error']}")
        return out
    out.append(f"\n{run['kind']}, started {run['started'] or '(unknown)'}\n{run['progress']}\n")
    out.append("Setting: ", "bold")
    out.append(f"{run['setting']}\n\n")
    team = {TOURNAMENT: "Entrants", CAMPAIGN: "Party", CHRONICLE: "Party"}.get(run["kind"], "Fighters")
    out.append(team + ": ", "bold")
    out.append(", ".join(run["fighters"]) or "(none)")
    if run["map"]:
        out.append("\nMap: ", "bold")
        out.append(run["map"])
    out.append(f"\nFolder: {Path(run['path']).name}\n\nEnter goes on with it.", "dim")
    if run["kind"] == CHRONICLE:
        out.append("\nl: its saves (the Load screen).", "dim")
    return out


# ---------------------------------------------------------------------------- tournaments


def _file_name(path: str | None) -> str:
    """The `name` in a JSON file (a scenario's, a map's), else its stem."""
    if not path:
        return "(not found)"
    with contextlib.suppress(OSError, ValueError, AttributeError):
        return str(json.loads(Path(path).read_text(encoding="utf-8"))["name"])
    return Path(path).stem


def _entrant_lines(rec: dict) -> Text:
    """A tournament summary's entrants: the participants, or each team with its members."""
    out = Text()
    entrants = rec["entrants"]
    if rec["team_size"] > 1:
        out.append(f"Entrants ({len(entrants)} teams of {rec['team_size']}):", "bold")
        for e in entrants:
            out.append(f"\n  {e['name']}: {', '.join(e['members'])}")
    else:
        out.append(f"Entrants ({len(entrants)}): ", "bold")
        out.append(", ".join(e["name"] for e in entrants))
    return out


def format_words(rec: dict) -> str:
    """A loaded tournament's format in words ("round robin", "mixed"; a free for all of teams: "teams free for all")."""
    words = S.FORMAT_WORDS[rec["format"]]
    return f"teams {words}" if rec["format"] == S.FREE_FOR_ALL and rec["team_size"] > 1 else words


def tournament_summary(rec: dict) -> Text:
    """The summary of a loaded tournament: format, entrants, who the AI plays, rounds, recovery and playoff."""
    out = Text(rec["name"], style="bold")
    fmt = format_words(rec)
    if rec["playoff"]:
        fmt += f", then a playoff of the top {rec['playoff']}"
    out.append("\n\nFormat: ", "bold")
    out.append(fmt + "\n")
    out.append_text(_entrant_lines(rec))
    ai = [f["name"] for f in rec["fighters"] if f["auto"]]
    out.append("\nAI at the start: ", "bold")
    out.append(", ".join(ai) or "nobody (you play everyone)")
    lists = (
        ("Rounds", rec["rounds"], rec["high_risk_rounds"]),
        ("Playoff rounds", rec["playoff_rounds"], rec["high_risk_playoff_rounds"]),
    )
    for title, rounds, risky in lists:
        if rounds:
            out.append(f"\n{title}:", "bold")
            for i, (path, high) in enumerate(zip(rounds, risky, strict=True), 1):
                kind = ""
                if rec["format"] == S.MIXED:
                    kind = S.type_note(rec["round_types"][i - 1], rec["round_team_sizes"][i - 1]) + ": "
                out.append(f"\n  {i}. {kind}{_file_name(path)}" + S.high_risk_note(int(high)))
    out.append("\nRecovery: ", "bold")
    out.append("full between rounds" if rec["full_recovery"] else "wounds carry over, one heals between rounds")
    return out


def tournament_label(entry: dict, folder: str | Path | None) -> Text:
    """A tournament's two lines in the list: its name, then format and size (an unusable one: its first error)."""
    rec = entry["tournament"]
    if rec is None:
        return Text(f"{F.map_file(entry['path'], folder)}\nunusable: {entry['error']}", style="dim")
    out = Text(rec["name"], style="bold")
    n = len(rec["rounds"])
    plural = "" if n == 1 and rec["format"] in S.POINTS_FORMATS else "s"
    out.append(f"\n{format_words(rec)} · {len(rec['entrants'])} entrants · {n} round{plural}", style="dim")
    return out


def tournament_entries(folder: str | Path, scenarios: str | Path) -> list[dict]:
    """T.tournament_catalog() of `folder`, each error without the file's path in front."""
    out = []
    for e in T.tournament_catalog(folder, scenarios):
        error = e["error"]
        if error:
            error = error.removeprefix(f"{Path(e['path']).resolve()}: ")
        out.append({**e, "error": error})
    return out


def campaign_summary(rec: dict) -> Text:
    """The summary of a loaded campaign: its briefing, the party and its roster, how many steps and endings."""
    out = Text(rec["name"], style="bold")
    if rec.get("briefing"):
        out.append(f"\n\n{rec['briefing']}")
    party = rec["party"]
    out.append("\n\nParty: ", "bold")
    out.append(f"{party['size']} fighter{'' if party['size'] == 1 else 's'}")
    roster = party["roster"]
    out.append("\nFrom: ", "bold")
    out.append(", ".join(r["name"] for r in roster) if roster is not None else "any fighter or creature")
    steps, endings = len(rec["steps"]), len(rec["endings"])
    out.append("\nSteps: ", "bold")
    out.append(f"{steps}, with {endings} ending{'' if endings == 1 else 's'}")
    out.append("\nFirst: ", "bold")
    out.append(next(st["scenario_name"] for st in rec["steps"] if st["id"] == rec["start"]))
    return out


def campaign_label(entry: dict, folder: str | Path | None) -> Text:
    """A campaign's two lines in the list: its name, then party size and steps (an unusable one: its first error)."""
    rec = entry["campaign"]
    if rec is None:
        return Text(f"{F.map_file(entry['path'], folder)}\nunusable: {entry['error']}", style="dim")
    out = Text(rec["name"], style="bold")
    out.append(f"\nparty of {rec['party']['size']} · {len(rec['steps'])} steps", style="dim")
    return out


def campaign_entries(folder: str | Path, scenarios: str | Path) -> list[dict]:
    """C.campaign_catalog() of `folder`, each error without the file's path in front."""
    out = []
    for e in C.campaign_catalog(folder, scenarios):
        error = e["error"]
        if error:
            error = error.removeprefix(f"{Path(e['path']).resolve()}: ")
        out.append({**e, "error": error})
    return out


def world_summary(rec: dict) -> Text:
    """The summary of a loaded world: its briefing, the party and its roster, its maps and places, its start map."""
    out = Text(rec["name"], style="bold")
    if rec.get("briefing"):
        out.append(f"\n\n{rec['briefing']}")
    party = rec["party"]
    out.append("\n\nParty: ", "bold")
    out.append(f"{party['size']} fighter{'' if party['size'] == 1 else 's'}")
    roster = party["roster"]
    out.append("\nFrom: ", "bold")
    out.append(", ".join(r["name"] for r in roster) if roster is not None else "any fighter or creature")
    maps, places = len(rec["maps"]), len(rec["places"])
    out.append("\nMaps: ", "bold")
    out.append(f"{maps}, with {places} place{'' if places == 1 else 's'}")
    out.append("\nStart: ", "bold")
    out.append(W.map_name(rec, rec["start"]["map"]))
    return out


def world_label(entry: dict, folder: str | Path | None) -> Text:
    """A world's two lines in the list: its name, then party size, maps and places (an unusable one: its error)."""
    rec = entry["world"]
    if rec is None:
        return Text(f"{F.map_file(entry['path'], folder)}\nunusable: {entry['error']}", style="dim")
    out = Text(rec["name"], style="bold")
    out.append(f"\nparty of {rec['party']['size']} · {len(rec['maps'])} maps · {len(rec['places'])} places", "dim")
    return out


def world_entries(folder: str | Path, scenarios: str | Path) -> list[dict]:
    """W.world_catalog() of `folder`, each error without the file's path in front."""
    out = []
    for e in W.world_catalog(folder, scenarios):
        error = e["error"]
        if error:
            error = error.removeprefix(f"{Path(e['path']).resolve()}: ")
        out.append({**e, "error": error})
    return out
