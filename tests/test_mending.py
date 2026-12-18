"""Mending wounds, action charges and the unlimited-healing warning (the `rest-and-risk` change).

Scenarios of action-resolution ("Mending wounds", "Action charges"), objects ("Mending supplies") and data-validation
("Unlimited healing is warned about"). The fighters are the test's own sheets (make_char), the dice scripted by name.
"""

from __future__ import annotations

import copy
import json

from conftest import ScriptedDice, common, put
from fights.present.fight import turn as PF_TURN
from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import events as EV
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import tournament as T

MEND = {
    "id": "tend",
    "name": "tend",
    "category": "recovery",
    "target": "opponent",
    "range": ["striking", "clinch"],
    "cost": 0,
    "on_hit": [{"step": "mend"}],
}
KIT = {"name": "first aid kit", "tags": ["light", "consumable"], "uses": 3, "use": {"mend": 1, "remove": ["bleeding"]}}


def play(a, action, b=None, dice=None, **kw):
    """`a` plays `action` (on `b`); the outcome (the command must be legal)."""
    cmd = R.Command(actor=a, action=action, target=b, others=(), **kw)
    assert R.why_not(a.session.state, cmd) is None
    return a.session.resolve(cmd, dice or ScriptedDice())


def refusal(a, action, b=None, **kw):
    """Why `a` can't play `action` (on `b`)."""
    return R.why_not(a.session.state, R.Command(actor=a, action=action, target=b, others=(), **kw))


def wounded(c, n):
    """`c` carries `n` knockdowns and `wounded`."""
    put(c, knockdowns=n, conditions={"wounded": None} if n else {})


# =========================================================================== mending wounds


def test_one_wound_tended(pair):
    a, b = pair
    wounded(b, 2)
    out = play(a, MEND, b)
    s = R.st(b)
    assert s["knockdowns"] == 1 and "wounded" in s["conditions"] and s["mended"]
    assert [(e.wounds, e.left) for e in out.of(EV.Mended)] == [(1, 1)]


def test_the_last_wound(pair):
    a, b = pair
    wounded(b, 1)
    play(a, MEND, b)
    assert R.st(b)["knockdowns"] == 0 and "wounded" not in R.st(b)["conditions"]


def test_not_twice_a_day(pair):
    a, b = pair
    wounded(b, 2)
    play(a, MEND, b)
    assert refusal(a, MEND, b) == "already patched up today"


def test_a_clumsy_hand(make_char, _fight):
    a = make_char("A", stats={"STR": 5, "AGI": 5, "END": 5, "TEC": 5, "WIT": 4, "NRV": 5})
    b = make_char("B")
    _fight.set_range(a, b, "striking")
    wounded(b, 2)
    clumsy = copy.deepcopy(MEND)
    clumsy["on_hit"] = [{"step": "mend", "check": {"stat": "WIT", "dc": 9}}]
    out = play(a, clumsy, b, ScriptedDice({"mend_check": 3}))
    assert R.st(b)["knockdowns"] == 2 and not R.st(b).get("mended")
    assert [e.passed for e in out.of(EV.Checked)] == [False] and not out.of(EV.Mended)


def test_nothing_to_tend(pair):
    a, b = pair
    assert refusal(a, MEND, b) == "no wounds to tend"


def test_a_sleep_clears_mended_and_a_fight_keeps_it(pair):
    from fights.engine import rest as RS
    from fights.engine import world as W

    a, b = pair
    wounded(b, 2)
    play(a, MEND, b)
    assert W.settle(R.st(b))["mended"]  # a fight's end keeps it
    assert "mended" not in RS.slept(R.st(b))


# =========================================================================== mending supplies


def test_a_first_aid_kit(pair):
    a, b = pair
    put(a, holding=copy.deepcopy(KIT))
    put(b, knockdowns=1, conditions={"wounded": None, "bleeding": [3]})
    play(a, common("use_item_on"), b)
    s = R.st(b)
    assert s["knockdowns"] == 0 and "wounded" not in s["conditions"] and "bleeding" not in s["conditions"]
    assert s["mended"] and R.st(a)["holding"]["uses"] == 2


def test_patched_up_by_hand(make_char, _fight):
    a = make_char("A", stats={"STR": 5, "AGI": 5, "END": 5, "TEC": 5, "WIT": 6, "NRV": 5})
    b = make_char("B")
    _fight.set_range(a, b, "striking")
    wounded(b, 2)
    play(a, common("patch_up"), b, ScriptedDice({"mend_check": 4}))
    assert R.st(b)["knockdowns"] == 1 and R.st(b)["mended"]


def test_nothing_a_kit_can_do(pair):
    a, b = pair
    put(a, holding=copy.deepcopy(KIT))
    assert refusal(a, common("use_item_on"), b) == "nothing the first aid kit can do for them"
    put(b, knockdowns=1, conditions={"wounded": None}, mended=True)
    assert refusal(a, common("use_item_on"), b) == "nothing the first aid kit can do for them"
    assert R.st(a)["holding"]["uses"] == 3


def test_the_common_kit_and_patch_up():
    kit = next(o for o in R.common_objects() if o["name"] == "first aid kit")
    assert kit["uses"] == 3 and kit["use"] == {"mend": 1, "remove": ["bleeding"]}
    p = common("patch_up")
    assert p["category"] == "recovery" and p["cost"] == 2 and "roll" not in p
    assert p["on_hit"] == [{"step": "mend", "check": {"stat": "WIT", "dc": 8}}]


# =========================================================================== action charges


def aria() -> dict:
    data = json.loads((paths.DATA / "fighters" / "aria_calder.json").read_text(encoding="utf-8"))
    return next(a for a in data["actions"] if a["id"] == "field_dressing")


def test_twice_a_day(make_char, _fight):
    dressing = aria() | {"charges": 2}
    a = make_char("A", actions=[dressing], stats={"STR": 5, "AGI": 5, "END": 5, "TEC": 5, "WIT": 6, "NRV": 5})
    b = make_char("B")
    _fight.set_range(a, b, "striking")
    put(b, hp=5)
    for _ in range(2):
        put(a, stamina=10)
        play(a, "field_dressing", b, ScriptedDice({"heal": 1}))
    put(a, stamina=10)
    assert refusal(a, "field_dressing", b) == "no charges left until a sleep"
    assert R.charges_left(a, dressing) == 0

    assert "0/2" in PF_TURN.charges_text(a, dressing)


def test_spent_on_a_miss(pair):
    a, b = pair
    once = {
        "id": "once",
        "name": "once",
        "category": "strike",
        "target": "opponent",
        "range": ["striking", "clinch"],
        "cost": 0,
        "charges": 1,
        "roll": {"attack": "STR", "defense": "AGI"},
        "on_hit": [{"step": "damage", "dice": "1d4"}],
    }
    out = play(a, once, b, ScriptedDice({"attack": 1, "defense": 10}))
    assert out.result == "miss"
    assert R.st(a)["charges_used"] == {"once": 1}
    assert refusal(a, once, b) == "no charges left until a sleep"


def test_a_new_fight(make_char, tmp_path):
    a = make_char("A", actions=[aria() | {"charges": 2}])
    put(a, charges_used={"field_dressing": 2})
    assert R.charges_left(a, aria() | {"charges": 2}) == 0
    fresh = R.fresh_status(R.load(str(tmp_path / "A.json")))
    assert "charges_used" not in fresh


def test_between_campaign_steps():
    s = {
        "hp": 10,
        "max_hp": 20,
        "stamina": 3,
        "max_stamina": 10,
        "conditions": {},
        "knockdowns": 0,
        "charges_used": {"field_dressing": 1},
        "holding": None,
    }
    assert "charges_used" not in C.carry(s) and "charges_used" not in T.recover(s)


# =========================================================================== unlimited healing


def test_arias_dressing():
    _, warnings = B.lint(aria(), scope="sheet")
    assert "field_dressing: heals without limit: give it charges" in warnings
    _, warnings = B.lint(aria() | {"charges": 2}, scope="sheet")
    assert not any("without limit" in w for w in warnings)


def test_help_is_limited_already():
    _, warnings = B.lint(common("help"))
    assert not any("without limit" in w for w in warnings)


def test_charges_below_one_are_refused():
    errors, _ = B.lint(aria() | {"charges": 0}, scope="sheet")
    assert any("charges" in e for e in errors)
