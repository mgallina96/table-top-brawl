"""The map drawn only when it changes (web-mapview): a message that leaves the map alone draws none of it, one that
changes it draws it once, and the map sent is always the one a fresh drawing gives.

Every test points the data root at its own `tmp_path` once the fight's names are found: `3` writes settings.json there.
"""

from __future__ import annotations

import pytest

from fights import fight as F
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import resolve as R
from fights.present.fight import board as BD
from fights.present.fight import screens as FD
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightProgram
from fights.web import host as H
from fights.web import tree as T
from web_tree import held, level, node, ops_of, page_key

SIZE = (160, 45)


def web_fight(
    tmp_path, monkeypatch, *, map_name: str = "arena", places: tuple = ("3,4", "6,4"), view3d: bool = False, sides=()
):
    """A web fight of the fixture duo on `map_name` at `places`, seed 3, no motion, drawing its own layers."""
    p = F.parser()
    args = p.parse_args(
        [
            "Aida Grassi",
            "Zoie Ross",
            "--map",
            str(R.MAPS_PATH / f"{map_name}.json"),
            "--place",
            f"Aida Grassi={places[0]}",
            "--place",
            f"Zoie Ross={places[1]}",
            "--logs",
            str(tmp_path / "logs"),
            "--seed",
            "3",
            "--motion",
            "off",
            "--callouts",
            "on",
            *(word for side in sides for word in ("--side", side)),
        ]
    )
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    setup = FS.fight_setup(p, args)
    monkeypatch.setattr(paths, "DATA", tmp_path)
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "settings.json").write_text('{"map_3d": %s}' % str(view3d).lower(), encoding="utf-8")
    s = H.Session(FightProgram(setup), SIZE)
    s.set_layers(on=True)
    s.view_message()
    s.rest()  # every level, as the server sends them right after
    return s


@pytest.fixture
def drawn(monkeypatch):
    """The `bare` flag of each map_text() call the board makes, in order."""
    calls: list[bool] = []
    real = BD.map_text

    def counted(*args, **kw):
        calls.append(kw.get("bare", False))
        return real(*args, **kw)

    monkeypatch.setattr(BD, "map_text", counted)
    return calls


key = page_key


def cursor(s: H.Session, x: int, y: int) -> dict:
    """The browser's cursor on (x, y)."""
    return s.handle({"type": "map", "id": "map", "action": "cursor", "x": x, "y": y})


def turned(s: H.Session, z: int) -> dict:
    """The browser shows level `z`, no cell of it taking the cursor."""
    return s.handle({"type": "map", "id": "map", "action": "cursor", "level": z, "look": 1})


@pytest.mark.parametrize("view3d", [False, True])
def test_a_step_in_the_action_list(tmp_path, monkeypatch, drawn, view3d):
    """Scenario "A step in the action list": the highlight between two actions with the same shading and previews."""
    s = web_fight(tmp_path, monkeypatch, view3d=view3d)
    acts = s.presenter.actions
    quiet = 0
    for _ in range(12):
        before = s.presenter.board.map_key(s.presenter.part("map"), s.presenter.actor)
        drawn.clear()
        msg = key(s, "down")
        if s.presenter.board.map_key(s.presenter.part("map"), s.presenter.actor) == before:
            quiet += 1
            assert drawn == []
            assert not ops_of(msg, "map")
    assert acts is s.presenter.actions
    assert quiet > 0, "no two neighbouring actions left the map alone"


@pytest.mark.parametrize("size", ["medium", "huge"])
def test_only_the_rows_shaded_anew(tmp_path, monkeypatch, size):
    """Scenarios "A preview draws no text" and "Only the rows whose shading changed": going through the whole list, a step
    that changes only the previewed paths draws no text, one that changes the shading draws some rows, and the map is
    always the one drawn afresh, a big figure standing across the edge of the rows included."""
    s = web_fight(tmp_path, monkeypatch)
    board = s.presenter.board
    if size == "huge":
        s.presenter.chars[1]["size"] = size
        assert R.foot(s.presenter.chars[1]) == 3  # noqa: PLR2004 - a huge one's square
        board.drawn = {}
        s.resend()
    windows: list = []
    real = BD.map_text

    def seen(*args, **kw):
        windows.append(kw["window"].rows)
        return real(*args, **kw)

    monkeypatch.setattr(BD, "map_text", seen)
    paths_only = shading = 0
    fewest = s.presenter.grid["h"]
    for step in ("down",) * 14 + ("up",) * 14:
        view, actor = s.presenter.part("map"), s.presenter.actor
        before = board.map_key(view, actor)
        windows.clear()
        key(s, step)
        after, drew = board.map_key(view, actor), list(windows)
        if after != before and after._replace(previews=before.previews) == before:
            paths_only += 1
            assert drew == []
        elif after != before and after._replace(previews=before.previews, shade=before.shade) == before:
            shading += 1
            assert len(drew) == 2  # noqa: PLR2004 - the text and the floor
            fewest = min(fewest, *drew)
        sent = T.find(s.sent.screens[-1], "map")
        kept = board.drawn
        new = fresh(s)
        assert [k for k in new if new[k] != sent.get(k)] == [], f"after {step}"
        board.drawn = kept  # the next step goes on from the rows put together, not from the fresh drawing
    assert paths_only and shading, (paths_only, shading)
    assert fewest < s.presenter.grid["h"], "every change of shading drew the whole map"


def test_drawn_once(tmp_path, monkeypatch, drawn):
    """Scenario "Drawn once": a destination set in the 3D view draws the text once and its bare floor once."""
    s = web_fight(tmp_path, monkeypatch, view3d=True)
    key(s, "m")
    drawn.clear()
    cursor(s, 4, 4)
    assert drawn == []  # the browser draws the cursor
    key(s, "enter")
    assert s.presenter.dest == (4, 4)
    assert sorted(drawn) == [False, True]


def test_one_cell_moved(tmp_path, monkeypatch):
    """Scenario "One cell moved": the cursor's step sends no cell of the map, and the pane names the new cell."""
    s = web_fight(tmp_path, monkeypatch, view3d=True)
    key(s, "m")
    msg = cursor(s, 4, 4)
    assert not [op for op in msg["ops"] if op["op"] in ("cells", "floor", "ground")]
    assert "go to 4,4" in node(s.resend(), "mappane")["sub"]


def fresh(s: H.Session) -> dict:
    """The fight map's node drawn afresh: nothing kept by the board, the presenter's state or the serializer."""
    p = s.presenter
    p.board.drawn, p.board.laid = {}, {}
    p.board.refresh_map()
    return T.find(T.Serializer(p.program if hasattr(p, "program") else s.program, {}, {}).screen(p), "map")


SCRIPT = (
    *("down", "down", "t", "down", "enter", "ctrl+i", "ctrl+k o", "ctrl+k o", "ctrl+k o", "ctrl+i", "m"),
    *((4, 4), (5, 4), "enter", "ctrl+k o", "ctrl+k o", "x", "ctrl+k o", "v", "down", "x", "x", "u", "x", "ctrl+k r", "v", "l"),
    *("down", "down", "down", "down", "down", "x", "u", "u", "s", "m", "z", (3, 3), "escape", "z", "x"),
)


@pytest.mark.parametrize(
    ("map_name", "places"),
    [
        ("arena", ("3,4", "6,4")),
        ("two_level_loft", ("3,4,0", "5,4,0")),
        ("two_level_loft", ("3,3,1", "4,3,0")),  # one above the other's level, each seen from it (the arrow, the gaps)
        ("bar", ("3,3", "6,3")),
    ],
)
def test_never_stale(tmp_path, monkeypatch, map_name, places):
    """Scenario "Never stale": after every step of a scripted fight the map sent equals one drawn afresh, every level of
    it, whichever shows."""
    s = web_fight(tmp_path, monkeypatch, map_name=map_name, places=places)
    script = (*SCRIPT, "m", 1, (4, 4), 0, "x", 1, "x", "u")
    for i, step in enumerate(script):
        if isinstance(step, tuple):
            cursor(s, *step)
        elif isinstance(step, int):
            turned(s, step)
        else:
            for name in step.split(" "):  # `ctrl+k o`: a line of the list
                key(s, name)
        assert s.presenter.__class__.__name__ == "FightPresenter", f"{step} (step {i}) opened another screen"
        sent = T.find(s.sent.screens[-1], "map")
        new = fresh(s)
        differ = [k for k in new if new[k] != sent.get(k)]
        assert differ == [], f"after {step!r} (step {i})"
    acted = [e for e in s.presenter.session.entries if e["op"] == "act"]
    assert acted, "the script played no turn"


MEZZANINE = "two_level_loft"  # the ground, and a mezzanine with open air from 4,1 to 7,3


def test_only_the_level_that_changed(tmp_path, monkeypatch, drawn):
    """Scenario "Only the level that changed": Zoie walks on the mezzanine, nobody under her: the ground is sent the
    marks over the cells she left and took; on the ground, the mezzanine isn't even drawn again."""
    s = web_fight(tmp_path, monkeypatch, map_name=MEZZANINE, places=("2,2,0", "1,4,1"))
    ground, up = (level(node(held(s), "map"), z)["id"] for z in (0, 1))
    s.presenter.board.map_pick(R.to_cell([3, 4, 1], s.presenter.grid))
    s.frame()
    drawn.clear()
    msg = key(s, "x")
    (under,) = [op["cells"] for op in ops_of(msg, ground) if op["op"] == "cells"]
    assert {(1, 4), (3, 4)} <= {(x, y) for x, y, *_ in under}
    assert {(x, y) for x, y, *_ in under if (x, y) not in {(1, 4), (3, 4)}} <= shaded_cells(s, 0)
    assert any(op["op"] == "cells" for op in ops_of(msg, up))
    # Aida's turn: a destination on the ground, under the mezzanine's floor
    drawn.clear()
    s.presenter.board.map_pick((2, 3))
    msg = s.frame()
    assert drawn == [False, True]  # the ground's text, and the floor the 3D view draws
    assert ops_of(msg, ground) and not ops_of(msg, up)


def shaded_cells(s: H.Session, z: int) -> set[tuple[int, int]]:
    """The cells level `z` shows shaded for the turn (as the level's own)."""
    h = s.presenter.grid["h"] + 1
    return {(x, y - z * h) for x, y in s.presenter.maps["map"].shade if y // h == z}


def test_a_map_with_one_level(tmp_path, monkeypatch):
    """Scenario "A map with one level": the map's node is its level's, and nothing follows the first view."""
    s = web_fight(tmp_path, monkeypatch)
    n = node(held(s), "map")
    assert not [c for c in n.get("c", ()) if c["k"] == "Level"] and len(n["cells"]) == s.presenter.grid["h"]
    s.resend()
    assert s.rest() is None


def test_the_first_view_holds_the_level_to_see(tmp_path, monkeypatch):
    """The browser holds every level: the level the host asks to see first, the other in the patch that follows."""
    s = web_fight(tmp_path, monkeypatch, map_name=MEZZANINE, places=("2,2,0", "1,4,1"))
    again = H.Session(s.program, SIZE)
    again.set_layers(on=True)
    n = node(again.view_message(), "map")
    assert [bool(level(n, z).get("cells")) for z in (0, 1)] == [False, True]  # Zoie's, upstairs
    more = again.rest()
    assert more is not None and more["ops"]
    assert [bool(level(node(held(again), "map"), z).get("cells")) for z in (0, 1)] == [True, True]


def test_a_falls_frames_on_both_levels(tmp_path, monkeypatch):
    """A motion plays on every level it touches: Aida, shoved off the mezzanine, leaves it in one frame and lands on the
    ground in a later one, whichever level shows."""
    s = web_fight(tmp_path, monkeypatch, map_name=MEZZANINE, places=("3,2,1", "2,2,1"))
    fp = s.presenter
    fp.motion = True
    fp.dice = D.Scripted({"attack": 10, "defense": 1, "fall_check": 1, "fall_damage": 1}, otherwise=5, spare=True)
    ids = [level(node(held(s), "map"), z)["id"] for z in (0, 1)]
    fp.target_id = next(R.fid(c) for c in fp.chars if c["name"] == "Aida Grassi")
    fp.action_id = "shove"
    fp.actions.rebuild_actions()
    s.frame()
    s.handle({"type": "key", "key": "x"})
    (play,) = [m for m in s.take_plays() if m["type"] == "play"]
    seen = [{i for i in ids if f.get("levels", {}).get(i, {}).get("cells")} for f in play["frames"]]
    assert ids[1] in set.union(*seen) and ids[0] in set.union(*seen)
    landed = next(f["levels"][ids[0]] for f in play["frames"] if (4, 2) in flashed(f, ids[0]))
    assert [4, 2] in [c[:2] for c in landed["cells"]]
    assert not any((4, 2) in flashed(f, ids[1]) for f in play["frames"])  # not on the open air above it


def flashed(frame: dict, lid: str) -> set[tuple[int, int]]:
    """The fighters' cells frame `frame` of a `play` flashes on level `lid`."""
    return {(c[0], c[1]) for c in frame.get("levels", {}).get(lid, {}).get("flash", ())}


def test_a_level_not_drawn_changes_no_colour(tmp_path, monkeypatch):
    """The sides' colours are given out before anything is drawn, down the map's rows: the bar asked first, a fighter
    acting first or a level not sent yet give the same ones."""
    given = []
    for i in range(3):
        s = web_fight(
            tmp_path / str(i),
            monkeypatch,
            map_name=MEZZANINE,
            places=("1,4,1", "2,2,0"),
            sides=("Aida Grassi=blue", "Zoie Ross=red"),
        )
        fp = s.presenter
        fp.side_colors.clear()
        fp.give_colours()
        if i == 1:
            fp.roster.refresh_roster()
        if i == 2:  # noqa: PLR2004  the mezzanine drawn before the ground
            fp.board.drawn = {}
            with fp.maps["map"].at_level(1):
                fp.board.refresh_map()
        given.append(list(fp.side_colors.items()))
        monkeypatch.undo()
    assert given[0][0][0] == "red" and given[0] == given[1] == given[2]  # Zoie's row is the ground's


def test_a_fight_with_no_map_yet(tmp_path):
    """A free fight that starts on the map picker: its first view is drawn, in a tab that draws the layers too."""
    p = F.parser()
    args = p.parse_args(["Aida Grassi", "Zoie Ross", "--logs", str(tmp_path / "logs"), "--seed", "3"])
    F.apply_setting(p, args)
    F._apply_paths(p, args)
    s = H.Session(FightProgram(FS.fight_setup(p, args)), SIZE)
    s.set_layers(on=True)
    fight = s.view_message()["screens"][0]["root"]
    assert s.presenter is not s.program and node(fight, "map")["k"] == "Map"
    assert isinstance(s.presenter, FD.MapPick)


def test_the_sides_colours_in_the_maps_order(tmp_path, monkeypatch):
    """The sides take their colours as the map draws them (Zoie above Aida, then Aida above Zoie), whoever's turn it is
    first: the fighters' bar is filled after the map."""
    for name, places, first in (("a", ("3,4", "3,2"), "red"), ("b", ("3,2", "3,4"), "blue")):
        s = web_fight(tmp_path / name, monkeypatch, places=places, sides=("Aida Grassi=blue", "Zoie Ross=red"))
        assert next(iter(s.presenter.side_colors)) == first
        monkeypatch.undo()
