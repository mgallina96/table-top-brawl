"""The kit's piece for the editor's scenarios (`web-editor-scenarios`): `CodeEditor`'s `soft_wrap`.

A soft-wrapped code editor is Textual's `TextArea(soft_wrap=True)` in the adapter, and a code region with `wrap` on
the web host, whose client wraps its lines where Textual does (`render.wrap_breaks()`, held to Textual's own
`compute_wrap_offsets()` here). The adapter's test starts an app (`tui_fight`); the browser's carries `web`.
"""

from __future__ import annotations

import asyncio

import pytest
from textual._wrap import compute_wrap_offsets
from textual.widgets import TextArea

from fights.present import kit as K
from fights.present import render as RD
from fights.present.presenter import Presenter, Program
from fights.ui import presenter_host as PH
from tui import until

SENTENCE = (
    "The alley behind the bar is dark, and the dogs are hungry tonight: hold the door until the rest come back."
)
SAMPLES = (
    SENTENCE,
    "aaaa bbbbb cc",
    "a  word   with    gaps and a trailing space ",
    "unbreakable" * 6 + " then words",
    "",
)


@pytest.mark.parametrize("text", SAMPLES)
@pytest.mark.parametrize("width", [10, 39, 63])
def test_the_breaks_are_textuals(text, width):
    """`wrap_breaks()` breaks a line where Textual's soft wrap does (its compute_wrap_offsets(), no tabs)."""
    assert RD.wrap_breaks(text, width) == compute_wrap_offsets(text, width, tab_size=4)


class Brief(Presenter):
    """A soft-wrapped code editor 40 cells wide holding a long sentence."""

    def __init__(self) -> None:
        super().__init__()
        self.focused = "brief"

    def view(self) -> K.Root:
        return K.Root(
            K.CodeEditor(id="brief", text=SENTENCE, soft_wrap=True, style={"width": "40", "height": "6"}),
            K.Static("under", id="under"),
        )


class One(Program):
    def first(self) -> Presenter:
        return Brief()


@pytest.mark.tui_fight
def test_a_wrapping_briefing_in_textual():
    """Scenario "A wrapping briefing in Textual": the TextArea has `soft_wrap`, the long line takes several rows,
    and the renderer draws the rows Textual wraps."""
    app = PH.PresenterApp(One())

    async def go():
        async with app.run_test(size=(60, 20)) as pilot:
            await until(pilot, lambda: app.ready)
            w = app.screen.query_one("#brief", TextArea)
            assert w.soft_wrap
            await until(pilot, lambda: w.wrapped_document.height > 1)
            rows = w.wrapped_document.height
            starts = [0, *w.wrapped_document.get_offsets(0)]
            assert rows == len(starts) >= 3  # noqa: PLR2004  100 characters in 39 cells
            assert w.wrap_width == RD.wrap_width(content_width()) == WRAP
            assert starts[1:] == RD.wrap_breaks(SENTENCE, WRAP)

    asyncio.run(go())
    assert RD.wrapped_lines(SENTENCE, WRAP)[0] == SENTENCE[: RD.wrap_breaks(SENTENCE, WRAP)[0]]


WRAP = 35  # 40 cells, less TextArea's border and padding (36 of text), less the cursor's cell


def content_width() -> int:
    """The editor's text width as the layout engine lays it out (TextArea's border and padding inside its 40)."""
    from fights.web import host as H  # noqa: PLC0415

    s = H.Session(One(), (60, 20))
    s.frame()
    return s.layout().of("brief").content.width


def test_a_wrapping_region_on_the_host():
    """The web host sends a soft-wrapped editor's region with `wrap`: Textual's wrap width (one cell for the cursor)."""
    from fights.web import host as H  # noqa: PLC0415

    s = H.Session(One(), (60, 20))
    view = s.frame()
    code = next(r["code"] for r in view["regions"] if "code" in r)
    assert code["wrap"] == WRAP
    assert code["text"] == SENTENCE
    assert H.PROTOCOL == "1.4"


@pytest.fixture
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    from web_browser import launch  # noqa: PLC0415

    with sync_api.sync_playwright() as p:
        browser, why = launch(p)
        if browser is None:
            pytest.skip(why)
        yield browser
        browser.close()


VISUAL_STARTS = """(() => {
  const content = document.querySelector('.cm-content');
  const walker = document.createTreeWalker(content, NodeFilter.SHOW_TEXT);
  const starts = [];
  let at = 0, top = null;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    for (let i = 0; i < node.length; i++) {
      const r = document.createRange();
      r.setStart(node, i);
      r.setEnd(node, i + 1);
      const box = r.getClientRects()[0];
      if (box && (top === null || box.top > top + 2)) { if (top !== null) starts.push(at); top = box.top; }
      at++;
    }
  }
  return starts;
})()"""


@pytest.mark.web
def test_a_wrapping_region_in_chromium(chromium):
    """Scenario "A wrapping region": the client's visual lines start at the characters Textual's soft-wrapped
    `TextArea` 40 cells wide starts them at (35 cells of text)."""
    from fights.web import server as SV  # noqa: PLC0415
    from web_browser import serving  # noqa: PLC0415

    server = SV.Server(One)
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1000, "height": 600})
        page.goto(url + "?cols=60&rows=20")
        page.wait_for_function("window.__fights && document.querySelector('.cm-content')", timeout=15000)
        page.wait_for_timeout(200)  # the editor's first measure
        starts = page.evaluate(VISUAL_STARTS)
    assert starts == compute_wrap_offsets(SENTENCE, WRAP, tab_size=4)
