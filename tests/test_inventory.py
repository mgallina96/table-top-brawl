"""A fighter's pack (the `character-inventory` change): weight and capacity, `bulky`, drawing, stowing, stashing, using a
consumable from the pack, the pack when down and dead, the record and the fight state, the words, the AI and the
command line.

Scenarios of the inventory spec, of objects ("A heavy sack", "Into the pack", "A bulky chair"), fight-state ("A
version-5 fight resumed", "A draw replayed"), narration-output ("A swap in words", "Loot in words"), fight-ai ("Draw the
better weapon", "No swapping back", "Bandage from the belt", "Nothing to stash") and resolve-cli ("Drawing by name",
"Not in the pack").
"""

from __future__ import annotations

import copy
import dataclasses
import json

import pytest

from conftest import ScriptedDice, clinch, common, put, rec, state_of, status
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine.steps import query as Q

BANDAGE = {"name": "bandage", "tags": ["light", "consumable"], "uses": 2, "use": {"remove": ["bleeding"]}}
FLASK = {"name": "hip flask", "tags": ["light", "throwable", "consumable"], "uses": 3, "use": {"stamina": 3}}
DUMBBELL = {"name": "dumbbell", "tags": ["heavy", "throwable", "swingable"], "requires": {"STR": 5}}
BIG_BAG = {"name": "big bag", "tags": [], "weight": 4}


def obj(name: str) -> dict:
    """A copy of the fixtures' common object called `name`."""
    return copy.deepcopy(next(o for o in R.common_objects() if o["name"] == name))


def items(names) -> list[dict]:
    return [obj(n) if isinstance(n, str) else copy.deepcopy(n) for n in names]


def pack(c) -> list[dict]:
    return R.pack_of(c)


def names(objs) -> list[str]:
    return [o["name"] for o in objs]


def act(c, aid, *, target=None, dice=None, **kw):
    """`c` uses the common action `aid` (legal: asserted), through the session."""
    cmd = R.Command(actor=c, action=common(aid), target=target, others=(), **kw)
    assert R.why_not(c.session.state, cmd) is None
    return c.session.resolve(cmd, dice or ScriptedDice())


def refused(c, aid, *, target=None, **kw) -> str | None:
    return R.why_not(c.session.state, R.Command(actor=c, action=common(aid), target=target, others=(), **kw))


# --------------------------------------------------------------------------- the pack and the record


class TestThePack:
    def test_a_sheet_starts_with_supplies(self, make_char):
        a = make_char("A", starting_status=status(holding=obj("baseball bat"), pack=[copy.deepcopy(BANDAGE)]))
        assert R.st(a)["holding"]["name"] == "baseball bat"
        assert pack(a) == [BANDAGE]

    def test_an_old_sheet(self, make_char):
        a = make_char("A")
        assert "pack" not in a.sheet["starting_status"] and pack(a) == []

    def test_a_heavy_sack(self):
        assert S.check_object({"name": "sack of coins", "tags": ["throwable"], "weight": 6}) is None
        assert S.check_object({"name": "sack of coins", "tags": ["throwable"], "weight": 0})

    def test_a_status_with_a_bad_pack_is_refused(self):
        bad = dict(status(), pack=[{"name": "x", "tags": [], "damage": "1d7"}])
        assert S.first(S.Status, bad)

    def test_a_bulky_chair(self):
        assert "bulky" in obj("chair")["tags"]


class TestWeight:
    def test_derived_weights(self):
        katana = obj("katana")
        assert katana["requires"] == {"TEC": 6}
        got = [
            R.weight(o)
            for o in (
                obj("pocket knife"),
                DUMBBELL,
                obj("baseball bat"),
                katana,
                {"name": "x", "tags": [], "weight": 3},
            )
        ]
        assert got == [1, 8, 5, 2, 3]

    def test_capacity_and_load(self, make_char):
        a = make_char("A", stats={"STR": 4})
        put(a, pack=items(["kitchen knife", "pocket knife"]), holding=obj("baseball bat"))
        assert R.capacity(a) == 10 and R.pack_load(a) == 3  # the hand doesn't count

    def test_room_for_one_more(self, make_char):
        a = make_char("A", stats={"STR": 4})
        put(a, pack=[dict(BIG_BAG, weight=7)])
        for name in ("kitchen knife", "pocket knife"):
            put(a, holding=obj(name))
            act(a, "stow")
        assert R.pack_load(a) == 10 and names(pack(a)) == ["big bag", "kitchen knife", "pocket knife"]
        put(a, holding=obj("baseball bat"))
        assert refused(a, "stow") == "no room for baseball bat (5): pack 10/10"

    def test_too_bulky(self, make_char):
        a = make_char("A", stats={"STR": 9})
        put(a, holding=obj("chair"))
        assert refused(a, "stow") == "chair is too bulky to stow"

    def test_an_overloaded_sheet(self):
        c = B.fighter(B.baseline())
        c["stats"]["STR"] = 2
        c["starting_status"]["pack"] = [copy.deepcopy(DUMBBELL)]
        errors, _ = B.lint_sheet(c)
        assert any("load 8 of 6" in e for e in errors)

    def test_a_bulky_starting_pack(self):
        c = B.fighter(B.baseline())
        c["starting_status"]["pack"] = [obj("chair")]
        errors, _ = B.lint_sheet(c)
        assert any("chair is too bulky" in e for e in errors)


# --------------------------------------------------------------------------- drawing, stowing, stashing


class TestDrawAndStow:
    def test_swapping_weapons(self, make_char):
        a = make_char("A", stats={"STR": 4})
        put(a, holding=obj("baseball bat"), pack=items(["kitchen knife"]))
        out = act(a, "draw", item=0)
        assert R.st(a)["holding"]["name"] == "kitchen knife" and names(pack(a)) == ["baseball bat"]
        assert out.has(EV.ItemDrawn, who="A", item="kitchen knife", stowed="baseball bat")

    def test_no_room_to_swap(self, make_char):
        a = make_char("A", stats={"STR": 3})
        put(a, holding=obj("baseball bat"), pack=items([FLASK, BIG_BAG]))
        assert R.capacity(a) == 8
        assert refused(a, "draw", item=0) == "no room for baseball bat (5): pack 4/8"

    def test_draw_with_an_empty_hand(self, make_char):
        a = make_char("A")
        put(a, pack=items([BANDAGE, "pocket knife"]))
        out = act(a, "draw", item=1)
        assert R.st(a)["holding"]["name"] == "pocket knife" and pack(a) == [BANDAGE]
        assert out.has(EV.ItemDrawn, who="A", item="pocket knife", stowed=None)

    def test_an_item_not_in_the_pack(self, make_char):
        a = make_char("A")
        put(a, pack=items(["pocket knife"]))
        assert refused(a, "draw", item=3) == "no such item in the pack"
        assert refused(a, "draw") == "needs --item"
        put(a, pack=[])
        assert refused(a, "draw", item=0) == "nothing in the pack"

    def test_stow_and_draw_in_a_clinch_but_not_prone(self, pair):
        a, b = pair
        put(a, holding=obj("pocket knife"), pack=items(["kitchen knife"]))
        clinch(a, b)
        assert refused(a, "stow") is None and refused(a, "draw", item=0) is None
        assert refused(a, "stash", object={"name": "small stone", "tags": ["light"]}) == "actor is in a clinch"
        put(a, conditions={"prone": None})
        assert refused(a, "stow") == "actor is on the ground" and refused(a, "draw", item=0) == "actor is on the ground"

    def test_nothing_to_stow(self, make_char):
        a = make_char("A")
        assert refused(a, "stow") == "nothing in hand to stow"

    def test_throwing_stays_hand_only(self, pair):
        a, b = pair
        put(a, pack=items(["small stone"]))
        assert refused(a, "throw_object", target=b)  # nothing in hand: draw first


class TestStash:
    def test_loot_with_a_weapon_in_hand(self, make_char, fight):
        a = make_char("A")
        if R.position(a) is None:
            R.place_scene(a, (4, 4), [a])
        put(a, holding=obj("baseball bat"))
        band = dict(copy.deepcopy(BANDAGE), at=list(R.position(a)))
        fight.state = fight.state.replace(ground=(band,))
        out = act(a, "stash", object=0)
        assert R.st(a)["holding"]["name"] == "baseball bat"
        assert pack(a) == [BANDAGE] and fight.state.ground == ()
        assert out.has(EV.ItemStowed, who="A", item="bandage", source="ground")

    def test_cant_stash_a_chair(self, make_char):
        a = make_char("A", stats={"STR": 9})
        assert refused(a, "stash", object=obj("chair")) == "chair is too bulky to stow"

    def test_into_the_pack(self, make_char, fight):
        a = make_char("A", stats={"STR": 5})
        if R.position(a) is None:
            R.place_scene(a, (4, 4), [a])
        put(a, holding=obj("baseball bat"))
        stone = dict(obj("small stone"), at=list(R.position(a)))
        fight.state = fight.state.replace(ground=(stone,))
        act(a, "stash", object=0)
        assert R.st(a)["holding"]["name"] == "baseball bat"
        assert names(pack(a)) == ["small stone"] and "at" not in pack(a)[0]
        assert not any(o["name"] == "small stone" for o in fight.state.ground)

    def test_pick_up_into_the_hand_is_unchanged(self, make_char):
        a = make_char("A")
        put(a, holding=obj("baseball bat"))
        assert refused(a, "pick_up", object={"name": "brick", "tags": []}) == "actor's hands are full"


# --------------------------------------------------------------------------- consumables from the pack


class TestUseFromThePack:
    def test_a_bandage_from_the_belt(self, make_char):
        a = make_char("A")
        put(a, holding=obj("baseball bat"), pack=items([BANDAGE]), conditions={"bleeding": [3]})
        put(a, stamina=6)
        out = act(a, "use_packed", item=0)
        s = R.st(a)
        assert "bleeding" not in s["conditions"] and s["holding"]["name"] == "baseball bat"
        assert pack(a) == [dict(BANDAGE, uses=1)]
        assert s["stamina"] == 6 + 1 - 2  # the turn's +1, then the cost of 2
        assert out.has(EV.ItemUsed, by="A", on="A", item="bandage", left=1)

    def test_used_up_it_leaves_the_pack(self, make_char):
        a = make_char("A")
        put(a, pack=items([dict(BANDAGE, uses=1), "pocket knife"]), conditions={"bleeding": [3]})
        act(a, "use_packed", item=0)
        assert names(pack(a)) == ["pocket knife"]

    def test_not_a_consumable(self, make_char):
        a = make_char("A")
        put(a, pack=items(["kitchen knife", BANDAGE]))
        assert refused(a, "use_packed", item=0) == "nothing to use in the pack"
        put(a, pack=items(["kitchen knife"]))
        assert refused(a, "use_packed", item=0) == "nothing consumable in the pack"

    def test_on_someone_next_to_them(self, pair):
        a, b = pair
        put(a, holding=obj("pocket knife"), pack=items([BANDAGE]))
        put(b, conditions={"bleeding": [3]})
        out = act(a, "use_packed_on", target=b, item=0)
        assert "bleeding" not in R.st(b)["conditions"] and R.st(a)["holding"]["name"] == "pocket knife"
        assert out.has(EV.ItemUsed, by="A", on="B", item="bandage", left=1)
        assert common("use_packed_on")["cost"] == 3 and not Q.rolls(common("use_packed_on"))


# --------------------------------------------------------------------------- down and dead


class TestDownAndDead:
    def test_knocked_down(self, pair):
        a, b = pair
        put(a, holding=obj("baseball bat"), pack=items([BANDAGE]), hp=2)
        hay = common("haymaker")
        b.session.resolve(
            R.Command(actor=b, action=hay, target=a, others=()),
            ScriptedDice({"attack": 9, "defense": 5, "damage": 4}, otherwise=1, spare=True),
        )
        assert R.st(a)["hp"] <= 0 and not R.dead(a)
        assert names(b.session.state.ground) == ["baseball bat"]
        assert pack(a) == [BANDAGE]

    def test_killed(self, pair):
        a, b = pair
        put(a, holding=obj("baseball bat"), pack=items([BANDAGE, "kitchen knife"]), hp=1, max_hp=4)
        cell = R.position(a)
        hay = common("haymaker")
        out = b.session.resolve(
            R.Command(actor=b, action=hay, target=a, others=()),
            ScriptedDice({"attack": 9, "defense": 5, "damage": 5}, otherwise=1, spare=True),
        )
        assert R.dead(a) and pack(a) == []
        ground = b.session.state.ground
        assert names(ground) == ["baseball bat", "bandage", "kitchen knife"]
        assert all(tuple(o["at"]) == tuple(cell) for o in ground)
        assert out.has(EV.PackDropped, who="A", items=("bandage", "kitchen knife"))
        assert "A's things spill on the floor" in N.beat(out) and "spill" not in N.summary(out)


# --------------------------------------------------------------------------- the fight state


class TestFightState:
    def test_a_version_5_fight_resumed(self, tmp_path):
        folder = tmp_path / "old"
        folder.mkdir()
        marco = B.fighter(B.baseline(name="Marco", fid="marco"))
        path = tmp_path / "marco.json"
        sheet = {k: v for k, v in marco.items() if not k.startswith("_")}
        path.write_text(json.dumps(sheet), encoding="utf-8")
        s = dict(copy.deepcopy(sheet["starting_status"]), hp=6)
        s.pop("pack", None)
        (folder / R.STATE).write_text(
            json.dumps({"version": 5, "fighters": {"marco": s}, "present": ["marco"], "ground": []}), encoding="utf-8"
        )
        session = R.open_fight(folder, sheets=[str(path)])
        st = session.state.fighters["marco"]
        assert st["hp"] == 6 and st["pack"] == []
        session.set_env(["wall"])
        assert state_of(folder)["version"] == 7

    def test_a_draw_replayed(self, make_char, fight):
        a = make_char("A")
        put(a, pack=items([BANDAGE, "pocket knife"]))
        fight.set_status(a, copy.deepcopy(R.st(a)))  # logged: the replay starts from it
        act(a, "draw", item=1)
        was = copy.deepcopy(fight.state.fighters["A"])
        got = R.replay(fight.folder).state.fighters["A"]
        assert got["holding"] == was["holding"] and got["pack"] == was["pack"]

    def test_the_item_is_in_the_command_log(self):
        cmd = R.Command(actor="A", action="draw", item=1)
        assert cmd.record()["item"] == 1 and R.Command.from_record(cmd.record()).item == 1
        assert "item" not in R.Command(actor="A", action="jab").record()


# --------------------------------------------------------------------------- words


class TestWords:
    def test_a_swap_in_words(self, make_char):
        a = make_char("Aida")
        put(a, holding=obj("baseball bat"), pack=items(["kitchen knife"]))
        out = act(a, "draw", item=0)
        assert "Aida draws the kitchen knife, putting the baseball bat away" in N.beat(out)

    def test_loot_in_words(self, make_char, fight):
        a = make_char("Aida")
        if R.position(a) is None:
            R.place_scene(a, (4, 4), [a])
        fight.state = fight.state.replace(ground=(dict(copy.deepcopy(BANDAGE), at=list(R.position(a))),))
        out = act(a, "stash", object=0)
        assert "Aida grabs the bandage and stashes it" in N.beat(out)
        quiet = dataclasses.replace(out, events=tuple(e for e in out.events if not isinstance(e, EV.ItemStowed)))
        assert N.summary(out) == N.summary(quiet)  # no notice: the summary is about the fight

    def test_stowing_and_dying_in_words(self, make_char):
        a = make_char("Aida")
        put(a, holding=obj("pocket knife"))
        out = act(a, "stow")
        assert "Aida puts the pocket knife away" in N.beat(out)
        quiet = dataclasses.replace(out, events=tuple(e for e in out.events if not isinstance(e, EV.ItemStowed)))
        assert N.summary(out) == N.summary(quiet)

    def test_no_digits(self, make_char):
        a = make_char("A")
        put(a, holding=obj("baseball bat"), pack=items(["kitchen knife"]))
        out = act(a, "draw", item=0)
        assert not any(ch.isdigit() for ch in N.summary(out))
        assert rec(out)["drawn"] == {"who": "A", "item": "kitchen knife", "stowed": "baseball bat"}


# --------------------------------------------------------------------------- the AI


def suggest(a, scene):
    return AI.suggest(a, scene, set(), deep=False)


def is_draw(r, name) -> bool:
    return r["action"]["id"] == "draw" and (r["object"] or {}).get("name") == name


class TestAI:
    def test_draw_the_better_weapon(self, make_char):
        a, b = make_char("A", stats={"STR": 6}), make_char("B")
        R.place_scene(a, (3, 4), [a, b])
        R.place_scene(b, (5, 4), [a, b])
        put(a, pack=items(["baseball bat"]))
        best = suggest(a, [a, b])[0]
        assert is_draw(best, "baseball bat"), AI.explain(best)

    def test_no_swapping_back(self, make_char, fight):
        a, b = make_char("A", stats={"STR": 6}), make_char("B")
        R.place_scene(a, (3, 4), [a, b])
        R.place_scene(b, (6, 4), [a, b])
        put(a, holding=obj("baseball bat"), pack=items(["kitchen knife"]))
        state, dice = fight.state, D.Dice(7)
        for _ in range(3):
            state, out = AI.play_turn(state, "A", dice)
            assert out is None or not out.has(EV.ItemDrawn, who="A", item="kitchen knife")

    def test_bandage_from_the_belt(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (1, 1), [a, b])
        R.place_scene(b, (8, 8), [a, b])
        put(a, holding=obj("baseball bat"), pack=items([BANDAGE]), conditions={"bleeding": [3, 3]})
        best = suggest(a, [a, b])[0]
        assert best["action"]["id"] == "use_packed" and best["object"]["name"] == "bandage", AI.explain(best)

    def test_nothing_to_stash(self, make_char, fight):
        a, b = make_char("A", stats={"STR": 1}), make_char("B")
        R.place_scene(a, (3, 4), [a, b])
        R.place_scene(b, (8, 4), [a, b])
        put(a, pack=[dict(BIG_BAG, weight=4)])
        assert R.pack_load(a) == R.capacity(a)
        fight.state = fight.state.replace(ground=(dict(copy.deepcopy(BANDAGE), at=[3, 4]),))
        stashes = [r for r in suggest(a, [a, b]) if r["action"]["id"] == "stash"]
        assert not [r for r in stashes if r["score"] > 0]

    def test_a_stash_is_worth_something_when_it_fits(self, make_char, fight):
        a, b = make_char("A", stats={"STR": 5}), make_char("B")
        R.place_scene(a, (3, 4), [a, b])
        R.place_scene(b, (8, 4), [a, b])
        put(a, holding=obj("baseball bat"))
        fight.state = fight.state.replace(ground=(dict(obj("kitchen knife"), at=[3, 4]),))
        parts = dict(next(r for r in suggest(a, [a, b]) if r["action"]["id"] == "stash")["parts"])
        assert parts["stashes kitchen knife"] == pytest.approx(
            AI.STASH_SHARE * AI.weapon_worth(a, obj("kitchen knife"))
        )


# --------------------------------------------------------------------------- the command line


class TestCLI:
    @pytest.fixture
    def cli(self, tmp_path, monkeypatch, capsys):
        sheet = B.fighter(B.baseline(name="A", fid="A"))
        sheet["starting_status"]["pack"] = [copy.deepcopy(BANDAGE), obj("kitchen knife")]
        path = tmp_path / "A.json"
        path.write_text(json.dumps({k: v for k, v in sheet.items() if not k.startswith("_")}), encoding="utf-8")
        folder = tmp_path / "cli"

        def run(*args):
            code = R.main(["--fight", str(folder), *args])
            return code, capsys.readouterr().out

        return path, run

    def test_drawing_by_name(self, cli):
        path, run = cli
        assert run("place", str(path), "4,4")[0] == 0
        code, out = run("act", str(path), "draw", "--item", "Kitchen Knife", "--seed", "1")
        assert code == 0, out
        assert json.loads(out)["actor_state"]["holding"] == "kitchen knife"
        code, out = run("status", str(path))
        assert json.loads(out)["A"]["pack"] == ["bandage ×2"]

    def test_not_in_the_pack(self, cli):
        path, run = cli
        assert run("place", str(path), "4,4")[0] == 0
        with pytest.raises(SystemExit, match=r"no 'rope' in A's pack \(in it: \['bandage', 'kitchen knife'\]\)"):
            run("act", str(path), "draw", "--item", "rope")
