"""The kit's pieces for the editor's map side (`web-editor-maps`): `Input`'s options, an option's tooltip, a map's
owner bindings and `fit`, `Sized` and `scroll_to()`.

The parity tests compare `fights.present.behave` with Textual's widgets' states, frozen as syrupy snapshots
(tests/frozen.py); the rest run on the harness.
"""

from __future__ import annotations



from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.map import MapState, map_text
from fights.present.map.view import map_component
from fights.present.presenter import Presenter, Program
from fights.web import host as WH
from map_fixture import fixture_map
from present import Harness
from web_tree import node
import frozen as FZ

# ---------------------------------------------------------------------- Input's options


def drive_field(field: K.Input, keys: list[str]) -> list[K.Input]:
    """Press `keys` on the kit's `field` (its Changed applied); the field's state after each one."""
    seen = []
    changes: list[EV.Changed] = []
    for key in keys:
        for event in BH.answer(field, key) or []:
            if isinstance(event, EV.Changed):
                field.value = event.value
                changes.append(event)
        seen.append((field.value, field.suggestion[len(field.value) :], field.valid))
    drive_field.changes = changes  # type: ignore[attr-defined]
    return seen


def test_a_suggestion_taken(snapshot):
    keys = ["d", "backspace", "p", "l", "right"]
    words = ["players", "dogs"]
    kit = drive_field(K.Input(id="sides", suggestions=tuple(words)), keys)

    FZ.check(snapshot, keys, [k[:2] for k in kit])
    assert [k[1] for k in kit[:4]] == ["ogs", "", "layers", "ayers"]
    assert kit[-1][0] == "players"


def test_two_characters_at_most(snapshot):
    keys = ["number_sign"] * 3
    kit = [v for v, _, _ in drive_field(K.Input(id="glyph", max_length=2), keys)]
    FZ.check(snapshot, keys, kit)
    assert kit == ["#", "##", "##"]


def test_out_of_range(snapshot):
    keys = ["1", "1"]
    kit = [ok for _, _, ok in drive_field(K.Input(id="turns", type=K.INTEGER, valid_range=(0, 10)), keys)]

    FZ.check(snapshot, keys, kit)
    assert kit == [True, False]
    assert drive_field.changes[-1] == EV.Changed("turns", "11", valid=False)  # type: ignore[attr-defined]


class Fields(Presenter):
    """A field with every option of Input, and a list whose rows carry tooltips."""

    def __init__(self) -> None:
        super().__init__()
        self.focused = "f"
        self.valid: list[bool] = []

    def view(self) -> K.Root:
        f = K.Input(
            id="f",
            value=self.values.get("f", ""),
            max_length=2,
            suggestions=("players", "dogs"),
            valid_range=(0, 10),
            type=K.INTEGER,
            style={"height": "3"},
        )
        opts = tuple(K.Option(f"o{i}", f"row {i}", tooltip=f"{'abc'[i]}.json") for i in range(3))
        return K.Root(f, K.OptionList(id="rows", options=opts, style={"height": "8"}))

    def on_changed(self, event: EV.Changed) -> None:
        self.valid.append(event.valid)


class One(Program):
    """A program of one presenter."""

    def __init__(self, presenter: Presenter) -> None:
        self.presenter = presenter

    def first(self) -> Presenter:
        return self.presenter


def test_a_rows_tooltip():
    """A row's tooltip goes with its option (the web client shows it under the mouse on that row)."""
    options = {o[0]: o[3] for o in node(WH.Session(One(Fields()), (60, 20)).view_message(), "rows")["options"]}
    assert options and "c.json" in options.values()


# ---------------------------------------------------------------------- a map's own keys, a fitted window


class Placer(Presenter):
    """A map of Night Alley whose owner binds `z` (its zone) and `v` (the whole map)."""

    def __init__(self) -> None:
        super().__init__()
        self.grid = fixture_map("alley.json")
        state = self.add_map("placer", MapState())
        state.grid = self.grid
        state.shade = set(self.grid["cells"])
        state.keep_cursor = True
        self.zones = 0
        self.focused = "placer"

    def detail(self, _frame: object) -> object:
        s = self.maps["placer"]
        return map_text(self.grid, (), shade=s.shade, window=s.shown, tileset="dark")

    def view(self) -> K.Root:
        binds = (KY.Binding("z", "zone", "Zone"), KY.Binding("v", "map.fit", "The whole map"))
        style = {"width": "40", "height": "10"}
        return K.Root(map_component(self.maps["placer"], self.detail, focused=True, bindings=binds, style=style))

    def action_zone(self) -> None:
        self.zones += 1


def test_the_placers_z_and_v():
    """Scenario "The placer's z and v": `z` is the presenter's; `v` is left to the browser (the whole map)."""
    h = Harness(Placer(), size=(80, 20))
    h.press("z")
    assert h.presenter.zones == 1
    keys = h.find("placer").view_keys
    assert keys["v"] == "fit" and "z" not in keys and keys["right"] == "step(1,0)"
    before = h.view()
    h.press("v")
    assert h.presenter.zones == 1 and h.view() == before


def test_the_whole_level():
    """Scenario "The whole level": the node of a map wider than its pane holds every cell, no cursor drawn in them."""
    s = WH.Session(One(Placer()), (80, 20))
    state = s.presenter.maps["placer"]
    state.cursor = (5, 5)
    n = node(s.view_message(), "placer")
    assert len(n["cells"]) == 12 and {len(row) for row in n["cells"]} == {32}
    plain = n["cells"]
    state.cursor = (6, 5)
    moved = node(s.resend(), "placer")
    assert moved["cells"] == plain and moved["cursor"][1:] == [6, 5]


def test_the_map_keys_in_the_footer():
    from fights.web import tree as TR  # noqa: PLC0415

    p = Placer()
    p.focused = "placer"
    shown = [b.action for b in TR.footer_bindings(p, ())]
    assert "zone" in shown and "map.fit" in shown
    assert "z" not in shown  # the owner's `z` shadows nothing of the map's


# ---------------------------------------------------------------------- Sized and scroll_to()


class Layouts(Presenter):
    """A form beside its list while it is 120 cells wide or more, above it otherwise."""

    SIZED = True

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[int] = []

    def on_sized(self, event: EV.Sized) -> None:
        if event.target == "form":
            self.seen.append(event.width)

    def beside(self) -> bool:
        return self.laid_sizes.get("form", (0, 0))[0] >= 120

    def view(self) -> K.Root:
        placer = K.Static("placer", id="placer", style={"height": "3"})
        lst = K.Static("list", id="list", style={"height": "3"})
        body = K.Row(placer, lst, id="body", style={"height": "3"}) if self.beside() else K.Column(
            placer, lst, id="body", style={"height": "6"})  # fmt: skip
        form = K.Column(body, id="form", report_size=True, style={"height": "8"})
        return K.Root(form)


def test_beside_then_above():
    """Scenario "Beside, then above" (the harness): the form's size reported 140 wide, then 100: Sized with each, the
    placer beside the list, then above it, each after one event."""
    h = Harness(Layouts(), size=(140, 30))
    h.report("form", 140, 8)
    assert h.presenter.seen == [140]
    assert isinstance(h.find("body"), K.Row)  # beside
    h.report("form", 100, 8)
    assert h.presenter.seen == [140, 100]
    assert isinstance(h.find("body"), K.Column)  # above


class Scrolled(Presenter):
    """A scroll pane holding forty rows above its placer (and twenty below); `t` scrolls the placer to the top."""

    BINDINGS = (KY.Binding("t", "top", "Top"),)

    def view(self) -> K.Root:
        rows = tuple(K.Static(f"row {i}", id=f"r{i}", style={"height": "1"}) for i in range(40))
        placer = K.Static("placer", id="placer", style={"height": "3"})
        after = tuple(K.Static(f"after {i}", id=f"a{i}", style={"height": "1"}) for i in range(20))
        return K.Root(K.Pane(id="body", body=(*rows, placer, *after), scroll=True, classes="", style={"height": "10"}))

    def action_top(self) -> None:
        self.scroll_to("placer", top=True)


def test_the_placer_scrolled_to_the_top():
    """On the harness, ctx.scroll_to() is recorded as the web host sends it (`scroll`, at the top)."""
    h = Harness(Scrolled(), size=(60, 20))
    h.press("t")
    assert h.scrolled == [("placer", True)]

