"""The scenario form on the editor presenter (`web-editor-scenarios`, sections 3 and 7): the harness, no app.

The scenario area (`fights.present.editor.scnform`) is the presenter's form in every host without native forms (the
web host, the harness): the placer, the entries, the fields, the difficulty, New, Delete. The same copies of the
data as tests/test_editor.py.
"""

from __future__ import annotations

import json

import pytest

from fights.engine import difficulty as DF
from fights.present import kit as K
from fights.present.editor import presenter as EP
from fights.present.editor import scenarios as SC
from fights.present.editor import scnform as SF
from present import Harness
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_presenter import make_model

SIZE = (200, 50)


def editor(d, size=SIZE) -> Harness:
    return Harness(EP.EditorProgram(make_model(d)), size)


def open_scenario(h: Harness, name: str = "Dogs in the Alley"):
    m = h.presenter.model
    doc = next(d for d in m.scenarios if d.name == name)
    h.tree_to("tree", f"scenario:{doc.source.path}")
    report_body(h)
    return doc


def report_body(h: Harness, width: int | None = None) -> None:
    """The sizes a browser reports for the scenario's body and its placer (the form's width, a window of the map)."""
    cols, rows = h.size
    width = width if width is not None else cols - 84  # the tree's and the figures' columns taken off
    h.report("scn-body", width, rows - 14)
    h.report("placer", min(60, width // 2), rows // 2)


def select(h: Harness, sel: tuple) -> None:
    h.highlight("entries", SC.sel_id(sel))


def cell_xy(h: Harness, cell: tuple[int, int]) -> tuple[int, int]:
    """The place on the placer's text of its map cell `cell` (through its window)."""
    x, y = h.map_place("placer", cell)
    s = h.presenter.maps["placer"]
    assert s.cell_at(x, y) == cell
    return x, y


def tree_labels(h: Harness) -> str:
    """Every node's label of the tree, one a line."""
    out = []

    def walk(nodes):
        for n in nodes:
            out.append(str(getattr(n.label, "plain", n.label)))
            walk(n.children)

    walk(h.find("tree").nodes)
    return "\n".join(out)


def slot_index(doc, label: str) -> int:
    return next(i for i, e in enumerate(doc.data["slots"]) if e.get("label") == label)


def test_a_scenario_opens_in_the_form(data):
    """Scenarios in the browser: the form shows its fields, the placer, the entries and the selected one's fields."""
    h = editor(data)
    doc = open_scenario(h)
    p = h.presenter
    assert p.form_id() == "form-scenario"
    assert p.model.entry == ("fighters", 0)
    assert h.find("scn-name").value == "Dogs in the Alley"
    assert "Slot S1: First in" in "\n".join(h.options("entries"))
    assert h.title("placer") == "Map (M)" and h.title("entries") == "Entries (e)"
    assert "f fighter, s slot" in h.text("scn-status")
    assert doc.name in h.text("stats") and "Who" in h.text("stats")


def test_a_slot_added(data):
    """Scenario "A slot added": the cursor on (6, 4) and `s`: Slot 3 of side players there, selected."""
    h = editor(data)
    doc = open_scenario(h)
    select(h, ("slots", slot_index(doc, "First in")))
    h.presenter.focused = "placer"
    h.presenter.maps["placer"].cursor = (6, 4)
    h.press("s")
    assert doc.data["slots"][-1] == {"label": "Slot 3", "side": "players", "at": [6, 4]}
    assert h.presenter.model.entry == ("slots", len(doc.data["slots"]) - 1)
    assert doc.source.dirty


def test_a_zone_by_a_drag(data):
    """Scenario "A zone by a drag": `z` and a drag from (4, 1) to (6, 3): both slots of players take the zone, no
    `at`; one ctrl+z puts both back."""
    h = editor(data)
    doc = open_scenario(h)
    before = json.loads(json.dumps(doc.data["slots"]))
    select(h, ("slots", slot_index(doc, "First in")))
    h.presenter.focused = "placer"
    h.press("z")
    h.map_mouse("placer", "down", *cell_xy(h, (4, 1)))
    h.map_mouse("placer", "up", *cell_xy(h, (6, 3)))
    players = [s for s in doc.data["slots"] if s.get("side") == "players"]
    assert len(players) == 2  # noqa: PLR2004  the scenario's two slots
    assert all(s["zone"] == [4, 1, 6, 3] and "at" not in s for s in players)
    h.press("ctrl+z")
    assert doc.data["slots"] == before


def test_a_side_suggested(data):
    """Scenario "A side suggested": a preset's side emptied and `p` typed: "p" with "layers" after it; `right`
    takes "players"."""
    h = editor(data)
    open_scenario(h)
    h.presenter.focused = "ent-side"
    h.set_field("ent-side", "")
    h.press("p")
    field = h.find("ent-side")
    assert field.value == "p" and field.suggestion[len(field.value) :] == "layers"
    h.press("right")
    assert h.find("ent-side").value == "players"


def test_the_briefing_wraps(data):
    """The briefing is a soft-wrapped code editor in the Briefing pane; an edit is the scenario's briefing."""
    h = editor(data)
    doc = open_scenario(h)
    brief = h.find("scn-briefing")
    assert isinstance(brief, K.CodeEditor) and brief.soft_wrap
    assert h.title("scn-briefing") == "Briefing (b)"
    text = (doc.data.get("briefing") or "") * 3
    h.edit_code("scn-briefing", 0, len(brief.text), text)
    assert doc.data["briefing"] == text


def test_rated_for_two(data, monkeypatch):
    """Scenario "Rated for two": the right column shows the level and the difficulty for the two named fighters, as
    render_difficulty() draws them."""
    monkeypatch.setattr(SF.ScenarioArea, "AUTO", True)
    level = {"level": 3, "size": 2, "low": 2, "high": 4, "rungs": {2: 0.7, 3: 0.5}}
    diff = {"runs": 4, "score": 0.5, "won": 0.5, "drawn": 0.0, "deaths": 0.0, "down_share": 0.25,
            "knockdowns": 1.0, "hp_left": 0.5, "rounds": 6, "notes": [], "fighters": [], "band": "fair"}  # fmt: skip
    seen: list = []

    def difficulty(sc, roster, **kw):
        seen.append([c["name"] for c in roster])
        return diff

    monkeypatch.setattr(DF, "difficulty", difficulty)
    monkeypatch.setattr(DF, "scenario_level", lambda sc, **kw: level)
    monkeypatch.setattr(DF, "band_text", lambda d: "a fair fight")
    h = editor(data)
    open_scenario(h)
    sheets = [o.source.data["name"] for o in h.presenter.model.sheet_owners()]
    names = ", ".join(sheets[:2])
    h.set_field("scn-ratefor", names)
    h.advance(SC.DELAY)
    h.run_workers()
    stats = h.text("stats")
    assert "Level 3 for 2" in stats
    assert f"For {names}  a fair fight" in stats
    assert seen == [sheets[:2]]


def test_an_edit_while_rating(data, monkeypatch):
    """Scenario "An edit while rating": a dog moved while the worker runs: its result is never shown."""
    monkeypatch.setattr(SF.ScenarioArea, "AUTO", True)
    calls: list = []

    def level(sc, **kw):
        calls.append(sc["fighters"][0]["at"])
        return {"level": len(calls), "size": 1, "low": 1, "high": 1, "rungs": {1: 0.5}}

    monkeypatch.setattr(DF, "scenario_level", level)
    h = editor(data)
    doc = open_scenario(h)
    h.advance(SC.DELAY)  # the first worker started, not run yet
    assert h.presenter.scenario_area.rating.get("note") == "rating..."
    h.presenter.focused = "placer"
    h.presenter.maps["placer"].cursor = next(
        c for c, cell in h.presenter.maps["placer"].grid["cells"].items() if not cell["blocks"] and c != tuple(
            doc.data["fighters"][0]["at"]))  # fmt: skip
    h.press("enter")
    moved = doc.data["fighters"][0]["at"]
    h.advance(SC.DELAY)
    h.run_workers()
    assert calls == [moved]  # the first worker stopped before it played: only the moved dog was rated
    assert "Level 1 for 1" in h.text("stats")


def test_a_new_scenario(data):
    """Scenario "A new scenario": ctrl+n on the Scenarios group, a name, Night Alley, Create: in the tree unsaved,
    its form open on Night Alley, no file written."""
    h = editor(data)
    before = sorted(p.name for p in (data / "scenarios").iterdir())
    h.tree_to("tree", "group:scenario")
    h.press("ctrl+n")
    dialog = h.presenter
    assert isinstance(dialog, SF.NewScenarioPresenter)
    alley = next(i for i, (label, _) in enumerate(dialog.map_rows) if label == "Night Alley")
    h.set_field("newscn-name", "Back Lot Brawl")
    h.pick("newscn-map", str(alley))
    h.click("newscn-create")
    p = h.presenter
    assert isinstance(p, EP.EditorPresenter)
    doc = p.model.scenario
    assert doc.name == "Back Lot Brawl" and doc.source.dirty and p.form_id() == "form-scenario"
    assert p.model.scenario_map(doc).name == "Night Alley"
    assert "Back Lot Brawl" in tree_labels(h)
    assert sorted(x.name for x in (data / "scenarios").iterdir()) == before


def test_a_scenario_deleted(data):
    """Scenario "A scenario deleted": Delete on Death Match asks first, then it is gone and its file on ctrl+s."""
    h = editor(data)
    doc = open_scenario(h, "Death Match")
    h.click("delete")
    q = h.presenter
    assert isinstance(q, EP.ConfirmPresenter)
    assert q.question.startswith("Delete the scenario 'Death Match'")
    h.click("yes")
    p = h.presenter
    assert doc not in p.model.scenarios and "Death Match" not in tree_labels(h)
    assert p.model.unsaved()
    h.press("ctrl+s")
    assert not (data / "scenarios" / "death_match.json").exists()


@pytest.mark.parametrize("width", [116, 76, 36])
def test_the_scenario_beside_or_above(data, width):
    """The body: the placer above the entry list when the whole map fits that way but not beside it, else beside
    (fit_scenario_body()'s rule, from the body's size as the browser reports it)."""
    h = editor(data)
    open_scenario(h)
    report_body(h, width)
    grid = h.presenter.scenario_area.grid
    body = h.find("scn-body")
    stacked = SC.stacked(h.presenter.laid_sizes["scn-body"], grid)
    ids = [c.id for c in K.walk(body)]
    assert ids.index("placer") < ids.index("entries")
    assert (h.find("placer").style.get("height") == str(grid["h"] + 2)) == stacked or not stacked


def test_a_fresh_interpreter_places_a_slot(data):
    """Scenario "A fresh interpreter places a slot": `s` on the placer of Dogs in the Alley, saved: three slots, and
    no Textual module loaded."""
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    code = f"""
import sys, json
from pathlib import Path
sys.path.insert(0, "tests")
from fights.present.editor import presenter as EP, tree as TR
from fights.present.editor.model import EditorModel
from present import Harness
d = Path({str(data)!r})
m = EditorModel(d / "common_actions", d / "common_creatures", d / "fighters", d / "refs" / "common_actions", d / "maps",
                scenarios=d / "scenarios", objects=d / "objects", tilesets=d / "tiles", logs=d / "logs",
                tournaments=d / "tournaments", campaigns=d / "campaigns", worlds=d / "worlds")
h = Harness(EP.EditorProgram(m), (200, 50))
doc = next(x for x in m.scenarios if x.name == "Dogs in the Alley")
h.tree_to("tree", TR.doc_id("scenario", doc))
h.presenter.focused = "placer"
h.presenter.maps["placer"].cursor = (6, 4)
h.press("s")
h.press("ctrl+s")
print(json.dumps([doc.source.path.read_text(encoding="utf-8"), [n for n in sys.modules if n.startswith("textual")]]))
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    text, mods = json.loads(out.stdout.strip().splitlines()[-1])
    assert len(json.loads(text)["slots"]) == 3  # noqa: PLR2004  the two slots and the new one
    assert mods == []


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


@pytest.mark.web
def test_the_placer_in_chromium(chromium, data):
    """Scenario "The placer in Chromium": Dogs in the Alley opened, "First in" selected, `z` and a drag from (4, 1)
    to (6, 3): the two slots' zone shaded on the placer and the scenario's node unsaved; then tags typed with a
    comma (a punctuation key through the client) and ctrl+z kept in the page (`web`, Chromium)."""
    from fights.web import server as SV  # noqa: PLC0415
    from test_web_fight import cell_size, field_focused, poll  # noqa: PLC0415
    from web_browser import serving  # noqa: PLC0415

    server = SV.Server(lambda: EP.EditorProgram(make_model(data)))
    with serving(server.app()) as url:
        page = chromium.new_page(viewport={"width": 2000, "height": 1100})
        page.goto(url + "?cols=200&rows=50")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
        session = next(iter(server.sessions.by_id.values()))
        p = session.presenter
        doc = next(d for d in p.model.scenarios if d.name == "Dogs in the Alley")
        p.handle(EP.EV.NodeToggled("tree", "group:scenario", expanded=True))
        p.handle(EP.EV.NodeHighlighted("tree", f"scenario:{doc.source.path}"))
        page.keyboard.press("e")
        poll(page, lambda: p.focused == "entries")
        for _ in range(3):  # three presets, then "First in"
            page.keyboard.press("ArrowDown")
        poll(page, lambda: p.model.entry == ("slots", slot_index(doc, "First in")))
        page.keyboard.press("M")
        poll(page, lambda: p.focused == "placer")
        page.keyboard.press("z")
        poll(page, lambda: p.scenario_area.zoning)
        state = p.maps["placer"]
        win = state.window
        cw, lh = cell_size(page)
        box = page.locator("canvas[data-map=placer]").bounding_box()

        def at(cell: tuple[int, int]) -> tuple[float, float]:
            x = state.pad[0] + state.ruler[0] + (cell[0] - win.x0) * 2
            y = state.pad[1] + state.ruler[1] + cell[1] - win.y0
            return box["x"] + (x + 0.5) * cw, box["y"] + (y + 0.5) * lh

        page.mouse.move(*at((4, 1)))
        page.mouse.down()
        page.mouse.move(*at((5, 2)))
        page.mouse.move(*at((6, 3)))
        page.mouse.up()
        poll(page, lambda: all(s.get("zone") == [4, 1, 6, 3] for s in doc.data["slots"]))
        assert doc.source.rel in p.model.unsaved() and not p.scenario_area.zoning
        page.keyboard.press("Escape")
        page.keyboard.press("F")
        poll(page, lambda: p.focused == "scn-name")
        page.keyboard.press("Tab")
        poll(page, lambda: p.focused == "scn-tags")
        field_focused(page, "scn-tags")  # the caret in the field: what the browser types is the field's
        page.keyboard.type("dark, wet")
        poll(page, lambda: doc.data.get("tags") == ["dark", "wet"])
        page.keyboard.press("Control+z")  # the field's own undo (the browser's, in the page): the tags follow it
        poll(page, lambda: doc.data.get("tags") != ["dark", "wet"])
        shown = page.input_value("[data-id=scn-tags] input")
        poll(page, lambda: doc.data.get("tags", []) == [t.strip() for t in shown.split(",") if t.strip()])
        assert page.url.startswith(url)
