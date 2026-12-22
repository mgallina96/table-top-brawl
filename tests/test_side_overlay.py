"""The side overlay (side-overlay spec): on the wire, on by itself while the player picks a target, and the controls
flagged so the client draws them on top. The key and the drawing are the client's (web/client/test/screen.test.ts,
sideoverlay.test.ts)."""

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


def attack(fp: FightPresenter) -> str:
    """The id of an action of the actor's that takes an opponent."""
    return next(a["id"] for a in R.all_actions(fp.actor) if a.get("target", "opponent") == "opponent")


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
    """Scenario "On the wire": the player aims in a layers fight: the node has `picking` true and Aida's `living`
    entry carries her side's colour (the first side's) and "Ai"."""
    s = layered_fight(tmp_path)
    fp = s.presenter
    aida = next(c for c in fp.chars if c["name"] == "Aida Grassi")
    zoie = next(c for c in fp.chars if c is not aida)
    fp.sides.update({R.fid(aida): "first", R.fid(zoie): "second"})
    fp.side_colors.clear()
    fp.side_colors["first"] = MD.palette_of(fp.tileset)[0]  # given out first
    highlight(fp, self_action(fp))
    assert map_node(s)["picking"] is False
    highlight(fp, attack(fp))
    n = map_node(s)
    assert n["picking"] is True
    entry = entry_of(n, R.fid(aida))
    assert entry[5] == MD.palette_of(fp.tileset)[0] == fp.side_colors["first"]
    assert entry[6] == "Ai"
    assert entry[4] == ""  # plain blood: the material's place kept


def test_not_for_an_old_client(tmp_path):
    """Scenario "Not for an old client": the player aims in a session without ground layers: no `picking`."""
    s = layered_fight(tmp_path, layers=False)
    highlight(s.presenter, attack(s.presenter))
    assert s.presenter.board.picking()
    assert "picking" not in map_node(s)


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


# =========================================================================== on while the player picks


def test_aiming(tmp_path):
    """Scenario "Aiming": the player's Spitter highlights acid splash (an aimed cone), the overlay off: it shows; a self
    action instead: it doesn't."""
    s = fire_fight(tmp_path, (spitter_sheet(tmp_path), (5, 5)), ("Zoie Ross", (6, 5)))
    fp = s.presenter
    assert fp.actor["name"] == "Spitter" and R.fid(fp.actor) not in fp.auto
    highlight(fp, "acid_splash")
    assert fp.board.aiming() and map_node(s)["picking"] is True
    highlight(fp, self_action(fp))
    assert map_node(s)["picking"] is False


def test_an_attack_and_the_target_list(tmp_path):
    """An action taking an opponent highlighted is a pick (on); so is the target list (T) while it is up."""
    fp = FightPresenter(setup_of(tmp_path))
    h = Harness(fp, SIZE)
    highlight(fp, attack(fp))
    assert fp.board.picking()
    highlight(fp, self_action(fp))
    assert not fp.board.picking()
    h.press("T")
    assert fp.target_list_open and fp.board.picking()
    h.press("escape")
    assert h.presenter is fp and not fp.target_list_open and not fp.board.picking()


def test_not_for_the_ai(tmp_path):
    """Scenario "Not for the AI": an AI-played fighter's turn with an area action highlighted, the overlay off: it
    doesn't show."""
    s = fire_fight(tmp_path, (spitter_sheet(tmp_path), (5, 5)), ("Zoie Ross", (6, 5)))
    fp = s.presenter
    fp.auto.add(R.fid(fp.actor))
    highlight(fp, "acid_splash")
    assert fp.board.aiming() and not fp.board.picking()
    assert map_node(s)["picking"] is False
