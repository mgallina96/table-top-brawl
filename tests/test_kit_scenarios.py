"""The kit's piece for the editor's scenarios (`web-editor-scenarios`): `CodeEditor`'s `soft_wrap`.

A soft-wrapped code editor is a `CodeEditor` with `wrap` on the web host, whose client wraps its lines where Textual
did (Textual's own `compute_wrap_offsets()`, its starts frozen here); the browser's test carries `web`.
"""

from __future__ import annotations


import pytest

from fights.present import kit as K
from fights.present.presenter import Presenter, Program

SENTENCE = "The alley behind the bar is dark, and the dogs are hungry tonight: hold the door until the rest come back."
SAMPLES = (
    SENTENCE,
    "aaaa bbbbb cc",
    "a  word   with    gaps and a trailing space ",
    "unbreakable" * 6 + " then words",
    "",
)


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


WRAP = 35  # 40 cells, less TextArea's border and padding (36 of text), less the cursor's cell
TEXTUAL_STARTS = [34, 67, 101]  # Textual's compute_wrap_offsets(SENTENCE, WRAP, tab_size=4), frozen at v3


def test_a_wrapping_region_on_the_host():
    """The web host sends a soft-wrapped editor with `wrap` (its client wraps at its width less the cursor's cell)."""
    from fights.web import host as H  # noqa: PLC0415
    from web_tree import node  # noqa: PLC0415

    s = H.Session(One(), (60, 20))
    code = node(s.view_message(), "brief")
    assert code["k"] == "CodeEditor" and code["wrap"] == 1 and code["text"] == SENTENCE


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
    from web_browser import serving, settled  # noqa: PLC0415

    server = SV.Server(One)
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 1000, "height": 600})
        page.goto(url + "?cols=60&rows=20")
        page.wait_for_function("window.__fights && document.querySelector('.cm-content')", timeout=15000)
        starts = settled(page, lambda: page.evaluate(VISUAL_STARTS))  # after the editor's first measure
    assert starts == TEXTUAL_STARTS
