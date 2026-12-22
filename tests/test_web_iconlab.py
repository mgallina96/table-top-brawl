"""The icon preview (icon-preview spec): `fights-web --icons` on the web host, no browser.

Every test runs an `IconLab` in a host Session with the fixture setting (tests/fixtures/data/: the Arena), plus a
Dragon (huge, the fixture's dragon.svg) and the Cyclops with an icon of its own (written in tmp_path), lent to the
creature library by the `creatures` fixture: a new fixture creature changes what other tests list as known. Icon
files being edited are written in tmp_path, and the watch timer is fired by hand (a session without a loop sets no
timer).
"""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest

from fights.engine import filenames as FN
from fights.engine import icons as IC
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import kit as K
from fights.present.map import draw as MD
from fights.web import host as H
from fights.web import iconlab as IL
from fights.web import server as SV
from fights.web import spans as SP
from web_tree import node, ops_of

SIZE = (160, 45)
SHAPE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"{base}>{body}</svg>'
BOX = '<rect class="body" x="10" y="10" width="80" height="80"/>'
DISC = '<circle class="body" cx="50" cy="50" r="30"/>'


def setup(**kw) -> IL.Setup:
    """The command line's setup (`kw`: map, fighter, creature, icon), any error raised as AssertionError."""
    args = SimpleNamespace(**({"map": "Arena", "fighter": None, "creature": "dragon", "icon": None} | kw))

    def error(msg: str) -> None:
        raise AssertionError(msg)

    return IL.setup_from(args, error)


def session(**kw) -> H.Session:
    """A layers session of the preview (`kw`: setup()'s), its first view sent."""
    s = H.Session(IL.IconLabProgram(setup(**kw)), SIZE)
    s.set_layers(on=True)
    s.view_message()
    return s


def lab(s: H.Session) -> IL.IconLab:
    return s.presenter  # type: ignore[return-value]


def main_map(s: H.Session) -> dict:
    """The main map's node as the client holds it after a whole view."""
    return node(s.resend(), IL.MAP_ID)


def save(path, body: str, base: str = "") -> None:
    """The icon file written with `body`, its modification time moved on (a save, whatever the clock's grain)."""
    before = path.stat().st_mtime_ns if path.exists() else 0
    path.write_text(SHAPE.format(base=base, body=body), encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, max(st.st_mtime_ns, before + 1_000_000_000)))


def tick(s: H.Session) -> dict:
    """The watch timer fires: the patch it brings."""
    lab(s).handle(EV.Timer(IL.WATCH))
    return s.frame()


def change(s: H.Session, target: str, value: str) -> dict:
    """A control changed (a choice picked, a field typed): the patch it brings."""
    lab(s).handle(EV.Changed(target, value))
    return s.frame()


def click(s: H.Session, cid: str) -> dict:
    """A click on a tick box or a button."""
    return s.handle({"type": "click", "id": cid})


def map_sets(patch: dict, mid: str = IL.MAP_ID) -> dict:
    """The fields a patch sets on map `mid` (merged)."""
    out: dict = {}
    for op in ops_of(patch, mid):
        if op["op"] == "set":
            out |= op["f"]
        elif op["op"] == "replace":
            out |= op["n"]
    return out


def footprint(n: dict, fig: list) -> list[tuple[int, int]]:
    """The cells of a figure's footprint in its map node's cells."""
    col, row, size = fig[:3]
    return [(col + i, row + j) for j in range(size) for i in range(size)]


def cell(n: dict, at: tuple[int, int]) -> list:
    x, y = at
    return n["cells"][y][x]


def shapes(name: str) -> list:
    """An icon's shapes as the wire carries them."""
    return [[c, t, a, d] for c, t, a, d in IC.load(name)]


CYCLOPS = '<rect class="body" x="30" y="20" width="40" height="73"/><circle class="cut" cx="50" cy="35" r="6"/>'


@pytest.fixture(autouse=True)
def creatures(tmp_path, monkeypatch):
    """The library's creatures with a huge Dragon (icon dragon) and the Cyclops given an icon `cyclops`."""
    import copy

    real = R.common_creatures()
    drake = next(t for t in real if t["id"] == "drake")
    dragon = copy.deepcopy(drake) | {"id": "dragon", "name": "Dragon", "size": "huge", "icon": "dragon"}
    lent = [t | {"icon": "cyclops"} if t["id"] == "cyclops" else t for t in real] + [dragon]
    monkeypatch.setattr(R, "common_creatures", lambda: lent)
    path = tmp_path / "icons" / "cyclops.svg"
    path.parent.mkdir()
    save(path, CYCLOPS, ' data-baseline="93"')
    find = IC.find
    monkeypatch.setattr(IC, "find", lambda name: path if name == "cyclops" else find(name))


@pytest.fixture
def svg(tmp_path):
    """An icon file outside any setting (a box), being edited."""
    path = tmp_path / "wip" / "newcomer.svg"
    path.parent.mkdir()
    save(path, BOX)
    return path


# =========================================================================== the program


def test_a_dragon_on_the_arena():
    """Scenario "A dragon on the arena": the map node holds a figure for the dragon with its size and icon, the
    dragon's shapes, and its footprint's cells carry the FIGURE flag."""
    s = session()
    n = main_map(s)
    (fig,) = n["figures"]
    assert fig[2:5] == [3, "dragon", "dragon"]
    assert n["icons"] == {"dragon": shapes("dragon")}
    assert all(cell(n, at)[3] & SP.FIGURE for at in footprint(n, fig))
    assert lab(s).problems() == []


def test_the_footprint_sits_in_the_middle():
    """The dragon (3 x 3) on the Arena (10 x 10, walls round it) stands at the free fit nearest the middle."""
    s = session()
    assert R.position(lab(s).fighter()) == (3, 3)


def test_changing_the_fighter():
    """Scenario "Changing the fighter": from the dragon to the cyclops, the next patch's map holds the cyclops's
    figure and icon and no dragon."""
    s = session()
    got = map_sets(change(s, "fighter", "creature:cyclops"))
    assert [f[3:5] for f in got["figures"]] == [["cyclops", "cyclops"]]
    assert set(got["icons"]) == {"cyclops"}


def test_exclusive_modes(tmp_path):
    """Scenario "Exclusive modes": `fights-web --icons --replay DIR` is a usage error."""
    with pytest.raises(SystemExit) as e:
        SV.main(["--icons", "--replay", str(tmp_path)])
    assert e.value.code == 2


@pytest.mark.parametrize(
    ("kw", "said"),
    [({"map": "Nowhere"}, "not the name of a map"), ({"creature": None, "fighter": "Nobody"}, "not the name of")],
)
def test_bad_names_exit(kw, said):
    """A bad --map or --fighter exits with fight's words."""
    with pytest.raises(AssertionError, match=said):
        setup(**kw)


def test_doesnt_fit(tmp_path):
    """Scenario "Doesn't fit": the dragon on a closet (2 x 2 of floor): the problems pane says so, the program runs."""
    closet = tmp_path / "closet.json"
    legend = {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}, ".": {"name": "the floor", "tags": []}}
    closet.write_text(json.dumps({"name": "Closet", "rows": ["####", "#..#", "#..#", "####"], "legend": legend}))
    s = session(map=str(closet))
    assert any("doesn't fit on Closet" in p for p in lab(s).problems())
    assert "doesn't fit on Closet" in "".join(str(x) for x in node(s.resend(), "problems")["text"])
    change(s, "fighter", "creature:ghoul")  # still running: a medium fighter fits
    assert not any("fit" in p for p in lab(s).problems())
    assert [f[3] for f in main_map(s)["figures"]] == [] and R.position(lab(s).fighter()) is not None


def test_no_icon_is_a_problem():
    """A fighter with no icon: the problems pane says so and the map shows their label (no figure)."""
    s = session(creature="ghoul")
    assert any("has no icon" in p for p in lab(s).problems())
    assert main_map(s)["figures"] == []


def test_a_sheet_naming_a_missing_icon(tmp_path):
    """A sheet whose icon the setting has no file for: its lint (balance.icon_errors()) in the problems pane."""
    found = FN.find_by_name("Zoie Ross", R.FIGHTERS_PATH)
    sheet = json.loads(found.read_text(encoding="utf-8")) | {"icon": "nothing"}
    path = tmp_path / "zoie.json"
    path.write_text(json.dumps(sheet), encoding="utf-8")
    s = session(creature=None, fighter=str(path))
    assert any(p.startswith("icon 'nothing'") for p in lab(s).problems())


# =========================================================================== live reload


def test_a_saved_change_shows(svg):
    """Scenario "A saved change shows": the file rewritten with another body, the timer fires: the patch carries the
    map's new icons entry."""
    s = session(icon=str(svg))
    assert "icons" not in map_sets(tick(s))  # nothing saved: nothing to send
    save(svg, DISC)
    got = map_sets(tick(s))
    assert got["icons"]["newcomer"] == [["body", "circle", {"cx": 50.0, "cy": 50.0, "r": 30.0}, False]]
    assert "reloaded" in node(s.resend(), "mappane")["sub"]


def test_a_new_baseline(svg):
    """Scenario "A new baseline": data-baseline from 100 to 90: the patch carries the baselines entry 90."""
    save(svg, BOX, ' data-baseline="100"')
    s = session(icon=str(svg))
    assert main_map(s)["baselines"] == {"newcomer": 100.0}
    save(svg, BOX, ' data-baseline="90"')
    assert map_sets(tick(s))["baselines"] == {"newcomer": 90.0}


def test_saved_by_rename(svg):
    """Scenario "Saved by rename": missing at one look, back with new content at the next: the first changes
    nothing, the second sends the new shapes."""
    s = session(icon=str(svg))
    svg.unlink()
    assert map_sets(tick(s)) == {}
    assert lab(s).problems() == []
    save(svg, DISC)
    assert map_sets(tick(s))["icons"]["newcomer"][0][1] == "circle"


def test_a_broken_save(svg):
    """Scenario "A broken save": a shape with no class: the problems pane holds the loader's message, the map's icons
    are unchanged and its subtitle says stale."""
    s = session(icon=str(svg))
    before = main_map(s)["icons"]
    save(svg, '<rect x="1" y="1" width="2" height="2"/>')
    patch = tick(s)
    (problem,) = lab(s).problems()
    assert "needs exactly one class" in problem and "newcomer.svg" in problem
    assert "icons" not in map_sets(patch)
    assert main_map(s)["icons"] == before
    assert "stale" in node(s.resend(), "mappane")["sub"]


def test_fixed_again(svg):
    """Scenario "Fixed again": the broken file saved valid: no problem, the new shapes sent."""
    s = session(icon=str(svg))
    save(svg, '<rect x="1" y="1" width="2" height="2"/>')
    tick(s)
    save(svg, DISC)
    got = map_sets(tick(s))
    assert lab(s).problems() == []
    assert got["icons"]["newcomer"][0][1] == "circle"
    assert "stale" not in node(s.resend(), "mappane")["sub"]


def test_nothing_is_written(svg, tmp_path):
    """The preview never writes a file: the folder holds what the test wrote."""
    before = sorted(p.name for p in tmp_path.rglob("*"))
    s = session(icon=str(svg))
    click(s, "crit")
    tick(s)
    assert sorted(p.name for p in tmp_path.rglob("*")) == before


# =========================================================================== any file, any size


def test_a_file_outside_the_setting(svg):
    """Scenario "A file outside the setting": --icon names an SVG in tmp_path: the figure's icon holds its shapes."""
    s = session(icon=str(svg))
    n = main_map(s)
    assert [f[4] for f in n["figures"]] == ["newcomer"]
    assert n["icons"] == {"newcomer": [["body", "rect", {"x": 10.0, "y": 10.0, "width": 80.0, "height": 80.0}, False]]}


def test_bigger_than_shipped():
    """Scenario "Bigger than shipped": the size override 4 for the cyclops (large, 2): the figure's size is 4 and 16
    cells carry the FIGURE flag."""
    s = session(creature="cyclops")
    assert main_map(s)["figures"][0][2] == 2
    change(s, "size", "4")
    n = main_map(s)
    assert n["figures"][0][2] == 4
    assert sum(1 for row in n["cells"] for c in row if c[3] & SP.FIGURE) == 16
    assert "preview-4" not in R.FOOTPRINT  # the reserved size is lent only while the preview draws


# =========================================================================== side colour and states


def test_a_typed_colour():
    """Scenario "A typed colour": #20c0a0 in the colour field: the figure's colour and the footprint's ink."""
    s = session()
    change(s, "hex", "#20c0a0")
    n = main_map(s)
    (fig,) = n["figures"]
    assert fig[5] == "#20c0a0"
    assert all(cell(n, at)[1] == "#20c0a0" for at in footprint(n, fig))


def test_a_bad_colour():
    """Scenario "A bad colour": #20c0 in the field: the field is invalid, the figure keeps its colour."""
    s = session()
    was = main_map(s)["figures"][0][5]
    change(s, "hex", "#20c0")
    view = s.resend()
    assert node(view, "hex").get("invalid") == 1
    assert node(view, IL.MAP_ID)["figures"][0][5] == was


def test_a_palette_colour():
    """A side colour picked from the palette: the figure takes it and the field shows it."""
    s = session()
    second = MD.palette_of(IL.TILESET)[1]
    change(s, "side", second)
    view = s.resend()
    assert node(view, IL.MAP_ID)["figures"][0][5] == second
    assert node(view, "hex")["value"] == second


def test_inverted():
    """Scenario "Inverted": active ticked: every footprint cell has the actor's label cell's reversed look (the side
    colour the background)."""
    s = session()
    click(s, "active")
    n = main_map(s)
    (fig,) = n["figures"]
    looks = {tuple(cell(n, at)[1:]) for at in footprint(n, fig)}
    assert len(looks) == 1
    ((_fg, bg, flags),) = looks
    assert bg == fig[5] and flags & SP.FIGURE


def test_ai_and_bleeding():
    """Scenario "AI and bleeding": the footprint's bottom row underlined, every footprint cell on BLEED_BG."""
    s = session()
    click(s, "ai")
    click(s, "bleeding")
    n = main_map(s)
    (fig,) = n["figures"]
    cells = footprint(n, fig)
    bottom = [at for at in cells if at[1] == fig[1] + fig[2] - 1]
    assert all(cell(n, at)[3] & SP.FLAG_BITS["u"] for at in bottom)
    assert all(cell(n, at)[2] == MD.BLEED_BG for at in cells)


def test_lying_and_dead():
    """Scenario "Lying and dead": lying ticked, the figure's key is in `lying`; then dead: a body (not living) and
    lying unticked."""
    s = session()
    click(s, "lying")
    n = main_map(s)
    assert [e[2] for e in n["lying"]] == ["dragon"]
    assert "dragon" in [e[2] for e in n["living"]]
    click(s, "dead")
    view = s.resend()
    n = node(view, IL.MAP_ID)
    assert [f[3] for f in n["figures"]] == ["dragon"]
    assert "dragon" not in [e[2] for e in n["living"]]
    assert lab(s).lying is False and not node(view, "lying")["value"]


def test_a_crit_flash():
    """Scenario "A crit flash": Crit pressed: a `play` whose frames carry the crit flash on the footprint cells."""
    s = session()
    n = main_map(s)
    (fig,) = n["figures"]
    click(s, "crit")
    plays = [p for p in s.take_plays() if p["type"] == "play" and p["id"] == IL.MAP_ID]
    assert len(plays) == 1
    first = {(c[0], c[1]): c for c in plays[0]["frames"][0]["cells"]}
    assert all(first[at][4] == MD.CRIT_BG for at in footprint(n, fig))


def test_a_hit_flash():
    """Hit pressed: the hit's flash colour, the fight's own frames (a flash, then its fade)."""
    s = session()
    click(s, "hit")
    (play,) = [p for p in s.take_plays() if p["type"] == "play"]
    assert len(play["frames"]) == 1 + len(MD.HIT_FADE)
    assert {c[4] for c in play["frames"][0]["cells"]} == {MD.HIT_BG}


# =========================================================================== the zoom strip and the guides


def test_a_small_map_fills_the_pane():
    """Scenario "A small map fills the pane" (the host's side): the main map is sent whole and opens fitted, looking at
    the fighter (view.ts fits it, bigger than zoom 1 when there is room)."""
    s = session()
    n = node(s.resend(), IL.MAP_ID)
    grid = lab(s).built.state.defs.grid
    assert (len(n["cells"][0]), len(n["cells"])) == (grid["w"], grid["h"])
    assert n["opens"] == "fit" and n["look"][3] == "turn" and tuple(n["look"][1:3]) == lab(s).maps[IL.MAP_ID].actor


def test_the_zoom_keys():
    """Scenario "The zoom keys" (the host's side): ctrl+plus and ctrl+minus are the main map's view's, with no focus on
    it; the strip's zooms are fixed."""
    s = session()
    n = node(s.resend(), IL.MAP_ID)
    assert (n["free_keys"]["ctrl+plus"], n["free_keys"]["ctrl+minus"]) == ("zoom(1)", "zoom(-1)")
    s.handle({"type": "key", "key": "ctrl+plus"})  # one that reached the host: sent back
    assert s.take_plays() == [{"type": "map_key", "id": IL.MAP_ID, "key": "ctrl+plus"}]
    strip = [K.find(lab(s).view(), f"{IL.STRIP_ID}{i}") for i in range(5)]
    assert [m.zoom for m in strip] == list(IL.STRIP_ZOOMS) and all(m.fixed_zoom for m in strip)


def test_five_zooms():
    """Scenario "Five zooms": five strip maps at 0.75, 1, 1.5, 2 and 3, fixed, each with the fighter's figure."""
    s = session()
    view = lab(s).view()
    maps = [K.find(view, f"{IL.STRIP_ID}{i}") for i in range(5)]
    assert [m.zoom for m in maps] == [0.75, 1.0, 1.5, 2.0, 3.0]
    assert all(m.fixed_zoom for m in maps)
    sent = s.resend()
    for i in range(5):
        n = node(sent, f"{IL.STRIP_ID}{i}")
        assert n["fixed_zoom"] is True
        assert [f[3:5] for f in n["figures"]] == [["dragon", "dragon"]]
        assert n["icons"] == {"dragon": shapes("dragon")}


def test_guides_on():
    """Scenario "Guides on": every preview map node carries `guides` true."""
    s = session()
    assert "guides" not in main_map(s)
    click(s, "guides")
    sent = s.resend()
    for mid in (IL.MAP_ID, *(f"{IL.STRIP_ID}{i}" for i in range(5))):
        assert node(sent, mid)["guides"] is True
