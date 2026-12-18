"""The fight folder the web replay tests and the UI benchmark share (no test here): Dogs in the Alley, four entries.

`dogs_fight(folder)` writes a fight folder from the fixture data: the scenario's three guard dogs against Aida Grassi
and Zoie Ross (the slots), its fight.settings as the fight screen writes it (nobody AI-played, so a resume starts no
worker), the turn order Zoie, Aida, then the dogs. The log's opening is that set-up fight, and the log holds exactly
four entries:

1. Zoie's turn begins (`turn`, begin);
2. Zoie moves two cells east (`act`, wait with a move);
3. Aida's turn begins;
4. Aida moves one cell east (`act`).

So entry 4 taken back moves one fighter back one cell, and a resume (the dogs' turn next) writes only its own turn.
"""

from __future__ import annotations

import json
from pathlib import Path

from fights.engine import fightfiles as FIGHTFILES
from fights.present.fight import setup as PF_SETUP
from fights.present.fight.screen import FightPresenter
from fights.present.fight.setup import FightSetup
from fights.engine import dice as D
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import session as S

ENTRIES = 4
SEED = 7


def _act_move(session: R.Session, who: dict, dx: int) -> None:
    here = R.position(who)
    session.act(R.Command(actor=R.fid(who), action="wait", to=(here[0] + dx, here[1])), D.Dice(SEED))


def dogs_fight(folder: Path) -> Path:
    """Write the fight folder (see the module's docstring) and return it."""
    folder = Path(folder)
    session = R.open_fight(folder)
    sc = R.load_scenario(PF_SETUP.find_scenario("Dogs in the Alley", R.SCENARIOS_PATH))
    grid = R.load_map(sc["map_path"])
    slots = [str(paths.FIGHTERS / "aida_grassi.json"), str(paths.FIGHTERS / "zoie_ross.json")]
    chars, sides, lethal, _auto, zones, env, map_path, _intro, refs = PF_SETUP.scenario_setup(
        session, sc, slots, folder, grid
    )
    fight = FightPresenter(
        FightSetup(
            chars=chars,
            env=env,
            seed=SEED,
            log_path=None,
            creature_dir=folder,
            sides=sides,
            lethal=lethal,
            auto=(),
            delay=0,
            map_path=map_path,
            zones=zones,
            tiles="dark",
            scenario=sc["path"],
            scenario_name=sc["name"],
            objectives=OB.defaults(sc),
            waves=sc["waves"],
            scenario_state={"refs": refs},
        )
    )
    (folder / FIGHTFILES.SETTINGS).write_text(json.dumps(fight.settings(), indent=2), encoding="utf-8")
    by_name = {c["name"]: c for c in session.chars}
    aida, zoie = by_name["Aida Grassi"], by_name["Zoie Ross"]
    dogs = [R.fid(c) for c in session.chars if c not in (aida, zoie)]
    session.turn(order=[R.fid(zoie), R.fid(aida), *dogs], at=0, no=0)
    # the opening: the set-up fight, so the log holds only the four entries below
    session.opening = S.state_record(session.state)
    session.entries = []
    session._rewrite_log()
    session.turn(at=0, no=1, begin=True)
    _act_move(session, zoie, 2)
    session.turn(at=1, no=2, begin=True)
    _act_move(session, aida, 1)
    assert len(session.entries) == ENTRIES, [e["op"] for e in session.entries]
    return folder
