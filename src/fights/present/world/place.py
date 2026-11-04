"""A chronicle's place on the fight screen: what its fight reports to (`PlaceStep`).

A place's fight (and a peaceful place, and an encounter) is a campaign step's fight (`fights.present.campaign
.StepFight`) whose step is a `PlaceStep`: the chronicle, the place's fight folder and its fighters. Its outcome goes
into the chronicle (`record_place()`), a party fighter's control too.
"""

from __future__ import annotations

from dataclasses import dataclass

from fights.engine import world as W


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
