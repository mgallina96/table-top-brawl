"""Death actions (the `death-actions` change): an action with `"trigger": "death"` fires by itself when its fighter
dies, as an `around` area from the cells they died on.

One test per Scenario of the `death-actions` spec. Synthetic fighters (every stat 5, 20 HP: dead below -10) on an open
room written to tmp_path; a kill is a 3d6 hit for 18 on someone at 1 HP; the dice are scripted by name, a death
action's attack as `attack:<its fighter>`.
"""

from __future__ import annotations

import json

import pytest

from conftest import ScriptedDice, action, use_grid
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S

OPEN = ["." * 12] * 10
KILLER = action(id="smash", name="smash", damage="3d6")
DROPPER = action(id="tap", name="tap", damage="1d6")


def burst(**kw) -> dict:
    """The spec's acid burst: an `around` 1 of END against AGI, 1d6 acid on a hit, the floor coated for 3 turns."""
    return {
        "id": "acid_burst",
        "name": "burst into acid",
        "description": "It bursts, spattering acid all around.",
        "category": "strike",
        "target": "area",
        "trigger": "death",
        "area": {"shape": "around", "size": 1},
        "roll": {"attack": "END", "defense": "AGI"},
        "on_hit": [{"step": "damage", "dice": "1d6", "type": "acid"}],
        "always": [{"step": "spill", "kind": "acid", "turns": 3, "damage": "1d4"}],
        **kw,
    }


def explosion(**kw) -> dict:
    """A blast of `around` 1, STR against AGI, 1d6 fire on a hit (30 with `damage="5d6"`); no spill."""
    dmg = kw.pop("damage", "1d6")
    return {
        "id": "explode",
        "name": "explode",
        "description": "It blows apart.",
        "category": "strike",
        "target": "area",
        "trigger": "death",
        "area": {"shape": "around", "size": 1},
        "roll": {"attack": "STR", "defense": "AGI"},
        "on_hit": [{"step": "damage", "dice": dmg, "type": "fire"}],
        **kw,
    }


@pytest.fixture
def room(tmp_path, fight):
    """An open 12 x 10 room (optionally with walls, `#`), the test's fight on it."""

    def make(rows=OPEN) -> dict:
        path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
        legend = {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}}
        path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": legend}), encoding="utf-8")
        grid = R.load_map(str(path))
        use_grid(fight, grid)
        return grid

    return make


def place(fight, *placed) -> None:
    for c, cell in placed:
        fight.place(c, cell)


def kill(fight, a, m, script=None):
    """`a` kills `m` (at 1 HP) with one hit for 18, the rest of the dice scripted by `script`: the outcome."""
    dice = ScriptedDice({"attack:A": 7, "defense:" + R.fid(m): 1, "damage": 18, **(script or {})})
    return fight.act(R.Command(actor=a, action=KILLER, target=m), dice)


def kinds(out) -> list[type]:
    return [type(e) for e in out.events]


# --------------------------------------------------------------------------- the field and its validation


def test_a_valid_death_action():
    """death-actions, "A valid death action": it validates."""
    assert S.action_errors(burst()) == []
    tpl = {"id": "blobling", "name": "Blobling", "stats": dict.fromkeys(R.STATS, 5), "actions": [burst()]}
    assert R.check_creature(tpl) is None


def test_size_zero():
    """death-actions, "Size zero": it validates, and an `around` of size 0 without `trigger` is rejected naming
    `area.size`."""
    assert S.action_errors(burst(area={"shape": "around", "size": 0})) == []
    plain = burst(area={"shape": "around", "size": 0})
    del plain["trigger"]
    (err,) = S.action_errors(plain)
    assert "area.size" in err


def test_not_an_area():
    """death-actions, "Not an area": `trigger` on an action against one opponent is rejected naming `trigger`."""
    a = burst(target="opponent", range=["striking"], always=[])
    del a["area"]
    (err,) = S.action_errors(a)
    assert err.startswith("trigger")


def test_not_around():
    """death-actions, "Not around": a burst is rejected, naming the shape."""
    (err,) = S.action_errors(burst(area={"shape": "burst", "size": 1, "aim_range": 4}))
    assert "trigger" in err and "burst" in err


def test_no_step_on_the_dead():
    """death-actions, "No step on the dead": a `self_damage` step (or a condition on self) is rejected naming it."""
    (err,) = S.action_errors(burst(on_hit=[{"step": "self_damage", "hp": 2}]))
    assert "self_damage" in err
    (err,) = S.action_errors(burst(on_hit=[{"step": "condition", "cond": "prone", "on": "self"}]))
    assert "condition" in err


def test_not_for_everyone():
    """death-actions, "Not for everyone": a death action in a setting's common actions is reported, naming it."""
    errors, _ = B.lint(burst(), [], scope="common")
    assert any("acid_burst" in e and "death action" in e for e in errors), errors
    errors, _ = B.lint(burst(), [], scope="creature", kind="humanoid")
    assert not any("death action" in e for e in errors), errors


# --------------------------------------------------------------------------- never taken


def test_refused(make_char, fight, room):
    """death-actions, "Refused": `why_not()` says "only as it dies"."""
    room()
    m, b = make_char("M", actions=[burst()]), make_char("B")
    place(fight, (m, (5, 5)), (b, (6, 5)))
    assert R.why_not(fight.state, R.Command(actor=m, action="acid_burst")) == "only as it dies"


def test_the_ai_never_picks_it(make_char, fight, room):
    """death-actions, "The AI never picks it": foes all around, the choice is not the death action."""
    room()
    m = make_char("M", actions=[burst()], side="blobs")
    foes = [make_char(n, side="hunters") for n in ("B", "C", "D")]
    place(fight, (m, (5, 5)), (foes[0], (6, 5)), (foes[1], (4, 5)), (foes[2], (5, 4)))
    scene = fight.state.view()
    moves = AI.suggest(scene.by_id["M"], list(scene.fighters), set(), scene.sides, deep=False)
    assert moves and moves[0]["action"]["id"] != "acid_burst"
    assert all(mv["action"]["id"] != "acid_burst" for mv in moves)


# --------------------------------------------------------------------------- firing


def test_killed_outright(make_char, fight, room):
    """death-actions, "Killed outright": M's `Died`, then a `LastAct` naming M and `acid_burst`, then the burst's
    events on B."""
    room()
    a, m, b = make_char("A", lethality="dead"), make_char("M", actions=[burst()], current={"hp": 1}), make_char("B")
    place(fight, (a, (4, 5)), (m, (5, 5)), (b, (6, 5)))
    out = kill(fight, a, m, {"attack:M": 9, "defense:A": 1, "defense:B": 1, "damage": [18, 2]})
    ks = kinds(out)
    last = out.first(EV.LastAct)
    assert (last.who, last.action) == ("M", "acid_burst")
    assert ks.index(EV.Died) < ks.index(EV.LastAct)
    after = out.events[ks.index(EV.LastAct) :]
    assert any(isinstance(e, EV.Attacked) and e.target == "B" for e in after)
    assert any(isinstance(e, EV.Damaged) and e.who == "B" for e in after)


def test_down_is_not_dead(make_char, fight, room):
    """death-actions, "Down is not dead": M hit to 0 HP goes down without dying: no `LastAct`."""
    room()
    a, m = make_char("A"), make_char("M", actions=[burst()], current={"hp": 1})
    place(fight, (a, (4, 5)), (m, (5, 5)))
    out = fight.act(R.Command(actor=a, action=DROPPER, target=m), ScriptedDice({"attack": 7, "defense": 1, "damage": 3}))
    assert out.has(EV.Down, who="M") and not out.has(EV.Died)
    assert not out.has(EV.LastAct)


def test_a_splitters_down_is_its_death(make_char, fight, room):
    """death-actions, "A splitter's down is its death": M, with a `split`, goes down without dying: its `Down`, then
    a `LastAct` naming M and `acid_burst`, then the burst's events on B, then its `Split`."""
    room()
    a = make_char("A")
    m = make_char("M", actions=[burst()], split={"into": [{"creature": "droplet"}]}, current={"hp": 1})
    b = make_char("B")
    place(fight, (a, (4, 5)), (m, (5, 5)), (b, (6, 5)))
    script = {"attack:A": 7, "defense:M": 1, "attack:M": 9, "defense:A": 1, "defense:B": 1, "damage": [3, 2]}
    out = fight.act(R.Command(actor=a, action=DROPPER, target=m), ScriptedDice(script))
    assert out.has(EV.Down, who="M") and not out.has(EV.Died, who="M")
    ks = kinds(out)
    last = out.first(EV.LastAct)
    assert (last.who, last.action) == ("M", "acid_burst")
    assert ks.index(EV.Down) < ks.index(EV.LastAct) < ks.index(EV.Split)
    after = out.events[ks.index(EV.LastAct) :]
    assert any(isinstance(e, EV.Damaged) and e.who == "B" for e in after)


def test_dies_later(make_char, fight, room):
    """death-actions, "Dies later": M, down and bleeding, dies of it at the end of its turn: its `LastAct` is there."""
    room()
    make_char("A")
    m = make_char("M", actions=[burst()], current={"hp": -10, "conditions": {"down": None, "bleeding": [3]}})
    place(fight, (m, (5, 5)))
    out = fight.upkeep(m, ScriptedDice({}, otherwise=1))
    assert out.has(EV.Died, who="M")
    assert out.first(EV.LastAct).who == "M"


def test_a_chain(make_char, fight, room):
    """death-actions, "A chain": M1's explosion kills M2, whose own fires: M1's `LastAct` then M2's, once each."""
    room()
    a = make_char("A", lethality="dead")
    m1 = make_char("M1", actions=[explosion(damage="5d6")], current={"hp": 5}, lethality="dead")
    m2 = make_char("M2", actions=[explosion(damage="5d6")], current={"hp": 5}, lethality="dead")
    place(fight, (a, (3, 5)), (m1, (4, 5)), (m2, (5, 5)))
    script = {"attack:A": 7, "attack:M1": 9, "defense": 1, "damage": [18, 30]}  # M2 catches nobody: no roll
    out = fight.act(R.Command(actor=a, action=KILLER, target=m1), ScriptedDice(script, otherwise=1))
    assert [e.who for e in out.of(EV.LastAct)] == ["M1", "M2"]
    assert out.has(EV.Died, who="M2")


def test_traits_hear_the_chain(make_char, fight, room):
    """death-actions, "Traits hear the chain": a ghoul 3 cells from its alpha killed by a death action: its
    `TraitFired` follows the death action's events."""
    room()
    leader_falls = {
        "id": "leader_falls",
        "name": "leader falls",
        "description": "The pack loses heart when its leader falls.",
        "on": "died",
        "who": {"tags": ["pack_leader"], "side": "ally"},
        "gives": {"cond": "demoralized"},
    }
    ghoul = make_char("Gnasher", tags=["ghoul"], side="ghouls", traits=[leader_falls])
    alpha = make_char("Alpha", tags=["ghoul", "pack_leader"], side="ghouls", current={"hp": 1})
    a = make_char("A", side="hunters", lethality="dead")
    m = make_char("M", actions=[explosion(damage="5d6")], side="hunters", current={"hp": 1}, lethality="dead")
    place(fight, (a, (2, 5)), (m, (3, 5)), (alpha, (4, 5)), (ghoul, (7, 5)))
    script = {"attack:A": 7, "defense:M": 1, "attack:M": 9, "defense": 1, "damage": [18, 30]}
    out = fight.act(R.Command(actor=a, action=KILLER, target=m), ScriptedDice(script, otherwise=1))
    assert out.has(EV.Died, who="Alpha")
    ks = kinds(out)
    fired = out.first(EV.TraitFired)
    assert fired is not None and (fired.who, fired.subject) == ("Gnasher", "Alpha")
    assert ks.index(EV.LastAct) < ks.index(EV.TraitFired)
    alpha_died = next(i for i, e in enumerate(out.events) if isinstance(e, EV.Died) and e.who == "Alpha")
    assert alpha_died < ks.index(EV.TraitFired)


def test_burst_and_split(make_char, fight, room):
    """death-actions, "Burst and split": a blob with a `split` and a spilling death action dies: its `LastAct` and
    `SpillLaid` before its `Split`."""
    room()
    a = make_char("A", lethality="dead")
    blob = make_char(
        "Blob", actions=[burst(area={"shape": "around", "size": 0})], split={"into": [{"creature": "droplet"}]},
        current={"hp": 1},
    )
    place(fight, (a, (4, 5)), (blob, (5, 5)))
    out = kill(fight, a, blob)
    ks = kinds(out)
    assert ks.index(EV.LastAct) < ks.index(EV.SpillLaid) < ks.index(EV.Split)


def test_nothing_changes_without_death_actions(make_char, fight, room, monkeypatch):
    """death-actions, "Nothing changes without death actions": a seeded fight draws the same dice and reaches the
    same states with the pass or without it."""
    from fights.engine import dice as D

    room()
    a, b = make_char("A", lethality="dead"), make_char("B", lethality="dead")
    place(fight, (a, (3, 3)), (b, (4, 3)))
    start = fight.state

    def play() -> tuple[list, list]:
        state, dice, states = start, D.Dice(11, record=True), []
        for i in range(16):
            me, them = ("A", "B") if i % 2 == 0 else ("B", "A")
            if not R.can_act(state.view().by_id[me]):
                state, _ = R.upkeep(state, me, dice)
            else:
                state, _ = R.resolve(state, R.Command(actor=me, action=KILLER, target=them), dice)
            states.append(state.fighters)
        return [tuple(x) for x in dice.asked], states

    with_pass = play()
    monkeypatch.setattr(R, "fire_death_actions", lambda *_a, **_k: None)
    assert play() == with_pass


# --------------------------------------------------------------------------- how a death action plays


def test_the_puddle_where_it_fell(make_char, fight, room):
    """death-actions, "The puddle where it fell": (5,5) holds an acid spill, `left` 3 and `by` M; no attack rolled."""
    room()
    a = make_char("A", lethality="dead")
    m = make_char("M", actions=[burst(area={"shape": "around", "size": 0})], current={"hp": 1})
    place(fight, (a, (3, 5)), (m, (5, 5)))
    out = fight.act(
        R.Command(actor=a, action=action(id="shot", name="shot", damage="3d6", range=["near", "striking", "clinch"]),
                  target=m),
        ScriptedDice({"attack:A": 7, "defense:M": 1, "damage": 18}),
    )
    spills = {tuple(x["at"]): x for x in fight.state.spills}
    assert set(spills) == {(5, 5)} and spills[(5, 5)]["left"] == 3 and spills[(5, 5)]["by"] == "M"
    assert not out.has(EV.Attacked, actor="M")


def test_a_ring_and_the_middle(make_char, fight, room):
    """death-actions, "A ring and the middle": the nine floor cells from (4,4) to (6,6) hold a spill each."""
    grid = room()
    m = make_char("M", actions=[burst()])
    place(fight, (m, (5, 5)))
    assert set(R.area_cells(fight.state.view().by_id["M"], burst(), None, grid, dying=True)) == {
        (x, y) for x in (4, 5, 6) for y in (4, 5, 6)
    }
    a = make_char("A", lethality="dead")
    fight.set_status(m, {**m.status, "hp": 1})
    place(fight, (a, (5, 3)))
    rng = action(id="shot", name="shot", damage="3d6", range=["near", "striking", "clinch"])
    fight.act(R.Command(actor=a, action=rng, target=m), ScriptedDice({"attack:A": 7, "defense:M": 1, "damage": 18}))
    assert {tuple(x["at"]) for x in fight.state.spills} == {(x, y) for x in (4, 5, 6) for y in (4, 5, 6)}


def test_the_blast_catches_friend_and_foe(make_char, fight, room):
    """death-actions, "The blast catches friend and foe": A hit for 5, C not hit, the attack is M's STR plus 6."""
    room()
    k = make_char("K", lethality="dead", side="hunters")
    a = make_char("A", side="hunters")
    m = make_char("M", actions=[explosion()], side="mechs", current={"hp": 1})
    c = make_char("C", side="mechs")
    place(fight, (k, (5, 7)), (m, (5, 5)), (a, (6, 5)), (c, (5, 4)))
    rng = action(id="shot", name="shot", damage="3d6", range=["near", "striking", "clinch"])
    script = {"attack:K": 7, "defense:M": 1, "attack:M": 6, "defense:A": 3, "defense:C": 9, "damage": [18, 5]}
    hp_a = R.st(a)["hp"]
    out = fight.act(R.Command(actor=k, action=rng, target=m), ScriptedDice(script))
    hit_a = out.first(EV.Attacked, actor="M", target="A")
    assert hit_a.result != "miss" and hit_a.attack.total == 5 + 6
    assert out.first(EV.Attacked, actor="M", target="C").result == "miss"
    assert R.st(a)["hp"] == hp_a - 5


def test_no_penalty_for_being_dead(make_char, fight, room):
    """death-actions, "No penalty for being dead": prone and wounded, `to_hit` 1: the attack is stat + die + 1."""
    room()
    a = make_char("A", lethality="dead")
    m = make_char(
        "M", actions=[explosion(roll={"attack": "STR", "defense": "AGI", "to_hit": 1})], current={"hp": 1, "conditions": {"prone": None, "wounded": None}}
    )
    b = make_char("B")
    place(fight, (a, (4, 5)), (m, (5, 5)), (b, (6, 5)))
    out = kill(fight, a, m, {"attack:M": 4, "defense:A": 1, "defense:B": 1, "damage": [18, 2]})
    att = out.first(EV.Attacked, actor="M")
    assert att.attack.total == 5 + 4 + 1
    assert [label for label, _ in att.attack.parts] == ["d10", "STR", "to hit"]


def test_walls_shield(make_char, fight, room):
    """death-actions, "Walls shield": B at (7,5) behind a wall at (6,5) is not caught from (5,5) (an `around` 2 here, so
    only the wall keeps B out)."""
    grid = room(["." * 12] * 5 + ["......#....."] + ["." * 12] * 4)
    m, b = make_char("M", actions=[explosion(area={"shape": "around", "size": 2})]), make_char("B")
    place(fight, (m, (5, 5)), (b, (7, 5)))
    cells = R.area_cells(fight.state.view().by_id["M"], explosion(area={"shape": "around", "size": 2}), None, grid,
                         dying=True)
    assert (6, 5) not in cells and (7, 5) not in cells


# --------------------------------------------------------------------------- words


def test_the_line(make_char, fight, room):
    """death-actions, "The line": a line on Blobling 1 naming the burst, no digits, no "turn", before the spill's."""
    room()
    a = make_char("A", lethality="dead")
    m = make_char("Blobling 1", file="M.json", actions=[burst(area={"shape": "around", "size": 0})], current={"hp": 1})
    place(fight, (a, (3, 5)), (m, (5, 5)))
    rng = action(id="shot", name="shot", damage="3d6", range=["near", "striking", "clinch"])
    out = fight.act(R.Command(actor=a, action=rng, target=m), ScriptedDice({"attack:A": 7, "defense:M": 1, "damage": 18}))
    text = N.summary(out)
    assert "As it dies, Blobling 1 bursts into acid" in text, text
    assert "turn" not in text.lower()
    tail = text[text.index("As it dies") :]
    assert not any(ch.isdigit() for ch in tail.replace("Blobling 1", ""))
    assert tail.index("bursts into acid") < tail.index("hisses")
    assert {"type": "LastAct", "who": "M", "action": "acid_burst", "name": "burst into acid"} in N.record(out)["events"]


def test_the_turns_own_record_stays_the_actors(make_char, fight, room):
    """The burst's rolls and area are not the killer's: the turn's record keeps the shot's roll, result and target."""
    room()
    a, m, b = make_char("A", lethality="dead"), make_char("M", actions=[burst()], current={"hp": 1}), make_char("B")
    place(fight, (a, (4, 5)), (m, (5, 5)), (b, (6, 5)))
    out = kill(fight, a, m, {"attack:M": 9, "defense:A": 1, "defense:B": 1, "damage": [18, 2]})
    rec = N.record(out)
    assert rec["target"] == "M" and rec["attack_roll"] == 12 and "area" not in rec
    assert rec["result"] == out.result == "crit"
    assert "As it dies, M bursts into acid" in rec["summary"]
    assert "As it dies" not in rec["summary"].split("M is dead")[0]


# --------------------------------------------------------------------------- the map


def test_the_map_shows_a_death_actions_flames_and_spray(make_char, fight, room):
    """marks.struck_areas() gives each area its action: a mech's fiery blast and a blobling's spray after a kill, and
    the animation plays the blast's flames after the killing blow."""
    from fights.engine import marks as MK
    from fights.present.map import draw as MD

    grid = room()
    a = make_char("A", lethality="dead")
    fiery = explosion(on_hit=[{"step": "damage", "dice": "1d6", "type": "fire"}, {"step": "condition", "cond": "burning"}])
    m = make_char("M", actions=[fiery], current={"hp": 1})
    b = make_char("B")
    place(fight, (a, (4, 5)), (m, (5, 5)), (b, (6, 5)))
    before_state, before = fight.state, fight.state.view().fighters
    command = R.Command(actor=a, action=KILLER, target=m)
    out = fight.act(command, ScriptedDice({"attack:A": 7, "defense:M": 1, "attack:M": 9, "defense:A": 1, "defense:B": 1, "damage": [18, 2]}))
    fire = MK.fire_areas(before_state, out, command)
    assert [(f.shape, f.origin) for f in fire] == [("around", (5, 5))]
    assert MK.spill_areas(before_state, out, command) == ()
    anim = MD.build_animation(out, before, fight.state.view().fighters, grid, fire=fire)
    assert any(f.fire == tuple(fire) for f in anim)


def test_an_upkeeps_death_action_sprays(make_char, fight, room):
    """A death on a skipped turn (no command): its death action's spray is still the turn's."""
    from fights.engine import marks as MK

    room()
    make_char("A")
    m = make_char("M", actions=[burst()], current={"hp": -10, "conditions": {"down": None, "bleeding": [3]}})
    place(fight, (m, (5, 5)))
    before_state = fight.state
    out = fight.upkeep(m, ScriptedDice({}, otherwise=1))
    (spray,) = MK.spill_areas(before_state, out, None)
    assert spray.kind == "acid" and spray.origin == (5, 5)
