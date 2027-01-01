"""Faces on the fighters' bar (fighter-faces, fight-screen): what the cards and the bar carry, on the fight screen and in
the replay viewer, and the bar in Chromium. The fixture portrait `faced` is the only one with a face; the wounds'
shares are test_wounds.py's, the picture the client tests' (web/client/test/faces.test.ts)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from fights.engine import paths
from fights.engine import portraits as PT
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present import kit as K
from fights.present.fight.roster import STATUS_ORDERS, faces_of, roster_cards
from fights.present.map.draw import palette_of
from fights.web import replay as RP
from test_portraits import portrait_sheet, portraits_in  # noqa: F401  the fixture
from test_web_mapview import fire_fight, map_node

if TYPE_CHECKING:
    from collections.abc import Sequence

AIDA, ZOIE = (4, 3), (8, 3)
BIG = 20  # the spec's big fight


def bar_node(s) -> dict:  # noqa: ANN001  a web session
    """The fighters' bar's node in the whole view."""

    def find(n: dict) -> dict | None:
        return n if n["k"] == "FighterBar" else next((f for c in n.get("c", ()) if (f := find(c))), None)

    return find(s.view_message()["screens"][-1]["root"])


def gore(monkeypatch: pytest.MonkeyPatch, *, on: bool) -> None:
    """The data root's gore flag."""
    monkeypatch.setattr(SET, "gore", lambda _data=None: on)


def cards_of(chars: Sequence[dict], mode: str = "initiative") -> tuple[K.FighterCard, ...]:
    """The bar's cards for those fighters, the first of them acting."""
    return roster_cards(
        chars, [R.fid(c) for c in chars], chars[0], sides=None, colors={}, palette=palette_of(None),
        grid=R.default_grid(), mode=mode,
    )  # fmt: skip


def test_a_card_with_a_face(tmp_path):
    """Scenario "A card with a face" (the browser's part is below): Aida's card names it, Zoie's says nothing."""
    s = fire_fight(tmp_path, (portrait_sheet(tmp_path, "aida_grassi", "faced"), AIDA), ("Zoie Ross", ZOIE))
    n = bar_node(s)
    cards = {c["id"]: c for c in n["cards"]}
    assert cards["aida_grassi"]["face"] == "faced"
    assert not {"face", "wounds", "blood"} & set(cards["zoie_ross"])
    assert n["faces"] == {"faced": PT.load("faced").face}


def test_no_face_with_the_map(tmp_path):
    """Scenario "No face with the map"."""
    s = fire_fight(tmp_path, (portrait_sheet(tmp_path, "aida_grassi", "faced"), AIDA), ("Zoie Ross", ZOIE))
    n = map_node(s)
    assert set(n["portraits"]) == {"faced"} and "face" not in n["portraits"]["faced"]


def test_two_fighters_with_one_portrait(tmp_path):
    """Scenario "Two fighters with one portrait": both cards name it and `faces` holds it once; a change that isn't a
    face's sends none again."""
    who = [(portrait_sheet(tmp_path, n, "faced"), at) for n, at in (("aida_grassi", AIDA), ("zoie_ross", ZOIE))]
    s = fire_fight(tmp_path, *who)
    n = bar_node(s)
    assert [c["face"] for c in n["cards"]] == ["faced", "faced"] and list(n["faces"]) == ["faced"]
    fp = s.presenter
    fp.session.set_status(fp.chars[0], {**fp.chars[0].status, "hp": 3})
    fp.refresh_status()
    sent = json.dumps(s.frame())
    assert '"cards"' in sent and '"faces"' not in sent


def test_a_portrait_with_no_face(tmp_path, portraits_in):  # noqa: F811  the fixture
    """Scenario "A portrait with no face": one has none, the other's file is invalid: neither card names one."""
    portraits_in("plain")
    portraits_in("bad", rows=[])
    who = [(portrait_sheet(tmp_path, n, p), at) for n, p, at in (("aida_grassi", "plain", AIDA), ("zoie_ross", "bad", ZOIE))]
    n = bar_node(fire_fight(tmp_path, *who))
    assert len(n["cards"]) == 2 and not any("face" in c for c in n["cards"]) and "faces" not in n


def test_a_big_fight(make_char):
    """Scenario "A big fight": two of 20 have faces, in every order of the bar."""
    chars = [make_char(f"F{i}", **({"portrait": "faced"} if i in (3, 17) else {})) for i in range(BIG)]
    for mode in STATUS_ORDERS:
        cards = cards_of(chars, mode)
        assert len(cards) == BIG and sorted(c.id for c in cards if c.face) == ["F17", "F3"]
        assert list(faces_of(cards)) == ["faced"]


def test_the_flag_off(make_char, monkeypatch):
    """Scenario "The flag off": the card names the face and has no wounds; with it on it has them, and their blood."""
    hurt = {"hp": 10, "max_hp": 20, "soil": {"blood": 10}, "rips": [{"kind": "slashing", "hp": 10, "seed": 1}]}
    c = make_char("Oily", portrait="faced", gore="oil", blood="#1a4fd0", current=hurt)
    gore(monkeypatch, on=False)
    [card] = cards_of([c])
    assert (card.face, card.wounds, card.blood) == ("faced", None, "")
    gore(monkeypatch, on=True)
    [card] = cards_of([c])
    assert (card.face, card.wounds, card.blood) == ("faced", {"slashing": 0.5}, "oil:#1a4fd0")


def test_between_matches(make_char, monkeypatch):
    """Scenario "Between matches": rips and no soil: the card has no `wounds`."""
    gore(monkeypatch, on=True)
    c = make_char("Rested", portrait="faced", current={"rips": [{"kind": "slashing", "hp": 6, "seed": 1}]})
    [card] = cards_of([c])
    assert card.face == "faced" and card.wounds is None


def test_the_replay_viewers_bar(tmp_path):
    """The replay viewer's bar has the faces too."""
    s = fire_fight(tmp_path, (portrait_sheet(tmp_path, "aida_grassi", "faced"), AIDA), ("Zoie Ross", ZOIE))
    folder = s.presenter.session.folder
    viewer = RP.Replay(RP.ReplayData.load(folder))
    bar = K.find(viewer.view(), "status")
    assert [c.face for c in bar.cards if c.face] == ["faced"] and list(bar.faces) == ["faced"]


@pytest.mark.web
def test_a_click_on_a_face(chromium, tmp_path):
    """Scenarios "A click on a face" and "A card with a face", in Chromium: Aida's card has her face left of her label,
    its canvas painted one pixel to one; Luz's is as wide as before, and the face is inside the bar's height; a click on the face makes her the target."""
    from test_web_map_3d import opened

    who = [(portrait_sheet(tmp_path, "aida_grassi", "faced"), AIDA), ("Luz Avalos", (6, 3)), ("Zoie Ross", ZOIE)]
    s = fire_fight(tmp_path, *who)
    with opened(chromium, s, flat=True) as (page, _srv, errors):
        page.wait_for_selector("[data-opt=aida_grassi] canvas.fface", timeout=15000)
        box = {
            name: page.locator(css).first.bounding_box()
            for name, css in {
                "face": "[data-opt=aida_grassi] .fface",
                "label": "[data-opt=aida_grassi] .flabel",
                "faced": "[data-opt=aida_grassi]",
                "plain": "[data-opt=luz_avalos]",
                "row": ".fbar",
            }.items()
        }
        assert (box["face"]["width"], box["face"]["height"]) == (PT.FACE_SIDE, PT.FACE_SIDE)
        assert box["face"]["x"] + PT.FACE_SIDE <= box["label"]["x"]
        assert box["faced"]["width"] > box["plain"]["width"] + PT.FACE_SIDE
        assert box["row"]["y"] <= box["face"]["y"]
        assert box["face"]["y"] + PT.FACE_SIDE <= box["row"]["y"] + box["row"]["height"] + 0.5
        painted = "(c) => c.getContext('2d').getImageData(28, 30, 1, 1).data[3]"
        assert page.eval_on_selector("[data-opt=aida_grassi] .fface", painted) == 255  # noqa: PLR2004  opaque
        assert page.locator("[data-opt=aida_grassi].-target").count() == 0
        page.click("[data-opt=aida_grassi] .fface")
        page.wait_for_selector("[data-opt=aida_grassi].-target", timeout=15000)
        assert not errors
