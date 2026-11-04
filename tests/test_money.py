"""Money, stacks, containers and locks (the money-and-loot change), without Textual.

Scenarios of the money spec ("Dollars in the city", "Inherited", "None anywhere", "On screen", "In words", "The
party's money"), objects ("Two piles become one", "Not stackable", "Stashed into a purse", "Only what fits", "A
till", "Not to be carried off", "Forced open", "It holds", "Someone else tries", "Emptying the till", "Locked", "Stash
the bat", "The AI leaves the till alone"), inventory ("Light money", "A purse in two pockets", "Down, not dead"),
settings ("A half currency"), peace-mode ("The till behind the bar", "The till stays empty") and chronicles ("Robbing
the till"). The screens' scenarios are in tests/test_money_screens.py.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest

from conftest import ScriptedDice, common, put, status
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import paths
from fights.engine import peace as PC
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import settings as SET
from fights.engine import world as W
from tavern import TAVERN, at_the_tavern, enter_tavern, tavern_world

TREE = Path(__file__).resolve().parent / "fixtures" / "settings"
MONEY = {"name": "money", "tags": ["light", "stackable", "money"], "weight": 1, "bundle": 100}
BOLTS = {"name": "bolts", "tags": ["light", "stackable"], "weight": 1, "bundle": 10}
BAT = {"name": "baseball bat", "tags": ["swingable", "throwable"], "requires": {"STR": 4}}
TILL = {"name": "till", "tags": ["bulky", "container"], "contents": [], "lock": {"stat": "TEC|STR", "dc": 7}}
LOCKER = {"name": "locker", "tags": ["bulky", "container"], "contents": [], "lock": {"stat": "TEC|STR", "dc": 9}}
DOLLARS = {"one": "dollar", "many": "dollars"}
COINS = {"one": "coin", "many": "coins"}


def money(n: int) -> dict:
    return R.with_count(MONEY, n)


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def set_currency(root: Path, setting: str, currency: dict | None) -> None:
    path = root / "settings" / setting / "setting.json"
    data = {k: v for k, v in read(path).items() if k != "currency"}
    write(path, data | ({"currency": currency} if currency else {}))


@pytest.fixture
def tree(tmp_path, monkeypatch) -> Path:
    """A copy of the settings fixture (base, child extending it) as the data root."""
    root = tmp_path / "data"
    shutil.copytree(TREE, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    return root


@pytest.fixture
def city(tree) -> SET.Setting:
    """The fixture tree with base in coins and child (the city) in dollars, child active."""
    set_currency(tree, "base", COINS)
    set_currency(tree, "child", DOLLARS)
    setting = SET.choose("child")
    SET.activate(setting)
    return setting


def act(c, aid, *, dice=None, **kw):
    """`c` uses the common action `aid` (legal: asserted), through the session."""
    cmd = R.Command(actor=c, action=common(aid), others=(), **kw)
    assert R.why_not(c.session.state, cmd) is None, R.why_not(c.session.state, cmd)
    return c.session.resolve(cmd, dice or ScriptedDice())


def refused(c, aid, **kw) -> str | None:
    return R.why_not(c.session.state, R.Command(actor=c, action=common(aid), others=(), **kw))


def placed(make_char, name="A", cell=(4, 4), **kw):
    c = make_char(name, **kw)
    R.place_scene(c, cell, [c])
    return c


def lay(fight, *objs) -> None:
    fight.state = fight.state.replace(ground=tuple(copy.deepcopy(o) for o in objs))


# =========================================================================== the currency


def test_dollars_in_the_city(tree):
    set_currency(tree, "base", COINS)
    set_currency(tree, "child", DOLLARS)
    known = SET.read_settings()
    assert SET.currency_of(known["child"], known) == ("dollar", "dollars")
    assert SET.currency_of(known["base"], known) == ("coin", "coins")


def test_inherited(tree):
    set_currency(tree, "base", COINS)
    set_currency(tree, "child", DOLLARS)
    write(tree / "settings" / "harbor" / "setting.json", {"name": "Harbor", "extends": "child"})
    known = SET.read_settings()
    assert SET.currency_of(known["harbor"], known) == ("dollar", "dollars")


def test_none_anywhere():
    assert not SET.is_tree()
    assert SET.currency() == ("coin", "coins")


def test_a_half_currency(tree):
    path = tree / "settings" / "child" / "setting.json"
    write(path, read(path) | {"currency": {"one": "crown"}})
    with pytest.raises(SystemExit) as e:
        SET.read_settings()
    assert str(path) in str(e.value) and "currency" in str(e.value)
    errors, _ = SET.problems()
    assert any("currency" in x for x in errors)


# =========================================================================== stacks


def test_light_money():
    assert [R.weight(money(n)) for n in (1, 100, 101)] == [1, 1, 2]


def test_not_stackable():
    assert S.check_object({"name": "brick", "tags": [], "count": 3}) == "count needs the tag stackable"
    assert S.check_object({"name": "brick", "tags": [], "bundle": 3}) == "bundle needs the tag stackable"


def test_the_same_stack():
    assert R.same_stack(money(3), dict(money(40), at=[1, 1]))
    assert not R.same_stack(money(3), BOLTS) and not R.same_stack(BAT, BAT)


def test_a_purse_in_two_pockets(make_char):
    a = make_char("A", starting_status=status(pack=[money(20), money(20)]))
    assert R.pack_of(a) == [money(40)]


def test_two_piles_become_one(pair):
    a, b = pair
    put(a, pack=[money(30)], hp=1, max_hp=4)
    cell = R.position(a)
    a.session.state = a.session.state.replace(ground=(dict(money(12), at=list(cell)),))
    b.session.resolve(
        R.Command(actor=b, action=common("haymaker"), target=a, others=()),
        ScriptedDice({"attack": 9, "defense": 5, "damage": 5}, otherwise=1, spare=True),
    )
    assert R.dead(a)
    on_cell = [o for o in b.session.state.ground if tuple(o["at"]) == tuple(cell)]
    assert on_cell == [dict(money(42), at=list(cell))]


def test_down_not_dead(pair):
    a, b = pair
    put(a, pack=[money(15)], hp=2)
    b.session.resolve(
        R.Command(actor=b, action=common("haymaker"), target=a, others=()),
        ScriptedDice({"attack": 9, "defense": 5, "damage": 4}, otherwise=1, spare=True),
    )
    assert R.st(a)["hp"] <= 0 and not R.dead(a)
    assert R.pack_of(a) == [money(15)] and not any(R.is_money(o) for o in b.session.state.ground)


def test_stashed_into_a_purse(make_char, fight):
    a = placed(make_char)
    put(a, pack=[money(10)])
    lay(fight, dict(money(5), at=[4, 4]))
    out = act(a, "stash", object=0)
    assert R.pack_of(a) == [money(15)] and fight.state.ground == ()
    assert out.has(EV.ItemStowed, who="A", item="money", source="ground", count=5, money=True)


def test_only_what_fits(make_char, fight):
    a = placed(make_char, stats={"STR": 4})  # capacity 10
    put(a, pack=[{"name": "big bag", "tags": [], "weight": 8}])
    lay(fight, dict(R.with_count(BOLTS, 50), at=[4, 4]))
    assert R.weight(R.with_count(BOLTS, 50)) == 5
    out = act(a, "stash", object=0)
    assert R.pack_of(a)[1] == R.with_count(BOLTS, 20)
    assert [(o["name"], R.count_of(o)) for o in fight.state.ground] == [("bolts", 30)]
    assert out.has(EV.ItemStowed, item="bolts", count=20)


def test_a_stack_into_the_hand_is_all_of_it(make_char, fight):
    a = placed(make_char, stats={"STR": 1})
    lay(fight, dict(money(500), at=[4, 4]))
    out = act(a, "pick_up", object=0)
    assert R.st(a)["holding"] == money(500) and fight.state.ground == ()
    assert out.has(EV.PickedUp, who="A", item="money", count=500, money=True)


def test_an_undo_brings_the_stack_back(make_char, fight):
    a = placed(make_char, stats={"STR": 4})
    put(a, pack=[{"name": "big bag", "tags": [], "weight": 8}])
    fight.set_status(a, copy.deepcopy(R.st(a)))
    fight.set_ground([dict(R.with_count(BOLTS, 50), at=[4, 4])])
    fight.act(R.Command(actor=a, action=common("stash"), others=(), object=0), ScriptedDice())
    fight.undo()
    assert [R.count_of(o) for o in fight.state.ground] == [50] and len(R.pack_of(a)) == 1


# =========================================================================== containers and locks


def test_a_till():
    till = {"name": "till", "tags": ["bulky", "container"], "contents": [money(80)]}
    assert S.check_object(till) is None
    assert S.check_object({"name": "box", "tags": ["container"]})  # the tag needs contents
    assert S.check_object({"name": "box", "tags": [], "contents": []})  # contents need the tag
    assert S.check_object({**till, "tags": ["container", "breakable"]}) == "a container is never breakable"


def test_not_to_be_carried_off(make_char, fight):
    a = placed(make_char)
    lay(fight, dict(TILL, at=[4, 5]))
    assert refused(a, "pick_up", object=0) == "the till stays where it is"
    assert refused(a, "stash", object=0) == "the till stays where it is"


def test_forced_open(make_char, fight):
    a = placed(make_char, stats={"TEC": 5, "STR": 7})
    lay(fight, dict(LOCKER, at=[4, 5]))
    out = act(a, "unlock", object=0, dice=ScriptedDice({"lock_check": 3}))
    assert "lock" not in fight.state.ground[0] and out.has(EV.Unlocked, who="A", container="locker")


def test_it_holds(make_char, fight):
    a = placed(make_char, stats={"TEC": 5, "STR": 4})
    lay(fight, dict(LOCKER, at=[4, 5]))
    out = act(a, "unlock", object=0, dice=ScriptedDice({"lock_check": 2}))
    locker = fight.state.ground[0]
    assert locker["lock"] == LOCKER["lock"] and locker["tried"] == ["A"] and out.has(EV.LockHeld, who="A")
    assert refused(a, "unlock", object=0) == "A can't open this lock"


def test_someone_else_tries(make_char, fight):
    a = placed(make_char, stats={"TEC": 5, "STR": 4})
    b = placed(make_char, "B", (5, 5), stats={"STR": 8})
    lay(fight, dict(LOCKER, at=[4, 5]))
    act(a, "unlock", object=0, dice=ScriptedDice({"lock_check": 2}))
    act(b, "unlock", object=0, dice=ScriptedDice({"lock_check": 1}))
    assert "lock" not in fight.state.ground[0]


def test_an_open_lock_isnt_tried(make_char, fight):
    a = placed(make_char)
    lay(fight, dict({k: v for k, v in TILL.items() if k != "lock"}, at=[4, 5]))
    assert refused(a, "unlock", object=0) == "the till isn't locked"


def test_emptying_the_till(make_char, fight):
    a = placed(make_char)
    lay(fight, {"name": "till", "tags": ["bulky", "container"], "contents": [money(80)], "at": [4, 5]})
    out = act(a, "loot", object=0, content=0)
    assert R.pack_of(a) == [money(80)] and fight.state.ground[0]["contents"] == []
    assert out.has(EV.Looted, who="A", container="till", item="money", count=80, money=True)


def test_locked(make_char, fight):
    a = placed(make_char)
    lay(fight, dict(LOCKER, contents=[money(5)], at=[4, 5]))
    assert refused(a, "loot", object=0, content=0) == "the locker is locked"
    open_one = {k: v for k, v in LOCKER.items() if k != "lock"}
    lay(fight, dict(open_one, contents=[money(5)], at=[4, 5]))
    assert refused(a, "loot", object=0, content=3) == "no such thing in the locker"
    assert refused(a, "loot", object=0) == "needs --content"


def test_stash_the_bat(make_char, fight):
    a = placed(make_char, stats={"STR": 6})
    put(a, holding=copy.deepcopy(BAT))
    lay(fight, dict({k: v for k, v in LOCKER.items() if k != "lock"}, contents=[money(3)], at=[4, 5]))
    out = act(a, "put_in", object=0)
    assert R.st(a)["holding"] is None and fight.state.ground[0]["contents"][-1] == BAT
    assert out.has(EV.PutIn, who="A", container="locker", item="baseball bat")


def test_out_of_reach(make_char, fight):
    a = placed(make_char)
    lay(fight, dict(TILL, at=[8, 8]))
    assert refused(a, "unlock", object=0) == "till is out of reach"


def test_the_ai_leaves_the_till_alone(make_char, fight):
    a, b = make_char("A"), make_char("B")
    R.place_scene(a, (3, 4), [a, b])
    R.place_scene(b, (8, 4), [a, b])
    till = {"name": "till", "tags": ["bulky", "container"], "contents": [money(80)], "at": [3, 5]}
    lay(fight, till, dict(money(20), at=[3, 4]))
    got = AI.suggest(a, [a, b], set(), deep=False)
    assert not [r for r in got if r["action"]["id"] in ("loot", "unlock", "put_in")]
    assert not [r for r in got if R.is_money(r["object"] or {}) and r["score"] > 0]
    assert AI.weapon_worth(a, money(20)) == 0.0


def test_a_scenario_object_with_its_own_contents(tmp_path):
    sc = {"objects": [{"name": "till", "at": [1, 1], "contents": [money(40)]}]}
    assert R.object_overrides(sc["objects"][0]) == {"contents": [money(40)]}


# =========================================================================== money in words and on screens


def test_on_screen(city, make_char):
    a = make_char("A", starting_status=status(pack=[money(37)]))
    assert R.held_label(money(37)) == "37 dollars" and R.held_label(money(1)) == "1 dollar"
    assert "37 dollars" in R.pack_label(a)


def test_in_words(city, make_char, fight):
    a = placed(make_char, "Aida Grassi")
    lay(fight, dict(money(40), at=[4, 4]))
    out = act(a, "pick_up", object=0)
    words = N.summary(out)
    assert "Aida Grassi picks up some dollars." in words and not any(ch.isdigit() for ch in words)


def test_money_words():
    cur = ("dollar", "dollars")
    got = [R.money_words(n, cur) for n in (1, 2, 9, 10, 99, 100)]
    assert got == [
        "a dollar",
        "a few dollars",
        "a few dollars",
        "some dollars",
        "some dollars",
        "a fat roll of dollars",
    ]


def test_the_lock_in_words(city, make_char, fight):
    a = placed(make_char, "Aida Grassi", stats={"TEC": 5, "STR": 4})
    lay(fight, dict(TILL, contents=[money(40)], at=[4, 5]))
    held = act(a, "unlock", object=0, dice=ScriptedDice({"lock_check": 1}))
    assert N.summary(held) == "The till's lock holds against Aida Grassi."
    b = placed(make_char, "Bo", (5, 5), stats={"STR": 8})
    opened = act(b, "unlock", object=0, dice=ScriptedDice({"lock_check": 5}))
    assert N.summary(opened) == "Bo gets the till open."
    took = act(b, "loot", object=0, content=0)
    assert N.summary(took) == "Bo takes some dollars from the till."


# =========================================================================== peace and the chronicle


TILL_CELL = [12, 4]  # at the end of the tavern's bar, out of the staff-only zone


def tavern_with_a_till(tmp_path) -> Path:
    sc = copy.deepcopy(TAVERN)
    sc["objects"].append({"name": "till", "at": TILL_CELL, "contents": [money(40)]})
    return tavern_world(tmp_path, sc)


def test_what_peace_offers_on_containers():
    pool = R.all_actions({"_id": "x", "name": "X", "stats": dict.fromkeys(R.STATS, 3), "actions": []})
    offered = {a["id"] for a in pool if PC.peaceful(a)}
    assert {"unlock", "loot", "put_in"} <= offered


def peace_session(tmp_path):
    from test_peace import tavern_state  # noqa: PLC0415  the tavern's fight set up as the screen sets it up

    chron = at_the_tavern(tmp_path, world=tavern_with_a_till(tmp_path))
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    return chron, session, refs


def test_the_till_behind_the_bar(tmp_path):
    chron, session, refs = peace_session(tmp_path)
    aida = session.fighter("aida_grassi")
    session.place(aida, (13, 5))
    till = next(i for i, o in enumerate(session.state.ground) if o["name"] == "till")
    offered = {a["id"] for a in PC.offered(aida)}
    assert "unlock" in offered
    cmd = R.Command(actor=aida, action="unlock", object=till)
    assert R.why_not(session.state, cmd) is None
    assert R.why_not(session.state, R.Command(actor=aida, action="loot", object=till, content=0)) == (
        "the till is locked"
    )
    session.act(cmd, ScriptedDice({"lock_check": 10}))
    assert R.why_not(session.state, R.Command(actor=aida, action="loot", object=till, content=0)) is None


def test_the_till_stays_empty(tmp_path):
    chron, session, refs = peace_session(tmp_path)
    ground = [dict(o) for o in session.state.ground]
    for o in ground:
        if o["name"] == "till":
            o["contents"] = []
            o.pop("lock")
    session.set_ground(ground)
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=PC.facts(session.state, refs, [], chron.living()))
    enter_tavern(chron)
    m = chron.open_place()
    till = next(o for o in m["ground"] if o["name"] == "till")
    assert till["contents"] == [] and "lock" not in till and tuple(till["at"]) == tuple(TILL_CELL)


def test_robbing_the_till(tmp_path, monkeypatch):
    monkeypatch.setattr(SET, "currency", lambda: ("dollar", "dollars"))  # the city's, on the fixtures' tavern
    chron = at_the_tavern(tmp_path, world=tavern_with_a_till(tmp_path))
    start = len(chron.entries)
    enter_tavern(chron)
    me = {"fighter": "aida_grassi", "who": "Aida Grassi"}
    chron.peace_do(W.UNLOCK, **me, container="till", opened=True, fight_seq=5)
    chron.peace_do(W.TAKE, **me, object="money", count=40, money=True, fight_seq=6, **{"from": "till"})
    ops = [e["op"] for e in chron.entries[start:]]
    assert ops == [W.ENTER, W.UNLOCK, W.TAKE] and chron.entries[-1]["from"] == "till"
    words = W.narration(chron.entries[start:])
    assert words[1:] == ["Aida Grassi gets the till open.", "Aida Grassi takes some dollars from the till."]
    assert chron.take_back((W.TAKE, W.UNLOCK)) and chron.take_back((W.TAKE, W.UNLOCK))
    assert chron.entries[-1]["op"] == W.ENTER


def test_a_lock_that_held_in_words():
    row = {"op": W.UNLOCK, "name": "The Tavern", "who": "Zoie Ross", "container": "till", "opened": False}
    assert W.narration([row]) == ["The till's lock holds against Zoie Ross."]


# =========================================================================== the purse


def test_the_partys_money(city):
    def s(n, *, hand=False):
        st = status(pack=[] if hand else [money(n)])
        if hand:
            st["holding"] = money(n)
        return st

    assert R.money_carried(s(30)) == 30 and R.money_carried(s(12, hand=True)) == 12

    class Chron:  # what purse_text() reads of a chronicle
        def __init__(self) -> None:
            self.state = {"party": ["aida", "zoie", "rex"], "dead": ["rex"]}
            self.statuses = {"aida": s(30), "zoie": s(12, hand=True), "rex": s(50)}

        def living(self) -> list[str]:
            return W.living(self.state)

        def fresh(self, fid: str) -> dict:
            return self.statuses[fid]

    from fights.ui.fight import world as FW  # noqa: PLC0415  the world screen's lines, drawn without the app

    assert FW.purse_text(Chron()) == "Purse: 42 dollars"
