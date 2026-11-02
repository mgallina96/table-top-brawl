"""Trade without Textual (the trade change), from the trade, objects, scenarios, peace-mode and chronicles specs.

Scenarios: objects ("A stack's worth", "Money has no price"), scenarios ("Stock behind the bar", "Free stock"), trade
("The barman serves", "Not with the angry ones", "Not with a dog", "Too far", "Companions on the road", "Buying
painkillers", "Selling a knife", "Too dear", "He can't pay", "No room", "Worthless", "Not for sale", "Bought and put
back"), chronicles ("The narrator at the bar", "Between companions", "Sharing the money") and peace-mode ("Sold out").
The panel's scenarios ("Two bandages for Zoie", "Changed her mind", "A round at the bar", "Taken back") are in
tests/test_trade_screens.py.
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from conftest import sheet
from fights.engine import balance as B
from fights.engine import peace as PC
from fights.engine import resolve as R
from fights.engine import trade as TR
from fights.engine import world as W
from tavern import TAVERN, at_the_tavern, chronicle, enter_tavern, tavern_world, write
from test_peace import tavern_state

AIDA, ZOIE = "aida_grassi", "zoie_ross"
STONE = {"name": "small stone", "tags": ["light", "throwable", "swingable"]}
ANVIL = {"name": "anvil", "tags": ["heavy"]}


def obj(name: str, **fields: object) -> dict:
    """A common object of the fixtures, with `fields` laid over it."""
    found = next(o for o in R.common_objects() if o["name"] == name)
    return copy.deepcopy(found) | fields


def money(n: int) -> dict:
    return R.with_count(obj("money"), n)


def bandages(n: int) -> dict:
    return R.with_count(obj("bandage", value=4) | {"tags": ["light", "consumable", "stackable"]}, n)


PAINKILLERS = {"value": 8}
KNIFE = {"value": 6}


def trader(name: str, *pack: dict, party: bool = True, stats: dict | None = None, holding: dict | None = None):
    data = sheet(name, stats)
    status = copy.deepcopy(data["starting_status"])
    status["pack"] = [copy.deepcopy(o) for o in pack]
    status["holding"] = holding
    return TR.Trader(data, status, party)


def names(status: dict) -> list[tuple[str, int]]:
    return [(x.obj["name"], R.count_of(x.obj)) for x in TR.items(status)]


def item(deal: TR.Deal, k: int, name: str) -> TR.Item:
    return next(x for x in deal.items(k) if x.obj["name"] == name)


# =========================================================================== objects and scenarios


def test_a_stacks_worth():
    assert TR.price(bandages(3)) == 12
    assert TR.price(bandages(3), 2) == 8
    assert TR.price(bandages(3), free=True) == 0
    assert TR.price(STONE) == 0


def test_money_has_no_price():
    errors, _ = B.lint_object(obj("money", value=1))
    assert errors and "money" in errors[0] and "value" in errors[0]


def test_every_value_is_a_whole_number():
    errors, _ = B.lint_object(obj("bandage", value=-1))
    assert errors


def stocked(pack: list, **barman: object) -> dict:
    """The tavern's scenario with the barman's own `pack` (and `barman` over his entry)."""
    sc = copy.deepcopy(TAVERN)
    sc["fighters"][0] |= {"pack": pack, **barman}
    return sc


def test_stock_behind_the_bar(tmp_path):
    pack = [obj("painkillers", **PAINKILLERS), obj("moonshine", value=6), money(30), money(30)]
    chron = at_the_tavern(tmp_path, world=tavern_world(tmp_path, scenario=stocked(pack)))
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    assert names(session.state.fighters[refs["barman"]]) == [("painkillers", 1), ("moonshine", 1), ("money", 60)]


def test_a_presets_pack_replaces_the_sheets():
    data = sheet("Barman")
    data["starting_status"]["pack"] = [obj("brick")]
    status = R.preset_status(data, {"pack": [obj("painkillers"), money(5), money(5)]})
    assert [(o["name"], R.count_of(o)) for o in status["pack"]] == [("painkillers", 1), ("money", 10)]
    assert R.preset_status(data, {"id": "barman"}) is None


def test_free_stock(tmp_path):
    sc = stocked([obj("painkillers", **PAINKILLERS), {"name": "hip flask", "tags": ["light"]}])
    errors, warnings = B.lint_scenario(sc, write(tmp_path / "scenarios" / "tavern.json", sc))
    assert errors == []
    assert "barman: hip flask has no value: it is not for sale" in warnings
    assert not any("painkillers" in w for w in warnings)


def test_a_presets_pack_is_checked_as_a_starting_pack(tmp_path):
    sc = stocked([obj("chair", value=15), *[dict(ANVIL, value=1)] * 2])
    errors, _ = B.lint_scenario(sc, write(tmp_path / "scenarios" / "tavern.json", sc))
    assert "fighters: barman: pack: chair is too bulky to carry" in errors
    assert any(e.startswith("fighters: barman: pack: load") for e in errors)


# =========================================================================== partners


def bar(tmp_path, scenario: dict | None = None):
    chron = at_the_tavern(tmp_path, world=tavern_world(tmp_path, scenario=scenario))
    enter_tavern(chron)
    session, refs = tavern_state(tmp_path, chron)
    return chron, session, refs


def partners_of(session, refs, *, hostile=(), attitudes=None) -> list[str]:
    aida = session.fighter(AIDA)
    party = [AIDA, ZOIE]
    att = {refs["barman"]: "passive", refs["bouncer"]: "defensive"} | (attitudes or {})
    ids = TR.hostile_ids(session.chars, party, refs, hostile)
    return [R.fid(o) for o in TR.partners(aida, session.chars, party, hostile=ids, attitudes=att, grid=session.grid)]


def test_the_barman_serves(tmp_path):
    _, session, refs = bar(tmp_path)
    session.place(session.fighter(AIDA), (12, 6))
    assert refs["barman"] in partners_of(session, refs)


def test_not_with_the_angry_ones(tmp_path):
    _, session, refs = bar(tmp_path)
    session.place(session.fighter(AIDA), (10, 13))
    assert refs["bouncer"] in partners_of(session, refs)
    assert refs["bouncer"] not in partners_of(session, refs, hostile=["bouncer"])
    session.place(session.fighter(AIDA), (12, 6))
    assert partners_of(session, refs, attitudes={refs["barman"]: "aggressive"}) == []
    session.edit(refs["barman"])["provoked_by"] = [AIDA]
    assert refs["barman"] not in partners_of(session, refs)


def test_not_with_a_dog(tmp_path):
    sc = copy.deepcopy(TAVERN)
    sc["fighters"].append({"id": "dog", "creature": "guard_dog", "at": [14, 5], "side": "tavern", "attitude": "passive"})
    _, session, refs = bar(tmp_path, sc)
    session.place(session.fighter(AIDA), (13, 6))
    found = partners_of(session, refs, attitudes={refs["dog"]: "passive"})
    assert refs["barman"] in found and refs["dog"] not in found


def test_too_far(tmp_path):
    _, session, refs = bar(tmp_path)
    session.place(session.fighter(AIDA), (12, 8))
    assert refs["barman"] not in partners_of(session, refs)


def test_a_companion_next_to_her(tmp_path):
    _, session, refs = bar(tmp_path)
    assert ZOIE in partners_of(session, refs)  # 3,7 and 3,8: side by side


def test_companions_on_the_road(tmp_path):
    chron = chronicle(tmp_path)
    kinds = {n: R.creature_type(chron.sheet(n)) for n in chron.living()}
    assert TR.world_partners(AIDA, chron.living(), kinds) == [ZOIE]
    assert TR.world_partners(AIDA, chron.living(), kinds | {ZOIE: "beast"}) == []


# =========================================================================== prices


def at_the_bar(aida_pack: list, barman_pack: list, **aida: object) -> TR.Deal:
    return TR.Deal(trader("Aida Grassi", *aida_pack, **aida), trader("Luz Avalos", *barman_pack, party=False))


def test_buying_painkillers():
    deal = at_the_bar([money(20)], [obj("painkillers", **PAINKILLERS)])
    assert deal.move(1, item(deal, 1, "painkillers")) is None
    mine, his = deal.statuses()
    assert names(mine) == [("money", 12), ("painkillers", 1)]
    assert R.money_carried(his) == 8
    assert deal.exchange() == {"gave": [], "got": [{"name": "painkillers", "count": 1}], "paid": 8, "received": 0}


def test_selling_a_knife():
    deal = at_the_bar([obj("kitchen knife", **KNIFE)], [money(30)])
    assert deal.move(0, item(deal, 0, "kitchen knife")) is None
    mine, his = deal.statuses()
    assert names(his) == [("money", 24), ("kitchen knife", 1)]
    assert R.money_carried(mine) == 6


def test_too_dear():
    deal = at_the_bar([money(5)], [obj("painkillers", **PAINKILLERS)])
    pills = item(deal, 1, "painkillers")
    why = deal.problem(1, pills)
    assert why == "can't afford: 8 coins, Aida Grassi has 5 coins"
    assert deal.move(1, pills) == why
    assert not deal.changed() and deal.statuses() == deal.before


def test_he_cant_pay():
    deal = at_the_bar([obj("kitchen knife", **KNIFE)], [money(3)])
    assert deal.problem(0, item(deal, 0, "kitchen knife")).startswith("can't afford")
    assert deal.move(0, item(deal, 0, "kitchen knife")) is not None
    assert not deal.changed()


def test_no_room():
    deal = at_the_bar([ANVIL], [obj("moonshine", value=6)], stats={"STR": 3}, holding=money(20))
    assert deal.problem(1, item(deal, 1, "moonshine")) == "no room: pack 8/8"
    assert deal.move(1, item(deal, 1, "moonshine")) is not None


def test_bulky_never_fits():
    deal = at_the_bar([money(50)], [], holding=None)
    deal.sides[1].status["holding"] = obj("chair", value=15)
    assert deal.problem(1, item(deal, 1, "chair")) == TR.TOO_BULKY


def test_worthless():
    deal = at_the_bar([STONE], [money(10)])
    assert deal.move(0, item(deal, 0, "small stone")) is None
    mine, his = deal.statuses()
    assert names(his) == [("money", 10), ("small stone", 1)] and R.money_carried(mine) == 0


def test_not_for_sale():
    deal = at_the_bar([money(50)], [{"name": "hip flask", "tags": ["light"]}])
    assert deal.problem(1, item(deal, 1, "hip flask")) == TR.NOT_FOR_SALE
    assert deal.move(1, item(deal, 1, "hip flask")) == TR.NOT_FOR_SALE


def test_money_moves_only_as_payment():
    deal = at_the_bar([money(50)], [money(10)])
    assert deal.problem(0, item(deal, 0, "money")) == TR.PAYMENT_ONLY
    assert deal.problem(1, item(deal, 1, "money")) == TR.PAYMENT_ONLY


def test_bought_and_put_back():
    deal = at_the_bar([money(20)], [obj("painkillers", **PAINKILLERS)])
    assert deal.move(1, item(deal, 1, "painkillers")) is None
    assert deal.move(0, item(deal, 0, "painkillers")) is None
    assert not deal.changed()
    assert R.money_carried(deal.sides[0].status) == 20 and R.money_carried(deal.sides[1].status) == 0


def test_paid_from_the_pack_then_the_hand():
    deal = at_the_bar([money(3)], [obj("painkillers", **PAINKILLERS)], holding=money(10))
    assert deal.move(1, item(deal, 1, "painkillers")) is None
    mine, _ = deal.statuses()
    assert R.count_of(mine["holding"]) == 5 and R.money_carried(mine) == 5


def test_part_of_a_stack_between_companions():
    deal = TR.Deal(trader("Aida Grassi", bandages(3)), trader("Zoie Ross"))
    assert deal.free
    assert deal.move(0, item(deal, 0, "bandage"), 2) is None
    mine, hers = deal.statuses()
    assert names(mine) == [("bandage", 1)] and names(hers) == [("bandage", 2)]
    assert deal.exchange()["gave"] == [{"name": "bandage", "count": 2}] and deal.exchange()["paid"] == 0


def test_apply_plays_moves_on_copies():
    a, b = trader("Aida Grassi", money(20)), trader("Luz Avalos", obj("painkillers", **PAINKILLERS), party=False)
    mine, his = TR.apply(a, b, [(1, 0, None)])
    assert names(mine) == [("money", 12), ("painkillers", 1)] and R.money_carried(his) == 8
    assert names(a.status) == [("money", 20)]
    with pytest.raises(ValueError, match="can't afford"):
        TR.apply(trader("Aida Grassi"), b, [(1, 0, None)])


# =========================================================================== the chronicle


def test_the_narrator_at_the_bar():
    deal = at_the_bar([money(20), obj("kitchen knife", **KNIFE)], [obj("painkillers", **PAINKILLERS), money(30)])
    assert deal.move(1, item(deal, 1, "painkillers")) is None
    assert deal.move(0, item(deal, 0, "kitchen knife")) is None
    a, b = deal.sides[0].sheet | {"_id": AIDA}, deal.sides[1].sheet | {"_id": "luz_avalos"}
    row = {"op": W.TRADE, **TR.entry_fields(deal, a, b, "barman", preset=True)}
    lines, _ = W.told(row, None)
    assert lines == ["Aida Grassi buys painkillers from the barman.", "Aida Grassi sells a kitchen knife to the barman."]
    assert not re.search(r"\d", " ".join(lines))


def companions(chron: W.Chronicle, mine: list, hers: list | None = None) -> TR.Deal:
    """A deal between Aida and Zoie on the map, Aida's pack `mine` (her status set by a DM's fix first)."""
    sa, sz = copy.deepcopy(chron.fresh(AIDA)), copy.deepcopy(chron.fresh(ZOIE))
    sa["pack"], sz["pack"] = mine, hers or []
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"status": {AIDA: sa, ZOIE: sz}}})
    return TR.Deal(TR.Trader(chron.sheet(AIDA), chron.fresh(AIDA), True), TR.Trader(chron.sheet(ZOIE), sz, True))


def settle(chron: W.Chronicle, deal: TR.Deal) -> str | None:
    mine, hers = deal.statuses()
    fields = TR.entry_fields(deal, deal.sides[0].sheet, deal.sides[1].sheet, ZOIE)
    return chron.do({"op": W.TRADE, **fields, "statuses": {AIDA: mine, ZOIE: hers}})


def test_between_companions(tmp_path):
    chron = chronicle(tmp_path)
    deal = companions(chron, [bandages(3)])
    clock = chron.state["clock"]
    assert deal.move(0, item(deal, 0, "bandage"), 2) is None
    assert settle(chron, deal) is None
    assert [e["op"] for e in chron.entries].count(W.TRADE) == 1
    assert W.narration(chron.entries)[-1] == "Aida Grassi gives two bandages to Zoie Ross."
    assert chron.state["clock"] == clock
    assert names(chron.fresh(AIDA))[-1] == ("bandage", 1) and names(chron.fresh(ZOIE)) == [("bandage", 2)]
    assert chron.undo() is None
    assert names(chron.fresh(ZOIE)) == []


def test_sharing_the_money(tmp_path):
    chron = chronicle(tmp_path)
    deal = companions(chron, [money(30)], [money(4)])
    clock = chron.state["clock"]
    assert deal.move(0, item(deal, 0, "money"), 10) is None
    assert settle(chron, deal) is None
    assert R.money_carried(chron.fresh(AIDA)) == 20 and R.money_carried(chron.fresh(ZOIE)) == 14
    assert chron.state["clock"] == clock
    assert W.narration(chron.entries)[-1] == "Aida Grassi gives Zoie Ross some coins."


def test_a_trade_on_the_map_needs_two_living_companions(tmp_path):
    chron = chronicle(tmp_path)
    assert chron.why_not({"op": W.TRADE, "fighter": AIDA, "partner": AIDA, "statuses": {}}) is not None
    assert chron.why_not({"op": W.TRADE, "fighter": AIDA, "partner": "nobody", "statuses": {}}) is not None


def test_the_words_of_counts():
    assert TR.thing_words("bandage", 1) == "a bandage"
    assert TR.thing_words("iron pipe", 1) == "an iron pipe"
    assert TR.thing_words("painkillers", 1) == "painkillers"
    assert TR.thing_words("bandage", 2) == "two bandages"
    assert TR.thing_words("bandage", 3) == "a few bandages"
    assert TR.thing_words("bandage", 12) == "some bandages"
    assert TR.list_words(["a", "b", "c"]) == "a, b and c"


# =========================================================================== the place remembers


def test_a_trade_in_the_fight_log_replays_and_undoes(tmp_path):
    _, session, refs = bar(tmp_path)
    before = copy.deepcopy(dict(session.state.fighters))
    deal = TR.Deal(
        TR.Trader(session.fighter(AIDA).sheet, R.st(session.fighter(AIDA)), True),
        TR.Trader(session.fighter(ZOIE).sheet, R.st(session.fighter(ZOIE)), True),
    )
    assert deal.move(0, item(deal, 0, "hardback library book")) is None
    mine, hers = deal.statuses()
    session.trade({AIDA: mine, ZOIE: hers})
    assert session.entries[-1]["op"] == "trade"
    assert R.replay(session.folder).state.fighters[ZOIE]["pack"][0]["name"] == "hardback library book"
    session.undo()
    assert dict(session.state.fighters) == before


def test_sold_out(tmp_path):
    pack = [obj("painkillers", **PAINKILLERS), obj("moonshine", value=6)]
    chron, session, refs = bar(tmp_path, stocked(pack))
    aida = session.fighter(AIDA)
    sa = copy.deepcopy(R.st(aida)) | {"pack": [money(20)]}
    session.set_status(aida, sa)
    deal = TR.Deal(TR.Trader(aida.sheet, sa, True), TR.Trader(session.fighter(refs["barman"]).sheet,
                                                                R.st(session.fighter(refs["barman"])), False))
    assert deal.move(1, item(deal, 1, "painkillers")) is None
    mine, his = deal.statuses()
    session.trade({AIDA: mine, refs["barman"]: his})
    facts = PC.facts(session.state, refs, [], chron.living())
    assert [o["name"] for o in facts["packs"]["barman"]["pack"]] == ["moonshine", "money"]
    statuses = {n: R.st(session.fighter(n)) for n in chron.state["current"]["fighters"]}
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=facts)
    enter_tavern(chron)
    session2, refs2 = tavern_state(tmp_path, chron)
    again = session2.state.fighters[refs2["barman"]]
    assert names(again) == [("moonshine", 1), ("money", 8)]
    assert R.money_carried(chron.fresh(AIDA)) == 12


def test_a_forgotten_preset_forgets_its_pack(tmp_path):
    chron = at_the_tavern(tmp_path)
    enter_tavern(chron)
    facts = PC.empty_facts() | {"packs": {"barman": {"holding": None, "pack": []}, "ghost": {"pack": []}}}
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=facts)
    kept, notes = W.reconcile(chron.state, chron.world)
    assert set(kept["places"]["tavern"]["packs"]) == {"barman"}
    assert any("ghost" in n and "carried" in n for n in notes)


def test_an_old_place_has_no_packs(tmp_path):
    sc = PC.setup(copy.deepcopy(TAVERN), {"dead": [], "gone": [], "hostile": [], "ground": None, "map": None})
    assert all("pack" not in f and "holding" not in f for f in sc["fighters"])
    assert json.dumps(sc)  # still a plain record
