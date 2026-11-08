"""Ground marks and fog on the map (map-effects): how map_text() draws them, the tileset's `marks`, fog in the data.

Every scenario of "Marks drawn on the map", "Tilesets style the marks", "Fog on maps and scenarios" and "Fog drawn
over the map". Maps are small rooms written to tmp_path; the tileset is the fixture's dark one, its floor made plain
(one background, no checker) so a cell's colour can be named.
"""

from __future__ import annotations

import copy
import json

import pytest
from rich.style import Style

from conftest import stub
from fights.engine import balance as B
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine.tilesets import load_tileset
from fights.present.map import draw as MD

FLOOR_BG = "#2a2a2a"
FLOOR_FG = "#46505a"
WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}


def room(tmp_path, rows=None, **extra) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    data = {"name": "Room", "rows": rows or ["." * 8] * 6, "legend": {"#": WALL}, **extra}
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


def plain(**marks) -> dict:
    """The dark tileset with a plain floor (FLOOR_BG, no variants, no checker), and `marks` when given."""
    ts = copy.deepcopy({k: v for k, v in load_tileset("dark").items() if k != "_memo"})
    ts["tiles"][ts["floor"]] = {"glyph": "· ", "fg": FLOOR_FG, "bg": FLOOR_BG}
    if marks:
        ts["marks"] = marks
    return ts


def look(text, grid: dict, cell: tuple) -> tuple[str, str | None, str | None]:
    """(glyph, fg, bg) of `cell` in map_text()'s whole-map text."""
    at = cell[1] * (2 * grid["w"] + 1) + 2 * cell[0]
    span = next(s for s in text.spans if s.start == at)
    style = Style.parse(str(span.style))
    hexed = [MD._hex(c) for c in (style.color, style.bgcolor)]  # noqa: SLF001  the drawing's own helper
    return text.plain[at : at + 2], hexed[0], hexed[1]


def mark(cell, kind, seed=0, **extra) -> dict:
    return {"at": tuple(cell), "kind": kind, "seed": seed, **extra}


def fighter(name, cell, **status):
    c = stub(name)
    R.st(c)["position"] = list(cell)
    R.st(c).update(status)
    return c


# =========================================================================== marks drawn on the map


class TestMarksDrawn:
    def test_blood_on_the_floor(self, tmp_path):
        """Scenario "Blood on the floor": #2a2a2a mixed toward #6a0d0d by 0.55 x 0.65, and a blood glyph."""
        g = room(tmp_path)
        text = MD.map_text(g, [], tileset=plain(), ground_marks=[mark((3, 2), "blood")])
        glyph, _, bg = look(text, g, (3, 2))
        assert bg == MD._mix(FLOOR_BG, "#6a0d0d", 0.55 * 0.65)  # noqa: SLF001
        assert glyph in MD.marks_of(plain())["glyphs"]["blood"]
        assert look(text, g, (4, 2))[2] == FLOOR_BG  # the cell next to it: untouched

    def test_the_newest_on_top(self, tmp_path):
        """Scenario "The newest on top": a scorch then a drip on a cell: drawn with the drip's colour and glyph."""
        g = room(tmp_path)
        text = MD.map_text(g, [], tileset=plain(), ground_marks=[mark((3, 2), "scorch"), mark((3, 2), "drip", 1)])
        drip = MD.map_text(g, [], tileset=plain(), ground_marks=[mark((3, 2), "drip", 1)])
        assert look(text, g, (3, 2)) == look(drip, g, (3, 2))
        assert look(text, g, (3, 2))[0] == " ."

    def test_a_fighter_on_a_stain(self, tmp_path):
        """Scenario "A fighter on a stain": a fighter not bleeding on a pool: their label on the pool's tint."""
        g = room(tmp_path)
        a = fighter("Aida", (3, 2))
        text = MD.map_text(g, [a], tileset=plain(), ground_marks=[mark((3, 2), "pool")])
        glyph, _, bg = look(text, g, (3, 2))
        assert glyph == MD.label_of("Aida", ["Aida"])
        assert bg == MD._mix(FLOOR_BG, "#6a0d0d", 0.75 * 0.65)  # noqa: SLF001

    def test_a_bleeding_fighter_keeps_their_marker(self, tmp_path):
        """Scenario "A bleeding fighter keeps their marker": the cell's background is BLEED_BG."""
        g = room(tmp_path)
        a = fighter("Aida", (3, 2), conditions={"bleeding": [3]})
        text = MD.map_text(g, [a], tileset=plain(), ground_marks=[mark((3, 2), "blood")])
        assert look(text, g, (3, 2))[2] == MD.BLEED_BG

    def test_opacity_off(self, tmp_path):
        """Scenario "Opacity off": with "marks": {"opacity": 0} a cell holding a mark draws exactly as without it."""
        g = room(tmp_path)
        ts = plain(opacity=0)
        with_marks = MD.map_text(g, [], tileset=ts, ground_marks=[mark((3, 2), "blood"), mark((1, 1), "scorch")])
        assert with_marks == MD.map_text(g, [], tileset=ts)

    def test_no_marks_no_change(self, tmp_path):
        """The defaults draw nothing: the frozen drawings stay as they are."""
        g = room(tmp_path)
        assert MD.map_text(g, [], tileset="dark") == MD.map_text(g, [], tileset="dark", ground_marks=(), fog=None)

    def test_an_object_is_drawn_over_a_mark(self, tmp_path):
        g = room(tmp_path)
        bottle = {"name": "bottle", "tags": ["light"], "at": [3, 2]}
        text = MD.map_text(g, [], tileset=plain(), objects=[bottle], ground_marks=[mark((3, 2), "blood")])
        glyph, _, bg = look(text, g, (3, 2))
        assert glyph == MD.object_rule(plain(), bottle)["glyph"]
        assert bg == MD._mix(FLOOR_BG, "#6a0d0d", 0.55 * 0.65)  # noqa: SLF001


    def test_blood_in_the_pond(self, tmp_path):
        """Scenario "Blood in the pond": a water cell of a tileset whose `water` is liquid, holding a pool, is drawn
        exactly as without it (liquid-surfaces); a floor cell beside it keeps its pool."""
        g = room(tmp_path, legend={"#": WALL, "~": {"name": "the pond", "tags": [], "tile": "water"}}, rows=["..~~...."] * 6)
        ts = plain()
        assert ts["tiles"]["water"]["liquid"] == "water"
        marks = [mark((2, 2), "pool"), mark((1, 2), "pool"), mark((3, 3), "scorch")]
        text = MD.map_text(g, [], tileset=ts, ground_marks=marks)
        clean = MD.map_text(g, [], tileset=ts)
        assert look(text, g, (2, 2)) == look(clean, g, (2, 2))
        assert look(text, g, (3, 3)) == look(clean, g, (3, 3))
        assert look(text, g, (1, 2)) != look(clean, g, (1, 2))

    def test_water_that_isnt_liquid(self, tmp_path):
        """Scenario "Water that isn't liquid": with no `liquid` on the `water` tile, a pool tints it as any floor."""
        g = room(tmp_path, legend={"#": WALL, "~": {"name": "the pond", "tags": [], "tile": "water"}}, rows=["..~~...."] * 6)
        ts = plain()
        del ts["tiles"]["water"]["liquid"]
        text = MD.map_text(g, [], tileset=ts, ground_marks=[mark((2, 2), "pool")])
        water_bg = ts["tiles"]["water"]["bg"]
        assert look(text, g, (2, 2))[2] == MD._mix(water_bg, "#6a0d0d", 0.75 * 0.65)  # noqa: SLF001

    def test_their_own_colour(self, tmp_path):
        """Scenario "Their own colour": a blood mark with "blood": "#0d5a0d" mixes the floor toward it, not #6a0d0d;
        its glyph's is that colour brighter; a scorch is never tinted by it."""
        g = room(tmp_path)
        own = mark((3, 2), "blood", blood="#0d5a0d")
        text = MD.map_text(g, [], tileset=plain(), ground_marks=[own])
        _, fg, bg = look(text, g, (3, 2))
        assert bg == MD._mix(FLOOR_BG, "#0d5a0d", 0.55 * 0.65)  # noqa: SLF001
        stain = MD.stain_of(own, MD.marks_of(plain()))
        assert stain.fg == MD._mix("#0d5a0d", "#169516", MD.BLOOD_GLYPH_SHARE)  # noqa: SLF001  #0d5a0d x 1.66
        assert MD.stain_of(mark((3, 2), "scorch", blood="#0d5a0d"), MD.marks_of(plain())).tint == "#060403"


# =========================================================================== tilesets style the marks


class TestTilesetMarks:
    def test_a_lighter_stain(self):
        """Scenario "A lighter stain": the dark tileset sets opacity 0.4: a blood mark's share is 0.55 x 0.4."""
        stains = MD.ground_stains([mark((1, 1), "blood")], plain(opacity=0.4))
        assert stains[(1, 1)].share == pytest.approx(0.55 * 0.4)

    def test_a_bad_opacity(self):
        """Scenario "A bad opacity": "marks": {"opacity": 2}: lint_tileset() reports it, naming marks.opacity."""
        errors, _ = B.lint_tileset({**plain(), "marks": {"opacity": 2}})
        assert any("marks.opacity" in e for e in errors)

    def test_colours_and_glyphs(self):
        errors, _ = B.lint_tileset({**plain(), "marks": {"blood": "red", "glyphs": {"blood": ["x"]}}})
        assert any("marks.blood" in e for e in errors) and any("marks.glyphs.blood" in e for e in errors)
        assert B.lint_tileset({**plain(), "marks": {"blood": "#204020", "glyphs": {"drip": [": "]}}})[0] == []
        stain = MD.ground_stains([mark((1, 1), "drip", 5)], plain(blood="#204020", glyphs={"drip": [": "]}))[(1, 1)]
        assert stain.tint == "#204020" and stain.glyph == ": "


# =========================================================================== fog on maps and scenarios


class TestFogData:
    def test_a_foggy_map(self, tmp_path):
        """Scenario "A foggy map": "fog": {"density": 0.5}: the map is drawn with fog of 0.5 in #b8c2ca."""
        g = room(tmp_path, fog={"density": 0.5})
        assert MD.fog_of(g) == {"density": 0.5}
        text = MD.map_text(g, [], tileset=plain(), fog=MD.fog_of(g))
        share = MD.fog_share(0.5, (2, 1))
        bg = look(text, g, (2, 1))[2]
        assert bg == MD._mix(FLOOR_BG, MD.FOG_COLOR, share * MD.FOG_BG)  # noqa: SLF001
        assert MD.FOG_COLOR == "#b8c2ca"

    def test_a_clear_night_on_a_foggy_map(self, tmp_path):
        """Scenario "A clear night on a foggy map": a scenario with "fog": false: no fog."""
        g = room(tmp_path, fog={"density": 0.5})
        assert MD.fog_of(g, {"name": "Night", "map": "Room", "fog": False}) is None
        assert S.scenario_errors({"name": "Night", "map": "Room", "fog": False}) == []
        assert MD.fog_of(g, {"fog": {"density": 0.2, "color": "#202020"}}) == {"density": 0.2, "color": "#202020"}
        assert MD.fog_of(g, {"name": "Night"}) == {"density": 0.5}  # as the map

    def test_bad_density(self, tmp_path):
        """Scenario "Bad density": "fog": {"density": 1.5}: loading it fails naming fog.density."""
        with pytest.raises(SystemExit, match=r"fog\.density"):
            room(tmp_path, fog={"density": 1.5})
        assert any("fog.color" in e for e in S.errors(S.Map, {"name": "x", "rows": [".."], "legend": {},
                                                               "fog": {"density": 0.5, "color": "grey"}}))  # fmt: skip
        assert any("fog.density" in e for e in S.scenario_errors({"name": "x", "map": "m", "fog": {"density": 0}}))

    def test_fog_doesnt_hide_anyone(self, tmp_path):
        """Scenario "Fog doesn't hide anyone": R.sees() gives the same answer with fog of density 1."""
        clear = room(tmp_path, rows=["." * 10] * 3)
        foggy = room(tmp_path, rows=["." * 10] * 3, fog={"density": 1})
        assert R.sees((1, 1), (6, 1), foggy) == R.sees((1, 1), (6, 1), clear) is True


# =========================================================================== fog drawn over the map


class TestFogDrawn:
    def test_veiled_floor(self, tmp_path):
        """Scenario "Veiled floor": fog of 0.5 at phase 0: the colours mixed toward the fog by the formula's share."""
        g = room(tmp_path)
        fog = {"density": 0.5}
        text = MD.map_text(g, [], tileset=plain(), fog=fog)
        for cell in ((1, 1), (5, 3)):
            share = 0.5 * (MD.FOG_FLOOR + (1 - MD.FOG_FLOOR) * MD.smoothstep(MD.noise(cell[0], cell[1] * 1.6)))
            glyph, fg, bg = look(text, g, cell)
            bg_want = MD._mix(FLOOR_BG, MD.FOG_COLOR, share * MD.FOG_BG)  # noqa: SLF001
            assert bg == bg_want
            if share > MD.FOG_THICK:
                assert glyph == MD.FOG_GLYPH
            else:
                assert fg == MD._mix(FLOOR_FG, MD.FOG_COLOR, share * MD.FOG_FG)  # noqa: SLF001
        assert MD.noise(3, 4) == MD.noise(3, 4)  # fixed
        assert MD.map_text(g, [], tileset=plain(), fog=fog, fog_phase=0.4) != text  # it drifts with the phase

    def test_the_cursor_stays_clear(self, tmp_path):
        """Scenario "The cursor stays clear": the cursor on a fogged cell: its background is CURSOR_BG."""
        g = room(tmp_path)
        text = MD.map_text(g, [], tileset=plain(), fog={"density": 1}, cursor=(2, 2), dest=(4, 2))
        assert look(text, g, (2, 2))[2] == MD.CURSOR_BG.removeprefix("on ")
        assert look(text, g, (4, 2))[2] == MD.DEST_BG.removeprefix("on ")

    def test_a_readable_fighter(self, tmp_path):
        """Scenario "A readable fighter": on a cell whose fog share is 0.6, the label is mixed toward the fog by
        0.21, not 0.6."""
        g = room(tmp_path)
        cell = (3, 2)
        density = 0.6 / MD.fog_share(1, cell)
        a = fighter("Aida", cell)
        clear = look(MD.map_text(g, [a], tileset=plain()), g, cell)
        veiled = look(MD.map_text(g, [a], tileset=plain(), fog={"density": density}), g, cell)
        assert veiled[0] == clear[0]
        assert MD.fog_share(density, cell) == pytest.approx(0.6)
        assert veiled[1] == MD._mix(clear[1], MD.FOG_COLOR, MD.fog_share(density, cell) * 0.35)  # noqa: SLF001
        assert 0.6 * MD.FOG_PERSON == pytest.approx(0.21)
