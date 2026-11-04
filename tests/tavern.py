"""The peaceful tavern the peace-mode tests share (no test here): Ashford with a tavern on the town map.

`tavern_world(tmp_path)` writes a copy of the fixtures' Ashford into tmp_path's worlds folder with the place `tavern`
(`peace: true`, entered from the town's cell 8,3) and its scenario `tavern.json` beside it: the fixtures' bar map, a
passive barman (Luz Avalos' sheet, at 12,5, with a greeting), a defensive bouncer (Pete Rammer's, at 10,14, with a
greeting whose first choice starts a fight), a beer bottle at 6,7, the party's slots in the zone 2,7 to 4,8 and a
trigger zone behind the counter (1,1 to 11,3, "That's staff only."). The bar's doors are its exits (11,15 and 20,0).
`at_the_tavern()` starts a chronicle of Aida Grassi and Zoie Ross walked to the tavern's door.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W

AIDA = {"sheet": "fighters/aida_grassi.json"}
ZOIE = {"sheet": "fighters/zoie_ross.json"}
PARTY = (AIDA, ZOIE)
DOOR = [8, 3]  # the tavern's entry on the town map
BAR_EXIT = (11, 15)
BEHIND_THE_COUNTER = (11, 2)
BARMAN_GREETING = {
    "text": "What'll it be?",
    "choices": [{"text": "Just a beer", "then": "end"}, {"text": "Nothing, we're off", "then": "leave"}],
}
BOUNCER_GREETING = {
    "text": "Keep it civil in here.",
    "choices": [{"text": "Make me", "then": "fight"}, {"text": "Sure thing", "then": "end"}],
}
TAVERN = {
    "name": "Tavern",
    "briefing": "A quiet tavern on the square.",
    "map": "bar.json",
    "fighters": [
        {
            "id": "barman",
            "sheet": "fighters/luz_avalos.json",
            "at": [12, 5],
            "side": "tavern",
            "attitude": "passive",
            "greeting": BARMAN_GREETING,
        },
        {
            "id": "bouncer",
            "sheet": "fighters/pete_rammer.json",
            "at": [10, 14],
            "side": "tavern",
            "attitude": "defensive",
            "greeting": BOUNCER_GREETING,
        },
    ],
    "objects": [{"name": "beer bottle", "at": [6, 7]}],
    "slots": [
        {"label": "First in", "side": "players", "zone": [2, 7, 4, 8]},
        {"label": "Second in", "side": "players", "zone": [2, 7, 4, 8]},
    ],
    "objectives": [{"type": "last_side", "side": "players"}, {"type": "last_side", "side": "tavern"}],
    "triggers": [{"zone": [1, 1, 11, 3], "text": "That's staff only."}],
}


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def world_data(**place: object) -> dict:
    """Ashford with the tavern (its place fields over `place`)."""
    data = json.loads((paths.DATA / "worlds" / "ashford.json").read_text(encoding="utf-8"))
    data["maps"][1]["entries"].append(
        {"id": "tavern_door", "name": "The Tavern", "zone": [*DOOR, *DOOR], "to": {"place": "tavern"}}
    )
    data["places"].append({"id": "tavern", "name": "The Tavern", "scenario": "tavern.json", "peace": True} | place)
    return data


def tavern_world(tmp_path, scenario: dict | None = None, **place: object) -> Path:
    """The world file (and the tavern's scenario beside it) in tmp_path/worlds."""
    write(tmp_path / "worlds" / "tavern.json", copy.deepcopy(TAVERN) if scenario is None else scenario)
    return write(tmp_path / "worlds" / "ashford.json", world_data(**place))


def chronicle(tmp_path, world: Path | None = None, folder: Path | None = None, picks=PARTY) -> W.Chronicle:
    """A chronicle of the tavern world (the party Aida and Zoie) in `folder` (default tmp_path/run)."""
    rec = W.load_world(world or tavern_world(tmp_path))
    where = folder or tmp_path / "run"
    return W.Chronicle.start(where, rec, [C.entry(p, paths.DATA) for p in picks], seed=1)


def at_the_tavern(tmp_path, folder: Path | None = None, world: Path | None = None) -> W.Chronicle:
    """The chronicle walked to the tavern's door (region 4,6 to town 1,8, then to 8,3)."""
    chron = chronicle(tmp_path, world, folder)
    for c in ((7, 6), (10, 4)):
        assert chron.do({"op": W.MOVE, "to": list(c)}) is None
    assert chron.do({"op": W.ENTER, "entry": "to_town"}) is None
    for c in ((4, 5), (8, 3)):
        assert chron.do({"op": W.MOVE, "to": list(c)}) is None, c
    return chron


def enter_tavern(chron: W.Chronicle) -> None:
    """The party walks into the tavern (the engine's enter, as the world screen writes it)."""
    fighters = chron.living()
    assert (
        chron.do({"op": W.ENTER, "entry": "tavern_door", "fighters": fighters, "peace": True, "name": "The Tavern"})
        is None
    )


# --------------------------------------------------------------------------- npcs-and-shops: the tavern's people

VINCE_DIALOGUE = {
    "start": "start",
    "nodes": [
        {
            "id": "start",
            "line": "What'll it be?",
            "choices": [
                {"text": "What's for sale?", "effects": [{"effect": "trade"}]},
                {
                    "text": "Seen anything odd?",
                    "needs": {"not_flags": ["heard_about_alley"]},
                    "effects": [
                        {"effect": "set_flag", "flag": "heard_about_alley"},
                        {"effect": "reveal_place", "place": "anchor"},
                    ],
                    "go": "rumor",
                },
                {"text": "Nothing."},
            ],
        },
        {
            "id": "rumor",
            "line": "Dogs. In the alley behind the Anchor. Off the chain.",
            "choices": [{"text": "Thanks."}],
        },
    ],
}
VINCE = {
    "id": "vince",
    "name": "Vince",
    "sheet": "fighters/luz_avalos.json",
    "pronoun": "he",
    "home": {"place": "tavern", "preset": "barman"},
    "attitude": "passive",
    "dialogue": VINCE_DIALOGUE,
    "shop": {
        "markup": 1.5,
        "discount": 0.5,
        "money": 40,
        "haggle_dc": 8,
        "stock": [{"object": "hip flask", "count": 3, "daily": True}, {"object": "painkillers", "count": 2}],
    },
}
DEZ = {
    "id": "dez",
    "name": "Dez",
    "sheet": "fighters/pete_rammer.json",
    "pronoun": "he",
    "home": {"place": "tavern", "preset": "bouncer"},
    "attitude": "defensive",
    "dialogue": {
        "start": "start",
        "nodes": [
            {
                "id": "start",
                "line": "Keep it civil in here.",
                "choices": [{"text": "Come with us.", "effects": [{"effect": "join"}]}, {"text": "Sure thing."}],
            }
        ],
    },
}


def npc_world(tmp_path, npcs=(VINCE, DEZ), scenario: dict | None = None) -> Path:
    """The tavern world with `npcs` (default Vince the barman and Dez the bouncer)."""
    write(tmp_path / "worlds" / "tavern.json", copy.deepcopy(TAVERN) if scenario is None else scenario)
    data = world_data()
    data["npcs"] = copy.deepcopy(list(npcs))
    return write(tmp_path / "worlds" / "ashford.json", data)


def at_the_npc_tavern(tmp_path, npcs=(VINCE, DEZ), folder: Path | None = None) -> W.Chronicle:
    """The chronicle of the tavern world with its people, walked to the tavern's door."""
    return at_the_tavern(tmp_path, folder=folder, world=npc_world(tmp_path, npcs))
