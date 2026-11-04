"""A chronicle's place on the fight screen: what its fight reports to (`PlaceStep`).

A place's fight (and an encounter) is a `PlaceFight`, a campaign step's fight (`fights.present.campaign.StepFight`)
whose step is a `PlaceStep`: the chronicle, the place's fight folder and its fighters. Its outcome goes into the
chronicle (`record_place()`), a party fighter's control too; the save keys save the chronicle with the fight.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text

from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import world as W
from fights.present import keys as KY
from fights.present import saves as PS
from fights.present.campaign import StepFight
from fights.present.fight.screen import FightPresenter

if TYPE_CHECKING:
    from pathlib import Path


@dataclass
class PlaceStep:
    """What a place's fight reports to: the chronicle, the place's fight folder and its fighters (ids, slot order)."""

    chron: W.Chronicle
    folder: str
    names: list[str]
    recorded_text: str = "The place is recorded: it can't be taken back"
    first_side: str | None = None  # the side when the fight began (an encounter has no place to ask once recorded)

    def __post_init__(self) -> None:
        """The party's side kept from the place in progress."""
        cur = self.chron.state["current"]
        self.first_side = cur["side"] if cur is not None else None

    @property
    def side(self) -> str:
        """The party's side in the place's scenario."""
        cur = self.chron.state["current"]
        if cur is not None:
            return cur["side"]
        return self.first_side or self.chron.place()["side"]

    @property
    def title(self) -> str:
        """The world and the place."""
        cur = self.chron.state["current"] or {}
        return f"{self.chron.world['name']} · {cur.get('name', '')}"

    def name_of(self, fid: str) -> str:
        """The chronicle's name of fighter `fid`."""
        return self.chron.name_of(fid)

    def recorded(self) -> bool:
        """Its outcome is in the chronicle (it is no longer the place in progress)."""
        cur = self.chron.state["current"]
        return cur is None or cur["folder"] != self.folder

    def record_outcome(self, outcome: dict, statuses: dict[str, dict], fates: dict[str, str]) -> None:
        """The place's outcome in the chronicle, one `place_result` entry."""
        self.chron.record_place(outcome, statuses, fates)

    def set_control(self, fid: str, who: str) -> object:
        """A party fighter's control, saved in the chronicle."""
        return self.chron.set_control(fid, who)


class PlaceFight(PS.SaveKeys, StepFight):
    """The fight screen for a place of a world (an encounter too): a campaign step's fight whose Enter goes back to the
    map, its outcome recorded in the chronicle with what became of the place's people (npcs-and-shops).

    The save keys (SAVE_BINDINGS) save the chronicle with the fight as it stands, or end the screen to load one; their
    lines go to the fight's log.
    """  # noqa: D205  the summary is one sentence over two lines

    BINDINGS: ClassVar[list[KY.Binding]] = [
        *FightPresenter.BINDINGS,
        KY.Binding("enter", "campaign", "Back to the map", show=False, priority=True),
        *PS.SAVE_BINDINGS,
    ]
    OUTCOME_HINT = "Enter: back to the map."
    step: PlaceStep

    def record_step(self) -> None:
        """The place's outcome in the chronicle (once), with what became of the people of the place (npcs-and-shops)."""
        if self.step.recorded():
            return
        statuses = {n: R.st(self.party_fighter(n)) for n in self.step.names}
        fates = OB.preset_fates(self.sc, dict(self.session.state.fighters))
        chron = self.step.chron
        arc_step = (chron.state["current"] or {}).get("arc")  # an arc's step: the place's people aren't in it
        npcs = None if arc_step else chron.npc_facts(self.session.state, self.sc.refs, self.sc.fled, self.step.names)
        chron.record_place(self.sc.outcome, statuses, fates, npcs=npcs)

    # ------------------------------------------------------------------ saves (SaveKeys)
    def save_folder(self) -> Path:
        """The chronicle's folder (the place's step reports to it)."""
        return self.step.chron.folder

    def save_world(self) -> dict | None:
        """The chronicle's world."""
        return self.step.chron.world

    def save_say(self, text: str) -> None:
        """A line in the fight's log pane (not its log file: saving writes nothing to the story)."""
        self.part("log").write(Text(text, style="bold yellow"))

    def before_save(self) -> None:
        """The fight's settings (its round, its turn) written first, so the save holds the fight as it is."""
        self.save_settings()

    def load_save(self, sid: str) -> None:
        """Load the save `sid`: the fight closed, the screen ends with (LOAD, sid) and the loop loads it."""
        self.close()
        super().load_save(sid)

    def key_rows(self) -> list[tuple[str, list[tuple[str, str]]]]:
        """The keys screen's groups, with the save keys after General."""
        return PS.with_saves(super().key_rows())
