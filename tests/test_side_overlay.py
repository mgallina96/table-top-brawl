"""The side overlay (side-overlay spec): on the wire, the key in the fight and in the replay viewer, on by itself while
the player picks a target, and the controls flagged so the client draws them on top. The drawing itself is the
client's (web/client/test/sideoverlay.test.ts)."""

from __future__ import annotations

from fights.engine import resolve as R
from fights.present.fight.screen import FightPresenter
from fights.present.fight.text import is_self
from fights.present.map import draw as MD
from fights.web import host as H
from fights.web import replay as RP
from fights.web import spans as SP
from present import Harness
from test_web_fight import SIZE, setup_of
from test_web_mapview import data, fire_fight, key, layered_fight, loop, map_node, node_cell, spitter_sheet  # noqa: F401
from web_tree import node


def self_action(fp: FightPresenter) -> str:
    """The id of an action of the actor's that targets themself."""
    return next(a["id"] for a in R.all_actions(fp.actor) if is_self(a))


def highlight(fp: FightPresenter, action: str) -> None:
    """The actor's `action` highlighted, the map drawn again."""
    fp.action_id = action
    fp.actions.rebuild_actions()
    fp.board.refresh_map()


def entry_of(n: dict, fid: str) -> list:
    """The `living` entry of fighter `fid` in map node `n`."""
    return next(e for e in n["living"] if e[2] == fid)


# =========================================================================== on the wire


def test_on_the_wire(tmp_path):
    """Scenario "On the wire": a layers fight with the overlay on: the node has `side_overlay` true and Aida's
    `living` entry carries her side's colour (the first side's) and "Ai"."""
    s = layered_fight(tmp_path)
    fp = s.presenter
    aida = next(c for c in fp.chars if c["name"] == "Aida Grassi")
    zoie = next(c for c in fp.chars if c is not aida)
    fp.sides.update({R.fid(aida): "first", R.fid(zoie): "second"})
    fp.side_colors.clear()
    fp.side_colors["first"] = MD.palette_of(fp.tileset)[0]  # given out first
    highlight(fp, self_action(fp))  # no pick under way: the key alone decides
    assert map_node(s)["side_overlay"] is False
    key(s, "S")
    n = map_node(s)
    assert n["side_overlay"] is True
    entry = entry_of(n, R.fid(aida))
    assert entry[5] == MD.palette_of(fp.tileset)[0] == fp.side_colors["first"]
    assert entry[6] == "Ai"
    assert entry[4] == ""  # plain blood: the material's place kept


def test_not_for_an_old_client(tmp_path):
    """Scenario "Not for an old client": a session without ground layers turns the overlay on: no `side_overlay`."""
    s = layered_fight(tmp_path, layers=False)
    key(s, "S")
    assert s.presenter.side_overlay
    assert "side_overlay" not in map_node(s)


def test_the_actor_is_a_control(tmp_path):
    """The actor's cells carry CONTROL and ACTOR (their highlight over the floor's layers), nobody else's; the terminal's
    cells neither."""
    s = layered_fight(tmp_path)
    fp = s.presenter
    highlight(fp, self_action(fp))
    n = map_node(s)
    flags = {(x, y): c[3] for y, row in enumerate(n["cells"]) for x, c in enumerate(row)}
    controls = {c for c, f in flags.items() if f & SP.CONTROL}
    assert controls == {tuple(node_cell(s, R.position(fp.actor)))}
    assert {c for c, f in flags.items() if f & SP.ACTOR} == controls
    s.set_layers(on=False)
    plain = map_node(s)
    assert not any(c[3] & (SP.CONTROL | SP.ACTOR) for row in plain["cells"] for c in row)


def test_an_aim_is_a_control(tmp_path):
    """The aimed cone's cells are controls, the fighters it catches left out (their overlay label stays theirs)."""
    s = fire_fight(tmp_path, (spitter_sheet(tmp_path), (5, 5)), ("Zoie Ross", (6, 5)))
    fp = s.presenter
    fp.aim = (7, 5)
    highlight(fp, "acid_splash")
    cells, _ = fp.board.area_preview()
    n = map_node(s)
    controls = {(x, y) for y, row in enumerate(n["cells"]) for x, c in enumerate(row) if c[3] & SP.CONTROL}
    zoie = tuple(node_cell(s, (6, 5)))
    assert zoie not in controls
    assert {tuple(node_cell(s, c)) for c in cells if c != (6, 5)} <= controls
    assert tuple(node_cell(s, (5, 5))) in controls  # the actor


# =========================================================================== the key


def test_toggled(tmp_path):
    """Scenario "Toggled": S in a fight, and again: the overlay shows, then doesn't, the sub-title saying so between."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    fp.ctx.layers = True  # a client that draws the layers
    highlight(fp, self_action(fp))
    assert not fp.board.side_overlay_shown() and "sides" not in fp.sub_title
    h.press("S")
    assert fp.side_overlay and fp.board.side_overlay_shown()
    assert fp.sub_title.endswith("|  sides") or "|  sides" in fp.sub_title
    assert h.find("map").side_overlay
    h.press("S")
    assert not fp.side_overlay and not fp.board.side_overlay_shown() and "sides" not in fp.sub_title
    assert not h.find("map").side_overlay


def test_not_saved(tmp_path):
    """The overlay is screen state: not in the fight's saved settings."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    h.press("S")
    settings = fp.session.folder / "fight.settings"
    assert "side_overlay" not in (settings.read_text(encoding="utf-8") if settings.exists() else "")


def test_in_the_replay(data, loop):
    """Scenario "In the replay": S in the replay viewer: the overlay shows on its map, the sub-title says so."""
    s = H.Session(RP.ReplayProgram(data), SIZE, loop=loop)
    s.set_layers(on=True)
    s.presenter.show(3)
    assert node(s.resend(), RP.MAP_ID)["side_overlay"] is False
    key(s, "S")
    assert node(s.resend(), RP.MAP_ID)["side_overlay"] is True
    assert s.presenter.subtitle().endswith("· sides")
    key(s, "S")
    assert node(s.resend(), RP.MAP_ID)["side_overlay"] is False


# =========================================================================== on while the player picks


def test_aiming(tmp_path):
    """Scenario "Aiming": the player's Spitter highlights acid splash (an aimed cone), the overlay off: it shows; a self
    action instead: it doesn't."""
    s = fire_fight(tmp_path, (spitter_sheet(tmp_path), (5, 5)), ("Zoie Ross", (6, 5)))
    fp = s.presenter
    assert fp.actor["name"] == "Spitter" and R.fid(fp.actor) not in fp.auto and not fp.side_overlay
    highlight(fp, "acid_splash")
    assert fp.board.aiming() and map_node(s)["side_overlay"] is True
    highlight(fp, self_action(fp))
    assert map_node(s)["side_overlay"] is False


def test_an_attack_and_the_target_list(tmp_path):
    """An action taking an opponent highlighted is a pick (on); so is the target list (T) while it is up."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    jab = next(a["id"] for a in R.all_actions(fp.actor) if a.get("target", "opponent") == "opponent")
    highlight(fp, jab)
    assert fp.board.side_overlay_shown()
    highlight(fp, self_action(fp))
    assert not fp.board.side_overlay_shown()
    h.press("T")
    assert fp.target_list_open and fp.board.side_overlay_shown()
    h.press("escape")
    assert h.presenter is fp and not fp.target_list_open and not fp.board.side_overlay_shown()


def test_not_for_the_ai(tmp_path):
    """Scenario "Not for the AI": an AI-played fighter's turn with an area action highlighted, the overlay off: it
    doesn't show."""
    s = fire_fight(tmp_path, (spitter_sheet(tmp_path), (5, 5)), ("Zoie Ross", (6, 5)))
    fp = s.presenter
    fp.auto.add(R.fid(fp.actor))
    highlight(fp, "acid_splash")
    assert fp.board.aiming() and not fp.board.side_overlay_shown()
    assert map_node(s)["side_overlay"] is False


def test_the_key_wins_after_the_pick(tmp_path):
    """Scenario "The key wins after the pick": on by the key, the player picks a target and acts: still on."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    h.press("S")
    first = fp.turn_no
    other = next(c for c in fp.chars if c is not fp.actor)
    jab = next(
        a["id"]
        for a in R.all_actions(fp.actor)
        if a.get("target", "opponent") == "opponent"
        and R.why_not(fp.session.state, R.Command(actor=fp.actor, action=a, target=other)) is None
    )
    highlight(fp, jab)
    h.press("T")
    h.highlight("tgtlist", R.fid(other))
    h.press("enter")
    assert fp.target_id == R.fid(other)
    h.press("x")
    h.advance(5)
    assert fp.turn_no > first
    highlight(fp, self_action(fp))
    assert fp.side_overlay and fp.board.side_overlay_shown()
