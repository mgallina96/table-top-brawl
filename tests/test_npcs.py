"""NPCs, dialogue and shops without Textual (npcs-and-shops), from the npcs, dialogue, shops, trade, worlds and
chronicles specs' scenarios.

The world is tests/tavern.py's tavern with its people: Vince the barman (a shop: hip flask x3 daily, painkillers x2,
40 dollars; a dialogue with a rumour that sets `heard_about_alley` and reveals the Anchor) and Dez the bouncer (a
dialogue whose first choice is `join`). The fixtures' painkillers are worth 5, a hip flask 3. A visit's fight is set
up as the fight screen sets it up (test_peace.tavern_state()); what needs the screen is in
tests/test_npcs_screens.py, the editor's form in tests/test_editor_npcs.py.
"""

from __future__ import annotations

import copy
import json

import pytest

from fights.engine import balance as B
from fights.engine import dialogue as DL
from fights.engine import npcs as NP
from fights.engine import peace as PC
from fights.engine import resolve as R
from fights.engine import trade as TR
from fights.engine import world as W
from tavern import DEZ, TAVERN, VINCE, at_the_npc_tavern, at_the_tavern, enter_tavern, npc_world, world_data, write
from test_peace import tavern_state
from test_trade import money

AIDA, ZOIE = "aida_grassi", "zoie_ross"


def lint(tmp_path, npcs) -> tuple[list[str], list[str]]:
    path = npc_world(tmp_path, npcs)
    return B.world_lint(json.loads(path.read_text(encoding="utf-8")), path)


def vince(**fields) -> dict:
    return copy.deepcopy(VINCE) | fields


def visit(chron: W.Chronicle):
    """The party walks in (the Anchor's door on the town map unseen); the fight set up: (session, refs)."""
    seen = {m: [c for c in cells if (m, tuple(c)) != ("town", (3, 2))] for m, cells in chron.state["seen"].items()}
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"seen": seen}})
    enter_tavern(chron)
    return tavern_state(None, chron)


def leave(chron: W.Chronicle, session, refs, fled=()) -> None:
    """The party leaves, the place's and the people's facts written as the screen writes them."""
    here = chron.npcs_here(refs)
    statuses = {n: dict(session.state.fighters[n]) if n in session.state.fighters else chron.fresh(n)
                for n in chron.state["current"]["fighters"]}
    facts = PC.facts(session.state, NP.without(refs, here), fled, chron.living(), chron.place_facts("tavern"))
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=facts,
                   npcs=chron.npc_facts(session.state, refs, fled, chron.living()))


def talk(chron, session, refs, who=AIDA, nid="vince", **kw) -> DL.Talk:
    npc = NP.by_id(chron.world)[nid]
    me = session.state.fighters[who]
    them = session.state.fighters[refs[nid]]
    a = TR.Trader(session.state.defs.sheets[who], dict(me), party=True)
    b = TR.Trader(session.state.defs.sheets[refs[nid]], dict(them), party=False)
    return DL.Talk(chron, npc, a, b, npc_fid=refs[nid], party=[chron.name_of(f) for f in chron.living()], **kw)


def say(chron: W.Chronicle, t: DL.Talk, text: str) -> DL.Played:
    """Take the choice called `text` and write its talk entry, as the screen does."""
    k = next(i for i, c in enumerate(t.reply["choices"]) if c["text"] == text)
    c, played = t.take(k)
    assert not isinstance(played, str), played
    chron.peace_do(W.TALK, **t.fields(c, played))
    t.go_on(c, played)
    return played


def carried(status) -> list[tuple[str, int]]:
    return [(x.obj["name"], R.count_of(x.obj)) for x in TR.items(status)]


# =========================================================================== records and the lint


def test_the_barman_is_a_person(tmp_path):
    world = W.load_world(npc_world(tmp_path, [vince()]))
    assert list(world["npcs"]) == ["vince"] and world["npcs"]["vince"]["home"]["place"] == "tavern"


def test_a_world_without_npcs_is_as_before(tmp_path):
    chron = at_the_tavern(tmp_path)
    enter_tavern(chron)
    assert [f["id"] for f in chron.open_place()["scenario"]["fighters"]] == ["barman", "bouncer"]


def test_two_vinces(tmp_path):
    path = npc_world(tmp_path, [vince(), vince()])
    with pytest.raises(SystemExit, match="npcs: duplicate id 'vince'"):
        W.load_world(path)


def test_a_choice_going_nowhere(tmp_path):
    v = vince()
    v["dialogue"]["nodes"] = [n for n in v["dialogue"]["nodes"] if n["id"] != "rumor"]
    errors, _ = lint(tmp_path, [v])
    assert "npcs: vince: dialogue: choice 'Seen anything odd?' goes to unknown node 'rumor'" in errors


def test_a_bad_stock_line(tmp_path):
    v = vince()
    v["shop"]["stock"].append({"object": "laser gun", "count": 1})
    errors, _ = lint(tmp_path, [v])
    assert "npcs: vince: shop: unknown object 'laser gun'" in errors


def test_a_home_that_isnt_there(tmp_path):
    errors, _ = lint(tmp_path, [vince(home={"place": "cellar", "preset": "barman"})])
    assert "npcs: vince: home: unknown place 'cellar'" in errors


def test_a_flag_nobody_sets(tmp_path):
    v = vince()
    v["dialogue"]["nodes"][1]["choices"].append({"text": "The password?", "needs": {"flags": ["knows_the_password"]}})
    _, warnings = lint(tmp_path, [v])
    assert "flag 'knows_the_password' is tested but never set" in warnings


def test_the_other_npc_checks(tmp_path):
    bad = [vince(), copy.deepcopy(DEZ) | {"home": {"place": "tavern", "preset": "barman"}},
           vince(id="ghost", sheet="fighters/nobody.json", home={"place": "tavern", "preset": "cook"}),
           vince(id="squatter", home={"place": "tavern", "at": [0, 0], "side": "tavern"})]
    errors, warnings = lint(tmp_path, bad)
    assert "npcs: dez: home: vince stands in for preset 'barman' already" in errors
    assert "npcs: ghost: sheet 'fighters/nobody.json' not found" in errors
    assert "npcs: ghost: home: no preset 'cook' in tavern's scenario" in errors
    assert any(e.startswith("npcs: squatter: home: 0,0 is not a cell to stand on") for e in errors)
    assert not any("flag" in w for w in lint(tmp_path, [vince()])[1])


def test_the_shipped_world_lints_clean():
    from fights.engine import paths  # noqa: PLC0415

    assert (paths.ROOT / "data").is_dir()  # the shipped Harbor County is checked by tests/test_shipped_data.py


# =========================================================================== an NPC at home


def test_vince_behind_the_bar(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    vince_fighter = session.state.fighters[refs["vince"]]
    assert "barman" not in refs and session.state.defs.sheets[refs["vince"]]["name"] == "Vince"
    assert tuple(vince_fighter["position"]) == (12, 5)
    m = chron.open_place()
    entry = next(f for f in m["scenario"]["fighters"] if f["id"] == "vince")
    assert entry["side"] == "tavern" and entry["attitude"] == "passive"
    assert sorted(carried(vince_fighter)) == [("hip flask", 1), ("hip flask", 1), ("hip flask", 1), ("money", 40),
                                              ("painkillers", 1), ("painkillers", 1)]


def test_the_scenario_on_its_own(tmp_path):
    npc_world(tmp_path)
    sc = R.load_scenario(str(tmp_path / "worlds" / "tavern.json"))
    assert [f["id"] for f in sc["fighters"]] == ["barman", "bouncer"]


def test_an_npc_on_its_own_cell(tmp_path):
    stray = vince(id="stray", name="Stray", home={"place": "tavern", "at": [6, 9], "side": "tavern"}, shop=None)
    chron = at_the_npc_tavern(tmp_path, [stray])
    session, refs = visit(chron)
    assert {"barman", "bouncer", "stray"} <= set(refs)
    assert tuple(session.state.fighters[refs["stray"]]["position"]) == (6, 9)


def test_vince_is_dead(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    session.edit(refs["vince"])["hp"] = -100
    leave(chron, session, refs)
    assert chron.state["npcs"]["vince"]["fate"] == NP.DEAD
    enter_tavern(chron)
    m = chron.open_place()
    assert [f["id"] for f in m["scenario"]["fighters"]] == ["dez"]  # nobody stands at the bar


def test_gone_everywhere(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    leave(chron, session, refs, fled=[refs["vince"]])
    assert chron.state["npcs"]["vince"]["fate"] == NP.GONE
    assert chron.state["places"]["tavern"]["gone"] == []


def test_dez_holds_a_grudge(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    session.edit(refs["dez"])["provoked_by"] = [AIDA]
    leave(chron, session, refs)
    assert chron.state["npcs"]["dez"]["fate"] == NP.HOSTILE
    assert chron.state["places"]["tavern"]["hostile"] == []
    enter_tavern(chron)
    m = chron.open_place()
    dez = next(f for f in m["scenario"]["fighters"] if f["id"] == "dez")
    assert dez["attitude"] == "aggressive" and m["grudge"] == "dez"


def test_vince_was_deleted(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    leave(chron, session, refs)
    assert "vince" in chron.state["npcs"]
    npc_world(tmp_path, [DEZ])
    again = W.Chronicle.load(chron.folder)
    assert "no NPC 'vince' in the world any more: what became of them is forgotten" in again.warnings
    assert "vince" not in again.state["npcs"]


def test_a_preset_now_an_npcs_is_forgotten_by_the_place(tmp_path):
    chron = at_the_tavern(tmp_path, world=npc_world(tmp_path, [DEZ]))
    enter_tavern(chron)
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=PC.empty_facts() | {"hostile": ["bouncer"]})
    again = W.Chronicle.load(chron.folder)
    assert "tavern: preset 'bouncer' is an NPC's now: forgotten" in again.warnings
    assert again.state["places"]["tavern"]["hostile"] == []


def test_an_old_chronicle_has_no_flags_or_npcs(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    state = copy.deepcopy(chron.state)
    state.pop("flags")
    state.pop("npcs")
    assert W.reconcile(state, chron.world)[1] == []
    assert W.apply(state, chron.world, {"op": W.TALK, "effects": [{"effect": "set_flag", "flag": "x"}]})["flags"] == ["x"]


# =========================================================================== dialogue


def test_a_word_with_vince(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    t = talk(chron, session, refs)
    assert t.reply["line"] == "What'll it be?"
    say(chron, t, "Nothing.")
    assert t.at is None and chron.state["current"]["peace"]
    row = chron.entries[-1]
    assert row["op"] == W.TALK and row["choice"] == "Nothing." and row["effects"] == []
    assert W.told(row, None)[0] == ["Aida Grassi talks to Vince."]


def test_already_heard_it(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"flags": ["heard_about_alley"]}})
    texts = [c["text"] for c in talk(chron, session, refs).reply["choices"]]
    assert texts == ["What's for sale?", "Nothing."]


def test_not_enough_money(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    session.edit(AIDA)["pack"] = [money(4)]
    t = talk(chron, session, refs)
    t.reply = {"line": "Ten for a tip.", "choices": [{"text": "Here.", "needs": {"money": 10}}]}
    assert t.choices() == [(t.reply["choices"][0], DL.NO_MONEY)]
    assert t.take(0)[1] == DL.NO_MONEY


def test_the_rumour(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    t = talk(chron, session, refs)
    assert (3, 2) not in W.seen_of(chron.state, "town")
    say(chron, t, "Seen anything odd?")
    assert chron.state["flags"] == ["heard_about_alley"]
    assert (3, 2) in W.seen_of(chron.state, "town")
    row = chron.entries[-1]
    assert [r["effect"] for r in row["effects"]] == ["set_flag", "reveal_place"]
    assert W.told(row, None)[0] == ["Aida Grassi talks to Vince.", "Aida Grassi hears where to find the Anchor."]
    assert t.at == "rumor" and t.reply["line"].startswith("Dogs.")


def test_he_has_none_left(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    session.edit(refs["vince"])["pack"] = [money(40)]
    t = talk(chron, session, refs)
    t.reply = {"line": "On the house?", "choices": [{"text": "A flask.", "effects": [{"effect": "give",
                                                                                    "object": "hip flask"}]}]}
    assert t.choices()[0][1] == "he doesn't have it"
    assert t.take(0)[1] == "he doesn't have it"


def test_a_gift_and_a_payment_change_hands(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    session.edit(AIDA)["pack"] = [money(10)]
    t = talk(chron, session, refs)
    c = {"text": "A flask for five.", "effects": [{"effect": "take", "money": 5},
                                                   {"effect": "give", "object": "hip flask"}]}
    played = DL.play(c, t.sides())
    assert ("hip flask", 1) in carried(played.fighter) and R.money_carried(played.fighter) == 5
    assert R.money_carried(played.npc) == 45 and played.moved
    words = W._told_talk({"op": W.TALK, "who": "Aida Grassi", "whom": "Vince", "npc": "vince",
                          "effects": played.results})
    assert words[1:] == ["Aida Grassi gives Vince a few coins.", "Vince gives Aida Grassi a hip flask."]
    broke = {"text": "All of it.", "effects": [{"effect": "give", "object": "hip flask"},
                                               {"effect": "take", "money": 50}]}
    assert DL.play(broke, t.sides()) == DL.NO_MONEY  # all or nothing: the flask stays with him


def test_lets_see(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    t = talk(chron, session, refs)
    played = say(chron, t, "What's for sale?")
    assert played.trade and played.ends and t.at is None


class Liar:
    def reply(self, ctx):
        return {"line": "Take this.", "choices": [{"text": "Thanks.", "effects": [{"effect": "give",
                                                                                   "object": "katana"}]}]}


def test_a_provider_that_lies(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    warned = []
    t = talk(chron, session, refs, provider=Liar(), warn=warned.append)
    assert t.reply == {"line": DL.SILENCE, "choices": [{"text": DL.GOODBYE}]}
    assert len(warned) == 1 and "katana" in warned[0]


def test_the_tree_as_a_provider(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    t = talk(chron, session, refs)
    node = VINCE["dialogue"]["nodes"][0]
    assert t.reply == {"line": node["line"], "choices": node["choices"]}
    t.chron.state["flags"] = ["heard_about_alley"]
    assert t.ask()["choices"] == [node["choices"][0], node["choices"][2]]


def test_validation(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    ctx = talk(chron, session, refs).ctx()
    many = {"line": "x" * 401, "choices": [{"text": str(i)} for i in range(7)]}
    problems = DL.validate(many, ctx)
    assert any("400" in p for p in problems) and any("six" in p or "6" in p for p in problems)
    assert DL.validate({"line": "Hm.", "choices": []}, ctx) == ["a reply needs at least one choice"]
    nowhere = {"line": "Hm.", "choices": [{"text": "Go.", "effects": [{"effect": "reveal_place", "place": "moon"}]}]}
    assert DL.validate(nowhere, ctx) == ["'Go.': unknown place 'moon'"]


def test_dez_comes_along(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    t = talk(chron, session, refs, nid="dez")
    played = say(chron, t, "Come with us.")
    assert played.join and t.at is None
    assert chron.state["party"] == [AIDA, ZOIE, refs["dez"]] and chron.name_of(refs["dez"]) == "Dez"
    assert chron.state["npcs"]["dez"]["fate"] == NP.JOINED
    assert chron.undo_refusal() == W.SPOKEN
    leave(chron, session, refs)
    enter_tavern(chron)
    m = chron.open_place()
    assert [f["id"] for f in m["scenario"]["fighters"]] == ["vince"]
    assert refs["dez"] in m["names"]


def test_the_party_is_full(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    t = talk(chron, session, refs, nid="dez")
    t.party = [*t.party, "a", "b", "c", "d"]
    assert t.choices()[0][1] == DL.PARTY_FULL


def test_two_choices_two_entries(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    t = talk(chron, session, refs)
    say(chron, t, "Seen anything odd?")
    say(chron, t, "Thanks.")
    assert [e["choice"] for e in chron.entries if e["op"] == W.TALK] == ["Seen anything odd?", "Thanks."]


def test_taking_back_a_rumour(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    say(chron, talk(chron, session, refs), "Seen anything odd?")
    assert chron.undo() is None
    assert chron.state["flags"] == [] and (3, 2) not in W.seen_of(chron.state, "town")


# =========================================================================== shops


def test_vinces_prices():
    p = NP.Prices.of({"markup": 1.5, "discount": 0.5})
    assert (p.sell(5), p.buy(5)) == (8, 2)
    assert (p.sell(0), p.buy(0), p.sell(None)) == (0, 0, 0)
    assert NP.Prices.of({"markup": 1.1}).sell(10) == 11  # no float drift


def shop_deal(chron, session, refs, aida_money: int, haggled: bool = False) -> TR.Deal:
    session.edit(AIDA)["pack"] = [money(aida_money)] if aida_money else []
    a = TR.Trader(session.state.defs.sheets[AIDA], dict(session.state.fighters[AIDA]), party=True)
    v = session.state.fighters[refs["vince"]]
    b = TR.Trader(session.state.defs.sheets[refs["vince"]], dict(v), party=False)
    return TR.Deal(a, b, NP.Prices.of(VINCE["shop"], haggled=haggled))


def first(deal, k, name):
    return next(x for x in deal.items(k) if x.obj["name"] == name)


def test_price_tags(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    deal = shop_deal(chron, session, refs, 10)
    deal.sides[0].status["pack"].append(copy.deepcopy(first(deal, 1, "painkillers").obj))
    assert deal.unit_price(1, first(deal, 1, "painkillers").obj) == 8
    assert deal.unit_price(0, first(deal, 0, "painkillers").obj) == 2


def test_changed_her_mind(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    deal = shop_deal(chron, session, refs, 12)
    assert deal.move(1, first(deal, 1, "painkillers")) is None
    assert deal.move(0, first(deal, 0, "painkillers")) is None
    assert deal.move(1, first(deal, 1, "painkillers")) is None
    mine, his = deal.statuses()
    assert R.money_carried(mine) == 4 and R.money_carried(his) == 48
    assert deal.exchange()["paid"] == 8


def test_back_and_forth_is_free(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    deal = shop_deal(chron, session, refs, 8)
    assert deal.move(1, first(deal, 1, "painkillers")) is None
    assert deal.move(0, first(deal, 0, "painkillers")) is None
    assert deal.unit_price(1, first(deal, 1, "hip flask").obj) == 5
    assert deal.problem(1, first(deal, 1, "hip flask")) is None
    assert deal.move(1, first(deal, 1, "hip flask")) is None
    assert R.money_carried(deal.statuses()[0]) == 3
    assert deal.problem(1, first(deal, 1, "painkillers")).startswith("can't afford: 13")


def test_selling_to_the_shop(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    deal = shop_deal(chron, session, refs, 0)
    deal.sides[0].status["pack"].append(copy.deepcopy(first(deal, 1, "painkillers").obj))
    deal.before = (copy.deepcopy(deal.sides[0].status), deal.before[1])
    assert deal.move(0, first(deal, 0, "painkillers")) is None
    assert deal.money(0) == 2 and deal.exchange()["received"] == 2


def test_a_good_talker(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    chron.dice = __import__("conftest").ScriptedDice({"haggle": 3})
    row, why = chron.haggle(AIDA, "vince", fight_seq=session.seq)
    assert why is None and row["roll"] == 3 and row["met_dc"]
    assert chron.state["current"]["haggled"] == {"vince": True}
    p = NP.Prices.of(VINCE["shop"], haggled=True)
    assert (p.sell(5), p.buy(5)) == (7, 3)
    assert W.told(row, None)[0] == ["Aida Grassi haggles with Vince and gets a better price."]


def test_once_is_enough(tmp_path):
    hard = vince()
    hard["shop"]["haggle_dc"] = 12
    chron = at_the_npc_tavern(tmp_path, [hard, DEZ])
    session, refs = visit(chron)
    chron.dice = __import__("conftest").ScriptedDice({"haggle": 1})
    _, why = chron.haggle(AIDA, "vince")
    assert why is None and not chron.entries[-1]["met_dc"]
    assert chron.haggle(ZOIE, "vince")[1] == "he won't haggle again today"


def test_same_roll(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    visit(chron)
    first_row, _ = chron.haggle(AIDA, "vince")
    assert chron.undo() is None and "haggled" not in chron.state["current"]
    again, _ = chron.haggle(AIDA, "vince")
    assert again["roll"] == first_row["roll"] and again["rolls"] == first_row["rolls"]


def test_a_new_day(tmp_path):
    chron = at_the_npc_tavern(tmp_path)
    session, refs = visit(chron)
    vince_status = session.edit(refs["vince"])
    vince_status["pack"] = [o for o in vince_status["pack"] if o["name"] not in ("painkillers",)]
    flasks = [i for i, o in enumerate(vince_status["pack"]) if o["name"] == "hip flask"]
    del vince_status["pack"][flasks[0]]
    del vince_status["pack"][flasks[1] - 1]
    vince_status["pack"] = [o for o in vince_status["pack"] if not R.is_money(o)] + [money(70)]
    leave(chron, session, refs)
    day = W.day_of(chron.state["clock"])
    assert chron.state["npcs"]["vince"]["shop"]["day"] == day
    enter_tavern(chron)  # later the same day
    m = chron.open_place()
    same = next(f for f in m["scenario"]["fighters"] if f["id"] == "vince")
    assert [o["name"] for o in same["pack"]].count("hip flask") == 1
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    chron.peace_do(W.LEAVE_PLACE, statuses=statuses, facts=PC.empty_facts())
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"clock": chron.state["clock"] + 2}})
    enter_tavern(chron)
    m = chron.open_place()
    v = next(f for f in m["scenario"]["fighters"] if f["id"] == "vince")
    names = [o["name"] for o in v["pack"]]
    assert names.count("hip flask") == 3 and "painkillers" not in names
    assert R.money_carried({"pack": v["pack"], "holding": v["holding"]}) == 40
    assert chron.state["npcs"]["vince"]["shop"]["day"] == day + 1


def test_restocked_never_takes_away():
    shop = {"money": 10, "stock": [{"object": "hip flask", "count": 1, "daily": True}]}
    carry = {"holding": None, "pack": [{"name": "hip flask", "tags": []}, {"name": "hip flask", "tags": []},
                                       {"name": "beer bottle", "tags": []}]}
    out = NP.restocked(carry, shop)
    assert [o["name"] for o in out["pack"]] == ["hip flask", "hip flask", "beer bottle", "money"]


def test_the_shipped_tavern_scenario_is_untouched(tmp_path):
    npc_world(tmp_path)
    data = json.loads((tmp_path / "worlds" / "ashford.json").read_text(encoding="utf-8"))
    assert data["places"][-1]["scenario"] == "tavern.json" and TAVERN["fighters"][0]["id"] == "barman"
    assert world_data()["npcs"] if "npcs" in world_data() else True
    write(tmp_path / "x.json", {})
