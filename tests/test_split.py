"""Creature splits (the `creature-split` change): a fighter with a `split` that goes down or dies leaves the fight, and
fresh creatures of another template take its place.

The fixtures' splitters (tests/fixtures/data/common/creatures/splitters.json): `mother_blob` (huge) into two
`droplet` and a `lump` (large), `blob` (large, 20 HP) into two `droplet` (medium, 6 HP), `goo` (medium) into one
`blobling` (small); the others don't split. A drop is a 1d6 hit for 3 on a blob at 1 HP; a kill is a 3d6 hit for 18.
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
from test_editor import data  # noqa: F401  (the editor's data fixture)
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


def into(*pieces) -> dict:
    """A split of these pieces: template ids, or (id, count) pairs."""
    return {"into": [{"creature": p} if isinstance(p, str) else {"creature": p[0], "count": p[1]} for p in pieces]}


def template(cid, size="medium", split=None) -> dict:
    """A creature template for the lint tests (with a description: the lint warns without one)."""
    t = {"id": cid, "name": cid.title(), "description": "ooze", "stats": STATS}
    if size != "medium":
        t["size"] = size
    if split:
        t["split"] = split
    return t


TEMPLATES = {"lump": template("lump", "large"), "droplet": template("droplet")}


def test_a_valid_split():
    """creature-split, "A valid split": a huge template into a lump and two droplets; the lump count 1, lint clean."""
    tpl = template("big", "huge", into("lump", ("droplet", 2)))
    assert R.check_creature(tpl) is None
    split = S.Split.model_validate(tpl["split"])
    assert [(p.creature, p.count) for p in split.into] == [("lump", 1), ("droplet", 2)]
    assert B.lint_creature(tpl, set(TEMPLATES), TEMPLATES) == ([], [])
    assert R.creature_sheet(tpl, "Big 1")["split"] == tpl["split"]


def test_an_empty_split():
    """creature-split, "An empty split": rejected, naming into."""
    assert R.check_creature(template("blob", split={"into": []})) == "split.into must list at least one piece"
    assert S.errors(S.Split, into(("droplet", 10))) == ["into.count: must be an integer from 1 to 9"]
    assert S.errors(S.Split, {**into("droplet"), "text": "into 2 bits"}) == [
        "text must have no digits (the narrator's words carry no numbers)"
    ]
    assert S.errors(S.Split, {**into("droplet"), "zap": 1}) == ["unknown fields ['zap']"]


def test_an_unknown_template():
    """creature-split, "An unknown template": the lint reports `nothing_here` as no creature template."""
    errors, _ = B.lint_creature(template("blob", "large", into("nothing_here")), set(TEMPLATES), TEMPLATES)
    assert errors == ["split.into: 'nothing_here' is no creature template"]


def test_doesnt_fit():
    """creature-split, "Doesn't fit": a large into five droplets, a medium into two: the pieces don't fit."""
    for size, n in (("large", 5), ("medium", 2)):
        errors, _ = B.lint_creature(template("blob", size, into(("droplet", n))), set(TEMPLATES), TEMPLATES)
        assert len(errors) == 1 and errors[0].startswith("split: the pieces don't fit in its footprint")
    assert B.lint_creature(template("blob", "large", into(("droplet", 4))), set(TEMPLATES), TEMPLATES)[0] == []


def test_a_loop():
    """creature-split, "A loop": blob into droplet and droplet into blob is reported, naming both."""
    blob = template("blob", split=into("droplet"))
    drop = template("droplet", split=into("blob"))
    errors, _ = B.lint_creature(blob, ["droplet"], {"droplet": drop})
    assert errors == ["split chain loops: blob -> droplet -> blob"]
    assert B.lint_creature(template("droplet"), ["blob"], {"blob": blob})[0] == []


def test_the_fixture_chain_lints_clean():
    assert B.common_library_errors() == []


# --------------------------------------------------------------------------- the rules emit it


def test_down_splits(make_char, fight, room, den):
    """creature-split, "Down splits": a Split naming the blob with pieces droplet, droplet, after its Down."""
    a, b = make_char("A"), spawned(fight, den, hp=1)
    fight.place(a, (3, 4))
    out = hit(fight, a, b)
    (sp,) = out.of(EV.Split)
    assert (sp.who, sp.pieces, sp.names) == (R.fid(b), ("droplet", "droplet"), ("Droplet", "Droplet"))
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


def test_mixed_sizes(make_char, fight, room, den):
    """creature-split, "Mixed sizes": a huge blob at (2,2) into two droplets and a lump: the lump on (2,2), the
    droplets on (4,2) and (4,3)."""
    a, m = make_char("A"), spawned(fight, den, "mother_blob", cell=(2, 2), hp=1)
    fight.place(a, (1, 2))
    out = hit(fight, a, m)
    (sp,) = out.of(EV.Split)
    assert sp.pieces == ("lump", "droplet", "droplet")  # largest first, then as listed
    came = fight.split(sp.who, sp.pieces)
    assert [(c["name"], R.position(c)) for c in came] == [
        ("Lump 1", (2, 2)),
        ("Droplet 1", (4, 2)),
        ("Droplet 2", (4, 3)),
    ]


def test_one_into_one(make_char, fight, room, den):
    """creature-split, "One into one": a medium goo into one small blobling, on the goo's cell."""
    a, g = make_char("A"), spawned(fight, den, "goo", cell=(5, 5), hp=1)
    fight.place(a, (4, 5))
    (sp,) = hit(fight, a, g).of(EV.Split)
    (bl,) = fight.split(sp.who, sp.pieces)
    assert bl["name"] == "Blobling 1" and R.position(bl) == (5, 5) and R.fid(g) not in fight.state.present


def test_the_packing():
    """Largest first, each on the first free square of the footprint in reading order; None when nothing is left."""
    huge = R.square((2, 2), 3)
    assert SP.packed(huge, [2, 1, 1, 1, 1, 1, 1]) == [(2, 2), (4, 2), (4, 3), (2, 4), (3, 4), (4, 4), None]
    assert SP.packed(huge, [2, 2]) == [(2, 2), None]
    assert SP.fits("huge", [2, 1, 1, 1, 1, 1]) and not SP.fits("huge", [2, 2])
    assert SP.packed(huge, [1], free=lambda x: x != (2, 2)) == [(3, 2)]  # someone there now: the next square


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


def test_two_pieces_where_the_parent_was(fight, tmp_path, den):
    """creature-split, "Two pieces where the parent was": the blob is gone, Droplet 1 on (4,4) and Droplet 2 on
    (5,4), both on side monsters with the droplet's HP."""
    app, a, b = downing(fight, tmp_path, den)
    blob = R.fid(b)

    async def t(app, pilot):
        await smash(app, pilot, blob)
        assert blob not in app.order and blob not in app.session.state.present
        d1, d2 = app.by_name("Droplet 1"), app.by_name("Droplet 2")
        assert R.position(d1) == (4, 4) and R.position(d2) == (5, 4)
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


def test_a_piece_without_room_is_logged(fight, tmp_path):
    """A sheet the lint would refuse (one cell into two droplets): one piece comes, the other is logged and skipped."""
    a = fight_char(fight, tmp_path, "A", initiative=9, actions=[SMASH])
    goo = fight_char(fight, tmp_path, "Ooze", split={"into": [{"creature": "droplet", "count": 2}]})
    fight.place(a, (3, 4))
    fight.place(goo, (4, 4))
    fight.set_status(goo, dict(goo.status, hp=1))
    app = split_app([a, goo], tmp_path, {"A": "players", "Ooze": "monsters"}, (5, 1))

    async def t(app, pilot):
        await smash(app, pilot, "Ooze")
        assert "Ooze" not in app.order
        assert R.position(app.by_name("Droplet 1")) == (4, 4)
        assert not any(c["name"] == "Droplet 2" for c in app.chars)
        assert "no room for Droplet where it split: it doesn't come" in app.logged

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
    """creature-split, "Played out": the pieces play their turns and the playout ends when one side is beaten."""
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
    """creature-split, "The CLI": the JSON has the Split; the folder's state has the two pieces and not the blob."""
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
    """creature-split, "The line": a blob into a lump and two droplets: the line names them, "two", no digits."""
    a, b = make_char("A"), spawned(fight, den, "mother_blob", cell=(4, 4), hp=1)
    fight.place(a, (3, 4))
    out = hit(fight, a, b)
    text = N.summary(out)
    assert "Mother Blob 1 tears apart into a Lump and two Droplets" in text
    assert not any(ch.isdigit() for ch in text.replace("Mother Blob 1", ""))
    assert f"{R.fid(b)}:split" in N.flags(out)
    own = EV.Split(who=R.fid(b), pieces=("droplet",), names=("Droplet",), text="bursts into wriggling gobbets")
    assert N.TELL[EV.Split].notice(own, out) == "Mother Blob 1 bursts into wriggling gobbets"
    one = EV.Split(who=R.fid(b), pieces=("ooze",), names=("Ooze",))
    assert N.TELL[EV.Split].notice(one, out) == "Mother Blob 1 tears apart into an Ooze"


def test_kept_by_the_editor(data):
    """creature-split, "Kept by the editor": a blob's name changed and saved; its split is as it was."""
    from editor_harness import editor_app  # noqa: PLC0415  the editor's harness, for this test only
    from fight_harness import press, until  # noqa: PLC0415
    from test_editor import drive, owner  # noqa: PLC0415
    from textual.widgets import Input  # noqa: PLC0415

    before = next(
        t for _, t in R.load_entries(data / "common_creatures", "creatures", lambda t: t["id"]) if t["id"] == "blob"
    )

    async def test(app, pilot):
        o = owner(app, "creature", "Blob")
        app.select_char(o)
        await settled(pilot)
        app.char_rows["creature"]["name"].query_one(Input).value = "Big Blob"
        await until(pilot, lambda: o.creature.get("name") == "Big Blob")
        await press(pilot, "ctrl+s")
        assert not o.source.dirty

    drive(editor_app(data), test)
    after = next(
        t for _, t in R.load_entries(data / "common_creatures", "creatures", lambda t: t["id"]) if t["id"] == "blob"
    )
    assert after["name"] == "Big Blob" and after["split"] == before["split"] == {
        "into": [{"creature": "droplet", "count": 2}]
    }
