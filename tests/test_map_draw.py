"""The map drawn only when it changes (web-mapview): a message that leaves the map alone draws none of it, one that
changes it draws it once, and the map sent is always the one a fresh drawing gives.

Every test points the data root at its own `tmp_path` once the fight's names are found: `3` writes settings.json there.
"""

from __future__ import annotations

import pytest

from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.present.fight import board as BD
from fights.present.fight import screens as FD
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightProgram
from fights.web import host as H
from fights.web import tree as T
from web_tree import node, ops_of

SIZE = (160, 45)


def web_fight(tmp_path, monkeypatch, *, map_name: str = "arena", places: tuple = ("3,4", "6,4"), view3d: bool = False, sides=()):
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


def key(s: H.Session, name: str) -> dict:
    """`name` pressed; the host's answer."""
    return s.handle({"type": "key", "key": name})


def cursor(s: H.Session, x: int, y: int) -> dict:
    """The browser's cursor on (x, y)."""
    return s.handle({"type": "map", "id": "map", "action": "cursor", "x": x, "y": y})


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
    p.board.drawn, p.board.laid = None, {}
    p.board.refresh_map()
    return T.find(T.Serializer(p.program if hasattr(p, "program") else s.program, {}, {}).screen(p), "map")


SCRIPT = (
    *("down", "down", "t", "down", "enter", "S", "O", "O", "O", "S", "m"),
    *((4, 4), (5, 4), "enter", "O", "O", "x", "O", "3", "down", "x", "x", "u", "x", "R", "3", "N"),
    *("down", "down", "down", "down", "down", "x", "u", "u", "V", "M", (3, 3), "escape", "M", "x"),
)


@pytest.mark.parametrize(
    ("map_name", "places"), [("arena", ("3,4", "6,4")), ("two_level_loft", ("3,4,0", "5,4,0")), ("bar", ("3,3", "6,3"))]
)
def test_never_stale(tmp_path, monkeypatch, map_name, places):
    """Scenario "Never stale": after every step of a scripted fight the map sent equals one drawn afresh."""
    s = web_fight(tmp_path, monkeypatch, map_name=map_name, places=places)
    script = (*SCRIPT, "m", "greater_than_sign", (4, 4), "less_than_sign", "x", "u")
    for i, step in enumerate(script):
        if isinstance(step, tuple):
            cursor(s, *step)
        else:
            key(s, step)
        assert s.presenter.__class__.__name__ == "FightPresenter", f"{step} (step {i}) opened another screen"
        sent = T.find(s.sent.screens[-1], "map")
        new = fresh(s)
        differ = [k for k in new if new[k] != sent.get(k)]
        assert differ == [], f"after {step!r} (step {i})"
    acted = [e for e in s.presenter.session.entries if e["op"] == "act"]
    assert acted, "the script played no turn"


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
