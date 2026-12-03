"""Creature splits (the `creature-split` change): a fighter with a `split` that goes down or dies leaves the fight, and
fresh creatures of another template take its place.

The fixtures' splitters (tests/fixtures/data/common/creatures/splitters.json): `mother_blob` (huge) into two `blob`,
`blob` (large, 20 HP) into two `droplet` (medium, 6 HP), which doesn't split. A drop is a 1d6 hit for 3 on a blob at
1 HP; a kill is a 3d6 hit for 18.
"""

from __future__ import annotations

import json

import pytest

from conftest import ScriptedDice, action, clinch, initiative, spawn_creature, state_of, use_grid
from fight_harness import settled
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import objectives as OB
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import split as SP
from test_fight import RecordingApp, choose, run_app

OPEN = ["." * 16] * 10
DROP = {"attack": 7, "defense": 6, "damage": 3}
KILL = {"attack": 7, "defense": 6, "damage": 18}
HIT = action(damage="1d6")
SMASH = action(id="smash", name="smash", damage="3d6")
STATS = dict.fromkeys(R.STATS, 5)


@pytest.fixture
def room(tmp_path, fight):
    """An open 16 x 10 room, the test's fight on it."""
    path = tmp_path / "room.json"
    path.write_text(json.dumps({"name": "Room", "rows": OPEN, "legend": {}}), encoding="utf-8")
    grid = R.load_map(str(path))
    use_grid(fight, grid)
    return grid


@pytest.fixture
def den(tmp_path):
    return tmp_path / "den"


def spawned(fight, den, cid="blob", cell=(4, 4), hp=None, **status):
    """A creature of the fixtures spawned into `den`, joined to the fight and placed (its HP set when given)."""
    (c,) = spawn_creature(fight, cid, den)
    fight.place(c, cell)
    if hp is not None or status:
        s = dict(c.status, **status)
        if hp is not None:
            s["hp"] = hp
        fight.set_status(c, s)
    return c


def hit(fight, a, b, dice=DROP, act=HIT):
    """`a` hits `b` once with scripted dice: the outcome."""
    return fight.act(R.Command(actor=a, action=act, target=b), ScriptedDice(dice, otherwise=1))


# --------------------------------------------------------------------------- the split field


def test_a_valid_split():
    """creature-split, "A valid split": it validates, with count 2."""
    tpl = {"id": "blob", "name": "Blob", "stats": STATS, "split": {"into": "droplet"}}
    assert R.check_creature(tpl) is None
    assert S.Split.model_validate({"into": "droplet"}).count == 2
    assert R.creature_sheet(tpl, "Blob 1")["split"] == {"into": "droplet"}


def test_too_many():
    """creature-split, "Too many": a count of 5 is rejected, naming count."""
    tpl = {"id": "blob", "name": "Blob", "stats": STATS, "split": {"into": "droplet", "count": 5}}
    assert R.check_creature(tpl) == "split.count must be an integer from 1 to 4"
    assert S.errors(S.Split, {"into": "droplet", "text": "into 2 bits"}) == [
        "text must have no digits (the narrator's words carry no numbers)"
    ]
    assert S.errors(S.Split, {"into": "droplet", "zap": 1}) == ["unknown fields ['zap']"]


def test_an_unknown_template():
    """creature-split, "An unknown template": the lint reports `nothing_here` as no creature template."""
    tpl = {"id": "blob", "name": "Blob", "description": "ooze", "stats": STATS, "split": {"into": "nothing_here"}}
    errors, _ = B.lint_creature(tpl, ["droplet"], {"droplet": {"id": "droplet"}})
    assert errors == ["split.into: 'nothing_here' is no creature template"]


def test_a_loop():
    """creature-split, "A loop": blob into droplet and droplet into blob is reported, naming both."""
    blob = {"id": "blob", "name": "Blob", "description": "ooze", "stats": STATS, "split": {"into": "droplet"}}
    drop = {"id": "droplet", "name": "Droplet", "description": "ooze", "stats": STATS, "split": {"into": "blob"}}
    errors, _ = B.lint_creature(blob, ["droplet"], {"droplet": drop})
    assert errors == ["split chain loops: blob -> droplet -> blob"]
    assert B.lint_creature(dict(drop, split=None), ["blob"], {"blob": blob})[0] == []


def test_the_fixture_chain_lints_clean():
    assert B.common_library_errors() == []


# --------------------------------------------------------------------------- the rules emit it


def test_down_splits(make_char, fight, room, den):
    """creature-split, "Down splits": a Split naming the blob, droplet and 2, after its Down."""
    a, b = make_char("A"), spawned(fight, den, hp=1)
    fight.place(a, (3, 4))
    out = hit(fight, a, b)
    (sp,) = out.of(EV.Split)
    assert (sp.who, sp.into, sp.count, sp.name) == (R.fid(b), "droplet", 2, "Droplet")
    kinds = [type(e) for e in out.events]
    assert kinds.index(EV.Split) > kinds.index(EV.Down)
    assert R.fid(b) in fight.state.present  # the rules only say it: the host takes it out


def test_down_and_dead_in_one_turn(make_char, fight, room, den):
    """creature-split, "Down and dead in one turn": exactly one Split for it."""
    a, b = make_char("A"), spawned(fight, den, hp=1)
    fight.place(a, (3, 4))
    out = hit(fight, a, b, KILL, action(damage="3d6"))
    assert out.has(EV.Died)  # straight past minus half: Died, with no Down of its own
    assert len(out.of(EV.Split)) == 1


def test_its_own_turn(make_char, fight, room, den):
    """creature-split, "Its own turn": a bleeding blob at 1 HP goes down at the end of its own turn, and splits."""
    a, b = make_char("A"), spawned(fight, den, hp=1, conditions={"bleeding": [3]})
    fight.place(a, (3, 4))
    slam = next(x for x in R.all_actions(b) if x["id"] == "slam")
    out = fight.act(R.Command(actor=b, action=slam, target=a), ScriptedDice({"attack": 1, "defense": 9}, otherwise=1))
    assert out.result == "miss" and out.has(EV.Down, who=R.fid(b))
    assert [e.who for e in out.of(EV.Split)] == [R.fid(b)]


def test_its_skipped_turn(make_char, fight, room, den):
    """A blob out cold that bleeds down on its skipped turn splits in that turn's outcome."""
    make_char("A")
    b = spawned(fight, den, hp=1, conditions={"bleeding": [3], "unconscious": 3})
    out = fight.upkeep(b, ScriptedDice({}, otherwise=1))
    assert [e.who for e in out.of(EV.Split)] == [R.fid(b)]


def test_out_cold_doesnt_split(make_char, fight, room, den):
    """creature-split, "Out cold doesn't split": a blob that passes out without going down has no Split."""
    a, b = make_char("A"), spawned(fight, den, hp=10)
    fight.place(a, (3, 4))
    knockout = action(on_hit=[{"step": "condition", "cond": "unconscious"}])
    out = hit(fight, a, b, {"attack": 7, "defense": 6}, knockout)
    assert "unconscious" in R.st(b)["conditions"] and R.st(b)["hp"] > 0
    assert not out.has(EV.Split)


def test_nothing_changes_without_a_split(make_char, fight, room, monkeypatch):
    """creature-split, "Nothing changes without a split": the same dice and states with the pass or not."""
    a, b = make_char("A", lethality="dead"), make_char("B", lethality="dead")
    fight.place(a, (3, 3))
    fight.place(b, (4, 3))
    start = fight.state

    def play() -> tuple[list, list]:
        state, dice, states = start, D.Dice(11, record=True), []
        for i in range(12):
            me, them = ("A", "B") if i % 2 == 0 else ("B", "A")
            if not R.can_act(state.view().by_id[me]):
                state, _ = R.upkeep(state, me, dice)
            else:
                state, _ = R.step(state, R.Command(actor=me, action=action(damage="3d6"), target=them), dice)
            states.append(state.fighters)
        return [tuple(x) for x in dice.asked], states

    with_pass = play()
    monkeypatch.setattr(R, "fire_splits", lambda *_a, **_k: None)
    assert play() == with_pass


# --------------------------------------------------------------------------- where the pieces stand


def test_big_into_big(room):
    """creature-split, "Big into big": a huge blob's two large pieces, the first on its top-left, the second on the
    nearest free 2 x 2 square (on its old cells)."""
    mother = R.creature_sheet(R.creature_template("mother_blob"), "Mother Blob 1")
    pieces = [R.creature_sheet(R.creature_template("blob"), f"Blob {i}") for i in (1, 2)]
    parent = R.square((2, 2), R.foot(mother))
    first, second = SP.child_cells(parent, pieces, [], room)
    assert first == (2, 2)
    assert second == (4, 2) and not set(R.square(first, 2)) & set(R.square(second, 2))


def test_a_dead_parent_leaves_its_footprint_at_died_at(make_char, fight, room, den):
    a, b = make_char("A"), spawned(fight, den, hp=1)
    fight.place(a, (3, 4))
    hit(fight, a, b, KILL, action(damage="3d6"))
    assert R.position(b) is None and SP.footprint(b) == R.square((4, 4), 2)


# --------------------------------------------------------------------------- the fight presenter


def split_app(chars, tmp_path, sides, init, **kw):
    """The fight presenter on the arena (or `map_path`), the fight's folder its creature folder."""
    app = RecordingApp(chars, "", None, creature_dir=tmp_path / "fight", sides=sides, **kw)
    app.dice = initiative(chars, init)
    return app


def downing(fight, tmp_path, den, *, blob_at=(4, 4), **kw):
    """A (initiative first, its own `smash`) next to a blob at 1 HP on side `monsters`: the app, A and the blob."""
    a = fight_char(fight, tmp_path, "A", initiative=9, actions=[SMASH])
    b = spawned(fight, den, cell=blob_at, hp=1)
    fight.place(a, (blob_at[0] - 1, blob_at[1]))
    for c in (a, b):
        c.session.save()
    app = split_app([a, b], tmp_path, {"A": "players", R.fid(b): "monsters"}, (5, 1), **kw)
    return app, a, b


def fight_char(fight, tmp_path, name, **extra):
    """A sheet written to tmp_path and joined (conftest's make_char without the fixture)."""
    data = {
        "name": name,
        "stats": dict(STATS),
        "actions": [],
        "starting_status": {
            "hp": 20,
            "max_hp": 20,
            "stamina": 10,
            "max_stamina": 10,
            "conditions": {},
            "holding": None,
            "low_hp_checked": False,
        },
        **extra,
    }
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = R.load(str(path))
    return fight.join(loaded, R.fresh_status(loaded))


async def smash(app, pilot, target, dice=None):
    """A smashes `target`, then the turn plays out (the next one begins)."""
    await choose(app, pilot, "smash", target)
    app.dice = ScriptedDice(dice or {**DROP, "initiative": [2, 2]}, otherwise=1, spare=True)
    app.action_act()
    await settled(pilot)


def test_two_children_where_the_parent_was(fight, tmp_path, den):
    """creature-split, "Two children where the parent was": the blob is gone, Droplet 1 on (4,4), Droplet 2 next to
    it, both on side monsters with the droplet's HP."""
    app, a, b = downing(fight, tmp_path, den)
    blob = R.fid(b)

    async def t(app, pilot):
        await smash(app, pilot, blob)
        assert blob not in app.order and blob not in app.session.state.present
        d1, d2 = app.by_name("Droplet 1"), app.by_name("Droplet 2")
        assert R.position(d1) == (4, 4) and R.cell_dist(R.position(d2), (4, 4)) == 1
        assert app.sides[R.fid(d1)] == app.sides[R.fid(d2)] == "monsters"
        assert R.st(d1)["hp"] == R.st(d1)["max_hp"] == 6
        assert any("tears apart into two Droplets" in line for line in app.logged)

    run_app(app, t)


def test_initiative(fight, tmp_path, den):
    """creature-split, "Initiative": each child has its own initiative key and place in the order; the blob's is gone."""
    app, a, b = downing(fight, tmp_path, den)
    blob = R.fid(b)

    async def t(app, pilot):
        assert app.order == ["A", blob]
        await smash(app, pilot, blob)
        kids = [R.fid(app.by_name(n)) for n in ("Droplet 1", "Droplet 2")]
        assert set(app.order) == {"A", *kids} and blob not in app.init_keys
        assert all(k in app.init_keys for k in kids)
        assert app.actor["name"] in ("Droplet 1", "Droplet 2")  # A played; a piece is up next

    run_app(app, t)


def test_grapples_end(fight, tmp_path, den):
    """creature-split, "Grapples end": the blob held A in a clinch; after the split nobody is in a grapple."""
    app, a, b = downing(fight, tmp_path, den)
    clinch(b, a)
    blob = R.fid(b)

    async def t(app, pilot):
        await smash(app, pilot, blob)
        assert app.session.state.grapples == ()
        assert R.fid(app.by_name("Droplet 1")) in app.order

    run_app(app, t)


def test_no_room(fight, tmp_path):
    """creature-split, "No room": a blob splitting with only one free cell around: one child, the other logged."""
    path = tmp_path / "slot.json"
    path.write_text(json.dumps({"name": "Slot", "rows": [".."], "legend": {}}), encoding="utf-8")
    grid = R.load_map(str(path))
    use_grid(fight, grid)
    a = fight_char(fight, tmp_path, "A", initiative=9, actions=[SMASH])
    goo = fight_char(fight, tmp_path, "Goo", split={"into": "droplet"}, current_status=None)
    fight.place(a, (0, 0))
    fight.place(goo, (1, 0))
    st = dict(goo.status, hp=1)
    fight.set_status(goo, st)
    app = split_app([a, goo], tmp_path, {"A": "players", "Goo": "monsters"}, (5, 1), map_path=str(path))

    async def t(app, pilot):
        await smash(app, pilot, "Goo")
        assert "Goo" not in app.order
        assert R.position(app.by_name("Droplet 1")) == (1, 0)
        assert not any(c["name"] == "Droplet 2" for c in app.chars)
        assert "no room for Droplet: it doesn't come" in app.logged

    run_app(app, t)


def test_undone(fight, tmp_path, den):
    """creature-split, "Undone": the blob back on its cells with its HP before the turn, no child in the fight."""
    app, a, b = downing(fight, tmp_path, den)
    blob = R.fid(b)

    async def t(app, pilot):
        await smash(app, pilot, blob)
        assert any(c["name"] == "Droplet 1" for c in app.chars)
        app.action_undo()
        await settled(pilot)
        back = app.by_id(blob)
        assert R.position(back) == (4, 4) and R.st(back)["hp"] == 1
        assert not any(c["name"].startswith("Droplet") for c in app.chars)
        assert blob in app.order

    run_app(app, t)


def test_the_actor_splits_on_its_own_turn(fight, tmp_path, den):
    """A blob that bleeds down on its own turn: the turn passes on to A, the pieces in the order."""
    a = fight_char(fight, tmp_path, "A", initiative=0)
    b = spawned(fight, den, hp=1, conditions={"bleeding": [3]})
    fight.place(a, (1, 1))
    for c in (a, b):
        c.session.save()
    blob = R.fid(b)
    app = split_app([a, b], tmp_path, {"A": "players", blob: "monsters"}, (1, 9))

    async def t(app, pilot):
        assert app.actor["name"] == "Blob 1"
        await choose(app, pilot, "wait")
        app.dice = ScriptedDice({"initiative": [1, 1]}, otherwise=1, spare=True)
        app.action_act()
        await settled(pilot)
        assert blob not in app.order and app.actor["name"] == "A"
        assert {app.by_id(i)["name"] for i in app.order} == {"A", "Droplet 1", "Droplet 2"}

    run_app(app, t)


# --------------------------------------------------------------------------- objectives


def test_not_won_yet(fight, tmp_path, den):
    """creature-split, "Not won yet": a defeat whose last foe splits isn't met; it is once both droplets are out."""
    app, a, b = downing(fight, tmp_path, den, objectives=[{"type": "defeat", "side": "players"}], waves=[])
    blob = R.fid(b)

    async def t(app, pilot):
        await smash(app, pilot, blob)
        assert not app.over and app.sc.outcome is None
        assert app.sc.split == [blob] and app.sc.fled == []
        for name in ("Droplet 1", "Droplet 2"):
            c = app.by_name(name)
            app.session.set_status(c, dict(R.st(c), hp=0))
        out = OB.check_outcome(app.objectives, app.chars, app.grid, app.sides, app.sc)
        assert out is not None and out["result"] == "win"

    run_app(app, t)


def test_not_an_escape():
    """creature-split, "Not an escape": a side's blob that splits doesn't count as escaped (and is down for protect)."""
    blob = R.creature_sheet(R.creature_template("blob"), "Blob 1")
    sc = OB.ScenarioState(refs={"boss": "blob_1"})
    sc.start([], {})
    sc.started = {"monsters": ["blob_1"]}
    sc.split_off(blob, {"blob_1": "monsters"})
    assert sc.fled == [] and sc.split == ["blob_1"]
    assert OB.met({"type": "escape", "side": "monsters"}, [], {}, sc) is None
    lost = OB.met({"type": "protect", "side": "monsters", "who": ["boss"]}, [], {}, sc)
    assert lost["result"] == "lose"
    assert OB.ScenarioState.from_json(sc.to_json()).split == ["blob_1"]
    assert "split" not in OB.ScenarioState().to_json()  # saved only when someone split


# --------------------------------------------------------------------------- the playout and the CLI


def test_played_out(room):
    """creature-split, "Played out": the children play their turns and the playout ends when one side is beaten."""
    heroes = [R.creature_sheet(R.creature_template("droplet"), n) for n in ("Hero", "Ally")]
    for h in heroes:
        h["stats"] = {**STATS, "STR": 7}
        h["starting_status"].update(hp=30, max_hp=30)
        h.pop("creature")
        h["actions"] = [SMASH]
    blob = R.creature_sheet(R.creature_template("blob"), "Blob 1")
    sheets = [*heroes, blob]
    ids = [R.fid(c) for c in sheets]
    state = R.new_state(R.make_defs(sheets, room), ids)
    sides = {"hero": "heroes", "ally": "heroes", "blob_1": "monsters"}
    state = state.replace(sides=sides)
    for i, cell in zip(ids, ((2, 4), (2, 6), (4, 4)), strict=True):
        state = R.place(state, i, cell)
    objectives = [{"type": "last_side", "side": "heroes"}, {"type": "last_side", "side": "monsters"}]
    pl = PO.Playout(
        state, objectives, [], OB.ScenarioState(), "heroes", ["hero", "ally"], {}, {}, {}, ["Hero", "Ally", "Blob 1"]
    )
    res = PO.play(pl, D.Dice(3))
    recs = res["fighters"]
    assert recs["blob_1"]["split"] is True and not recs["blob_1"]["fled"]
    kids = [i for i, r in recs.items() if r["name"].startswith("Droplet")]
    assert len(kids) == 2 and any(recs[k]["used"] for k in kids)
    assert res["outcome"] is not None and res["result"] in ("win", "lose")


def test_the_cli(capsys, fight, room, den):
    """creature-split, "The CLI": the JSON has the Split; the folder's state has the two children and not the blob."""
    a = fight_char(fight, fight.folder.parent, "A", actions=[SMASH])
    b = spawned(fight, den, hp=1)
    fight.place(a, (3, 4))
    fight.save()
    for seed in range(40):  # a seed whose smash hits
        code = R.main(["act", a["_path"], "smash", b["_path"], "--seed", str(seed), "--dry-run"])
        got = json.loads(capsys.readouterr().out)
        if code == 0 and any(e["type"] == "Split" for e in got["events"]):
            break
    else:
        pytest.fail("no seed hits")
    assert R.main(["act", a["_path"], "smash", b["_path"], "--seed", str(seed)]) == 0
    got = json.loads(capsys.readouterr().out)
    assert any(e["type"] == "Split" and e["who"] == R.fid(b) for e in got["events"])
    rec = state_of(fight.folder)
    present = set(rec["present"])
    assert R.fid(b) not in present
    names = {json.loads(p.read_text(encoding="utf-8"))["name"] for p in fight.folder.glob("*.json")}
    assert {"Droplet 1", "Droplet 2"} <= names
    assert len(present) == 3


# --------------------------------------------------------------------------- words and the editor


def test_the_line(make_char, fight, room, den):
    """creature-split, "The line": the log names the blob and "two", with no digits besides the names."""
    a, b = make_char("A"), spawned(fight, den, hp=1)
    fight.place(a, (3, 4))
    out = hit(fight, a, b)
    text = N.summary(out)
    assert "Blob 1 tears apart into two Droplets" in text
    assert not any(ch.isdigit() for ch in text.replace("Blob 1", ""))
    assert f"{R.fid(b)}:split" in N.flags(out)
    own = EV.Split(who=R.fid(b), into="droplet", count=2, name="Droplet", text="bursts into wriggling gobbets")
    assert N.TELL[EV.Split].notice(own, out) == "Blob 1 bursts into wriggling gobbets"
