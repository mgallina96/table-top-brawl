"""The fight screen's keys that the page answers by itself or has to hold back (openspec/specs/keyboard), in Chromium.

The rules of the panels are tested in web/client/test/screen.test.ts, the presenter's side in tests/test_keyboard.py.
Playwright gives a key to the page, not to the browser's own shortcuts: "Every ctrl key arrives" is that the client
takes each and stops its default, not that no browser keeps one for itself (that was tried by hand: the change's
design.md).
"""

from __future__ import annotations

import pytest

from fights.engine import settings as SET
from test_web_display import LOFT, MAP, THREE, WAREHOUSE, fight_page, lit, press, shown, title
from web_browser import frames, poll, silent, window_of

pytestmark = pytest.mark.web

CTRL = ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "+", "-", "0", ",", ".", "Home", "i", "k", "z", "c")


def titles(page, *panes: str) -> list[str]:
    """The border titles of `panes`, as they read."""
    return [page.locator(f"[data-id={p}] .bt").first.inner_text().strip() for p in panes]


def test_every_ctrl_key_arrives(chromium, tmp_path, monkeypatch):
    """Scenario "Every ctrl key arrives": the page gets each and stops what the browser would do of its own."""
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, _session, _got):
        page.evaluate(
            "() => { window.__keys = []; window.addEventListener('keydown', e => { if (e.key !== 'Control')"
            " setTimeout(() => window.__keys.push([e.key, e.ctrlKey, e.defaultPrevented])); }, true); }"
        )
        for key in CTRL:
            press(page, f"Control+{key}")
            if key == "k":
                press(page, "Escape")
        got = [k for k in page.evaluate("window.__keys") if k[0] != "Escape"]
        assert got == [[key, True, True] for key in CTRL]


def test_the_log_hidden_and_shown(chromium, tmp_path, monkeypatch):
    """Scenario "The log hidden and shown": `l`, `q`: the map takes its rows, `hide_log` is written; `l`: back."""
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got):
        rows = window_of(page)[0][3]
        press(page, "l", "l")  # twice: nothing more
        assert lit(page) == "logpane" and window_of(page)[0][3] == rows
        press(page, "q")
        assert not shown(page, "logpane") and window_of(page)[0][3] > rows
        poll(page, lambda: SET.hide_log(tmp_path) and session.presenter.focused == "actions")
        press(page, "l")
        assert shown(page, "logpane") and window_of(page)[0][3] == rows and lit(page) == "logpane"
        poll(page, lambda: not SET.hide_log(tmp_path) and session.presenter.focused == "log")


def test_the_fighters_maximised_and_the_details_hidden(chromium, tmp_path, monkeypatch):
    """Scenarios "The fighters maximised", "The details hidden" and "The actions stay"."""
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got):
        press(page, "q")  # on the actions
        assert all(shown(page, p) for p in ("side", "detailbox", "logpane", "mappane", "turn"))
        press(page, "f", "z")
        assert shown(page, "side") and not any(shown(page, p) for p in ("detailbox", "logpane", "mappane", "turn"))
        press(page, "z")
        tall = "document.querySelector('[data-id=turn]').getBoundingClientRect().height"
        was = page.evaluate(tall)
        press(page, "d", "q")
        assert not shown(page, "detailbox") and page.evaluate(tall) > was
        poll(page, lambda: session.presenter.unseen == {"detailbox"} and session.presenter.focused == "actions")


def test_the_keys_in_the_title(chromium, tmp_path, monkeypatch):
    """Scenario "The keys in the title": with a silent server the focused panel's title gains the keys it answers."""
    with (
        fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got),
        pytest.MonkeyPatch.context() as mp,
        silent(page, session, mp),
    ):
        assert titles(page, "logpane") == ["Log (l)"]
        press(page, "l")
        assert titles(page, "logpane") == ["Log (l · z q)"]
        assert page.get_by_text("Action (a)", exact=False).count() == 1
        press(page, "a")
        assert titles(page, "logpane") == ["Log (l)"] and page.get_by_text("Action (a ·", exact=False).count() == 1


def test_the_view_from_any_panel(chromium, tmp_path, monkeypatch):
    """Scenario "Panning from the actions", with a silent server; in the keys screen's field ctrl+right stays the
    field's."""
    with (
        fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got),
        pytest.MonkeyPatch.context() as mp,
    ):
        with silent(page, session, mp) as asked:
            press(page, "Control+=")  # bigger than its pane
            x = window_of(page)[0][0]
            press(page, "Control+ArrowRight")
            assert window_of(page)[0][0] == x + 4 and lit(page) == ""
            assert asked == []
        assert session.presenter.focused == "actions"
        page.keyboard.press("?")
        page.wait_for_selector("[data-id=keysbox]", timeout=15000)
        press(page, "Control+ArrowRight")
        assert window_of(page)[0][0] == x + 4


def test_up_a_level_from_the_log(chromium, tmp_path, monkeypatch):
    """Scenario "Up a level from the log": the mezzanine shows, the log still focused."""
    with fight_page(chromium, tmp_path, monkeypatch, LOFT, "--motion", "off", places=("2,2", "3,2")) as (page, *_):
        press(page, "l", "Control+.")
        assert page.evaluate(f"{MAP}.dataset.level") == "1" and "the mezzanine" in title(page)
        assert lit(page) == "logpane"


def test_the_maps_view(chromium, tmp_path, monkeypatch):
    """Scenario "The map's view": `v` with the map focused turns 3D into tactical; with the actions focused it doesn't."""
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got):
        blocked = session.presenter.show_blocked
        press(page, "v")
        poll(page, lambda: session.presenter.show_blocked != blocked)
        assert "map_3d" not in (tmp_path / "settings.json").read_text() or not SET.map_3d(tmp_path)
        press(page, "m", "v")
        poll(page, lambda: SET.map_3d(tmp_path))
        page.wait_for_function(
            f"{THREE} && !{THREE}.dataset.morph && ['gl', 'off', 'lost'].includes({THREE}.dataset.mode)", timeout=15000
        )
        press(page, "v")
        page.wait_for_function(f"!{THREE}", timeout=15000)
        poll(page, lambda: not SET.map_3d(tmp_path))


def test_typed_fast(chromium, tmp_path, monkeypatch):
    """Scenario "Typed fast": ctrl+k and `o` before the answer to ctrl+k: the overlay, and no list left open; a panel's
    key typed as fast goes to the list, which has no such line."""
    with (
        fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got),
        pytest.MonkeyPatch.context() as mp,
    ):
        fp = session.presenter
        with silent(page, session, mp):
            page.keyboard.press("Control+k")
            page.keyboard.press("o")
        poll(page, lambda: list(fp.overlays) == ["threat"] and session.presenter is fp)
        with silent(page, session, mp):
            page.keyboard.press("Control+k")
            page.keyboard.press("f")
        page.wait_for_selector("[data-id=morebox]", timeout=15000)
        assert fp.focused == "actions"
        page.keyboard.press("l")  # the list's own `l`, not the log's
        poll(page, lambda: fp.strip_mode == "all" and session.presenter is fp)
        assert fp.focused == "actions"


def test_a_key_of_the_pages(chromium, tmp_path, monkeypatch):
    """Scenario "A key of the page's": the keys screen, "names" and Enter: the names and sides, as by ctrl+i; and
    "maximise", the actions' own."""
    with fight_page(chromium, tmp_path, monkeypatch, WAREHOUSE, "--motion", "off") as (page, session, _got):
        assert "sides" not in title(page)
        for text, done in (
            ("names", lambda: "sides" in title(page)),
            ("maximise", lambda: session.presenter.whole == "actions"),
        ):
            page.keyboard.press("?")
            page.wait_for_selector("[data-id=keysbox]", timeout=15000)
            page.keyboard.type(text)
            poll(page, lambda text=text: session.presenter.values.get("keysfilter") == text)
            page.keyboard.press("Enter")
            page.wait_for_selector("[data-id=keysbox]", state="detached", timeout=15000)
            poll(page, done)
            frames(page)
