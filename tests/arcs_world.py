"""The arc tests' world (no test here): a town with four places and a three-step Night Shift as its arc.

`arc_world(tmp_path)` writes into tmp_path/worlds a one-map world on the fixtures' Ashford Town (turn 1, sight 3,
the party starting at 1,8) with the places `back_alley` (5,5, Dogs in the Alley), `the_park` (9,5, Wolves in the
Park), `the_warehouse` (9,7, Bar Brawl), `the_anchor` (3,2, Bar Brawl) and the peaceful `the_lantern` (8,3, the
tavern of tests/tavern.py, with Vince the barman whose "Any work going?" starts `night_shift`), and beside it the
campaign `night_shift.json` ("Night Shift": `alley` on `alley_boss.json`, Dogs in the Alley with its first dog the
preset `boss`, setting `boss_spared` when the boss lives; `park`, with a two-day deadline and a `late` option to
`too_late_park`; `mezzanine`; the endings `dawn`, `turned_back`, `mauled`, `thrown_out` and `too_late_park`). Its arc
`night_shift` maps `alley`, `park` and `mezzanine` to `back_alley`, `the_park` and `the_warehouse`.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W
from tavern import TAVERN, VINCE

AIDA = {"sheet": "fighters/aida_grassi.json"}
WIN = {"side": "players", "result": "win", "type": "defeat", "text": "the other side is done"}
LOSS = {"side": "dogs", "result": "win", "type": "last_side", "text": "the other side keeps it"}
DOORS = {"back_alley": (5, 5), "the_park": (9, 5), "the_warehouse": (9, 7), "the_anchor": (3, 2), "the_lantern": (8, 3)}
NIGHT_SHIFT = {
    "name": "Night Shift",
    "briefing": "One long night across the east side.",
    "party": {"size": 2},
    "start": "alley",
    "steps": [
        {
            "id": "alley",
            "scenario": "alley_boss.json",
            "briefing": "The butcher's dogs are off the chain behind the shop.",
            "win_text": "The dogs scatter.",
            "lose_text": "The dogs keep the alley.",
            "sets": [{"flag": "boss_spared", "when": {"alive": "boss"}}],
            "next": [
                {"result": "win", "flags": ["boss_spared"], "go": "park"},
                {"result": "win", "go": "dawn"},
                {"go": "turned_back"},
            ],
        },
        {
            "id": "park",
            "scenario": "Wolves in the Park",
            "briefing": "Across the park to the north gate, before the wolves have their fill.",
            "win_text": "The wardens came in time.",
            "deadline": 2,
            "next": [
                {"result": "win", "go": "mezzanine"},
                {"result": "late", "go": "too_late_park"},
                {"go": "mauled"},
            ],
        },
        {
            "id": "mezzanine",
            "scenario": "Bar Brawl",
            "briefing": "The bar on Ninth, and the crew upstairs.",
            "next": [{"result": "win", "go": "dawn"}, {"go": "thrown_out"}],
        },
    ],
    "endings": [
        {"id": "dawn", "result": "win", "text": "The sky goes grey over the east side."},
        {"id": "turned_back", "result": "lose", "text": "You never got past the alley."},
        {"id": "mauled", "result": "lose", "text": "Bitten and lost in the dark."},
        {"id": "thrown_out", "result": "lose", "text": "Soaked on the curb outside the bar."},
        {"id": "too_late_park", "result": "lose", "text": "The wolves had their fill."},
    ],
}
ARC = {
    "id": "night_shift",
    "campaign": "night_shift.json",
    "start": "talk",
    "places": {"alley": "back_alley", "park": "the_park", "mezzanine": "the_warehouse"},
}
WORK = {"text": "Any work going?", "effects": [{"effect": "start_arc", "arc": "night_shift"}]}


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def place(pid: str, name: str, scenario: str, **more) -> dict:
    return {"id": pid, "name": name, "scenario": scenario, **more}


def world_data(arcs=(ARC,), vince_choices=(WORK,)) -> dict:
    """The arc world as a record (the arcs `arcs`; Vince's start node with `vince_choices` before its own)."""
    entries = [
        {"id": f"{pid}_door", "name": pid.replace("_", " ").title(), "zone": [*cell, *cell], "to": {"place": pid}}
        for pid, cell in DOORS.items()
    ]
    vince = copy.deepcopy(VINCE) | {"home": {"place": "the_lantern", "preset": "barman"}}
    vince["dialogue"]["nodes"][0]["choices"] = [
        *copy.deepcopy(list(vince_choices)),
        *vince["dialogue"]["nodes"][0]["choices"],
    ]
    for c in vince["dialogue"]["nodes"][0]["choices"]:  # the tavern world's rumour reveals the Anchor: here it's ours
        for e in c.get("effects") or []:
            if e.get("place") == "anchor":
                e["place"] = "the_anchor"
    return {
        "name": "Night Town",
        "party": {"size": 2},
        "start": {"map": "town", "at": [1, 8]},
        "maps": [{"id": "town", "map": "Ashford Town", "turn": 1, "sight": 3, "entries": entries}],
        "places": [
            place("back_alley", "The back alley", "Dogs in the Alley", win_text="The alley is yours."),
            place("the_park", "The park", "Wolves in the Park"),
            place("the_warehouse", "The warehouse", "Bar Brawl"),
            place("the_anchor", "The Anchor", "Bar Brawl"),
            place("the_lantern", "The Lantern", "tavern.json", peace=True),
        ],
        "npcs": [vince],
        "arcs": copy.deepcopy(list(arcs)),
    }


def boss_alley() -> dict:
    """Dogs in the Alley with its first dog the preset `boss`."""
    sc = json.loads((paths.DATA / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8"))
    sc["name"] = "Dogs and their Boss"
    sc["fighters"][0]["id"] = "boss"
    return sc


def arc_world(tmp_path, data: dict | None = None, campaign: dict | None = None) -> Path:
    """The world file, its campaign and their scenarios in tmp_path/worlds."""
    folder = tmp_path / "worlds"
    write(folder / "tavern.json", copy.deepcopy(TAVERN))
    write(folder / "alley_boss.json", boss_alley())
    write(folder / "night_shift.json", copy.deepcopy(NIGHT_SHIFT) if campaign is None else campaign)
    return write(folder / "town.json", world_data() if data is None else data)


def chronicle(tmp_path, world: Path | None = None, picks=(AIDA,)) -> W.Chronicle:
    """A chronicle of the arc world (the party: Aida Grassi) in tmp_path/run."""
    rec = W.load_world(world or arc_world(tmp_path))
    return W.Chronicle.start(tmp_path / "run", rec, [C.entry(p, paths.DATA) for p in picks], seed=1)


def stand(chron: W.Chronicle, cell) -> None:
    """The party put on `cell` by the DM (no clock moved)."""
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "town", "cell": list(cell)}}})


def dm(chron: W.Chronicle, **changes) -> None:
    """A DM's change of the state (the clock, the arcs, the flags)."""
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": changes})


def enter(chron: W.Chronicle, pid: str) -> str | None:
    """The party at `pid`'s door, then in (every living fighter)."""
    stand(chron, DOORS[pid])
    return chron.do({"op": W.ENTER, "entry": f"{pid}_door", "fighters": chron.living()})


def statuses(chron: W.Chronicle, **over: dict) -> dict:
    return {fid: chron.fresh(fid) | over.get(fid, {}) for fid in chron.state["current"]["fighters"]}


def play(chron: W.Chronicle, pid: str, outcome=WIN, fates=None) -> str:
    """Enter `pid` and record `outcome` (fates: {preset: fate})."""
    assert enter(chron, pid) is None
    return chron.record_place(outcome, statuses(chron), fates or {})


def pending(aid="night_shift", step="park", since=0) -> dict:
    """An arc state with `step` pending since `since`."""
    return {aid: {"step": step, "since": since, "history": [], "ending": None, "stalled": False}}
