"""Motions in the 3D view (map-3d-motion): what a `play` carries for it, on the host's Session.

The frames set the map's `living` where a fighter moves, carry the 3D floor's changed cells as a `floor` op and, on a
hit, the `strike` and the flashed cards. The client's side (the slide, the hop, the lunge) is tested in
`web/client/test/moves.test.ts`; the browser's in `tests/test_web_map_3d.py`. The fights are
`test_web_mapview.fire_fight()`'s, with the 3D view on (settings.map_3d() patched true: nothing is written).
"""

from __future__ import annotations

from fights.engine import dice as D
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present.map import draw as MD
from fights.present.map import layers as LY
from fights.web import host as H
from test_web_mapview import act, fire_fight, key, map_node, motion_end, node_cell
from web_tree import ops_of

A_ID, B_ID = "aida_grassi", "zoie_ross"


def fight_3d(tmp_path, monkeypatch, *fighters: tuple[str, tuple[int, int]]) -> H.Session:
    """fire_fight() with the 3D view on (a client that draws the layers, motion on)."""
    monkeypatch.setattr(SET, "map_3d", lambda _data=None: True)
    s = fire_fight(tmp_path, *fighters)
    assert s.presenter.view3d
    return s


def living_sets(play: dict, fid: str) -> list[list[int]]:
    """The cells `fid` has in each `set` of the map's `living` in the play's frames, in order."""
    out = []
    for frame in play["frames"]:
        for op in frame.get("ops", []):
            if op["op"] == "set" and op["id"] == "map" and "living" in op["f"]:
                out.extend(e[:2] for e in op["f"]["living"] if e[2] == fid)
    return out


def test_a_three_step_walk(tmp_path, monkeypatch):
    """Scenario "A three-step walk": Aida walks from 2,2 to 5,2: the frames set `living` with her at 3,2, 4,2 and
    5,2; the patch with the `play` sets no `living`, and the motion's end leaves her at 5,2."""
    s = fight_3d(tmp_path, monkeypatch, ("Aida Grassi", (2, 2)), ("Zoie Ross", (9, 6)))
    fp = s.presenter
    assert fp.actor["name"] == "Aida Grassi"
    fp.dest = (5, 2)
    fp.actions.rebuild_actions()
    patch = key(s, "x")
    (play,) = [p for p in s.take_plays() if p["type"] == "play"]
    assert living_sets(play, A_ID) == [node_cell(s, (3, 2)), node_cell(s, (4, 2)), node_cell(s, (5, 2))]
    assert not any("living" in op.get("f", {}) for op in ops_of(patch, "map"))
    motion_end(s)
    assert [e[:2] for e in map_node(s)["living"] if e[2] == A_ID] == [node_cell(s, (5, 2))]


def test_a_push_jumps_in_one_frame(tmp_path, monkeypatch):
    """Scenario "A push": a frame that puts Zoie three cells east of where she stood: her `living` entry jumps the
    three cells in that frame (the client slides it without the hop)."""
    s = fight_3d(tmp_path, monkeypatch, ("Aida Grassi", (4, 4)), ("Zoie Ross", (5, 4)))
    fp = s.presenter
    frames = [MD.Frame(0.1), MD.Frame(0.1, fighters={B_ID: (8, 4)})]
    got = LY.ground_layers(fp.grid, fp.chars, (), None, fog=None, tileset=fp.tileset, anim=frames)
    zoie = [[e[:2] for e in living if e[2] == B_ID] for living in got["living_frames"]]
    assert zoie == [[(5, 4)], [(8, 4)]]


def test_a_flash_on_the_floor(tmp_path, monkeypatch):
    """Scenario "A flash on the floor": Aida's jab lands on Zoie at 5,4: the hit's frame has a `floor` op with the
    cell 5,4 in the flash's colour; the patch with the `play` has no `floor` op, and the motion's end brings the
    cell back."""
    s = fight_3d(tmp_path, monkeypatch, ("Aida Grassi", (4, 4)), ("Zoie Ross", (5, 4)))
    fp = s.presenter
    before = map_node(s)["floor"]
    fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
    (play,) = act(s, "jab")
    hit = next(f for f in play["frames"] if f.get("strike"))
    colour = hit["flash"][0][2]
    m = fp.maps["map"]
    fx, fy = 5 - m.drawn.x0, 4 - m.drawn.y0  # the floor's cells are the drawn window's
    floored = [op for op in hit["ops"] if op["op"] == "floor"]
    assert any(c[:2] == [fx, fy] and c[4] == colour for op in floored for c in op["cells"])
    end = motion_end(s)
    assert map_node(s)["floor"][fy][fx] == before[fy][fx] or any(op["op"] == "floor" for op in end)


def test_a_jab_lands(tmp_path, monkeypatch):
    """Scenario "A jab lands": A at 4,4 jabs B at 5,4: the hit's frame carries `strike` [A's id, 5, 4] and `flash`
    with B's cell; no other frame strikes."""
    s = fight_3d(tmp_path, monkeypatch, ("Aida Grassi", (4, 4)), ("Zoie Ross", (5, 4)))
    fp = s.presenter
    fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
    (play,) = act(s, "jab")
    strikes = [f["strike"] for f in play["frames"] if "strike" in f]
    assert strikes == [[A_ID, *node_cell(s, (5, 4))]]
    hit = next(f for f in play["frames"] if "strike" in f)
    assert [c[:2] for c in hit["flash"]] == [node_cell(s, (5, 4))]
    assert R.position(next(c for c in fp.chars if R.fid(c) == A_ID)) == (4, 4)


def test_no_strike_on_a_flash_with_no_one(tmp_path, monkeypatch):
    """A frame of phase ACT flashing a cell nobody stands on carries no strike; a fade's flash carries none either."""
    s = fight_3d(tmp_path, monkeypatch, ("Aida Grassi", (4, 4)), ("Zoie Ross", (5, 4)))
    fp = s.presenter
    frames = [
        MD.Frame(0.1, flash={(7, 7): MD.HIT_BG}, phase=MD.ACT),
        MD.Frame(0.1, flash={(5, 4): (MD.HIT_BG, 0.5)}, phase=MD.ACT),
        MD.Frame(0.1, flash={(5, 4): MD.HIT_BG}, phase=MD.ACT),
    ]
    got = LY.strikes_of(frames, fp.chars, A_ID, (0, 0))
    assert got[0] == {}
    assert got[1] == {"flash": [[5, 4, MD.HIT_BG, 0.5]]}
    assert got[2] == {"strike": [A_ID, 5, 4], "flash": [[5, 4, MD.HIT_BG, 1.0]]}
