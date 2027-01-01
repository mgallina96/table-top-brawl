"""Scenarios of the spec fighter-faces ("Wounds by what caused them"): what a face shows, worked out from the status."""

from __future__ import annotations

from fights.engine import rips as RIPS
from fights.engine import soil as SOIL
from fights.engine.wounds import wounds_of

TOP = 20  # the fighters' max HP here


def hit(status: dict, kind: str, hp: int) -> None:
    """Take `hp` of that damage as the rules write it: on the soil and among the rips."""
    SOIL.soil(status, [(kind, hp)])
    RIPS.rip(status, [(kind, hp)], "zoe")


def shares(status: dict) -> dict[str, float]:
    """The wounds as a card carries them."""
    return SOIL.shares(wounds_of(status), status.get("max_hp"))


def test_fists_and_a_knife():
    """Scenario "Fists and a knife"; nothing is written in the status."""
    status = {"max_hp": TOP}
    hit(status, "blunt", 4)
    hit(status, "slashing", 6)
    before = repr(status)
    assert shares(status) == {"blunt": 0.2, "slashing": 0.3}
    assert repr(status) == before


def test_healed_the_oldest_first():
    """Scenario "Healed, the oldest first": 4 HP back take the older bruise off, and the cut stays."""
    status = {"max_hp": TOP}
    hit(status, "blunt", 4)
    hit(status, "slashing", 6)
    SOIL.clean(status, 4, "zoe")
    assert shares(status) == {"slashing": 0.3}


def test_bleeding():
    """Scenario "Bleeding": the blood past the one hit's HP is that hit's."""
    status = {"max_hp": TOP, "soil": {"blood": 8}, "rips": [{"kind": "slashing", "hp": 6, "seed": 1}]}
    assert shares(status) == {"slashing": 0.4}


def test_bleeding_shared_in_proportion():
    """Blood no hit explains goes to each kind by what its hits were given; fire's and acid's rips take none."""
    rips = [{"kind": k, "hp": hp, "seed": 1} for k, hp in (("piercing", 2), ("fire", 5), ("slashing", 6), ("acid", 3))]
    status = {"max_hp": TOP, "soil": {"blood": 12, "acid": 3, "burnt": 5}, "rips": rips}
    assert shares(status) == {"acid": 0.15, "burnt": 0.25, "piercing": 0.15, "slashing": 0.45}


def test_blood_with_no_hit_known():
    """Scenario "Blood with no hit known": an older save's is blunt."""
    assert shares({"max_hp": TOP, "soil": {"blood": 5}}) == {"blunt": 0.25}


def test_a_last_great_blow():
    """Scenario "A last great blow": at the cap every hit counts, each look up to the max HP."""
    status = {"max_hp": TOP}
    hit(status, "slashing", 8)
    hit(status, "blunt", 30)
    assert shares(status) == {"blunt": 1.0, "slashing": 0.4}


def test_between_matches():
    """Scenario "Between matches": rips and no soil: nothing to show."""
    assert shares({"max_hp": TOP, "rips": [{"kind": "slashing", "hp": 6, "seed": 1}]}) == {}


def test_no_max_hp():
    """A status with no max HP has no shares."""
    assert shares({"soil": {"blood": 5}}) == {}
