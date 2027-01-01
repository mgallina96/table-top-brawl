"""How a fighter lies and how they fell (map-3d-ragdoll): the status key `fell` and the map node's `falls`.

The turns are played on a web fight's session in an open room (test_web_mapview.fire_fight()), the dice scripted; the
falls themselves are the client's (web/client/test/ragdoll.test.ts, bodies.test.ts). What a kill took off (dismemberment):
`fell`'s `lost`, and the map node's.
"""

from __future__ import annotations

import copy
import json
import zlib
from types import SimpleNamespace

import pytest

from conftest import common
from fights.engine import dice as D
from fights.engine import falls as FL
from fights.engine import marks as MK
from fights.engine import resolve as R
from fights.engine import session as SS
from fights.engine import settings as SET
from fights.engine import state as SM
from fights.present.map import layers as LY
from fights.present.map import state as MS
from test_map_3d import loft_fight
from test_portraits import portrait_sheet
from test_web_mapview import act, fire_fight, map_node, motion_end, ops_of

A, B, C = "aida_grassi", "zoie_ross", "pete_rammer"
ALL = [3, 3, 3, 3]  # nothing solid within three cells
LEGEND = {"#": {"name": "a wall", "blocks": True}, "_": {"name": "the drop", "open": True}}


def dice() -> D.Scripted:
    """Dice with which a jab lands."""
    return D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)


def fight(tmp_path, b=(5, 4), c=None, *, parts: bool = False):
    """A web fight: Aida at 4,4, Zoie at `b` (with the fixture's jointed portrait when `parts`), Pete at `c`."""
    zoie = portrait_sheet(tmp_path, "zoie_ross", "jointed") if parts else "Zoie Ross"
    who = [("Aida Grassi", (4, 4)), (zoie, b), *([("Pete Rammer", c)] if c else [])]
    return fire_fight(tmp_path, *who)


def status(s, fid: str) -> dict:
    return s.presenter.session.state.fighters[fid]


def whole(fell: dict) -> dict:
    """`fell` but for what came off (dismemberment): a jab that kills one of 2 max HP takes some part."""
    return {k: v for k, v in fell.items() if k != "lost"}


def blow(fell: dict) -> dict:
    """whole(), but for the share of the blow."""
    return {k: v for k, v in whole(fell).items() if k != "share"}


def changed(s, fid: str, **changes) -> None:
    """`fid`'s status with those changes, logged."""
    s.presenter.session.set_status(fid, {**status(s, fid), **changes})


def struck(s, actor: str, fid: str) -> int:
    """`actor` jabs `fid`, the jab landing: the HP it took."""
    had = status(s, fid)["hp"]
    s.presenter.session.act(R.Command(actor=actor, action=common("jab"), target=fid, others=()), dice())
    return had - status(s, fid)["hp"]


def knocked_down(s, actor: str, fid: str) -> None:
    """`actor`'s turn puts `fid` on the ground: a jab from which they are left with 0 HP."""
    changed(s, fid, hp=1, max_hp=40)
    struck(s, actor, fid)
    assert FL.is_down(status(s, fid)) and not R.dead_status(status(s, fid))


def killed(s, actor: str, fid: str, max_hp: int = 40) -> int:
    """`actor`'s jab kills `fid`, who lies already, of `max_hp`: the HP it took."""
    changed(s, fid, hp=-(max_hp // 2), max_hp=max_hp)
    took = struck(s, actor, fid)
    assert R.dead_status(status(s, fid))
    return took


def test_killed_standing_by_a_heavy_blow(tmp_path):
    """Scenario "Killed standing by a heavy blow": B, at 5,4, had 1 HP of 2; no turn's dead stand after it."""
    s = fight(tmp_path)
    changed(s, B, hp=1, max_hp=2)
    took = struck(s, A, B)
    assert took >= 2  # noqa: PLR2004  half of it and more
    fell = {"side": 1, "force": "heavy", "stood": True, "push": [1, 0], "room": ALL}
    assert whole(status(s, B)["fell"]) == {**fell, "share": took / 2}


def test_knocked_down_then_killed(tmp_path):
    """Scenario "Knocked down, then killed": A, west of B, lays them down; C, south-east, kills them lightly."""
    s = fight(tmp_path, c=(6, 5))
    knocked_down(s, A, B)
    thrown = status(s, B)["fell"]
    assert blow(thrown) == {"side": 1, "force": "normal", "stood": True, "push": [1, 0], "room": ALL, "at": [5, 4]}
    changed(s, B, max_hp=100, hp=-50)
    took = struck(s, C, B)
    assert took < 15  # noqa: PLR2004  light: under 0.15 of 100
    fell = {"side": 1, "force": "light", "stood": False, "push": [-1, -1], "room": ALL, "share": took / 100}
    after = {k: thrown[k] for k in ("side", "force", "stood", "push", "room", "share")}
    assert status(s, B)["fell"] == {**fell, "after": after} and thrown["share"] > 0


def walled(rows: list[str], levels: tuple[list[str], ...] = ()) -> dict:
    """The grid of a map with those rows, and levels over it."""
    over = [{"name": f"floor {i}", "rows": r} for i, r in enumerate(levels, 1)]
    return R.grid_of({"name": "Room", "rows": rows, "legend": LEGEND, **({"levels": over} if over else {})})


def test_the_room_beside_a_wall(tmp_path):
    """Scenario "The room beside a wall": B dies at 5,4 with a wall right to the east, one two cells north, open air three
    cells west; the same after a turn on the map without the wall to the east.
    """
    rows = ["." * 16] * 10
    rows[2] = ".....#.........."
    rows[4] = ".._...#........."
    s = fight(tmp_path, b=(5, 4), c=(4, 5))
    session = s.presenter.session

    def on(rows: list[str]) -> None:
        defs = session.state.defs
        session.state = session.state.replace(defs=SM.Defs(defs.sheets, defs.library, walled(rows)))

    on(rows)
    changed(s, B, hp=1, max_hp=2)
    struck(s, A, B)
    assert status(s, B)["fell"]["room"] == [2, 1, 0, 3]
    rows[4] = ".._............."
    on(rows)
    struck(s, A, C)
    assert status(s, B)["fell"]["room"] == [2, 1, 0, 3]


def test_the_room_on_a_level():
    """`room` is counted on the body's own level, whose edges are solid; all of it with no map or no cell."""
    ground = ["......", "......", "......"]
    grid = walled(ground, (["......", ".#....", "......"],))
    assert FL.room_of(R.to_cell([1, 2, 1], grid), grid) == [1, 0, 3, 0]
    assert FL.room_of((1, 2), grid) == [1, 2, 3, 0]
    assert FL.room_of((1, 2), None) == FL.room_of(None, grid) == ALL


@pytest.mark.parametrize(("share", "force"), [(0.1, "light"), (0.15, "normal"), (0.39, "normal"), (0.4, "heavy")])
def test_the_force_of_a_blow(share, force):
    """`force`: under 0.15 of the max HP light, from 0.4 heavy."""
    assert FL.force_of(share) == force


def test_bleeding_to_death_on_the_ground(tmp_path):
    """Scenario "Bleeding to death on the ground": B, laid to the left by A, dies of their own turn's bleeding."""
    s = fight(tmp_path, b=(3, 4))
    knocked_down(s, A, B)
    assert status(s, B)["fell"]["side"] == -1
    cond = {**status(s, B)["conditions"], "bleeding": [3]}
    changed(s, B, max_hp=40, hp=-20, conditions=cond)
    s.presenter.session.upkeep(B, dice())
    assert R.dead_status(status(s, B))
    fell = status(s, B)["fell"]
    assert (fell["side"], fell["stood"], fell["push"]) == (-1, False, [0, 0])


def test_up_again(tmp_path):
    """Scenario "Up again": who was laid down has no `fell` after the turn that finds them standing."""
    s = fight(tmp_path)
    knocked_down(s, A, B)
    cond = {k: v for k, v in status(s, B)["conditions"].items() if k not in FL.LYING}
    changed(s, B, hp=20, conditions=cond)
    struck(s, B, A)
    assert "fell" not in status(s, B)


def test_saved_undone_and_replayed(tmp_path):
    """Scenario "Saved, undone and replayed": a knockdown to the left and a death: the same after opening the folder
    and after replaying the log; an undone death leaves the `fell` of before it.
    """
    s = fight(tmp_path, b=(3, 4), c=(5, 4))
    knocked_down(s, A, B)
    session = s.presenter.session
    changed(s, C, hp=1, max_hp=2)
    before = status(s, B)["fell"]
    struck(s, A, C)
    both = [status(s, f)["fell"] for f in (B, C)]
    left = {"side": -1, "force": "normal", "stood": True, "push": [-1, 0], "room": ALL, "at": [3, 4]}
    assert [blow(f) for f in both] == [left, {"side": 1, "force": "heavy", "stood": True, "push": [1, 0], "room": ALL}]
    for again in (SS.open_session(session.folder), SS.replay(session.folder)):
        assert [again.state.fighters[f]["fell"] for f in (B, C)] == both
    killed(s, A, B)
    assert status(s, B)["fell"]["force"]
    session.undo()
    assert status(s, B)["fell"] == before


def test_hit_while_down(tmp_path):
    """Scenario "Hit while down": a miss, another's turn and a blow that hurts leave B as thrown."""
    s = fight(tmp_path, c=(4, 5))
    knocked_down(s, A, B)
    thrown = status(s, B)["fell"]
    struck(s, A, C)
    assert status(s, B)["fell"] == thrown
    miss = D.Scripted({"attack": 1, "defense": 10}, otherwise=1, spare=True)
    s.presenter.session.act(R.Command(actor=A, action=common("jab"), target=B, others=()), miss)
    assert status(s, B)["fell"] == thrown
    changed(s, B, max_hp=100)
    assert struck(s, A, B) > 0 and not R.dead_status(status(s, B))
    assert status(s, B)["fell"] == thrown


def lying(old: dict, new: dict, actor: dict | None) -> dict | None:
    """The `fell` of a fighter of 10 HP on 5,4 after a turn that changed them so."""
    base = {"hp": 10, "max_hp": 10, "conditions": {}, "position": [5, 4]}
    return FL._fell({**base, **old}, {**base, **new}, actor, None)  # noqa: SLF001  the turn's own rule, with no fight


def test_who_is_thrown():
    """Scenario "Lying down with care": prone on their own turn is the side alone; laid prone by another, or passing out
    on their own turn, is a fall; elsewhere than where they fell, the side alone again.
    """
    prone, out = {"conditions": {"prone": None}}, {"conditions": {"prone": None, "down": None}}
    other = {"position": [4, 4]}
    assert lying({}, prone, None) == {"side": 1}
    swept = lying({}, prone, other)
    assert (swept["force"], swept["push"], swept["at"]) == ("light", [1, 0], [5, 4])
    assert lying({}, out, None)["push"] == [0, 0]
    down = {**prone, "fell": swept}
    assert lying(down, down, other) == swept
    assert lying(down, {**down, "hp": 9}, other) == swept
    assert lying(down, {**down, "position": [6, 4]}, None) == {"side": 1}
    asleep = {"asleep": True}
    assert lying({}, asleep, other)["share"] == 0  # "Asleep with no damage"
    assert lying(down, {**down, "conditions": {}}, None) is None
    dead = {**down, "hp": -10, "position": None}
    assert lying(down, {**dead, "died_at": [5, 4]}, other)["after"]["push"] == [1, 0]
    assert "after" not in lying(down, {**dead, "died_at": [6, 4]}, other)  # thrown on by the blow
    assert "after" not in lying({**prone, "fell": {"side": 1}}, {**dead, "died_at": [5, 4]}, other)


def test_moved_while_down(tmp_path):
    """Scenarios "Moved while down for good" and "Moved while down": dragged elsewhere the unconscious keep the share of
    their blow beside the side, the awake nothing but the side; who passes out elsewhere gets that turn's. None of them
    is thrown on the map."""
    prone, out = {"conditions": {"prone": None}}, {"conditions": {"prone": None, "unconscious": None}}
    actor = {"position": [4, 4]}
    beaten = lying({}, {**out, "hp": 5}, actor)
    lay = {**out, "hp": 5, "fell": beaten}
    dragged = lying(lay, {**lay, "position": [6, 4]}, actor)
    assert dragged == {"side": 1, "share": 0.5}
    moved = {**lay, "position": [6, 4], "fell": dragged}
    assert lying(moved, {**moved, "position": [7, 4]}, actor) == dragged
    awake = {**prone, "hp": 5, "fell": lying({}, {**prone, "hp": 5}, actor)}
    assert lying(awake, {**awake, "position": [6, 4]}, actor) == {"side": 1}
    assert lying(awake, {**out, "hp": 1, "position": [6, 4], "fell": awake["fell"]}, actor) == {"side": 1, "share": 0.4}
    s = fight(tmp_path, parts=True)
    thrown = {**beaten, "at": [5, 4]}
    changed(s, B, conditions=out["conditions"], fell=thrown)
    assert set(falls_of(s)) == {B}
    changed(s, B, position=[6, 4], fell=dragged)
    assert falls_of(s) == {}


def falls_of(s) -> dict:
    """The map node's `falls`, the fight's screen drawn again."""
    s.presenter.refresh_status()
    return map_node(s).get("falls") or {}


def test_the_share_of_a_blow():
    """Scenarios "Killed standing by a heavy blow", "Knocked down, then killed" and "Passing out on the ground" by their
    numbers: the share is of the blow that caused the state, whoever lay awake gets the later one's, and no other blow
    changes it; a first fall from a save without one hands none on.
    """
    prone, out = {"conditions": {"prone": None}}, {"conditions": {"prone": None, "unconscious": None}}
    actor = {"position": [4, 4]}
    dead = {"hp": -10, "position": None, "died_at": [5, 4]}
    heavy = {"side": 1, "force": "heavy", "stood": True, "push": [1, 0], "share": 0.5, "room": ALL}
    assert lying({"hp": -5}, dead, actor) == heavy
    first = lying({}, {**prone, "hp": 9}, actor)
    assert first["share"] == 0.1  # noqa: PLR2004  a tenth of the 10
    lay = {**prone, "hp": 9, "fell": first}
    passed = lying(lay, {**out, "hp": 4, "fell": first}, actor)
    assert passed == {**first, "share": 0.5}
    beaten = {**out, "hp": 4, "fell": passed}
    assert lying(beaten, {**beaten, "hp": 1}, actor) == passed
    killed_so = lying(lay, {**dead, "hp": -10, "fell": first}, actor)
    assert (killed_so["share"], killed_so["after"]["share"]) == (1.9, 0.1)
    old = {k: v for k, v in first.items() if k != "share"}
    assert "share" not in lying({**lay, "fell": old}, {**dead, "fell": old}, actor)["after"]


def test_twitches_sent():
    """Scenarios "The three states", "Killed as they lay", "Passing out" and "An older save" of "Twitches sent with the
    map"; one asleep has a share of 0, and whoever isn't in `falls` nothing.
    """
    at = {"max_hp": 10, "hp": 5, "position": [1, 1]}

    def fell(share: float | None, **more) -> dict:
        own = {} if share is None else {"share": share}
        return {"side": 1, "force": "heavy", "stood": True, "push": [1, 0], "room": ALL, **own, **more}

    def lies(cond: str | None, share: float, **more) -> SimpleNamespace:
        conditions = {cond: None} if cond else {}
        return SimpleNamespace(status={**at, "conditions": conditions, "fell": fell(share, at=[1, 1]), **more})

    def died(f: dict) -> SimpleNamespace:
        return SimpleNamespace(status={"max_hp": 10, "hp": -9, "conditions": {}, "died_at": [2, 3], "fell": f})

    who = {
        "killed": died(fell(0.8)),
        "out": lies("unconscious", 0.35),
        "prone": lies("prone", 0.1),
        "asleep": lies(None, 0.4, asleep=True),
        "careful": SimpleNamespace(status={**at, "conditions": {"prone": None}, "fell": {"side": 1}}),
        "lay": died(fell(0.5, after=fell(0.1))),
        "old": died(fell(None, after=fell(None) | {"force": "light"})),
    }

    def sent() -> tuple[dict, dict]:
        falls = LY.falls_of(who, who, {"jointed": {"parts": {"scale": 2}}}, dict.fromkeys(who, "jointed"))
        return falls, LY.twitches_of(falls, who)

    falls, twitches = sent()
    assert twitches == {
        "killed": ("dead", 0.8),
        "out": ("out", 0.35),
        "prone": ("awake", 0.1),
        "asleep": ("awake", 0),
        "lay": ("dead", 0.5, 0.1),
        "old": ("dead", 0.6, 0.1),
    }
    who["prone"] = lies("unconscious", 0.5)
    again, now = sent()
    assert again == falls and now["prone"] == ("out", 0.5)


def test_who_is_in_falls():
    """Scenario "Who is in it": one with parts killed standing, one with parts killed lying (from a save without
    `room`), a body without parts, one with no `fell`, one with parts lying alive, one downed, one downed and moved
    since, and one killed as they lay thrown: `falls` has the first two, the one downed and, with both falls, the last.
    """

    def body(**more) -> SimpleNamespace:
        return SimpleNamespace(status={"hp": -9, "max_hp": 10, "conditions": {}, "died_at": [2, 3], **more})

    fell = {"side": -1, "force": "light"}
    alive = {"hp": 5, "max_hp": 10, "conditions": {"prone": None}, "position": [1, 1], "fell": {"side": 1}}
    was = {"side": -1, "force": "heavy", "push": [-1, 0], "room": ALL}
    thrown = {**fell, "stood": True, "push": [-1, 0], "room": ALL}
    who = {
        "stood": body(fell={**fell, "stood": True, "push": [-1, 0], "room": [0, 3, 2, 1]}),
        "lay": body(fell={**fell, "stood": False, "push": [0, 1]}),
        "plain": body(fell={**fell, "stood": True, "push": [-1, 0]}),
        "old": body(),
        "alive": SimpleNamespace(status=alive),
        "downed": SimpleNamespace(status={**alive, "fell": {**thrown, "at": [1, 1]}}),
        "again": body(fell={**fell, "stood": False, "push": [0, 1], "room": ALL, "after": was}),
        "moved": SimpleNamespace(status={**alive, "fell": {**thrown, "at": [2, 1]}}),
    }
    portraits = {"jointed": {"parts": {"scale": 2}}, "duo": {}}
    names = dict.fromkeys(who, "jointed") | {"plain": "duo"}
    got = LY.falls_of(who, who, portraits, names)
    twice = zlib.crc32(b"again:2,3")
    assert got == {
        "stood": (-1, "light", zlib.crc32(b"stood:2,3"), [-1, 0], True, [0, 3, 2, 1]),
        "lay": (-1, "light", zlib.crc32(b"lay:2,3"), [0, 1], False, ALL),
        "downed": (-1, "light", zlib.crc32(b"downed:1,1"), [-1, 0], True, ALL),
        "again": (-1, "light", twice, [0, 1], False, ALL, (-1, "heavy", twice, [-1, 0], True, ALL)),
    }


def test_after_the_blow(tmp_path):
    """Scenarios "After the blow" and "The same after the fight is opened again" of "Falls sent with the map": the
    patch at the killing blow's motion's end brings `falls` with `lying`, none before it.
    """
    s = fight(tmp_path, parts=True)
    changed(s, B, hp=1, max_hp=2)
    fp = s.presenter
    fp.board.refresh_map()
    s.frame()
    fp.dice = dice()
    assert act(s, "jab")
    assert not any({"falls", "lying", "twitches"} & set(op.get("f", {})) for op in ops_of(s.frame(), "map"))
    (last,) = [op["f"] for op in motion_end(s) if "falls" in op.get("f", {})]
    side, force, seed, *how = last["falls"][B]
    assert [e[2] for e in last["lying"]] == [B] and (side, force, how) == (1, "heavy", [[1, 0], True, ALL])
    assert map_node(s)["falls"] == {B: [side, force, seed, *how]}
    assert last["twitches"] == map_node(s)["twitches"] == {B: ["dead", status(s, B)["fell"]["share"]]}
    again = SS.open_session(fp.session.folder).state.fighters[B]
    assert again["fell"] == status(s, B)["fell"] and FL.seed_of(B, again["died_at"]) == seed


def test_bodies_on_one_cell(tmp_path):
    """Scenario "Stepped on" (web-map-3d): B dead, then C dead on B's cell, then A standing there: `lying` has the one
    the flat map writes, `covered` the others, and `falls` them all.
    """
    s = fight(tmp_path, c=(7, 4), parts=True)
    killed(s, A, B)
    cell = tuple(status(s, B)["died_at"])
    fp = s.presenter

    def shown() -> tuple[list, list, set]:
        fp.board.refresh_map()
        n = map_node(s)
        return [e[2] for e in n["lying"]], [[e[2], e[6]] for e in n["covered"]], set(n["falls"])

    assert shown() == ([B], [], {B})
    changed(s, C, hp=-20, position=None, died_at=cell)
    lying, covered, falls = shown()
    assert len(lying) == len(covered) == 1 and {lying[0], covered[0][0]} == {B, C} and B in falls
    fp.session.place(A, cell)
    lying, covered, falls = shown()
    assert lying == [] and {f for f, _ in covered} == {B, C} and B in falls
    assert all(len(label) == 2 for _, label in covered)  # noqa: PLR2004  a label's two characters


# ----------------------------------------------------------------------------- a fall between levels

OPEN_SHAFT = "#.....o..#"  # row 2 of each level over the ground: open air at column 6


def shaft(tmp_path, levels: int = 1, *, parts: bool = False, motion: bool = False, b: tuple[int, int] = (5, 2)):
    """A fight on a room with so many levels over it, a shaft of open air at 6,2: Aida at 4,2 and Zoie at `b`, on top."""
    wall, floor = "#" * 10, "#........#"
    over = [{"name": f"floor {i}", "rows": [wall, floor, OPEN_SHAFT, floor, floor, wall]} for i in range(1, levels + 1)]
    ground = [wall, floor, floor, floor, "#S.......#", wall]
    for lower in over[:-1]:
        lower["rows"][4] = "#S.......#"
    legend = {
        "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
        ".": {"name": "the floor"},
        "S": {"name": "the stairs", "up": True},
        "o": {"name": "the open edge", "open": True},
    }
    path = tmp_path / "shaft.json"
    path.write_text(json.dumps({"name": "Shaft", "rows": ground, "levels": over, "legend": legend}), encoding="utf-8")
    s = loft_fight(tmp_path, f"4,2,{levels}", f"{b[0]},{b[1]},{levels}", map_path=str(path), motion=motion)
    if parts:
        session = s.presenter.session
        sheet = copy.deepcopy(session.state.defs.sheets[B]) | {"portrait": "jointed"}
        session.state = session.state.replace(defs=session.state.defs.with_sheet(sheet))
    return s


def shoved(s, check: int = 1, damage: int = 1, others: tuple[str, ...] = ()) -> dict:
    """Aida shoves Zoie, the shove landing, with that die for the AGI check of a fall: Zoie's status after it."""
    scripted = {"attack": 6, "defense": 1, "fall_check": check, "fall_damage": damage}
    rolls = D.Scripted(scripted, otherwise=5, spare=True)
    s.presenter.session.act(R.Command(actor=A, action=common("shove"), target=B, others=others), rolls)
    return status(s, B)


def test_shoved_over_the_edge(tmp_path):
    """Scenario "Shoved over the edge": the side and the push from the open-air cell, the rest from the landing one."""
    now = shoved(shaft(tmp_path))
    fell = {"side": 1, "stood": True, "push": [1, 0], "room": [3, 1, 2, 2], "at": [6, 2], "drop": [0, 0, 1]}
    assert tuple(now["position"]) == (6, 2)
    assert {k: v for k, v in now["fell"].items() if k not in ("force", "share")} == fell


def test_landed_beside(tmp_path):
    """Scenario "Landed beside": two levels down, the cell below taken: the `drop` is from the one they land on."""
    s = shaft(tmp_path, 2)
    session = s.presenter.session
    extra = copy.deepcopy(session.state.defs.sheets[A]) | {"_id": C, "name": "Pete Rammer"}
    session.state = SS.joined_state(session.state, extra)
    session.place(C, (6, 2))
    changed(s, B, hp=1, max_hp=2)
    now = shoved(s, damage=12, others=(C,))
    assert R.dead_status(now)
    at, fell = now["died_at"], now["fell"]
    assert tuple(at) != (6, 2) and max(abs(at[0] - 6), abs(at[1] - 2)) == 1
    assert fell["drop"] == [6 - at[0], 2 - at[1], 2] and fell["push"] == [1, 0] and "at" not in fell
    assert fell["room"] == FL.room_of(at, session.state.defs.grid)


def test_on_their_feet_after_a_drop(tmp_path):
    """Scenario "On their feet": the AGI check passed, they stand on the landing cell with no `fell`."""
    now = shoved(shaft(tmp_path), check=10)
    assert tuple(now["position"]) == (6, 2) and "fell" not in now


def test_a_jump_down_that_ends_prone(tmp_path):
    """Scenario "A jump down that ends prone": it is a fall, though on their own turn, with no push."""
    s = shaft(tmp_path)
    session = s.presenter.session
    over = R.to_cell([6, 2, 1], session.state.defs.grid)
    jump = R.Command(actor=B, action=common("jump"), target=None, others=(), aim=over)
    session.act(jump, D.Scripted({"fall_check": 1, "fall_damage": 1}, otherwise=5, spare=True))
    fell = status(s, B)["fell"]
    assert (fell["side"], fell["push"], fell["stood"], fell["drop"]) == (1, [0, 0], True, [0, 0, 1])


def test_pushed_over_while_lying(tmp_path):
    """Scenario "Pushed over while lying": a new `fell`, though they lay before the turn."""
    s = shaft(tmp_path)
    cond = {**status(s, B)["conditions"], "prone": None}
    changed(s, B, conditions=cond, fell={"side": -1})
    fell = shoved(s)["fell"]
    assert (fell["side"], fell["stood"], fell["drop"], fell["at"]) == (1, False, [0, 0, 1], [6, 2])


def test_pushed_over_while_limp(tmp_path):
    """Scenario "Pushed over while limp": the knockdown is the new fall's `after`, and its entry the one sent before."""

    def entry() -> tuple:
        who = {B: SimpleNamespace(status=status(s, B))}
        return LY.falls_of(who, who, {"jointed": {"parts": {"scale": 2}}}, {B: "jointed"})[B]

    s = shaft(tmp_path)
    now = status(s, B)
    at = [int(v) for v in now["position"]]
    was = {"side": 1, "force": "light", "stood": True, "push": [1, 0], "room": [3, 1, 0, 2], "share": 0.1}
    changed(s, B, conditions={**now["conditions"], "prone": None}, fell={**was, "at": at})
    before = entry()
    fell = shoved(s)["fell"]
    assert fell["after"] == {**was, "at": at} and (fell["stood"], fell["drop"]) == (False, [0, 0, 1])
    after = entry()
    assert after[6] == before and after[2] != before[2]
    s.presenter.session.place(A, (5, 2))
    killed(s, A, B)
    dead = entry()  # killed there: the drop's fall before it, and the knockdown before that
    assert dead[6] == after and dead[6][6] == before


def test_killed_where_the_drop_left_them(tmp_path):
    """Scenario "Killed where the drop left them": the death has no `drop`, the fall before it in `after` has."""
    s = shaft(tmp_path)
    first = shoved(s)["fell"]
    session = s.presenter.session
    session.place(A, (5, 2))
    killed(s, A, B)
    fell = status(s, B)["fell"]
    assert "drop" not in fell and (fell["after"]["stood"], fell["after"]["drop"]) == (True, first["drop"])
    who = {B: SimpleNamespace(status=status(s, B))}
    (entry,) = LY.falls_of(who, who, {"jointed": {"parts": {"scale": 2}}}, {B: "jointed"}).values()
    assert len(entry) == 7 and entry[6][6:] == (None, [0, 0, 1])  # noqa: PLR2004  an entry's items


def test_a_drop_undone_and_replayed(tmp_path):
    """The `drop` is the same once the folder is opened or the log replayed, and goes with an undo."""
    s = shaft(tmp_path)
    fell = shoved(s)["fell"]
    session = s.presenter.session
    for again in (SS.open_session(session.folder), SS.replay(session.folder)):
        assert again.state.fighters[B]["fell"] == fell
    session.undo()
    assert "fell" not in status(s, B)


def test_moved_on_after_a_drop():
    """A fall counts only on the cell it landed them on: one moved on afterwards in the turn lies as with none; and
    the rows are counted within a level."""
    grid = walled(["......"] * 3, (["......"] * 3, ["......"] * 3))
    fell = FL.EV.Fell(
        who=B, frm=(2, 9), to=(3, 2), levels=2, damage=1, prone=True, check={}, edge="", level="", place=""
    )
    there = {"position": [3, 2]}
    drop = FL._drop(fell, there, {"position": [1, 8]}, grid)  # noqa: SLF001  the record's own rule, with no fight
    assert drop == ([2, 1], [1, 0], [-1, -1, 2])
    assert FL._drop(fell, {"position": [4, 2]}, None, grid) is None  # noqa: SLF001  the record's own rule, with no fight


def test_falls_with_a_drop():
    """Scenario "With a drop": eight items, the seventh null, the last the drop; one on their own level has six."""
    fell = {"side": 1, "force": "light", "stood": True, "push": [1, 0], "room": ALL}
    dead = {"hp": -9, "max_hp": 10, "conditions": {}, "died_at": [2, 3]}
    who = {
        "down": SimpleNamespace(status={**dead, "fell": {**fell, "drop": [0, 0, 1]}}),
        "here": SimpleNamespace(status={**dead, "fell": fell}),
    }
    got = LY.falls_of(who, who, {"jointed": {"parts": {"scale": 2}}}, dict.fromkeys(who, "jointed"))
    assert got["down"][6:] == (None, [0, 0, 1]) and len(got["here"]) == 6  # noqa: PLR2004  an entry's items


# ----------------------------------------------------------------------------- what a kill takes off (dismemberment)


def slashed(s, actor: str, fid: str, harm: str = "slashing") -> None:
    """`actor`'s jab, of that harm, kills `fid`, who stands with 1 HP of 2: what passes the 2 HP it takes is overkill."""
    changed(s, fid, hp=1, max_hp=2)
    jab = copy.deepcopy(common("jab"))
    for step in jab["on_hit"]:
        if step["step"] == "damage":
            step["type"] = harm
    s.presenter.session.act(R.Command(actor=actor, action=jab, target=fid, others=()), dice())
    assert R.dead_status(status(s, fid))


def flags(monkeypatch, *, gore: bool, overkill: bool) -> None:
    monkeypatch.setattr(SET, "gore", lambda _data=None: gore)
    monkeypatch.setattr(SET, "gore_overkill", lambda _data=None: overkill)


@pytest.mark.parametrize(("over", "count"), [(0.99, 0), (1.0, 1)])
def test_under_the_line(tmp_path, monkeypatch, over, count):
    """Scenario "Under the line": a slashing kill of 0.99 records no `lost`, one of 1.0 a `lost` with one part."""
    s = fight(tmp_path)
    monkeypatch.setattr(MK, "overkills", lambda *_: {B: MK.Overkill(over, "slashing")})
    slashed(s, A, B)
    lost = status(s, B)["fell"].get("lost")
    assert (
        (lost is None) if not count else (lost["harm"], lost["over"], len(lost["parts"])) == ("slashing", over, count)
    )


def test_lost_by_harm():
    """Scenario "By harm": at 3, a blunt kill takes three or four parts, never the head or `half`; the others nothing."""
    blunt = [FL.lost_to("blunt", 3, seed) for seed in range(100)]
    assert {len(p) for p in blunt} == {3, 4} == {len(set(p)) for p in blunt}
    assert not {"head", FL.HALF} & {part for parts in blunt for part in parts}
    assert not any(FL.lost_to(harm, 3, seed) for harm in ("piercing", "fire", None) for seed in range(100))


def test_cut_in_half():
    """Scenario "Cut in half": 5% to 15% of a thousand slashing kills of 1.0 are `half` alone, 40% to 50% of those of 2.5
    have it, with at most one part more.
    """
    once, many = ([FL.lost_to("slashing", over, seed) for seed in range(1000)] for over in (1.0, 2.5))
    assert {len(p) for p in once} == {1}
    assert 50 <= sum(p == [FL.HALF] for p in once) <= 150  # noqa: PLR2004  the scenario's shares
    halves = [p for p in many if FL.HALF in p]
    assert 400 <= len(halves) <= 500  # noqa: PLR2004  the scenario's shares
    assert {len(p) for p in halves} == {1, 2} and {len(p) for p in many if FL.HALF not in p} == {2, 3}


def test_a_limb_once():
    """Scenario "A limb once": no slashing kill of 2.5 takes a limb and its lower part both; the parts are the
    portrait's.
    """
    from fights.engine import portraits as PT

    seen = [FL.lost_to("slashing", 2.5, seed) for seed in range(1000)]
    for limb in ("left_{}_arm", "right_{}_arm", "left_{}_leg", "right_{}_leg"):
        assert not any({limb.format("upper"), limb.format("lower")} <= set(parts) for parts in seen)
    assert {part for parts in seen for part in parts} - {FL.HALF} == set(PT.PIECES) - {"torso"}


def test_bled_out_whole(tmp_path):
    """Scenario "Bled out": who dies of their bleeding lost nothing, however little their max HP."""
    s = fight(tmp_path)
    changed(s, B, max_hp=2, hp=-1, conditions={**status(s, B)["conditions"], "bleeding": [3]})
    s.presenter.session.upkeep(B, dice())
    assert R.dead_status(status(s, B)) and "lost" not in status(s, B)["fell"]


@pytest.mark.parametrize("harm", ["slashing", "blunt"])
def test_lost_replayed(tmp_path, harm):
    """Scenario "Replayed": the same `lost` after opening the folder and replaying the log, and after later turns; an
    undone kill has none.
    """
    s = fight(tmp_path, c=(4, 5))
    slashed(s, A, B, harm)
    session = s.presenter.session
    lost = status(s, B)["fell"]["lost"]
    assert lost["harm"] == harm and lost["parts"] and lost["over"] >= FL.OFF_FROM
    for again in (SS.open_session(session.folder), SS.replay(session.folder)):
        assert again.state.fighters[B]["fell"]["lost"] == lost
    struck(s, A, C)
    assert status(s, B)["fell"]["lost"] == lost
    session.undo()
    session.undo()
    assert "lost" not in status(s, B).get("fell", {})


def test_what_came_off_is_sent(tmp_path, monkeypatch):
    """Scenario "The flags" of "What came off is sent": `lost` is on the map only with both flags on; it is held back
    while the killing blow's motion plays, as `falls` is.
    """
    flags(monkeypatch, gore=True, overkill=True)
    s = fight(tmp_path, parts=True)
    changed(s, B, hp=1, max_hp=2)
    fp = s.presenter
    fp.board.refresh_map()
    s.frame()
    monkeypatch.setattr(MK, "overkills", lambda *_: {B: MK.Overkill(3.0, "slashing")})
    fp.dice = dice()
    assert act(s, "jab")
    assert not any({"falls", "lost"} & set(op.get("f", {})) for op in ops_of(s.frame(), "map"))
    (last,) = [op["f"] for op in motion_end(s) if "falls" in op.get("f", {})]
    parts = status(s, B)["fell"]["lost"]["parts"]
    assert parts and last["lost"] == map_node(s)["lost"] == {B: ["slashing", 3.0, parts]}
    for gore, overkill in ((True, False), (False, True)):
        flags(monkeypatch, gore=gore, overkill=overkill)
        fp.board.refresh_map()
        s.frame()
        node = map_node(s)
        assert B in node["falls"] and not node.get("lost")


def test_a_dismemberment_leaves_no_mark(tmp_path, monkeypatch):
    """Scenario "No mark" of "The parts bleed": the fight's marks are the same with the flags on and off."""
    marks = []
    for on in (True, False):
        flags(monkeypatch, gore=on, overkill=on)
        folder = tmp_path / str(on)
        folder.mkdir()
        s = fight(folder)
        slashed(s, A, B)
        assert status(s, B)["fell"]["lost"]
        marks.append(s.presenter.session.state.marks)
    assert marks[0] == marks[1] and marks[0]


def test_the_play_lays_the_body(tmp_path):
    """Scenario "The turn waits for the body": the `play` of the turn that throws one brings what lays them (`rest`), as
    the motion's end does, and the fallback leaves a client in 3D the time; a turn that throws nobody has none."""
    s = fight(tmp_path, parts=True)
    s.send = lambda _msg: None
    changed(s, B, hp=1, max_hp=60)
    fp = s.presenter
    fp.board.refresh_map()
    s.frame()
    fp.dice = dice()
    (play,) = act(s, "jab")
    (rest,) = play["rest"]
    assert (rest["op"], rest["id"]) == ("set", "map") and B in rest["f"]["falls"]
    assert rest["f"]["twitches"] == {B: ["out", status(s, B)["fell"]["share"]]}
    m = fp.maps["map"]
    assert m.motion_time == pytest.approx(m.duration + MS.MOTION_SLACK + MS.FALL_SLACK)
    assert len(play["focus"]) == len(play["frames"])
    s.handle({"type": "played", "id": "map", "motion": play["motion"]})
    assert map_node(s)["falls"] == rest["f"]["falls"] and map_node(s)["lying"] == rest["f"]["lying"]
