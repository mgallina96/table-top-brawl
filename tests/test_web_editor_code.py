"""The JSON tab's code region (`web-editor-records`, 6.2-6.4): its text, version and kept keys out, `edit` in.

Driven through `host.Session` (no app, no marker); the browser test carries `web` and skips when no Chromium starts.
"""

from __future__ import annotations

import pytest

from fights.present.editor import presenter as EP
from fights.web import host as H
from fights.web import server as SV
from test_editor import data  # noqa: F401  the fixture
from test_editor_presenter import make_model
from test_web_editor import chromium, regions, session  # noqa: F401  the fixture


def json_session(d) -> H.Session:
    """A session with the JSON tab open on the first action."""
    s = session(d)
    s.frame()
    s.handle({"type": "key", "key": "n"})  # the JSON panel key: its tab opens, the text focused
    return s


def test_the_json_is_a_code_region(data):
    """The JSON tab's text goes as a code region: its text, version, focus and kept keys; its cells blanked."""
    s = json_session(data)
    view = s.view_message()
    code = regions(view)["json"]["code"]
    p = s.presenter
    assert code["text"] == p.json_text and code["version"] == p.json_version and code["focus"] == 1
    assert {"escape", "ctrl+s", "ctrl+q", "ctrl+n", "alt+n", "ctrl+e"} <= set(code["keep"])
    assert '"id"' not in "".join(H.region_text(regions(view)["json"]))  # the client draws the text


def test_an_edit_reaches_the_presenter(data):
    """Scenario "An edit reaches the presenter": the client's changes applied to the text; Apply JSON applies it."""
    s = json_session(data)
    p = s.presenter
    a = p.model.action
    text = p.json_text
    at = text.index('"id": "') + len('"id": "')
    end = text.index('"', at)
    patch = s.handle({"type": "edit", "id": "json", "version": p.json_version, "changes": [[at, end, "my_move"]]})
    assert patch["type"] == "patch"
    assert '"id": "my_move"' in p.json_text
    p.handle(H.EV.Pressed("apply"))
    assert a["id"] == "my_move" and p.model.owner.source.dirty


def test_a_stale_edit_is_dropped(data):
    """Scenario "A stale edit dropped": an edit of an older version (the presenter set a new text since) is
    dropped."""
    s = json_session(data)
    p = s.presenter
    old = p.json_version
    p.show_json()  # a new text (another record opened, a JSON applied): the version moves on
    p.touch()
    before = p.json_text
    s.handle({"type": "edit", "id": "json", "version": old, "changes": [[0, 0, "garbage"]]})
    assert p.json_text == before


def test_a_new_record_sends_a_new_version(data):
    """Opening another record sends the code region's new text and version in the patch."""
    s = json_session(data)
    p = s.presenter
    v = p.json_version
    o = next(o for o in p.model.owners for a in o.actions if a.get("id") == "haymaker")
    p.handle(H.EV.NodeHighlighted("tree", f"action:{o.key}:haymaker"))
    patch = s.frame()
    code = patch.get("code", {}).get("json") or regions(patch).get("json", {}).get("code")
    assert code is not None and code["version"] > v and '"haymaker"' in code["text"]


def test_focus_from_the_client(data):
    """The client's `focus` (a click into the editor): the presenter's focus moves to the code editor."""
    s = session(data)
    s.frame()
    s.presenter.highlighted["tabs"] = 1
    s.presenter.touch()
    s.handle({"type": "focus", "id": "json"})
    assert s.presenter.focused == "json"


@pytest.mark.web
def test_the_json_tab_in_chromium(chromium, data):  # noqa: F811  the fixture
    """CodeMirror in the JSON tab (6.3): `n` opens it focused, a typed punctuation key is an `edit` the presenter
    holds, each line's characters sit on the region's cells, Esc leaves the text (`web`, Chromium)."""
    from test_web_fight import poll
    from web_browser import serving

    server = SV.Server(lambda: EP.EditorProgram(make_model(data)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 2000, "height": 1100})
        page.goto(url + "?cols=200&rows=50")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session_ = next(iter(server.sessions.by_id.values()))
        p = session_.presenter
        page.keyboard.press("n")
        poll(page, lambda: p.focused == "json")
        page.wait_for_selector(".code .cm-content")
        poll(page, lambda: page.evaluate("!!document.activeElement?.classList.contains('cm-content')"))
        page.keyboard.press("End")
        page.keyboard.type("{")
        poll(page, lambda: p.json_text.split("\n")[0] == "{{")
        lay = session_.layout().of("json")
        cw, lh = page.evaluate(
            "(() => { const r = document.querySelector('.measure').getBoundingClientRect();"
            " return [r.width / 200, r.height]; })()"
        )
        spots = page.evaluate(
            "[...document.querySelectorAll('.code .cm-line')].slice(0, 3)"
            ".map((l) => { const r = l.getBoundingClientRect(); return [r.left, r.top]; })"
        )
        assert len(spots) == 3  # noqa: PLR2004  the first three lines
        for i, (left, top) in enumerate(spots):
            assert abs(left - lay.content.x * cw) < 1.5, (i, left, lay.content.x * cw)  # noqa: PLR2004  px
            assert abs(top - (lay.content.y + i) * lh) < 1.5, (i, top, (lay.content.y + i) * lh)  # noqa: PLR2004
        width = page.evaluate(
            "(() => { const r = document.createRange(); const t = document.querySelector('.code .cm-line');"
            " r.selectNodeContents(t); return r.getBoundingClientRect().width; })()"
        )
        first = p.json_text.split("\n")[0]
        assert abs(width - len(first) * cw) < 1.5  # noqa: PLR2004  a character per cell
        page.keyboard.press("Escape")
        poll(page, lambda: p.focused != "json")
