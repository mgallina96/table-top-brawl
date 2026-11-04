"""The world's loop as one logic both front ends ask: the world screen, the place it hands over, the world screen again.

`WorldFlow` is a `Program` that goes on (`first()`, then `next(value)` after each screen, as the campaign's flow):
for a new world the party picker first (Esc: nothing started), then the chronicle started from its picks; then
`screen()`, what the chronicle holds now: an encounter's fight (begun, or opened from its folder), the place in
progress (resumed from its fight folder; one never begun is taken back), else the world screen with the notice a
load left. What a screen ends with decides the next: the world screen's slot-screen picks or ("peace",) enter the
place (`enter_command()`) and open its fight, ("encounter",) and (LOADED,) look again, (LOAD, id) rewinds the
chronicle to that save (`load_save()`) and opens what it holds, a place's CAMPAIGN goes back to the world screen;
anything else (ctrl+q, None) ends the run. Textual's `play()` runs one app per screen of it
(`presenter_host.run_flow()`), the web's play loop the screens in one tab. `--dm` is `DMProgram` (screen.py).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from fights.engine import arcs as AR
from fights.engine import dm as DM
from fights.engine import saves as SV
from fights.engine import tournament as T
from fights.engine import world as W
from fights.present import campaign as PC
from fights.present import keys as KY
from fights.present.presenter import Presenter, Program
from fights.present.saves import LOADED, load_command
from fights.present.world.peace import PeaceFight
from fights.present.world.place import PlaceFight, PlaceStep
from fights.present.world.screen import WorldScreen
from fights.present.world.text import TITLE

if TYPE_CHECKING:
    import argparse


def place_fight(chron: W.Chronicle, args: argparse.Namespace) -> PlaceFight:
    """The place in progress set up as a scenario fight in its own folder (a peaceful place: in peace, or a grudge)."""
    m = chron.open_place()
    place = chron.place()
    cur = chron.state["current"]
    briefing = place.get("briefing")
    if cur.get("arc"):  # an arc's step: its story's name and its own briefing
        arc = AR.arc_of(chron.world, cur["arc"]) or {}
        briefing = (AR.step_of(arc, cur["step"]) or {}).get("briefing")
        place = place | {"name": f"{place['name']} ({arc.get('name', cur['arc'])})"}
    head = [f"{chron.world['name']}: {place['name']}"] + ([briefing] if briefing else [])
    step = PlaceStep(chron, cur["folder"], m["names"])
    if not m.get("peace"):
        return PlaceFight(PC.fight_setup(m, head, args), step=step)
    state = {"peace": True} if m["grudge"] is None else None
    fight = PeaceFight(PC.fight_setup(m, head, args, scenario_state=state), step=step)
    fight.grudge = m["grudge"]  # someone remembers the party: the visit starts in a fight (its `brawl` at the start)
    return fight


def resumed_place_fight(chron: W.Chronicle, args: argparse.Namespace) -> PlaceFight:
    """The place in progress going on from its fight folder (a peaceful place in whichever state it was)."""
    cur = chron.state["current"]
    step = PlaceStep(chron, cur["folder"], list(cur["fighters"]))
    cls = PeaceFight if cur.get("peace") else PlaceFight
    return cls(PC.resumed_setup(chron.place_folder(), step.names, chron.control, args), step=step)


def encounter_fight(chron: W.Chronicle, args: argparse.Namespace) -> PlaceFight:
    """The encounter in progress as a scenario fight in its own folder, the party on its rolled cells."""
    m = chron.open_encounter()
    cur = chron.state["current"]
    if cur.get("spawned"):  # the DM's: out of nowhere
        words = DM.WORDS["spawn"]
    elif cur.get("group"):  # a roaming group met: the words of how
        met = next((e["met"] for e in reversed(chron.entries) if e.get("met")), {"name": cur.get("met")})
        words = W.met_words(met)
    elif (chron.state.get("pending") or {}).get("kind") == "sleep":
        words = W.TOLD["ambushed"]
    else:
        words = W.TOLD["encountered"]
    head = [f"{chron.world['name']}: {cur['name']}", words]
    return PlaceFight(PC.fight_setup(m, head, args), step=PlaceStep(chron, cur["folder"], m["names"]))


def unfinished(chron: W.Chronicle) -> bool:
    """A place in progress whose fight folder holds a fight to go on with (one never begun is taken back)."""
    if chron.state["current"] is None:
        return False
    if chron.place_begun():
        return True
    chron.undo()
    return False


def load_save(chron: W.Chronicle, sid: str) -> tuple[W.Chronicle, str]:
    """The chronicle rewound to the save `sid` and reopened from disk, with the screen's line ("Loaded: day 5, ...")."""
    try:
        meta = SV.load(chron.folder, sid, world=chron.world)
    except ValueError as e:
        return chron, str(e)
    return W.Chronicle.load(chron.folder, chron.world), SV.loaded_words(meta)


def enter_command(chron: W.Chronicle, entry: str, picked: tuple) -> dict:
    """The `enter` of a place: the slot screen's picks, or for a peaceful place the whole living party."""
    if picked == ("peace",):
        found = chron.sheets_found()
        place = chron.world["places"][chron.world["entries"][entry][1]["to"]["place"]]
        if not chron.fight_at(place["id"])["peace"]:  # an arc's step pending there now: everyone, in a fight
            return {"op": W.ENTER, "entry": entry, "fighters": [n for n in chron.living() if found.get(n)]}
        fighters = [n for n in chron.living() if found.get(n)]
        return {"op": W.ENTER, "entry": entry, "fighters": fighters, "peace": True, "name": place["name"]}
    by_sheet = {str(Path(chron.sheet_for(n)).resolve()): n for n in chron.living()}
    fighters = [by_sheet[str(Path(p).resolve())] for p in picked[1] if p]
    return {"op": W.ENTER, "entry": entry, "fighters": fighters}


def chronicle_folder(logs: str | Path) -> Path:
    """A new chronicle's folder under `logs`: `<date>_<time>_chronicle`."""
    return Path(logs) / f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}_chronicle"


def set_auto(p: argparse.ArgumentParser | None, chron: W.Chronicle, names: list[str]) -> None:
    """--auto NAME: each party fighter named goes to the AI (a name that isn't one: an error)."""
    for name in names or ():
        if (fid := chron.find(name)) is None:
            msg = f"--auto {name!r}: not the name of a party fighter"
            if p is not None:
                p.error(msg)
            raise SystemExit(msg)
        chron.set_control(fid, T.AI)


def world_record(p: argparse.ArgumentParser, args: argparse.Namespace) -> dict:
    """--world: the file found and loaded (the errors are `p.error()`'s)."""
    path = W.find_world(args.world, args.worlds)
    if path is None:
        p.error(f"--world {args.world!r}: no such file, nor a world of that name in {args.worlds}")
    try:
        return W.load_world(path, maps=args.maps, scenarios=args.scenarios)
    except SystemExit as e:
        p.error(f"--world: {e}")
    raise AssertionError  # p.error() never returns


def is_world(args: argparse.Namespace) -> bool:
    """`args` name a world (`--world`) or resume a chronicle's folder."""
    return bool(getattr(args, "world", None)) or bool(
        getattr(args, "resume", None) and (Path(args.resume) / W.STATE_FILE).is_file()
    )


def world_flow_for(
    p: argparse.ArgumentParser, args: argparse.Namespace, *, later: argparse.ArgumentParser | None = None
) -> WorldFlow | None:
    """The flow of the world `args` name (its party picked first) or the chronicle they resume; None: neither.

    The errors are `p.error()`'s; a new chronicle's `--auto` names are checked after its party picker (`later`'s).
    """
    if getattr(args, "world", None):
        return WorldFlow(None, args, p=later, world=world_record(p, args))
    if is_world(args):
        try:
            chron = W.Chronicle.load(args.resume)
        except SystemExit as e:
            p.error(f"--resume: {e}")
        set_auto(p, chron, args.auto)
        return WorldFlow(chron, args)
    return None


class WorldFlow(Program):
    """The run of a world: (a new one's party picker,) the world screen, the place it hands over, the screen again.

    See the module's docstring. The party picker has the app-level ctrl+q and `?` ("Party picker"); the other screens
    have their own.
    """

    TITLE = TITLE
    BINDINGS: ClassVar[tuple[KY.Binding, ...]] = ()

    def __init__(
        self,
        chron: W.Chronicle | None,
        args: argparse.Namespace,
        *,
        p: argparse.ArgumentParser | None = None,
        world: dict | None = None,
        notice: str = "",
    ) -> None:
        """The run of `chron` (None: a new chronicle of `world`, its party picked first) with the fight options."""
        self.chron, self.args, self.p, self.world, self.notice = chron, args, p, world, notice
        self.current: Presenter | None = None

    def show(self, presenter: Presenter | None) -> Presenter | None:
        """`presenter` is the screen now; the party picker has the app-level keys, the others their own."""
        self.current = presenter
        party = isinstance(presenter, PC.Party)
        self.BINDINGS = Program.BINDINGS if party else ()
        self.HELP_GROUP = PC.PartyPicker.HELP_GROUP if party else None
        return presenter

    def first(self) -> Presenter:
        """The party picker (a new world), else what the chronicle holds now (screen())."""
        if self.chron is None:
            world = self.world or {}
            return self.show(PC.Party(world, PC.candidates(world, self.args.fighters)))  # type: ignore[return-value]
        return self.show(self.screen())  # type: ignore[return-value]

    def screen(self) -> Presenter | None:
        """An encounter's fight, the place in progress, the world screen (with the notice), or None: nothing to open."""
        chron, args = self.chron, self.args
        assert chron is not None  # noqa: S101  started by now
        if chron.is_encounter():  # a sleep's or a long turn's fight: never taken back, opened or gone on with
            fight = resumed_place_fight(chron, args) if chron.place_begun() else encounter_fight(chron, args)
        elif unfinished(chron):
            fight = resumed_place_fight(chron, args)
        elif chron.state["current"] is not None:  # an enter that can't be taken back with no fight: the end
            return None
        else:
            screen = WorldScreen(chron, tiles=args.tiles, notice=self.notice)
            self.notice = ""
            return screen
        if self.notice:
            fight.pending_log.append(self.notice)
            self.notice = ""
        return fight

    def next(self, value: object) -> Presenter | None:  # noqa: PLR0911  one return per screen and its answers
        """What follows the screen that ended with `value` (see the module's docstring)."""
        cur = self.current
        if isinstance(cur, PC.Party):
            if not value:
                return self.show(None)
            try:
                self.chron = W.Chronicle.start(
                    chronicle_folder(self.args.logs),
                    cur.record,
                    value,
                    seed=self.args.seed,  # type: ignore[arg-type]
                )
                set_auto(self.p, self.chron, self.args.auto)
            except SystemExit:
                if self.p is not None:
                    raise
                return self.show(None)
            return self.show(self.screen())
        chron = self.chron
        assert chron is not None  # noqa: S101  started by now
        if (sid := load_command(value)) is not None:
            self.chron, self.notice = load_save(chron, sid)
            return self.show(self.screen())
        if isinstance(cur, WorldScreen):
            if cur.encounter or value == (LOADED,):
                return self.show(self.screen())
            if not value or cur.entering is None:
                return self.show(None)
            if chron.do(enter_command(chron, cur.entering, value)) is not None:  # type: ignore[arg-type]
                return self.show(self.screen())
            return self.show(place_fight(chron, self.args))
        if value != PC.CAMPAIGN:
            return self.show(None)
        return self.show(self.screen())
