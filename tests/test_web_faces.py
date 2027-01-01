"""Faces on the fighters' bar (fighter-faces, fight-screen): what the cards and the bar carry, on the fight screen and in
the replay viewer, and the bar in Chromium. The fixture portrait `faced` is the only one with a face; the wounds'
shares are test_wounds.py's, the picture the client tests' (web/client/test/faces.test.ts)."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from fights.engine import events as EV
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import portraits as PT
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present import kit as K
from fights.present.fight.roster import STATUS_ORDERS, faces_of, flinches, look_of, roster_cards
from fights.present.map.draw import palette_of
from fights.web import replay as RP
from test_portraits import portrait_sheet, portraits_in  # noqa: F401  the fixture
from test_web_mapview import act, fire_fight, map_node, motion_end

if TYPE_CHECKING:
    from collections.abc import Sequence

AIDA, ZOIE = (4, 3), (8, 3)
A, B = "aida_grassi", "zoie_ross"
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


def look(make_char, acting: bool = False, peace: bool = False, **current) -> str:  # noqa: FBT001, FBT002  the two switches
    """The look of a fighter of 20 max HP and stamina in that state."""
    state = {"hp": 20, "max_hp": 20, "stamina": 20, "max_stamina": 20} | current
    return look_of(make_char("Faced", portrait="faced", current=state), acting=acting, peace=peace)


def test_the_look_of_a_state(make_char):
    """Scenario "Spent on their own turn" and the rest of the order: the first that holds."""
    assert look(make_char) == ""
    assert look(make_char, acting=True, hp=4) == "spent"
    assert look(make_char, acting=True, hp=15) == "fierce"
    assert look(make_char, acting=True, peace=True, hp=15) == ""
    assert look(make_char, hp=5) == "" and look(make_char, stamina=5) == "spent" and look(make_char, stamina=6) == ""
    assert look(make_char, conditions={"dazed": 1}) == "spent"
    assert look(make_char, asleep=True, hp=4) == "limp"
    out = {"conditions": {"prone": None, "unconscious": None}, "hp": 1}
    assert look(make_char, **out, fell={"side": 1, "share": 0.4}) == "shock"
    assert look(make_char, **out, fell={"side": 1, "share": 0.39}) == "limp"
    assert look(make_char, **out, fell={"side": 1, "force": "heavy"}) == "shock"  # a save from before the share
    assert look(make_char, **out, fell={"side": 1, "force": "normal"}) == "limp"
    assert look(make_char, **out, fell={"side": 1}) == look(make_char, **out) == "limp"


def duel(tmp_path, at: tuple[int, int] = (5, 3), **status: object):  # noqa: ANN201  a web session
    """Aida at 4,3 and Zoie at `at`, both with a face, Aida to act and her blows landing; `status`: Zoie's."""
    sheets = [portrait_sheet(tmp_path, A, "faced"), portrait_sheet(tmp_path, B, "looked")]
    s = fire_fight(tmp_path, (sheets[0], AIDA), (sheets[1], at))
    fp = s.presenter
    assert R.fid(fp.actor) == A
    fp.dice = D.Scripted({"attack": 10, "defense": 1}, otherwise=5, spare=True)
    changed(s, **status)
    s.frame()
    return s


def changed(s, **status: object) -> None:  # noqa: ANN001  a web session
    """Zoie's status with those changes, the screen drawn again."""
    fp = s.presenter
    fp.session.set_status(B, {**fp.session.state.fighters[B], **status})
    fp.refresh_status()


def card(s, fid: str = B) -> K.FighterCard:  # noqa: ANN001  a web session
    """Their card as the bar has it now."""
    return next(c for c in s.presenter.roster_cards if c.id == fid)


def harm(amount: int, cause: str = "hit") -> EV.Damaged:
    """Zoie, of 20 max HP, hurt so."""
    return EV.Damaged(who=B, amount=amount, cause=cause, max_hp=20)


def test_what_makes_a_flinch(make_char):
    """Scenarios "A punch", "A great blow, and fire" and "Bleeding only", by the turn's events; nobody flinches as they
    go down, and a turn's losses add up."""
    c = make_char("Zoie", current={"hp": 12, "max_hp": 20})

    def flinch(*events: EV.Damaged) -> str | None:
        own = tuple(replace(e, who=R.fid(c)) for e in events)
        return flinches(EV.Outcome(actor=A, events=own), [c], 3).get(R.fid(c))

    assert flinch(harm(2)) == "wince:3"
    assert flinch(harm(6)) == flinch(harm(1, "burning")) == flinch(harm(3), harm(2)) == "scream:3"
    assert flinch(harm(1, "bleeding")) is flinch(harm(9, "poisoned")) is flinch() is None
    assert flinch(harm(2), harm(9, "bleeding")) == "wince:3"
    c.session.set_status(c, {**c.status, "conditions": {"prone": None, "down": None}})
    assert flinch(harm(6)) is None


def told(plays: list[dict], name: str = "flinch") -> list[str]:
    """What Zoie's card says at each frame of a turn's plays, where the frames have the bar's cards."""
    found = []
    for frame in (f for p in plays for f in p["frames"]):
        for op in frame.get("ops", ()):
            if op["op"] == "set" and "cards" in op["f"]:
                found.append(next(c for c in op["f"]["cards"] if c["id"] == B))
    return [c.get(name, "") for c in found]


def test_a_punch(tmp_path):
    """Scenarios "A punch" and "Undone", and the flinch's share of "Not before the blow": it comes with the flash."""
    s = duel(tmp_path, hp=40, max_hp=40)
    turn = s.presenter.turn_no
    plays = act(s, "jab")
    flinch = f"wince:{turn}"
    assert card(s).flinch == ""  # held while the turn plays: the browser gets it with the blow
    said = told(plays)
    assert said and said[0] == flinch
    motion_end(s)
    assert card(s).flinch == flinch and card(s, A).flinch == ""
    s.presenter.action_undo()
    assert not any(c.flinch for c in s.presenter.roster_cards)


def test_a_turn_later(tmp_path):
    """Scenario "A punch", its end: the next turn, which hurts nobody, leaves no card a flinch."""
    s = duel(tmp_path, hp=40, max_hp=40)
    act(s, "jab")
    motion_end(s)
    assert card(s).flinch
    act(s, "guard")
    motion_end(s)
    assert not any(c.flinch for c in s.presenter.roster_cards)


def test_not_before_the_blow(tmp_path):
    """Scenarios "Not before the blow" and "Knocked out cold": Aida walks up and jabs; Zoie is spent until it lands,
    shocked from the frame that flashes her card, and after them."""
    s = duel(tmp_path, at=(8, 3), hp=2, max_hp=10)
    assert card(s).look == "spent"
    s.presenter.dest = (7, 3)
    plays = act(s, "jab")
    status = s.presenter.session.state.fighters[B]
    assert status["fell"]["share"] >= 0.4  # noqa: PLR2004  half of hers and more
    assert card(s).look == "spent"
    anim = s.presenter.maps["map"].anim
    blow = next(i for i, f in enumerate(anim) if (8, 3) in f.flash)
    _, roster = s.presenter.motion_frames()
    looks = [next(c for c in cards if c.id == B).look for cards in roster]
    assert blow and looks == ["spent"] * blow + ["shock"] * (len(anim) - blow)
    assert told(plays, "look")[-1] == "shock"  # the browser's frames too
    motion_end(s)
    assert (card(s).look, card(s).flinch) == ("shock", "")


def test_how_they_went_down(tmp_path):
    """Scenarios "Bled out", "Knocked out, then bled to death" and "Dragged away", by the falls the turns leave."""
    s = duel(tmp_path, hp=2, max_hp=10)
    act(s, "jab")
    motion_end(s)
    fell = s.presenter.session.state.fighters[B]["fell"]
    changed(s, position=[8, 3], fell={k: fell[k] for k in ("side", "share")})  # what falls.py leaves (test_falls.py)
    assert card(s).look == "shock"
    changed(s, hp=-10, died_at=[8, 3], position=None, fell={"side": 1, "force": "light", "share": 0.1})
    assert card(s).look == "limp"


def test_the_look_in_the_replay_viewer(tmp_path):
    """Scenario "Undone", in the viewer: its cards have the looks; a flinch comes on a step forward alone, and the blow is
    not told before the frame it lands in."""
    s = duel(tmp_path, hp=40, max_hp=40)
    act(s, "jab")
    motion_end(s)
    viewer = RP.Replay(RP.ReplayData.load(s.presenter.session.folder))

    def seen() -> K.FighterCard:
        return next(c for c in K.find(viewer.view(), "status").cards if c.id == B)

    count = viewer.data.count
    hit = next(i for i, out in enumerate(viewer.data.outcomes) if out is not None and out.target == B)
    assert not seen().flinch
    viewer.show(hit - 1)
    assert not seen().flinch
    viewer.action_step(1)
    assert seen().flinch == card(s).flinch
    beside = dict(K.find(viewer.view(), RP.MAP_ID).beside)["status"]
    first = [next(c for c in cards if c.id == B).flinch for cards in beside]
    assert first[-1] == seen().flinch
    viewer.show(hit - 1)
    assert not seen().flinch
    viewer.show(count)
    assert seen().face == "looked"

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
