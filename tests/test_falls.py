"""How a fighter lies and how the dead fell (map-3d-ragdoll): the status key `fell` and the map node's `falls`.

The turns are played on a web fight's session in an open room (test_web_mapview.fire_fight()), the dice scripted; the
falls themselves are the client's (web/client/test/ragdoll.test.ts, bodies.test.ts).
"""

from __future__ import annotations

import zlib
from types import SimpleNamespace

import pytest

from conftest import common
from fights.engine import dice as D
from fights.engine import falls as FL
from fights.engine import resolve as R
from fights.engine import session as SS
from fights.engine import state as SM
from fights.present.map import layers as LY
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
    assert struck(s, A, B) >= 2  # noqa: PLR2004  half of it and more
    assert status(s, B)["fell"] == {"side": 1, "force": "heavy", "stood": True, "push": [1, 0], "room": ALL}


def test_knocked_down_then_killed(tmp_path):
    """Scenario "Knocked down, then killed": A, west of B, lays them down; C, south-east, kills them lightly."""
    s = fight(tmp_path, c=(6, 5))
    knocked_down(s, A, B)
    assert status(s, B)["fell"] == {"side": 1}
    changed(s, B, max_hp=100, hp=-50)
    assert struck(s, C, B) < 15  # noqa: PLR2004  light: under 0.15 of 100
    assert status(s, B)["fell"] == {"side": 1, "force": "light", "stood": False, "push": [-1, -1], "room": ALL}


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
    assert status(s, B)["fell"] == {"side": -1}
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
    assert both == [{"side": -1}, {"side": 1, "force": "heavy", "stood": True, "push": [1, 0], "room": ALL}]
    for again in (SS.open_session(session.folder), SS.replay(session.folder)):
        assert [again.state.fighters[f]["fell"] for f in (B, C)] == both
    killed(s, A, B)
    assert status(s, B)["fell"]["force"]
    session.undo()
    assert status(s, B)["fell"] == before


def test_who_is_in_falls():
    """Scenario "Who is in it": one with parts killed standing, one with parts killed lying (from a save without
    `room`), a body without parts, one with no `fell` and one with parts lying alive: `falls` has the first two.
    """

    def body(**more) -> SimpleNamespace:
        return SimpleNamespace(status={"hp": -9, "max_hp": 10, "conditions": {}, "died_at": [2, 3], **more})

    fell = {"side": -1, "force": "light"}
    alive = {"hp": 5, "max_hp": 10, "conditions": {"prone": None}, "position": [1, 1], "fell": {"side": 1}}
    who = {
        "stood": body(fell={**fell, "stood": True, "push": [-1, 0], "room": [0, 3, 2, 1]}),
        "lay": body(fell={**fell, "stood": False, "push": [0, 1]}),
        "plain": body(fell={**fell, "stood": True, "push": [-1, 0]}),
        "old": body(),
        "alive": SimpleNamespace(status=alive),
    }
    portraits = {"jointed": {"parts": {"scale": 2}}, "duo": {}}
    names = dict.fromkeys(who, "jointed") | {"plain": "duo"}
    got = LY.falls_of(who, who, portraits, names)
    assert got == {
        "stood": (-1, "light", zlib.crc32(b"stood:2,3"), [-1, 0], True, [0, 3, 2, 1]),
        "lay": (-1, "light", zlib.crc32(b"lay:2,3"), [0, 1], False, ALL),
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
    assert not any({"falls", "lying"} & set(op.get("f", {})) for op in ops_of(s.frame(), "map"))
    (last,) = [op["f"] for op in motion_end(s) if "falls" in op.get("f", {})]
    side, force, seed, *how = last["falls"][B]
    assert [e[2] for e in last["lying"]] == [B] and (side, force, how) == (1, "heavy", [[1, 0], True, ALL])
    assert map_node(s)["falls"] == {B: [side, force, seed, *how]}
    again = SS.open_session(fp.session.folder).state.fighters[B]
    assert again["fell"] == status(s, B)["fell"] and FL.seed_of(B, again["died_at"]) == seed
