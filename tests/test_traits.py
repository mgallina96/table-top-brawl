"""Traits (the `traits` change): passive features that react to deaths and downs nearby with a condition.

Synthetic fighters (every stat 5) on an open room; a kill is a 3d6 hit for 18 on someone at 1 HP.
"""

from __future__ import annotations

import json

import pytest

from conftest import ScriptedDice, action, use_grid, working
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S
from test_editor import data

OPEN = ["." * 16] * 10
KILL = {"attack": 7, "defense": 6, "damage": 18}
KILLER = {"damage": "3d6"}
DROP = {"attack": 7, "defense": 6, "damage": 3}
DROPPER = {"damage": "1d6"}
LEADER_FALLS = {
    "id": "leader_falls",
    "name": "leader falls",
    "description": "The pack loses heart when its leader falls.",
    "on": "died",
    "who": {"tags": ["pack_leader"], "side": "ally"},
    "gives": {"cond": "demoralized"},
}
BLOODLUST = {
    "id": "bloodlust",
    "name": "bloodlust",
    "description": "A kill that isn't one of the pack drives them wild.",
    "on": "died",
    "who": {"not_tags": ["ghoul"]},
    "gives": {"cond": "bloodlust"},
}
GHOUL = {"tags": ["ghoul"], "side": "ghouls", "traits": [LEADER_FALLS, BLOODLUST]}


@pytest.fixture
def room(tmp_path, fight):
    path = tmp_path / "room.json"
    path.write_text(json.dumps({"name": "Room", "rows": OPEN, "legend": {}}), encoding="utf-8")
    grid = R.load_map(str(path))
    use_grid(fight, grid)
    return grid


def place(fight, *placed):
    for c, cell in placed:
        fight.place(c, cell)


def kill(fight, a, b):
    """`a` kills `b` (at 1 HP) with one hit: the outcome."""
    return fight.act(R.Command(actor=a, action=action(**KILLER), target=b), ScriptedDice(KILL, otherwise=1))


def conds(c):
    return R.st(c)["conditions"]


# --------------------------------------------------------------------------- the model


def test_a_valid_trait():
    """traits, "A valid trait": it validates, with within 5 and side any."""
    t = S.Trait.model_validate(BLOODLUST)
    assert t.within == 5 and t.who.side == "any" and t.who.not_tags == ["ghoul"]
    tpl = {"id": "ghoul", "name": "Ghoul", "stats": dict.fromkeys(R.STATS, 5), "traits": [BLOODLUST]}
    assert R.check_creature(tpl) is None


def test_an_unknown_condition():
    """traits, "An unknown condition": rejected, naming the condition."""
    assert S.errors(S.Trait, {**BLOODLUST, "gives": {"cond": "frenzied"}}) == [
        "gives.cond: unknown condition 'frenzied'"
    ]


def test_an_unknown_trigger():
    """traits, "An unknown trigger": rejected, naming the accepted triggers."""
    (err,) = S.errors(S.Trait, {**BLOODLUST, "on": "hurt"})
    assert "'died'" in err and "'down'" in err


def test_unknown_keys_and_duplicate_ids():
    assert S.errors(S.Trait, {**BLOODLUST, "zap": 1}) == ["unknown fields ['zap']"]
    tpl = {"id": "ghoul", "name": "Ghoul", "stats": dict.fromkeys(R.STATS, 5), "traits": [BLOODLUST, BLOODLUST]}
    assert "duplicate trait ids ['bloodlust']" in R.check_creature(tpl)


def test_a_creature_passes_its_traits_on():
    tpl = {"id": "ghoul", "name": "Ghoul", "stats": dict.fromkeys(R.STATS, 5), "traits": [BLOODLUST]}
    assert R.creature_sheet(tpl, "Ghoul 1")["traits"] == [BLOODLUST]


def test_demoralized_attacks_worse(make_char, fight, room):
    """traits, "Demoralized attacks worse": the attack roll carries -2 from demoralized."""
    a, b = make_char("A", current={"conditions": {"demoralized": 3}}), make_char("B")
    place(fight, (a, (3, 3)), (b, (4, 3)))
    dice = ScriptedDice({"attack": 9, "defense": 6, "damage": 3}, otherwise=1)
    out = fight.act(R.Command(actor=a, action=action(**DROPPER), target=b, others=()), dice)
    roll = out.first(EV.Attacked).attack
    assert ("demoralized", -2) in roll.parts
    assert R.CONDITIONS["bloodlust"] == (3, 1, 3) and R.CONDITIONS["demoralized"] == (-2, 0, 3)


# --------------------------------------------------------------------------- firing


@pytest.fixture
def pack(make_char):
    """A ghoul (both traits), its alpha (a pack leader at 1 HP) and a hunter (side hunters) who kills."""
    ghoul = make_char("Gnasher", **GHOUL)
    alpha = make_char("Alpha", tags=["ghoul", "pack_leader"], side="ghouls", current={"hp": 1})
    hunter = make_char("Hunter", side="hunters", lethality="dead")
    return ghoul, alpha, hunter


def test_the_alpha_falls(fight, room, pack):
    """traits, "The alpha falls": demoralized for 3 turns, and a TraitFired naming the ghoul, the trait, the alpha."""
    ghoul, alpha, hunter = pack
    place(fight, (ghoul, (2, 2)), (alpha, (5, 2)), (hunter, (6, 2)))
    out = kill(fight, hunter, alpha)
    assert out.has(EV.Died, who="Alpha")
    assert conds(ghoul)["demoralized"] == 3
    fired = out.first(EV.TraitFired)
    assert (fired.who, fired.trait, fired.subject) == ("Gnasher", "leader_falls", "Alpha")
    assert out.has(EV.ConditionApplied, who="Gnasher", condition="demoralized", cause="trait")
    assert "bloodlust" not in conds(ghoul)  # a ghoul died: no bloodlust


def test_too_far(fight, room, pack):
    """traits, "Too far": the alpha killed 7 cells from the ghoul gives nothing."""
    ghoul, alpha, hunter = pack
    place(fight, (ghoul, (0, 2)), (alpha, (7, 2)), (hunter, (8, 2)))
    out = kill(fight, hunter, alpha)
    assert out.has(EV.Died, who="Alpha") and not out.has(EV.TraitFired)
    assert conds(ghoul) == {}


def test_a_foes_leader_doesnt_count(make_char, fight, room):
    """traits, "A foe's leader doesn't count": a pack leader on the other side killed next to the ghoul."""
    ghoul = make_char("Gnasher", **GHOUL, lethality="dead")
    boss = make_char("Boss", tags=["ghoul", "pack_leader"], side="rivals", current={"hp": 1})
    place(fight, (ghoul, (2, 2)), (boss, (3, 2)))
    out = kill(fight, ghoul, boss)
    assert out.has(EV.Died, who="Boss") and not out.has(EV.TraitFired)
    assert "demoralized" not in conds(ghoul)


def test_bloodlust(make_char, fight, room):
    """traits, "Bloodlust": a human killed 2 cells from the ghoul: bloodlust, attack +3 and defense +1, 3 turns."""
    ghoul = make_char("Gnasher", **GHOUL)
    human = make_char("Human", side="hunters", current={"hp": 1})
    other = make_char("Other", side="ghouls", lethality="dead")
    place(fight, (ghoul, (2, 2)), (human, (4, 2)), (other, (5, 2)))
    out = kill(fight, other, human)
    assert out.first(EV.TraitFired).trait == "bloodlust"
    assert conds(ghoul)["bloodlust"] == 3
    assert R.CONDITIONS["bloodlust"][:2] == (3, 1)


def test_bloodlust_on_the_ghouls_own_kill_lasts_its_turns(make_char, fight, room):
    """The actor's own kill: the pass runs after their end of turn, so the condition isn't ticked that turn."""
    ghoul = make_char("Gnasher", **GHOUL, lethality="dead")
    human = make_char("Human", side="hunters", current={"hp": 1})
    place(fight, (ghoul, (2, 2)), (human, (3, 2)))
    kill(fight, ghoul, human)
    assert conds(ghoul)["bloodlust"] == 3


def test_not_for_a_ghouls_death(make_char, fight, room):
    """traits, "Not for a ghoul's death": a ghoul killed next to another ghoul: no bloodlust."""
    ghoul = make_char("Gnasher", **GHOUL)
    other = make_char("Biter", tags=["ghoul"], side="ghouls", current={"hp": 1})
    hunter = make_char("Hunter", side="hunters", lethality="dead")
    place(fight, (ghoul, (2, 2)), (other, (3, 2)), (hunter, (4, 2)))
    out = kill(fight, hunter, other)
    assert out.has(EV.Died, who="Biter") and not out.has(EV.TraitFired)


def test_refreshed_not_stacked(make_char, fight, room):
    """traits, "Refreshed, not stacked": 1 turn of bloodlust left, a second human killed: 3 turns, +3 not +6."""
    ghoul = make_char("Gnasher", **GHOUL, current={"conditions": {"bloodlust": 1}})
    human = make_char("Human", side="hunters", current={"hp": 1})
    other = make_char("Other", side="ghouls", lethality="dead")
    place(fight, (ghoul, (2, 2)), (human, (4, 2)), (other, (5, 2)))
    kill(fight, other, human)
    assert conds(ghoul)["bloodlust"] == 3
    assert R.mods(ghoul) == (3, 1)


def test_a_down(make_char, fight, room):
    """traits, "A down": a `down` trait fires on someone going down nearby without dying."""
    watcher = make_char("Watcher", traits=[{**BLOODLUST, "id": "scent", "on": "down"}])
    human = make_char("Human", side="hunters", current={"hp": 1})
    hitter = make_char("Hitter")
    place(fight, (watcher, (2, 2)), (human, (4, 2)), (hitter, (5, 2)))
    dice = ScriptedDice({"attack": 7, "defense": 6, "damage": 3}, otherwise=1)
    out = fight.act(R.Command(actor=hitter, action=action(**DROPPER), target=human), dice)
    assert out.has(EV.Down, who="Human") and not out.has(EV.Died)
    fired = out.first(EV.TraitFired)
    assert (fired.who, fired.trait, fired.on) == ("Watcher", "scent", "down")


def test_down_and_dead_in_one_turn_is_died_only(make_char, fight, room):
    """traits, "A down": who went down and died in one turn counts as died: a `down` trait doesn't fire for them."""
    watcher = make_char("Watcher", traits=[{**BLOODLUST, "id": "scent", "on": "down"}, BLOODLUST])
    make_char("Human")
    place(fight, (watcher, (2, 2)))
    with working(fight) as sc:
        human = sc.by_id["Human"]
        sc.by_id["Watcher"].status["position"], human.status["position"] = [2, 2], [3, 2]
        ev = EV.Events()
        ev.emit(EV.Down(who="Human"))
        ev.emit(EV.Died(who="Human"))
        R.fire_traits(ev, sc.fighters, None, None)
    assert [e.trait for e in ev.of(EV.TraitFired)] == ["bloodlust"]


def test_out_cold_doesnt_react(make_char, fight, room):
    """traits, "Out cold doesn't react": an unconscious ghoul next to a human who is killed."""
    ghoul = make_char("Gnasher", **GHOUL, current={"conditions": {"unconscious": 3}})
    human = make_char("Human", side="hunters", current={"hp": 1})
    other = make_char("Other", side="ghouls", lethality="dead")
    place(fight, (ghoul, (2, 2)), (human, (3, 2)), (other, (4, 2)))
    out = kill(fight, other, human)
    assert out.has(EV.Died, who="Human") and not out.has(EV.TraitFired)
    assert "bloodlust" not in conds(ghoul)


def test_nothing_changes_without_traits(make_char, fight, room, monkeypatch):
    """traits, "Nothing changes without traits": a seeded fight plays the same dice and states with the pass or not."""
    a, b = make_char("A", lethality="dead"), make_char("B", lethality="dead")
    place(fight, (a, (3, 3)), (b, (4, 3)))
    start = fight.state

    def play() -> tuple[list, list]:
        state, dice, states = start, R.D.Dice(11, record=True), []
        for i in range(12):
            me, them = ("A", "B") if i % 2 == 0 else ("B", "A")
            if not R.can_act(state.view().by_id[me]):
                state, _ = R.upkeep(state, me, dice)
            else:
                state, _ = R.step(state, R.Command(actor=me, action=action(**KILLER), target=them), dice)
            states.append(state.fighters)
        return [tuple(x) for x in dice.asked], states

    with_pass = play()
    monkeypatch.setattr(R, "fire_traits", lambda *_a, **_k: None)
    assert play() == with_pass


def test_a_beat(fight, room, pack):
    """traits, "A beat": the log's line names the ghoul and the alpha, with no digits."""
    ghoul, alpha, hunter = pack
    place(fight, (ghoul, (2, 2)), (alpha, (5, 2)), (hunter, (6, 2)))
    out = kill(fight, hunter, alpha)
    words = "Gnasher loses heart as Alpha falls"
    assert words in N.beat(out) and words in N.summary(out)
    assert not any(ch.isdigit() for ch in N.summary(out))


# --------------------------------------------------------------------------- on screen


def test_shown(tmp_path):
    """traits, "Shown": a ghoul's traits, names and descriptions, in the details (the target's) and the roster."""
    from fights import fight as F
    from fights.present.fight import setup as FS
    from fights.present.fight.screen import FightPresenter
    from present import Harness

    from conftest import sheet

    paths = []
    for name, extra in (("Gnasher", {**GHOUL, "initiative": 0}), ("Hunter", {"side": "hunters", "initiative": 30})):
        data = sheet(name, actions=[], **extra)
        del data["_id"]
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        paths.append(str(path))
    p = F.parser()
    alley = str(R.MAPS_PATH / "alley.json")
    args = p.parse_args([*paths, "--map", alley, "--auto-place", "--logs", str(tmp_path / "logs"), "--seed", "3"])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    fp = FightPresenter(FS.fight_setup(p, args))
    h = Harness(fp, (160, 45))
    assert fp.actor["name"] == "Hunter" and fp.selected_target()["name"] == "Gnasher"
    assert "traits: leader falls, bloodlust" in [words for c in fp.roster_cards for _, words in c.details]
    detail = h.text("detail")
    assert f"leader falls: {LEADER_FALLS['description']}" in detail
    assert f"bloodlust: {BLOODLUST['description']}" in detail


def test_kept_by_the_editor(data):
    """traits, "Kept by the editor": a creature with traits opened, renamed and saved keeps the same traits."""
    from test_editor_presenter import editor

    d = data
    path = d / "common_creatures" / "creatures.json"
    pool = json.loads(path.read_text(encoding="utf-8"))
    wolf = next(t for t in pool["creatures"] if t["id"] == "wolf")
    wolf["traits"] = [LEADER_FALLS, BLOODLUST]
    path.write_text(json.dumps(pool, indent=2), encoding="utf-8")
    h = editor(d)
    o = next(o for o in h.presenter.model.owners if o.scope == "creature" and o.label == "Wolf")
    h.tree_to("tree", f"owner:{o.key}")
    assert json.loads(h.find("f-traits").value) == [LEADER_FALLS, BLOODLUST]
    h.set_field("f-name", "Grey Wolf")
    h.press("ctrl+s")
    saved = next(t for t in json.loads(path.read_text(encoding="utf-8"))["creatures"] if t["id"] == "wolf")
    assert saved["name"] == "Grey Wolf" and saved["traits"] == [LEADER_FALLS, BLOODLUST]
    h.set_field("f-traits", json.dumps([BLOODLUST]))
    assert o.creature["traits"] == [BLOODLUST]
    h.set_field("f-traits", "[{")  # half typed: nothing written
    assert o.creature["traits"] == [BLOODLUST]


def test_the_skill_builds_a_sheet_with_traits():
    """The brawl-character builder takes `traits` and refuses a bad one, as the engine does."""
    import importlib.util  # noqa: PLC0415

    from test_shipped_data import SKILL_SCRIPTS  # noqa: PLC0415

    spec = importlib.util.spec_from_file_location("build_character_traits", SKILL_SCRIPTS / "build_character.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    draft = {"name": "Marta Ferri", "tier": "fit", "style": "grappler",
             "reasons": dict.fromkeys(("STR", "AGI", "END", "TEC", "WIT", "NRV"), "why"),
             "stats": {"STR": 8, "AGI": 5, "END": 7, "TEC": 4, "WIT": 5, "NRV": 4}, "actions": []}  # fmt: skip
    char, errors, _ = b.build({**draft, "traits": [BLOODLUST]})
    assert not errors and char["traits"] == [BLOODLUST]
    assert S.errors(S.Sheet, char) == []
    _, errors, _ = b.build({**draft, "traits": [{**BLOODLUST, "gives": {"cond": "frenzied"}}]})
    assert any("gives.cond" in e for e in errors)
    assert set(b.CONDITIONS) <= set(R.CONDITIONS)
