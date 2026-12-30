"""Torn clothes and lost shoes in Chromium (torn-clothes): a hit that tears a card, the death after it, the undo, a shoe
on the floor through a reload. What is torn, and how, is Vitest's (`web/client/test/tears.test.ts`, `shoes.test.ts`).

Every test waits on the 3D canvas's hooks: `torn` (`id=front|back`, the share of each garment that is gone) and `shoes`
(`id/left@level:x,y,z,rest|flying` of each loose one).
"""

from __future__ import annotations

import pytest
from conftest import ScriptedDice, action

from fights.engine import resolve as R
from fights.web import host as H
from test_portraits import portrait_sheet
from test_web_map_3d import CANVAS, hook, opened, room, scene, three_d
from web_browser import on_server

AIDA, ZOIE = "aida_grassi", "zoie_ross"
SHARES = f"({CANVAS}.dataset.torn || '').split(/[=|,]/).slice(1).map(Number)"  # of the one fighter whose clothes tear
TORN = f"{SHARES}.some((v) => v > 0.005)"


def fight(tmp_path, monkeypatch) -> H.Session:
    """Aida beside Zoie, whose portrait has layers."""
    s = room(tmp_path, ("Aida Grassi", (5, 5)), (portrait_sheet(tmp_path, ZOIE, "layered"), (6, 5)))
    return three_d(s, tmp_path, monkeypatch)


def cut(fp, hp: int) -> None:
    """Aida cuts Zoie's belly for `hp`, a command of the fight."""
    act = {**action(on_hit=[{"step": "damage", "dice": "1d100", "type": "slashing"}]), "hit_spot": True}
    dice = ScriptedDice({"attack": 9, "defense": 1, "damage": hp, "nerve": 10}, otherwise=5, spare=True)
    fp.session.act(R.Command(actor=AIDA, action=act, target=ZOIE, spot="the belly"), dice)
    fp.board.refresh_map()


def undone(fp) -> None:
    fp.session.undo()
    fp.board.refresh_map()


def shown(page) -> None:
    """The page brought up to date (F8, no command)."""
    page.keyboard.press("F8")


@pytest.mark.web
def test_a_hit_a_death_and_the_undo_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Card and body" and "Undo": the card is torn by the hit, the fallen body too, and whole when undone."""
    s = fight(tmp_path, monkeypatch)
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        fp = srv.presenter
        assert not page.evaluate(TORN)
        on_server(srv, lambda: cut(fp, 4))
        shown(page)
        page.wait_for_function(TORN, timeout=15000)
        on_the_card = hook(page, "torn")
        assert [e.split("=")[0] for e in on_the_card] == [ZOIE]
        on_server(srv, lambda: cut(fp, 90))
        shown(page)
        page.wait_for_function(f"({CANVAS}.dataset.falls || '') === '{ZOIE},rest'", timeout=20000)
        page.wait_for_function(TORN, timeout=15000)
        shares = page.evaluate(SHARES)
        assert max(shares) <= 0.4  # noqa: PLR2004  no garment loses more
        for _ in range(2):
            on_server(srv, lambda: undone(fp))
        shown(page)
        page.wait_for_function(f"!({TORN}) && !{CANVAS}.dataset.falls", timeout=15000)
        assert not errors


@pytest.mark.web
def test_a_shoe_knocked_off_in_chromium(chromium, tmp_path, monkeypatch):
    """Scenarios "Knocked off alive" and "Undone" (torn-clothes): it lies at the same place when the page is loaded again;
    with the hit undone none lies on the floor. "Another day": a rip with no cell leaves none."""
    s = fight(tmp_path, monkeypatch)
    fp = s.presenter
    clean = dict(fp.session.state.fighters[ZOIE])
    hard = {"kind": "slashing", "hp": 30, "seed": 11, "part": "left_foot", "side": "front"}  # so much: surely off

    def with_rips(*rips: dict) -> None:
        fp.session.state = fp.session.state.with_status(ZOIE, {**clean, **({"rips": list(rips)} if rips else {})})
        fp.board.refresh_map()

    lying = f"/{ZOIE}.left@.*,rest/.test({CANVAS}?.dataset.shoes || '')"
    with opened(chromium, s) as (page, srv, errors):
        scene(page)
        on_server(srv, lambda: with_rips({**hard, "at": [6, 5]}))
        shown(page)
        page.wait_for_function(lying, timeout=15000)
        there = hook(page, "shoes")
        x, _y, z = (float(v) for v in there[0].split(":")[1].split(",")[:3])
        assert abs(x - 6.5) <= 1.5 and abs(z - 5.5) <= 1.5  # noqa: PLR2004  that cell, or one beside it
        page.reload()
        page.wait_for_function(lying, timeout=15000)
        assert hook(page, "shoes") == there
        on_server(srv, with_rips)
        shown(page)
        page.wait_for_function(f"({CANVAS}.dataset.shoes || '') === ''", timeout=15000)
        on_server(srv, lambda: with_rips(hard))
        shown(page)
        page.wait_for_function(TORN, timeout=15000)
        assert not hook(page, "shoes")
        assert not errors
