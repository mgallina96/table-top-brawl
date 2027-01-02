"""Fighters' portraits (fighter-portraits): the file, the sheet's field, the map node's, and the importer.

The fixture data root has seven, tests/fixtures/data/portraits/: `duo` (2 x 2, with a `source`), `halves` (32 x 96,
red and white), `jointed` (boxes for a head, a torso and limbs, with `parts`: map-3d-ragdoll) and `skirted` (the same
in a blue skirt: fighter-garments) `backed` (skirted, with a back of other colours and hair over it: real-backs) and `layered` (a dress over
tights over a swimsuit, in shoes: torn-clothes) and `faced` (duo, with a drawn face:
fighter-faces). The importer runs on figures drawn here (figure()): no render is in the repository. Its data root is a
copy of the settings fixture (test_settings.py's tree: Zoya's sheet is base's, child extends base).
"""

from __future__ import annotations

import shutil
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import numpy as np
import pytest
from PIL import Image, ImageDraw

from fights import portraiter, portraitface
from fights import portraitlayers as PL
from fights import portraitmaker as PM
from fights import portraitparts as PP
from fights.engine import balance as B
from fights.engine import paths
from fights.engine import portraits as PT
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present.editor import fields as FD
from test_creature_icons import plain
from test_settings import TREE, ZOYA, read, set_hide, use, write
from test_web_mapview import fire_fight, map_node

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

DUO = {"width": 2, "height": 2, "palette": ["#101010", "#e0b0a0"], "rows": [".0", "1."]}


@pytest.fixture
def portraits_in(tmp_path, monkeypatch):
    """Write a portrait file of that name (DUO with those changes) into a fresh portraits folder; its path."""
    folder = tmp_path / "portraits"
    folder.mkdir()
    monkeypatch.setattr(PT, "PORTRAITS_PATH", folder)
    return lambda name, **changes: str(write(folder / f"{name}.json", DUO | changes))


@pytest.fixture
def tree(tmp_path, monkeypatch) -> Path:
    """A copy of the settings fixture, the data root for the test."""
    root = tmp_path / "data"
    shutil.copytree(TREE, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    return root


# =========================================================================== the file


def test_a_valid_portrait():
    """Scenario "A valid portrait": the fixture's size, palette and rows; its source stays off the wire."""
    p = PT.load("duo")
    assert (p.width, p.height, p.palette, p.rows) == (2, 2, ("#101010", "#e0b0a0"), (".0", "1."))
    assert p.source and p.wire() == DUO
    assert PT.names() == ["backed", "duo", "faced", "halves", "jointed", "layered", "looked", "skirted"]


def test_a_colour_outside_the_palette(portraits_in):
    """Scenario "A colour outside the palette": a row holding `2` of two colours: an error naming the file and row."""
    path = portraits_in("odd", rows=[".0", "2."])
    with pytest.raises(PT.PortraitError) as e:
        PT.load("odd")
    assert path in str(e.value) and "row 2" in str(e.value)


def test_a_row_too_short(portraits_in):
    """Scenario "A row too short": a row of 3 characters in a width of 4: an error naming the file and the row."""
    path = portraits_in("short", width=4, rows=["0101", "010"])
    with pytest.raises(PT.PortraitError) as e:
        PT.load("short")
    assert path in str(e.value) and "row 2" in str(e.value)


@pytest.mark.parametrize(
    "changes",
    [
        {"width": 0},
        {"width": True},
        {"height": 129},
        {"raised": 2},
        {"raised": -1},
        {"raised": 65},
        {"palette": []},
        {"palette": ["#101010"] * 63},
        {"palette": ["black", "#ffffff"]},
        {"rows": [".0"]},
        {"rows": ".01."},
        {"source": 3},
        {"joints": {}},
    ],
)
def test_anything_else_is_refused(portraits_in, changes):
    """A size, a palette, rows or a source out of shape, an unknown key: an error naming the file."""
    path = portraits_in("bad", **changes)
    assert path in (PT.error("bad") or "")


def test_no_json_and_no_file(portraits_in):
    """A file that isn't JSON, a missing key, a name no folder has or that leaves it: errors."""
    path = Path(portraits_in("bad"))
    path.write_text("{", encoding="utf-8")
    assert str(path) in (PT.error("bad") or "")
    write(path.with_name("less.json"), {"width": 2})
    assert "height" in (PT.error("less") or "")
    assert "nobody" in (PT.error("nobody") or "")
    assert PT.find("../portraits/bad") is None


def test_from_the_parent_setting(tree):
    """Scenario "From the parent setting": child has no portrait, base has it: load() returns base's; child's own of
    that name wins, and one child hides is gone."""
    write(tree / "settings" / "base" / "portraits" / "zoya.json", DUO)
    use("child")
    assert PT.load("zoya").rows == (".0", "1.")
    write(tree / "settings" / "child" / "portraits" / "zoya.json", DUO | {"rows": ["00", "11"]})
    assert PT.load("zoya").rows == ("00", "11")
    (tree / "settings" / "child" / "portraits" / "zoya.json").unlink()
    set_hide(tree, "child", "portraits/zoya")
    use("child")
    assert PT.find("zoya") is None and PT.names() == []


def jointed(**changes) -> dict:
    """The `jointed` fixture's file with those changes to its parts."""
    file = read(paths.DATA / "portraits" / "jointed.json")
    return file | {"parts": file["parts"] | changes}


def test_a_portrait_with_parts(portraits_in, monkeypatch):
    """Scenario "A portrait with parts": the ten pieces and joints as the file has them; without `parts` it has none."""
    file = jointed()
    path = Path(portraits_in("whole", **file))
    parts = PT.load("whole").parts
    assert parts == file["parts"] and set(parts["pieces"]) == set(PT.PIECES) and set(parts["joints"]) == set(PT.JOINTS)
    write(path.with_name("none.json"), {k: v for k, v in file.items() if k != "parts"})
    assert PT.load("none").parts is None


@pytest.mark.parametrize("colour", [False, True])
def test_a_piece_missing(portraits_in, colour):
    """Scenario "A piece missing": no head, or a head's row with a colour outside the palette: an error naming both."""
    pieces = dict(jointed()["parts"]["pieces"])
    head = pieces.pop("head")
    if colour:
        pieces["head"] = head | {"rows": ["f" + head["rows"][0][1:], *head["rows"][1:]]}
    path = portraits_in("odd", **jointed(pieces=pieces))
    with pytest.raises(PT.PortraitError) as e:
        PT.load("odd")
    assert path in str(e.value) and "head" in str(e.value)


@pytest.mark.parametrize(
    "changes",
    [{"scale": 3}, {"joints": {}}, {"stand": {"tail": 3}}, {"stand": {"head": "up"}}, {"pieces": []}, {"x": 1}],
)
def test_parts_out_of_shape(portraits_in, changes):
    """Another scale, joints or angles out of shape, an unknown key: an error naming the file."""
    path = portraits_in("bad", **jointed(**changes))
    assert path in (PT.error("bad") or "")


def test_thirty_two_colours(portraits_in):
    """Scenario "Thirty-two colours": a row with `v` (or `V`) names the last of 32; 63 are an error naming the file."""
    palette = [f"#{i:02x}0000" for i in range(63)]
    portraits_in("full", palette=palette[:32], rows=[".v", "V1"])
    assert PT.load("full").rows == (".v", "V1") and PT.load("full").palette[PT.DIGITS.index("v")] == "#1f0000"
    path = portraits_in("over", palette=palette)
    assert path in (PT.error("over") or "")
    assert "row 1" in (PT.error(Path(portraits_in("less", palette=palette[:31], rows=[".v", "11"])).stem) or "")


def test_more_than_thirty_two(portraits_in):
    """Scenario "More than thirty-two": `A` is colour 36 of 40, and colour 10 of 32 as the small letter is."""
    palette = [f"#{i:02x}0000" for i in range(62)]
    portraits_in("many", palette=palette[:40], rows=[".A", "1a"])
    p = PT.load("many")
    assert [PT.digits_of(len(p.palette))[c] for c in "Aa"] == [36, 10]
    assert [PT.digits_of(32)[c] for c in "Aa"] == [10, 10]
    portraits_in("own", palette=palette[:32], rows=[".A", "1a"])
    assert PT.load("own").rows == (".A", "1a")
    assert "row 1" in (PT.error(Path(portraits_in("less", palette=palette[:36], rows=[".A", "1a"])).stem) or "")
    portraits_in("all", palette=palette, rows=[".Z", "1a"])
    assert PT.digits_of(62)["Z"] == 61 and PT.error("all") is None


def test_one_made_before(portraits_in):
    """Scenario "One made before": 96 rows, 16 colours (a hex digit each), parts and no garments: as it was."""
    file = jointed()
    file |= {"palette": [*file["palette"], *(f"#0000{i:02x}" for i in range(12))]}
    file["rows"] = ["fF" + r[2:] for r in file["rows"]]
    portraits_in("old", **file)
    p = PT.load("old")
    assert (p.height, len(p.palette), p.rows, p.parts) == (96, 16, tuple(file["rows"]), file["parts"])
    assert "garments" not in p.parts


def skirted(**changes) -> dict:
    """The `skirted` fixture's file with those changes to its one garment (None: that key gone)."""
    file = read(paths.DATA / "portraits" / "skirted.json")
    garment = {k: v for k, v in (file["parts"]["garments"][0] | changes).items() if v is not None}
    return file | {"parts": file["parts"] | {"garments": [garment]}}


def test_garments(tmp_path):
    """Scenario "Garments": the closed one that follows both legs is loaded, and is in the map node's entry."""
    [garment] = PT.load("skirted").parts["garments"]
    assert garment["closed"] is True and garment["follow"] == "both"
    n = map_node(
        fire_fight(tmp_path, (portrait_sheet(tmp_path, "aida_grassi", "skirted"), (4, 3)), ("Zoie Ross", (8, 3)))
    )
    assert n["portraits"]["skirted"]["parts"]["garments"] == [garment]


@pytest.mark.parametrize(
    "changes",
    [
        {"follow": "arm"},
        {"follow": "left"},
        {"behind": True},
        {"closed": 1},
        {"follow": None},
        {"length": 3},
        {"rows": []},
        {"rows": ["z"]},
        {"x": 380},
    ],
)
def test_a_bad_garment(portraits_in, changes):
    """Scenario "A bad garment": another `follow`, a closed one that follows a leg alone or is behind them, a key or a
    picture out of shape: an error naming the file and the garment, counted from 1."""
    path = portraits_in("odd", **skirted(**changes))
    said = PT.error("odd") or ""
    assert path in said and "garment 1" in said


def backed(**changes) -> dict:
    """The `backed` fixture's file with those changes to its back (None: that key gone)."""
    file = read(paths.DATA / "portraits" / "backed.json")
    back = {k: v for k, v in (file["parts"]["back"] | changes).items() if v is not None}
    return file | {"parts": file["parts"] | {"back": back}}


def test_a_back(portraits_in, tmp_path):
    """Scenario "A back": its ten pieces, garment and hair as the file has them, and on the wire; without it, none."""
    file = backed()
    portraits_in("whole", **file)
    back = PT.load("whole").parts["back"]
    assert back == file["parts"]["back"] and set(back) == {"pieces", "garments", "hair"}
    assert set(back["pieces"]) == set(PT.PIECES)
    assert PT.load("whole").wire()["parts"]["back"] == back
    portraits_in("none", **file | {"parts": {k: v for k, v in file["parts"].items() if k != "back"}})
    assert "back" not in PT.load("none").parts
    assert portraiter.file_text(PT.load("whole")).count('"back"') == 1


def test_a_back_on_the_wire(tmp_path):
    """Portraits sent with the map: a back goes with the parts."""
    who = (portrait_sheet(tmp_path, "aida_grassi", "backed"), (4, 3))
    n = map_node(fire_fight(tmp_path, who, ("Zoie Ross", (8, 3))))
    assert n["portraits"]["backed"]["parts"]["back"] == backed()["parts"]["back"]


def layered(**changes) -> dict:
    """The `layered` fixture's file with those changes to its parts (None: that key gone)."""
    file = read(paths.DATA / "portraits" / "layered.json")
    return file | {"parts": {k: v for k, v in (file["parts"] | changes).items() if v is not None}}


def test_layers(portraits_in):
    """Scenario "Layers": the three as the file has them; the same file without them loads with none."""
    file = layered()
    portraits_in("whole", **file)
    p = PT.load("whole")
    assert p.parts["layers"] == file["parts"]["layers"] and len(p.parts["layers"]) == 3
    assert [set(layer) for layer in p.parts["layers"]] == [
        {"name", "covers"},
        {"name", "rows", "pieces", "back", "covers"},
        {"name", "rows", "pieces", "back"},
    ]
    portraits_in("none", **layered(layers=None, shoes=None, pose=None))
    assert "layers" not in PT.load("none").parts
    # written as it was read, a line a row
    written = portraits_in("again")
    Path(written).write_text(portraiter.file_text(p), encoding="utf-8")
    assert PT.load("again") == p


def test_layers_on_the_wire(tmp_path):
    """Scenario "Layers", sent with the map: the layers, the shoes and the pose go with the parts."""
    who = (portrait_sheet(tmp_path, "aida_grassi", "layered"), (4, 3))
    sent = map_node(fire_fight(tmp_path, who, ("Zoie Ross", (8, 3))))["portraits"]["layered"]["parts"]
    assert {k: sent[k] for k in ("layers", "shoes", "pose")} == {
        k: layered()["parts"][k] for k in ("layers", "shoes", "pose")
    }


def with_layer(n: int, **changes) -> dict:
    """The `layered` fixture's layers with those changes to number `n` (None: that key gone)."""
    layers = list(layered()["parts"]["layers"])
    layers[n - 1] = {k: v for k, v in (layers[n - 1] | changes).items() if v is not None}
    return {"layers": layers}


def without(pieces: dict, name: str) -> dict:
    return {k: v for k, v in pieces.items() if k != name}


@pytest.mark.parametrize(
    ("changes", "named"),
    [
        (lambda ls: with_layer(2, pieces=without(ls[1]["pieces"], "torso")), ("layer 2", "torso")),
        (lambda ls: with_layer(3, back=without(ls[2]["back"], "head")), ("layer 3", "head")),
        (lambda _ls: with_layer(1, covers=None), ("layer 1", "covers")),
        (lambda ls: with_layer(1, covers={"rows": ls[0]["covers"]["rows"]}), ("layer 1", "covers")),
        (lambda ls: with_layer(3, covers=ls[0]["covers"]), ("layer 3", "covers")),
        (lambda _ls: with_layer(2, rows=None), ("layer 2", "rows")),
        (lambda ls: with_layer(2, rows=ls[1]["rows"][1:]), ("layer 2",)),
        (lambda _ls: with_layer(2, colour="#101010"), ("layer 2", "colour")),
        (lambda ls: with_layer(1, covers=ls[0]["covers"] | {"rows": ["2" * 30] * 96}), ("layer 1", "covers")),
        (lambda ls: {"layers": ls[:1]}, ("layers",)),
        (lambda _ls: {"pose": None}, ("pose",)),
        (lambda _ls: {"pose": {"neck": [3, 4]}}, ("pose",)),
        (lambda _ls: {"shoes": {"fit": 1}}, ("shoes",)),
        (lambda _ls: {"shoes": {"from": 180, "fit": 0}}, ("shoes", "fit")),
    ],
)
def test_a_layer_without_a_piece(portraits_in, changes, named):
    """Scenario "A layer without a piece": a piece, `covers` or anything a layer needs missing: named, counted from 1."""
    path = portraits_in("odd", **layered(**changes(layered()["parts"]["layers"])))
    said = PT.error("odd") or ""
    assert path in said and all(n in said for n in named), said


BLOT = {"x": 0, "y": 0, "rows": ["0"]}


@pytest.mark.parametrize(
    ("changes", "named"),
    [
        ({"pieces": {n: BLOT for n in PT.PIECES if n != "left_lower_arm"}}, "left_lower_arm"),
        ({"garments": [BLOT, BLOT]}, "garments"),
        ({"garments": None}, "garments"),
        ({"garments": [BLOT | {"follow": "both"}]}, "garment 1"),
        ({"hair": {"x": 0, "y": 0, "rows": ["z"]}}, "hair"),
        ({"pieces": None}, "pieces"),
        ({"joints": {}}, "nothing else"),
    ],
)
def test_a_back_with_a_piece_missing(portraits_in, changes, named):
    """Scenario "A back with a piece missing": a piece, a garment too few or too many, a picture or a key out of shape."""
    path = portraits_in("odd", **backed(**changes))
    said = PT.error("odd") or ""
    assert path in said and "back" in said and named in said


# =========================================================================== the sheet's field


def test_an_unknown_portrait(make_char):
    """Scenario "An unknown portrait": the lint reports `portrait 'nobody'` and why; a known one is no error."""
    errors, _ = B.lint_sheet(plain(make_char, "Uni", portrait="nobody"))
    assert any("portrait 'nobody'" in e and "portraits/nobody.json" in e for e in errors)
    assert B.lint_sheet(plain(make_char, "Duo", portrait="duo"))[0] == []


def test_the_editors_choices(portraits_in):
    """Scenario "The editor's choices": a setting with the portraits a and b: a sheet's `portrait` field offers both."""
    portraits_in("a")
    portraits_in("b")
    field = next(f for _, fields in FD.SHEET_SECTIONS for f in fields if f.path == "portrait")
    assert list(field.choices) == ["a", "b"]


# =========================================================================== the map node


def portrait_sheet(tmp_path, stem: str, portrait: str) -> str:
    """The fixture sheet `stem` with that portrait, in tmp_path: name@path."""
    sheet = read(paths.FIGHTERS / f"{stem}.json") | {"portrait": portrait}
    return f"{sheet['name']}@{write(tmp_path / f'{stem}.json', sheet)}"


def test_two_fighters_with_one_portrait(tmp_path):
    """Scenarios "Two fighters with one portrait" and "The flat map unchanged": `portraits` holds it once, without its
    source, `portrait_of` has both ids; `figures` has no entry for them and their cells hold their labels."""
    who = [(portrait_sheet(tmp_path, s, "duo"), at) for s, at in (("aida_grassi", (4, 3)), ("zoie_ross", (8, 3)))]
    n = map_node(fire_fight(tmp_path, *who))
    assert n["portraits"] == {"duo": DUO}
    assert n["portrait_of"] == {"aida_grassi": "duo", "zoie_ross": "duo"}
    assert n["figures"] == []
    assert all(n["cells"][row][col][0].strip() for col, row, *_ in n["living"])


def test_parts_on_the_wire(tmp_path):
    """Scenario "Parts on the wire": only the portrait that has parts sends them."""
    who = [
        (portrait_sheet(tmp_path, "aida_grassi", "jointed"), (4, 3)),
        (portrait_sheet(tmp_path, "zoie_ross", "duo"), (8, 3)),
    ]
    n = map_node(fire_fight(tmp_path, *who))
    assert n["portraits"]["jointed"]["parts"] == PT.load("jointed").parts
    assert "parts" not in n["portraits"]["duo"]


def test_a_broken_portrait_file(tmp_path, portraits_in):
    """Scenario "A broken file": the node has no entry for it, and the map is drawn."""
    portraits_in("bad", rows=[])
    n = map_node(fire_fight(tmp_path, (portrait_sheet(tmp_path, "aida_grassi", "bad"), (4, 3)), ("Zoie Ross", (8, 3))))
    assert n["portraits"] == n["portrait_of"] == {}
    assert len(n["living"]) == 2  # noqa: PLR2004  both fighters


def test_a_body_keeps_its_portrait(tmp_path):
    """A dead fighter is still in `portrait_of`."""
    s = fire_fight(tmp_path, ("Aida Grassi", (4, 3)), (portrait_sheet(tmp_path, "zoie_ross", "duo"), (8, 3)))
    fp = s.presenter
    st = fp.session.state
    dead = dict(st.fighters["zoie_ross"])
    dead |= {"hp": -dead["max_hp"], "position": None, "died_at": (8, 3)}
    fp.session.state = st.with_status("zoie_ross", dead)
    fp.board.refresh_map()
    n = map_node(s)
    assert [e[2] for e in n["living"]] == ["aida_grassi"]
    assert n["portrait_of"] == {"zoie_ross": "duo"}


# =========================================================================== the importer

GREY, SKIN, HAIR, SHIRT, TROUSERS = (120, 122, 125), (226, 180, 156), (14, 12, 12), (70, 110, 70), (40, 40, 46)
FACE = (222, 60, 278, 135)  # the drawn figure's face, in the picture
TOP, FEET = 30, 930


def figure(path: Path, *, fringe: bool = False, shirt: tuple[int, int, int] = SHIRT) -> Path:
    """A person of 900 px on a grey backdrop: black hair round a pale face with black eyes, an arm on the hip."""
    im = Image.new("RGB", (500, 960), GREY)
    d = ImageDraw.Draw(im)
    d.ellipse((200, TOP, 300, 170), fill=HAIR)
    d.rectangle((190, 160, 310, 420), fill=shirt)
    d.line([(195, 180), (90, 300), (195, 400)], fill=SKIN, width=30, joint="curve")  # round a hole of the backdrop
    d.rectangle((310, 170, 342, 480), fill=SKIN)
    d.rectangle((190, 420, 310, 900), fill=TROUSERS)
    d.rectangle((190, 900, 310, FEET - 1), fill=HAIR)
    d.ellipse(FACE, fill=SKIN)
    for x in (238, 262):
        d.ellipse((x - 7, 88, x + 7, 100), fill=(0, 0, 0))
    if fringe:
        d.rectangle((310, 170, 311, 480), fill=(40, 60, 235))
        d.rectangle((341, 170, 342, 480), fill=(255, 90, 10))
    im.save(path)
    return path


@pytest.fixture
def importer(tree, tmp_path, capsys):
    """Run fights-portrait on Zoya of the settings fixture (in child, her sheet is base's): (exit code, what it said)."""

    def run(picture: Path, *args: str) -> tuple[int, str]:
        code = portraiter.main(["Zoya Mitchell", str(picture), "--setting", "child", *args])
        said = capsys.readouterr()
        return code, said.out + said.err

    return run


def portrait_file(tree: Path) -> Path:
    return tree / "settings" / "base" / "portraits" / "zoya_mitchell.json"


def sheet_file(tree: Path) -> Path:
    return tree / "settings" / "base" / "fighters" / f"{ZOYA}.json"


def pixel(p: PT.Portrait, x: int, y: int) -> str:
    """The portrait's digit at a place of the drawn figure (its left is the arm's elbow, its top the hair's)."""
    left, right = drawn_across()
    return p.rows[int((y - TOP) / (FEET - TOP) * p.height)][int((x - left) / (right - left) * p.width)]


def drawn_across() -> tuple[int, int]:
    """The drawn figure's left and right in the picture."""
    im = Image.new("L", (500, 960))
    d = ImageDraw.Draw(im)
    d.line([(195, 180), (90, 300), (195, 400)], fill=255, width=30, joint="curve")
    d.rectangle((310, 170, 342, 480), fill=255)
    box = im.getbbox()
    return box[0], box[2]


def test_a_drawn_figure(importer, tree, tmp_path):
    """Scenario "A drawn figure": 128 rows, at most 32 colours, an empty corner, the file in the sheet's own setting and
    the sheet naming it, its other keys as they were."""
    before = read(sheet_file(tree))
    code, said = importer(figure(tmp_path / "zoya.png"))
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    assert p.height == PM.ROWS == len(p.rows) == 128 and len(p.palette) <= PT.OWN_COLOURS == 32  # noqa: PLR2004  the size
    assert p.rows[0][0] == PT.EMPTY and p.rows[-1].strip(PT.EMPTY)
    assert any(r[0] != PT.EMPTY for r in p.rows) and any(r[-1] != PT.EMPTY for r in p.rows)  # cropped to the figure
    assert read(sheet_file(tree)) == before | {"portrait": "zoya_mitchell"}
    assert B.portrait_errors(read(sheet_file(tree))) == []


def test_an_arm_over_the_head(importer, tree, tmp_path):
    """Scenario "An arm over the head": the head and the body take the rows they take without it, the arm more."""
    picture = figure(tmp_path / "zoya.png")
    assert importer(picture)[0] == 0
    plain = PT.read(portrait_file(tree))
    up = 25  # how far over the head
    with Image.open(picture) as im:
        ImageDraw.Draw(im).rectangle((190, TOP - up, 215, TOP + 60), fill=SKIN)
        im.save(picture)
    hints = write(tmp_path / "hints.json", {"crown": up / (FEET - TOP + up)})
    assert importer(picture, "--hints", str(hints))[0] == 0
    p = PT.read(portrait_file(tree))
    assert p.raised == round(PM.ROWS * up / (FEET - TOP)) > 0 == plain.raised
    assert p.height == len(p.rows) == PM.ROWS + p.raised and p.wire()["raised"] == p.raised
    assert "raised" not in plain.wire()
    # row by row from the shoulders down, as wide as without the arm
    wide, was = ([len(r) - r.count(PT.EMPTY) for r in q.rows[-100:]] for q in (p, plain))
    assert max(abs(a - b) for a, b in zip(wide, was, strict=True)) <= 2  # noqa: PLR2004  the grid's offset


def test_the_backdrop_between_an_arm_and_the_body(importer, tree, tmp_path):
    """Scenario "The backdrop between an arm and the body": what the arm encloses is `.`, the arm round it isn't."""
    importer(figure(tmp_path / "zoya.png"))
    p = PT.read(portrait_file(tree))
    assert pixel(p, 160, 295) == PT.EMPTY
    assert pixel(p, 95, 300) != PT.EMPTY and pixel(p, 250, 295) != PT.EMPTY


def test_the_fringe_stripped(importer, tree, tmp_path):
    """Scenario "The fringe stripped": no palette colour is blue or a saturated orange."""
    importer(figure(tmp_path / "zoya.png", fringe=True))
    rgb = [tuple(bytes.fromhex(c[1:])) for c in PT.read(portrait_file(tree)).palette]
    assert not [c for c in rgb if c[2] > c[0] + 25]
    assert not [c for c in rgb if c[0] > c[2] + 110]


HINTS = {"face": [0.52, 0.03, 0.76, 0.12], "cloth": [[[0.4, 0.144], [0.87, 0.144], [0.87, 0.43], [0.4, 0.43]]]}


def test_twice_the_same(importer, tree, tmp_path):
    """Scenario "Twice the same": the second time without --hints, the file is identical; the hints are in its source."""
    picture = figure(tmp_path / "zoya.png")
    hints = write(tmp_path / "hints.json", HINTS)
    assert importer(picture, "--hints", str(hints))[0] == 0
    first = portrait_file(tree).read_bytes()
    assert read(portrait_file(tree))["source"] == HINTS
    assert importer(picture)[0] == 0
    assert portrait_file(tree).read_bytes() == first


def test_only_a_preview(importer, tree, tmp_path):
    """Scenario "Only a preview": the PNG is written, no portrait and no sheet changes."""
    sheet = sheet_file(tree).read_bytes()
    out = tmp_path / "out.png"
    assert importer(figure(tmp_path / "zoya.png"), "--preview", str(out))[0] == 0
    with Image.open(out) as im:
        assert im.format == "PNG" and im.height > PM.ROWS
    assert not portrait_file(tree).exists() and sheet_file(tree).read_bytes() == sheet


def test_an_empty_picture(importer, tree, tmp_path):
    """Scenario "An empty picture": one flat colour: it says it found no figure and writes nothing."""
    picture = tmp_path / "flat.png"
    Image.new("RGB", (300, 400), GREY).save(picture)
    sheet = sheet_file(tree).read_bytes()
    code, said = importer(picture)
    assert code != 0 and "found no figure" in said
    assert not portrait_file(tree).exists() and sheet_file(tree).read_bytes() == sheet


def test_a_missing_dependency(importer, tree, tmp_path, monkeypatch):
    """Without the extra's packages the command says how to install them and writes nothing."""
    monkeypatch.delitem(sys.modules, "fights.portraitmaker", raising=False)
    monkeypatch.delattr("fights.portraitmaker", raising=False)
    monkeypatch.setitem(sys.modules, "scipy", None)
    code, said = importer(figure(tmp_path / "zoya.png"))
    assert code != 0 and portraiter.EXTRA in said
    assert not portrait_file(tree).exists()


@pytest.mark.parametrize(
    "hints",
    [
        [],
        {"eyes": []},
        {"face": [0.5, 0.1, 0.4, 0.2]},
        {"face": [0, 0, 2, 1]},
        {"cloth": [[[0, 0], [1, 1]]]},
        {"skin": 3},
        {"own_skin": True},
        {"crown": 0.5},
        {"crown": "up"},
        {"skin": [], "own_skin": 1},
        {"face_outline": [[0, 0], [1, 1]]},
    ],
)
def test_bad_hints(importer, tree, tmp_path, hints):
    """Hints out of shape: a message, nothing written."""
    path = write(tmp_path / "hints.json", hints)
    code, said = importer(figure(tmp_path / "zoya.png"), "--hints", str(path))
    assert code != 0 and "hints" in said and not portrait_file(tree).exists()


@pytest.mark.parametrize("hinted", [False, True])
def test_dark_eyes_in_a_pale_face(importer, tree, tmp_path, hinted):
    """Scenario "Dark eyes in a pale face": every pixel inside the face is a skin tone, those at the eyes at most a
    darker one, none the hair's colour (nor a blend with it)."""
    args = ["--hints", str(write(tmp_path / "hints.json", HINTS))] if hinted else []
    importer(figure(tmp_path / "zoya.png"), *args)
    p = PT.read(portrait_file(tree))
    x0, y0, x1, y1 = FACE
    middle = [(x, y) for x in range(x0 + 14, x1 - 13, 4) for y in range(y0 + 14, y1 - 13, 4)]
    inside = {pixel(p, x, y) for x, y in [*middle, (238, 94), (262, 94)]}
    assert PT.EMPTY not in inside
    lab = PM.to_lab(np.array([list(bytes.fromhex(p.palette[int(c, 36)][1:])) for c in inside], float))
    assert (lab[:, 0] > 0.6).all()  # noqa: PLR2004  the hair's is under 0.3, a blend's between
    assert (lab[:, 1] > PM.SKIN_A).all()
    assert pixel(p, 212, 100) != pixel(p, 250, 110)  # the hair beside it is not the face's


def skin_tones(p: PT.Portrait, box: tuple[int, int, int, int] = FACE) -> list[float]:
    """The lightness of every colour well inside the drawn figure's face, sorted; all of them skin's."""
    x0, y0, x1, y1 = box
    inside = {pixel(p, x, y) for x in range(x0 + 12, x1 - 11, 3) for y in range(y0 + 12, y1 - 11, 3)}
    assert all(c[0] > c[2] for c in rgb_of(p, inside))
    return sorted(lightness(p, "".join(inside)))


def rgb_of(p: PT.Portrait, digits: Iterable[str]) -> list[tuple[int, ...]]:
    """The colours of those digits."""
    return [tuple(bytes.fromhex(p.palette[int(c, 36)][1:])) for c in digits]


def lit_from_the_right(path: Path) -> Path:
    """figure() with its face's skin darker and darker toward the left."""
    with Image.open(figure(path)) as im:
        a = np.asarray(im).astype(float)
    x0, y0, x1, y1 = FACE
    there = (a == np.array(SKIN)).all(-1)
    there[:y0] = there[y1 + 1 :] = False
    there[:, :x0] = there[:, x1 + 1 :] = False
    a[there] *= np.broadcast_to(0.72 + 0.28 * np.clip((np.arange(a.shape[1]) - x0) / (x1 - x0), 0, 1), there.shape)[
        there
    ][:, None]
    Image.fromarray(a.astype(np.uint8)).save(path)
    return path


OUTLINE = [[0.52, 0.034], [0.75, 0.034], [0.75, 0.116], [0.52, 0.116]]


@pytest.mark.parametrize(
    "hints", [{}, {"face": HINTS["face"], "face_outline": OUTLINE, "skin": []}], ids=["none", "outlined"]
)
def test_not_flat(importer, tree, tmp_path, hints):
    """Scenario "Not flat": a face lit from its right has three skin tones or more, the lit side's the lighter."""
    importer(lit_from_the_right(tmp_path / "zoya.png"), "--hints", str(write(tmp_path / "hints.json", hints)))
    p = PT.read(portrait_file(tree))
    assert len(skin_tones(p)) >= 3  # noqa: PLR2004  the scenario's
    shaded, lit = lightness(p, pixel(p, 232, 118) + pixel(p, 268, 118))
    assert lit > shaded + 0.02


def test_many_browns(importer, tree, tmp_path):
    """Scenario "Many browns": a coat of more browns than the palette has colours: the face still has three tones."""
    picture = lit_from_the_right(tmp_path / "zoya.png")
    with Image.open(picture) as im:
        d = ImageDraw.Draw(im)
        for i in range(48):
            y = 160 + i * 15
            d.rectangle((190, y, 310, y + 14), fill=(70 + 3 * i, 45 + 2 * (i % 24), 20 + 2 * (i * 7 % 24)))
        im.save(picture)
    importer(picture)
    p = PT.read(portrait_file(tree))
    assert len(p.palette) > 20 and len(skin_tones(p)) >= 3  # noqa: PLR2004  many colours, and the scenario's


# =========================================================================== clothes keep their colours (fighter-garments)

COAT_BOX = (150, 30, 350, 930)  # coated()'s left, top, right and feet
TAN = (222, 184, 160)  # a coat of skin's colour
BROWN, RED = (124, 82, 52), (176, 30, 34)  # as light as each other


def coated(
    path: Path,
    coat: tuple[int, int, int],
    jumper: tuple[int, int, int] | None = None,
    skin: tuple[int, int, int] = SKIN,
) -> Path:
    """A person in a coat with sleeves down to their hands, open over a jumper."""
    im = Image.new("RGB", (500, 960), GREY)
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = COAT_BOX
    d.ellipse((200, y0, 300, 170), fill=HAIR)
    d.rectangle((x0, 170, x1, 700), fill=coat)
    if jumper:
        d.rectangle((225, 170, 275, 500), fill=jumper)
    d.rectangle((x0, 440, x0 + 40, 490), fill=skin)  # the hands, before the coat
    d.rectangle((x1 - 40, 440, x1, 490), fill=skin)
    d.rectangle((190, 700, 310, y1 - 1), fill=TROUSERS)
    d.ellipse(FACE, fill=skin)
    im.save(path)
    return path


def fraction(box: tuple[int, int, int, int], *points: tuple[int, int]) -> list[list[float]]:
    """Places of a drawn figure as fractions of its box."""
    x0, y0, x1, y1 = box
    return [[(x - x0) / (x1 - x0), (y - y0) / (y1 - y0)] for x, y in points]


def boxed(box: tuple[int, int, int, int], x0: int, y0: int, x1: int, y1: int) -> list[list[float]]:
    """A box of a drawn figure as an outline."""
    return fraction(box, (x0, y0), (x1, y0), (x1, y1), (x0, y1))


HANDS = [boxed(COAT_BOX, 150, 438, 192, 492), boxed(COAT_BOX, 308, 438, 350, 492)]


def colours_at(p: PT.Portrait, box: tuple[int, int, int, int], x0: int, y0: int, x1: int, y1: int) -> set[str]:
    """The digits of a portrait in a box of the drawn figure, whose own box is `box`."""
    [[left, top], [right, bottom]] = fraction(box, (x0, y0), (x1, y1))
    rows = p.rows[round(top * p.height) + 1 : round(bottom * p.height) - 1]
    return {c for r in rows for c in r[round(left * p.width) + 1 : round(right * p.width) - 1]}


def imported(importer, tree: Path, tmp_path: Path, picture: Path, **more: object) -> PT.Portrait:
    """The portrait of a coated() picture, its skin and its face outlined."""
    hints = {"skin": HANDS, "face_outline": boxed(COAT_BOX, 226, 64, 274, 131), **more}
    code, said = importer(picture, "--hints", str(write(tmp_path / "hints.json", hints)))
    assert code == 0, said
    return PT.read(portrait_file(tree))


def test_a_tan_coat(importer, tree, tmp_path):
    """Scenario "A tan coat": the hands in skin tones, the coat in its own tan, in no colour the face has."""
    p = imported(importer, tree, tmp_path, coated(tmp_path / "zoya.png", TAN))
    coat = colours_at(p, COAT_BOX, 150, 200, 350, 420) | colours_at(p, COAT_BOX, 150, 510, 350, 690)
    assert all(max(abs(a - b) for a, b in zip(c, TAN, strict=True)) < 25 for c in rgb_of(p, coat))  # noqa: PLR2004  near its tan
    hands = colours_at(p, COAT_BOX, 152, 442, 188, 488)
    assert not coat & (hands | colours_at(p, COAT_BOX, 235, 75, 265, 120))


def test_red_beside_brown(importer, tree, tmp_path):
    """Scenario "Red beside brown": the jumper's pixels are red and the coat's brown, though as light."""
    p = imported(importer, tree, tmp_path, coated(tmp_path / "zoya.png", BROWN, RED))
    jumper = rgb_of(p, colours_at(p, COAT_BOX, 225, 180, 275, 490))
    coat = rgb_of(p, colours_at(p, COAT_BOX, 150, 180, 220, 420) | colours_at(p, COAT_BOX, 150, 510, 350, 690))
    assert all(r > 2.2 * g for r, g, _ in jumper)
    assert all(g < r < 2 * g for r, g, _ in coat)


def test_a_white_sleeve(importer, tree, tmp_path):
    """Scenario "A white sleeve": white cloth with a faint warm tint, and its shade, are whites and greys."""
    picture = coated(tmp_path / "zoya.png", (250, 243, 238))
    with Image.open(picture) as im:
        ImageDraw.Draw(im).rectangle((150, 200, 180, 420), fill=(224, 205, 196))
        im.save(picture)
    p = imported(importer, tree, tmp_path, picture)
    white = rgb_of(p, colours_at(p, COAT_BOX, 150, 180, 350, 420) | colours_at(p, COAT_BOX, 150, 510, 350, 690))
    assert all(max(c) - min(c) < 10 for c in white)  # noqa: PLR2004  no tint to see


def test_a_dark_skin(importer, tree, tmp_path):
    """Scenario "A dark skin": with `own_skin` the face and the hands are of its brown; without it the face is far lighter."""
    dark = (120, 72, 50)
    picture = coated(tmp_path / "zoya.png", BLUE, skin=dark)

    def lights(**more: object) -> tuple[float, float]:
        p = imported(importer, tree, tmp_path, picture, **more)
        places = ((235, 80, 265, 120), (152, 442, 188, 488))
        return tuple(np.mean([sum(c) for c in rgb_of(p, colours_at(p, COAT_BOX, *at))]) for at in places)

    face, hands = lights(own_skin=True)
    assert abs(face - sum(dark)) < 120 and abs(hands - sum(dark)) < 120  # noqa: PLR2004  40 a channel
    assert lights()[0] > face + 150  # noqa: PLR2004  a fair skin's


def test_a_dark_face_in_shade(importer, tree, tmp_path):
    """Scenario "A dark face in shade": the shade on it is a little darker and no redder: not a wound."""
    lit, shade = (120, 72, 50), (72, 40, 27)
    picture = coated(tmp_path / "zoya.png", BLUE, skin=lit)
    with Image.open(picture) as im:
        a = np.asarray(im).copy()
    left = a[:140, :250]
    left[(left == np.array(lit)).all(-1)] = shade
    Image.fromarray(a).save(picture)
    p = imported(importer, tree, tmp_path, picture, own_skin=True)
    dark, light = (
        PM.to_lab(np.array(rgb_of(p, colours_at(p, COAT_BOX, x, 80, x + 18, 125)), float)).mean(0) for x in (228, 254)
    )
    assert 0 < light[0] - dark[0] < 0.12  # noqa: PLR2004  it was 0.15 in the picture
    assert np.hypot(*dark[1:]) < np.hypot(*light[1:]) + 0.01


def dark_haired(path: Path, sheen: tuple[int, int, int] | None) -> Path:
    """figure() with black hair and maybe a band of `sheen` across it."""
    with Image.open(figure(path)) as im:
        a = np.asarray(im).copy()
        a[(a == np.array(HAIR)).all(-1)] = (0, 0, 0)
        if sheen:
            band = np.zeros(a.shape[:2], bool)
            band[48:58, 225:275] = True
            a[band & (a == 0).all(-1)] = sheen
        Image.fromarray(a).save(path)
    return path


@pytest.mark.parametrize(
    ("sheen", "hinted", "apart"), [((9, 8, 8), True, True), ((9, 8, 8), False, False), (None, True, False)]
)
def test_dark_hair(importer, tree, tmp_path, sheen, hinted, apart):
    """Scenarios "Black hair with a sheen" and "Black hair with none": `dark_hair` brings out what is there, only."""
    hints = {"face": HINTS["face"], "face_outline": OUTLINE, "skin": []}
    if hinted:
        hints["dark_hair"] = [[[0, 0], [1, 0], [1, 0.16], [0, 0.16]]]
    picture = dark_haired(tmp_path / "zoya.png", sheen)
    code, said = importer(picture, "--hints", str(write(tmp_path / "hints.json", hints)))
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    band, rest = lightness(p, pixel(p, 250, 53) + pixel(p, 250, 36))
    assert (band > rest + 0.06) == apart  # noqa: PLR2004  seen at a glance


def test_less_sheen():
    """Scenario "Less sheen": half the `sheen` brings the band out half as much, and 0 not at all."""
    lab = np.zeros((60, 60, 3))
    lab[..., 0] = 0.06
    lab[20:40, 15:45, 0] = 0.18
    fig, hair = PM.Figure(lab, np.ones((60, 60))), {"dark_hair": [[[0, 0], [1, 0], [1, 1], [0, 1]]]}
    whole, half, none = (PM.combed(fig, hair | {"sheen": s}).lab[30, 30, 0] - 0.18 for s in (1, 0.5, 0))
    assert whole > 0.1 and half == pytest.approx(whole / 2) and none == pytest.approx(0)  # noqa: PLR2004  seen


def test_a_sheen_that_isnt_one():
    """The `sheen` is a share: 0 to 1."""
    with pytest.raises(PM.PictureError, match="sheen"):
        PM.check_hints({"sheen": 2})


def test_shaded_cloth():
    """Scenario "A red at its brightest": its faint folds come out, a white edge stays, and even cloth stays even."""
    lab = np.tile([0.63, 0.22, 0.13], (80, 80, 1))
    lab[:, 50:, 0], lab[:, 76:, 0] = 0.6, 0.9
    hints = {"shade": [[[0, 0], [1, 0], [1, 1], [0, 1]]]}
    light = PM.plain(PM.Figure(lab, np.ones((80, 80))), hints).lab[40, :, 0]
    assert light[10] - light[65] > 0.1 and light[78] == pytest.approx(0.9)  # noqa: PLR2004  it was 0.03
    lab[..., 0] = 0.63
    assert np.ptp(PM.plain(PM.Figure(lab, np.ones((80, 80))), hints).lab[..., 0]) < 0.01  # noqa: PLR2004


def test_lit_skin():
    """Scenario "Skin lit white": white in the outline of `skin` is skin's colour with `lit_skin`, and a cuff without."""
    lab = np.tile([0.85, 0.03, 0.03], (60, 60, 1))
    lab[20:40, 20:40] = [0.99, 0, 0]
    fig, hints = PM.Figure(lab, np.ones((60, 60))), {"skin": [[[0, 0], [1, 0], [1, 1], [0, 1]]]}
    lit, cuff = (PM.look(fig, hints | {"lit_skin": on}, None)[0][30, 30] for on in (True, False))
    assert np.hypot(*lit[1:]) > 0.03 and np.hypot(*cuff[1:]) < 0.01  # noqa: PLR2004  a skin's chroma, and none


def test_the_faces_light():
    """Scenario "A face paler than the body": a dim face is lifted less with a lower `face_light`, a lit one never."""
    whole = [[0, 0], [1, 0], [1, 1], [0, 1]]

    def seen(light: float, **more: float) -> float:
        fig = PM.Figure(np.tile([light, 0.04, 0.045], (60, 60, 1)), np.ones((60, 60)))
        return PM.look(fig, {"skin": [], "face_outline": whole} | more, None)[0][30, 30, 0]

    assert seen(0.63) > seen(0.63, face_light=0.72) > seen(0.63, face_light=0.6)
    assert seen(0.85) == pytest.approx(seen(0.85, face_light=0.72))


def test_a_lit_skin_that_isnt_one():
    """`lit_skin` is true or false."""
    with pytest.raises(PM.PictureError, match="lit_skin"):
        PM.check_hints({"lit_skin": 1})


def test_an_outline_that_isnt_one(importer, tree, tmp_path):
    """Scenario "An outline that isn't one": a `skin` outline of two points: it names `skin` and writes nothing."""
    hints = write(tmp_path / "hints.json", {"skin": [[[0, 0], [1, 1]]]})
    code, said = importer(figure(tmp_path / "zoya.png"), "--hints", str(hints))
    assert code != 0 and "skin" in said and not portrait_file(tree).exists()


def flat(*boxes: tuple[tuple[int, int, int, int], tuple[int, int, int]]) -> PM.Figure:
    """A figure 100 pixels a side that fills its box, of flat boxes of colour (left, top, right, bottom)."""
    rgb = np.zeros((100, 100, 3))
    for (x0, y0, x1, y1), colour in boxes:
        rgb[y0:y1, x0:x1] = colour
    return PM.Figure(PM.to_lab(rgb), np.ones((100, 100)))


ALL_OF_IT = [[[0, 0], [1, 0], [1, 1], [0, 1]]]


def test_plain_hair():
    """Scenario "The scalp between the locks": the thin line and the backdrop's grey become hair, the cheek stays."""
    fig = flat(((20, 0, 24, 60), (200, 120, 90)), ((40, 10, 65, 40), (64, 60, 58)), ((70, 60, 100, 100), SKIN))
    lab = PM.plain(fig, {"plain_hair": ALL_OF_IT}).lab
    assert lab[30, 22, 0] < 0.1 and lab[25, 50, 0] < 0.1  # noqa: PLR2004  the hair's black
    assert np.allclose(lab[85, 85], fig.lab[85, 85])
    assert np.allclose(PM.plain(fig, {}).lab, fig.lab)


def test_grey():
    """Scenario "White laces": inside `grey` the colour goes and the light stays; outside nothing changes."""
    fig = flat(((0, 0, 100, 100), (150, 170, 220)))
    lab = PM.plain(fig, {"grey": [[[0, 0.5], [1, 0.5], [1, 1], [0, 1]]]}).lab
    assert np.allclose(lab[80, :, 1:], 0) and np.allclose(lab[..., 0], fig.lab[..., 0])
    assert np.allclose(lab[20], fig.lab[20])


@pytest.mark.parametrize("key", ["plain_hair", "grey"])
def test_an_outline_of_two_points(importer, tree, tmp_path, key):
    """The hints for the hair and the greys are outlines too: one that isn't is named, and nothing is written."""
    hints = write(tmp_path / "hints.json", {key: [[[0, 0], [1, 1]]]})
    code, said = importer(figure(tmp_path / "zoya.png"), "--hints", str(hints))
    assert code != 0 and key in said and not portrait_file(tree).exists()


# =========================================================================== the parts (map-3d-ragdoll)

PALE = (232, 232, 236)  # their top
T_BOX = (100, 30, 800, 930)  # the drawn T-pose's left, top, right and feet


def t_pose(path: Path, *, level: bool = True) -> Path:
    """The person of figure() with their arms out level (or hanging): black hair over the shoulders of a pale top."""
    im = Image.new("RGB", (900, 960), GREY)
    d = ImageDraw.Draw(im)
    d.rectangle((395, 160, 505, 330), fill=PALE)
    d.rectangle((395, 330, 505, 390), fill=SKIN)
    if level:
        d.rectangle((T_BOX[0], 170, 395, 210), fill=SKIN)
        d.rectangle((505, 170, T_BOX[2], 210), fill=SKIN)
    else:
        for x in (355, 505):
            d.rectangle((x, 170, x + 40, 480), fill=SKIN)
    d.rectangle((390, 390, 446, 900), fill=TROUSERS)
    d.rectangle((454, 390, 510, 900), fill=TROUSERS)
    d.rectangle((390, 390, 510, 480), fill=TROUSERS)
    d.rectangle((390, 900, 446, T_BOX[3] - 1), fill=HAIR)
    d.rectangle((454, 900, 510, T_BOX[3] - 1), fill=HAIR)
    d.ellipse((400, T_BOX[1], 500, 170), fill=HAIR)
    for x in (400, 482):  # two locks over the top
        d.rectangle((x, 100, x + 18, 235), fill=HAIR)
    d.ellipse((422, 60, 478, 150), fill=SKIN)
    for x in (438, 462):
        d.ellipse((x - 7, 88, x + 7, 100), fill=(0, 0, 0))
    im.save(path)
    return path


def lightness(p: PT.Portrait, digits: str) -> list[float]:
    """The palette's lightness (OKLab) of each digit."""
    lab = PM.to_lab(np.array([list(bytes.fromhex(p.palette[int(c, 36)][1:])) for c in digits], float))
    return [float(x) for x in lab[:, 0]]


@pytest.fixture
def cut_out(importer, tree, tmp_path) -> PT.Portrait:
    """Zoya imported with the drawn T-pose: her portrait."""
    code, said = importer(figure(tmp_path / "zoya.png", shirt=PALE), "--t-pose", str(t_pose(tmp_path / "t.png")))
    assert code == 0, said
    return PT.read(portrait_file(tree))


def test_a_t_pose(cut_out):
    """Scenario "A T-pose": the ten pieces, in the portrait's palette, each arm's to its own side of the torso's."""
    pieces = cut_out.parts["pieces"]
    assert set(pieces) == set(PT.PIECES)
    assert {int(c, 36) for p in pieces.values() for r in p["rows"] for c in r if c != "."} < set(
        range(len(cut_out.palette))
    )
    left, right = pieces["torso"]["x"], pieces["torso"]["x"] + len(pieces["torso"]["rows"][0])
    for name in ("upper_arm", "lower_arm"):
        arm = pieces[f"left_{name}"]
        assert arm["x"] < left and arm["x"] + len(arm["rows"][0]) < right
        arm = pieces[f"right_{name}"]
        assert arm["x"] > left and arm["x"] + len(arm["rows"][0]) > right
    assert pieces["left_lower_arm"]["x"] < pieces["left_upper_arm"]["x"]


def test_hair_over_the_shoulders(cut_out):
    """Scenario "Hair over the shoulders": the head has the locks, the torso's chest has neither them nor a hole, and
    no arm has any."""
    pieces = cut_out.parts["pieces"]
    dark = 0.3
    head = pieces["head"]["rows"]
    low = "".join(head[-6:]).replace(".", "")
    assert low and max(lightness(cut_out, low)) < dark  # the locks' ends, under the chin
    torso = pieces["torso"]
    chest = [r.strip(".") for r in torso["rows"][: 60 - torso["y"]]]
    assert all(r and "." not in r for r in chest[2:])
    assert min(lightness(cut_out, "".join(chest[2:]))) > dark
    for name in PT.PIECES:
        if name.endswith("arm"):
            assert min(lightness(cut_out, "".join(pieces[name]["rows"]).replace(".", ""))) > dark


def test_no_features_on_the_head_piece(cut_out):
    """ "A face suggested, not drawn", the head piece's: inside the face no pixel is dark where the eyes are."""
    head = cut_out.parts["pieces"]["head"]
    px = 2 * PM.ROWS / (T_BOX[3] - T_BOX[1])
    rows, left, top = head["rows"], head["x"], head["y"]
    spots = [
        (int((x - T_BOX[0]) * px) - left, int((y - T_BOX[1]) * px) - top)
        for x in range(434, 468, 4)
        for y in range(76, 136, 4)
    ]
    face = "".join(rows[row][column] for column, row in spots)
    light = lightness(cut_out, face.replace(".", ""))
    assert "." not in face and min(light) > 0.6  # noqa: PLR2004  the eyes' black is under 0.3


def test_not_a_t_pose(importer, tree, tmp_path):
    """Scenario "Not a T-pose": the arms hang: the command fails naming the piece, and writes nothing."""
    code, said = importer(figure(tmp_path / "zoya.png"), "--t-pose", str(t_pose(tmp_path / "t.png", level=False)))
    assert code != 0 and "arm" in said
    assert not portrait_file(tree).exists()


def test_imported_again_without_the_t_pose(importer, tree, tmp_path, cut_out):
    """Scenario "Imported again without the T-pose": the same picture keeps the parts; one of other colours drops them
    and says so."""
    picture = tmp_path / "zoya.png"
    assert importer(picture)[0] == 0
    assert PT.read(portrait_file(tree)).parts == cut_out.parts
    with Image.open(picture) as im:
        a = np.asarray(im).copy()
    a[(a == np.array(PALE)).all(-1)] = (190, 60, 50)
    Image.fromarray(a).save(picture)
    code, said = importer(picture)
    assert code == 0 and "parts" in said and "--t-pose" in said
    assert PT.read(portrait_file(tree)).parts is None


def test_parts_of_another_size(importer, tree, tmp_path, cut_out):
    """Scenario "Parts of another size": the portrait it has is 96 rows tall, the new one of the same colours 128: its
    parts are dropped, and the command says so."""
    path = portrait_file(tree)
    was = read(path)
    write(path, was | {"height": 96, "rows": was["rows"][-96:]})
    code, said = importer(tmp_path / "zoya.png")
    assert code == 0 and "height" in said and "--t-pose" in said
    p = PT.read(path)
    assert (p.parts, p.palette, p.height) == (None, cut_out.palette, PM.ROWS)


def test_the_preview_of_a_t_pose(importer, tree, tmp_path):
    """With --t-pose the preview shows the parts and the falls too: a wider sheet than the portrait's alone."""
    picture, out = figure(tmp_path / "zoya.png"), tmp_path / "out.png"
    wide = []
    for more in ([], ["--t-pose", str(t_pose(tmp_path / "t.png"))]):
        assert importer(picture, "--preview", str(out), *more)[0] == 0
        with Image.open(out) as im:
            wide.append(im.width)
    assert wide[1] > 5 * wide[0]
    assert not portrait_file(tree).exists()


@pytest.mark.parametrize(
    "hints",
    [[], {"nose": 1}, {"joints": {"tail": [0, 0]}}, {"stand": {"head": "up"}}, {"outlines": {"head": [[0, 0]]}}, {"neck": [[0, 0]]}],
)
def test_bad_t_pose_hints(importer, tree, tmp_path, hints):
    """The T-pose's hints out of shape: a message, nothing written."""
    path = write(tmp_path / "hints.json", {"t_pose": hints})
    code, said = importer(figure(tmp_path / "zoya.png"), "--hints", str(path))
    assert code != 0 and "hints" in said and not portrait_file(tree).exists()


# =========================================================================== the back (real-backs)

FRONT_RED, BACK_BLUE, GREEN = (130, 24, 26), (30, 50, 150), (40, 160, 60)


def dyed(path: Path, colour: tuple[int, int, int], *, glove: tuple[int, int] | None = None) -> Path:
    """The person of a drawn picture all of one colour, but for a green hand between two columns."""
    with Image.open(path) as im:
        a = np.asarray(im).copy()
    on = (a != np.array(GREY)).any(-1)
    a[on] = colour
    if glove:
        there = on.copy()
        there[:, : glove[0]] = there[:, glove[1] :] = False
        a[there] = GREEN
    Image.fromarray(a).save(path)
    return path


def tail_pose(path: Path) -> Path:
    """t_pose() from behind: the head all hair, and a tail of it down a white shirt."""
    with Image.open(t_pose(path)) as im:
        d = ImageDraw.Draw(im)
        d.rectangle((395, 171, 505, 330), fill=PALE)
        d.ellipse((400, T_BOX[1], 500, 170), fill=HAIR)
        d.rectangle((438, 150, 462, 290), fill=HAIR)
        im.save(path)
    return path


def test_front_and_back(importer, tree, tmp_path):
    """Scenario "Front and back": red parts, a blue back though the portrait has no blue, each piece on its front."""
    picture = dyed(figure(tmp_path / "zoya.png"), FRONT_RED)
    front = dyed(t_pose(tmp_path / "t.png"), FRONT_RED)
    back = dyed(t_pose(tmp_path / "b.png"), BACK_BLUE)
    args = ("--t-pose", str(front), "--t-pose-back", str(back))
    code, said = importer(picture, *args)
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    assert len(p.palette) <= PT.OWN_COLOURS
    for name in PT.PIECES:
        one, other = p.parts["pieces"][name], p.parts["back"]["pieces"][name]
        assert all(r > 1.5 * b for r, _, b in rgb_of(p, set("".join(one["rows"])) - {"."})), name
        assert all(b > 1.5 * r for r, _, b in rgb_of(p, set("".join(other["rows"])) - {"."})), name
        assert max(abs(one[k] - other[k]) for k in ("x", "y")) <= PP.REACH
    assert "hair" not in p.parts["back"]
    # and again, the same file
    first = portrait_file(tree).read_bytes()
    assert importer(picture, *args)[0] == 0 and portrait_file(tree).read_bytes() == first


def hues(p: PT.Portrait, rows: Iterable[str]) -> float:
    """The middle hue of those rows, in degrees."""
    lab = PM.to_lab(np.array(rgb_of(p, "".join(rows).replace(".", "")), float))
    return float(np.degrees(np.arctan2(np.median(lab[:, PM.B]), np.median(lab[:, PM.A]))))


def test_the_same_skin(importer, tree, tmp_path):
    """Scenario "The same skin": the arms behind have the front's hue, in a further layer too, whatever skin is at the
    head's place there (a yellower neck)."""
    whole = [[[0, 0], [1, 0], [1, 1], [0, 1]]]
    face = fraction(T_BOX, (426, 60), (474, 60), (474, 130), (426, 130))
    chest = [[[0.4, 0.15], [0.6, 0.15], [0.6, 0.35], [0.4, 0.35]]]
    under = {"name": "top", "cloth": [], "t_pose": {"cloth": [], "back": {"cloth": []}}}
    hints = {
        "t_pose": {"skin": whole, "face_outline": face, "back": {"skin": whole}},
        "layers": [{"name": "shirt", "covers": chest, "t_pose": {"covers": chest}}, under],
    }
    picture, front, back = figure(tmp_path / "zoya.png"), t_pose(tmp_path / "t.png"), t_pose(tmp_path / "b.png")
    for path in (front, back):
        with Image.open(path) as im:
            a = np.asarray(im).copy()
        skin = (a == np.array(SKIN)).all(-1)
        a[skin] = (240, 190, 178)
        if path == back:
            skin[160:] = False
            a[skin] = (232, 196, 140)
        Image.fromarray(a).save(path)
    seen = PP.mosaic_of(PM.open_picture(front), hints["t_pose"])
    behind = PP.behind(PM.open_picture(back), hints["t_pose"]["back"], seen)
    for m in (seen.mosaic, behind):  # before the palette, which may bring two near hues together
        arm = m.v[m.on & (m.v[..., PM.LIGHTNESS] > 0.75)]  # noqa: PLR2004  the lit skin
        hue = np.degrees(np.arctan2(np.median(arm[:, PM.B]), np.median(arm[:, PM.A])))
        assert abs(hue - np.degrees(seen.hue)) < 3  # noqa: PLR2004  not to be seen
    paths = [str(p) for p in (picture, front, back)]
    path = write(tmp_path / "hints.json", hints)
    code, said = importer(
        picture, "--t-pose", paths[1], "--t-pose-back", paths[2], "--hints", str(path), "--layer", *paths
    )
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    ahead = hues(p, p.parts["pieces"]["left_lower_arm"]["rows"])
    inner = p.parts["layers"][1]["back"]["left_lower_arm"]
    for rows in (p.parts["back"]["pieces"]["left_lower_arm"]["rows"], inner):
        assert abs(hues(p, rows) - ahead) < 3  # noqa: PLR2004  not to be seen


def test_mirrored(importer, tree, tmp_path):
    """Scenario "Mirrored": a green glove on the right hand, at the picture's left from the front and right from behind."""
    front = dyed(t_pose(tmp_path / "t.png"), FRONT_RED, glove=(0, 160))
    back = dyed(t_pose(tmp_path / "b.png"), BACK_BLUE, glove=(740, 900))
    picture = dyed(figure(tmp_path / "zoya.png"), FRONT_RED)
    code, said = importer(picture, "--t-pose", str(front), "--t-pose-back", str(back))
    assert code == 0, said
    p = PT.read(portrait_file(tree))

    def gloved(pieces: dict) -> list[str]:
        green = {
            PT.DIGITS[i] for i, (r, g, b) in enumerate(rgb_of(p, PT.DIGITS[: len(p.palette)])) if g > 1.5 * max(r, b)
        }
        return [n for n, piece in pieces.items() if green & set("".join(piece["rows"]))]

    assert gloved(p.parts["pieces"]) == gloved(p.parts["back"]["pieces"]) == ["left_lower_arm"]


TAIL = [[0.47, 0.14], [0.53, 0.14], [0.53, 0.34], [0.47, 0.34]]


def test_a_ponytail(importer, tree, tmp_path):
    """Scenario "A ponytail": `hair` is black, and the torso behind it white with no hole."""
    hints = write(tmp_path / "hints.json", {"t_pose": {"back": {"hair": TAIL}}})
    front, back = t_pose(tmp_path / "t.png"), tail_pose(tmp_path / "b.png")
    picture = figure(tmp_path / "zoya.png", shirt=PALE)
    code, said = importer(picture, "--t-pose", str(front), "--t-pose-back", str(back), "--hints", str(hints))
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    behind = p.parts["back"]
    hair, torso = behind["hair"], behind["pieces"]["torso"]
    dark = 0.5  # its edge is blended with the shirt
    assert max(lightness(p, "".join(hair["rows"]).replace(".", ""))) < dark
    assert len(hair["rows"]) > 30  # noqa: PLR2004  down to the tail's end
    shirt = [r.strip(".") for r in torso["rows"][12:46]]
    assert all("." not in r for r in shirt) and min(lightness(p, "".join(shirt))) > 0.6  # noqa: PLR2004  white
    assert p.source["t_pose"]["back"] == {"hair": TAIL}


def test_another_pose(importer, tree, tmp_path):
    """Scenario "Another pose": the arms hang in the picture from behind: it names an arm's piece, writes nothing."""
    front, back = t_pose(tmp_path / "t.png"), t_pose(tmp_path / "b.png", level=False)
    code, said = importer(figure(tmp_path / "zoya.png"), "--t-pose", str(front), "--t-pose-back", str(back))
    assert code != 0 and "arm" in said and "behind" in said and not portrait_file(tree).exists()


def test_a_back_with_no_front(importer, tree, tmp_path):
    """Scenario "A back with no front": it says it needs --t-pose, and writes nothing."""
    code, said = importer(figure(tmp_path / "zoya.png"), "--t-pose-back", str(t_pose(tmp_path / "b.png")))
    assert code != 0 and "--t-pose," in said and not portrait_file(tree).exists()


def test_imported_again_without_the_back(importer, tree, tmp_path):
    """Scenario "Imported again without the back": with --t-pose alone its parts have none, and the command says so."""
    picture, front = figure(tmp_path / "zoya.png"), t_pose(tmp_path / "t.png")
    assert importer(picture, "--t-pose", str(front), "--t-pose-back", str(t_pose(tmp_path / "b.png")))[0] == 0
    assert "back" in PT.read(portrait_file(tree)).parts
    code, said = importer(picture, "--t-pose", str(front))
    assert code == 0 and "no back" in said
    assert "back" not in PT.read(portrait_file(tree)).parts


@pytest.mark.parametrize(
    "hints",
    [
        [],
        {"face": [0, 0, 1, 1]},
        {"hair": [[0, 0], [1, 1]]},
        {"own_skin": True},
        {"hair": [[0, 0.8], [0.1, 0.8], [0, 0.9]]},
    ],
)
def test_bad_hints_for_the_back(importer, tree, tmp_path, hints):
    """The back's hints out of shape, or an outline that holds no hair: a message, nothing written."""
    path = write(tmp_path / "hints.json", {"t_pose": {"back": hints}})
    pose = str(t_pose(tmp_path / "t.png"))
    code, said = importer(figure(tmp_path / "zoya.png"), "--t-pose", pose, "--t-pose-back", pose, "--hints", str(path))
    assert code != 0 and ("hints" in said or "hair" in said) and not portrait_file(tree).exists()


# =========================================================================== garments (fighter-garments)

BLUE, INSIDE = (40, 70, 200), (150, 96, 60)  # a skirt; a coat's lining
SKIRT = [(395, 390), (505, 390), (560, 660), (340, 660)]
HEM = (670 - T_BOX[1]) / (T_BOX[3] - T_BOX[1])


def skirt_pose(path: Path) -> Path:
    """t_pose() with bare legs, in a blue skirt with a patch of the lining's brown."""
    with Image.open(t_pose(path)) as im:
        d = ImageDraw.Draw(im)
        d.rectangle((390, 390, 510, 900), fill=GREY)
        d.rectangle((390, 390, 440, 900), fill=SKIN)
        d.rectangle((460, 390, 510, 900), fill=SKIN)
        d.polygon(SKIRT, fill=BLUE)
        d.rectangle((430, 560, 470, 650), fill=INSIDE)
        im.save(path)
    return path


def t_fractions(*points: tuple[int, int]) -> list[list[float]]:
    """Places of the drawn T-pose as fractions of its box."""
    return [[min(1, max(0, v)) for v in p] for p in fraction(T_BOX, *points)]


@pytest.fixture
def wear(importer, tree, tmp_path):
    """Import the figure in a skirt with those garments (their hem, unless told not): (exit code, what it said)."""

    def run(*garments: dict, hem: bool = True, more: tuple[str, ...] = ()) -> tuple[int, str]:
        picture = figure(tmp_path / "zoya.png", shirt=BLUE)
        with Image.open(picture) as im:
            ImageDraw.Draw(im).rectangle((190, 300, 310, 420), fill=INSIDE)
            im.save(picture)
        hints = {"t_pose": {"garments": list(garments)} | ({"hem": HEM} if hem else {})}
        path = write(tmp_path / "hints.json", hints)
        return importer(picture, "--t-pose", str(skirt_pose(tmp_path / "t.png")), "--hints", str(path), *more)

    return run


CLOSED = {"outline": t_fractions(*SKIRT), "follow": "both", "closed": True}
FILLED = {"outline": t_fractions(*SKIRT), "follow": "both", "behind": True}
FILLED |= {"fill": [v for p in t_fractions((435, 565), (465, 640)) for v in p]}


def commonest(rows: Iterable[str]) -> str:
    """The digit most of those rows' pixels have."""
    return Counter("".join(rows).replace(".", "")).most_common(1)[0][0]


def test_a_skirt(wear, tree):
    """Scenario "A skirt": one closed garment, blue; both thighs from the hip in the legs' colours, with no blue."""
    code, said = wear(CLOSED)
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    [garment] = p.parts["garments"]
    assert (garment["follow"], garment["closed"], "behind" in garment) == ("both", True, False)
    [(r, g, b)] = rgb_of(p, commonest(garment["rows"]))
    assert b > 1.5 * max(r, g)
    px = 2 * PM.ROWS / (T_BOX[3] - T_BOX[1])
    for side in PT.SIDES:
        leg = p.parts["pieces"][f"{side}_upper_leg"]
        assert leg["y"] <= p.parts["joints"][f"{side}_hip"][1]
        assert leg["y"] + len(leg["rows"]) >= p.parts["joints"][f"{side}_knee"][1]
        assert all(abs(len(r.strip(".")) - 50 * px) < 4 for r in leg["rows"])  # noqa: PLR2004  as wide as the leg all along
        for name in ("upper_leg", "lower_leg"):
            digits = {c for r in p.parts["pieces"][f"{side}_{name}"]["rows"][:40] for c in r} - {"."}
            assert all(c[0] > c[2] for c in rgb_of(p, digits))


def test_a_lining(wear, tree):
    """Scenario "A lining": the whole outline in its `fill` box's commonest colour, its bottom in a darker one."""
    code, said = wear(FILLED, CLOSED)
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    lining, _ = p.parts["garments"]
    assert lining["behind"] is True and "closed" not in lining
    top, bottom = set("".join(lining["rows"][:-10])) - {"."}, set(lining["rows"][-1]) - {"."}
    assert len(top) == len(bottom) == 1
    [(r, g, b)] = rgb_of(p, top)
    assert r > g > b and abs(r - INSIDE[0]) < 30  # noqa: PLR2004  near its brown
    assert lightness(p, "".join(bottom)) < lightness(p, "".join(top))
    assert all("." not in r.strip(".") for r in lining["rows"])


@pytest.mark.parametrize(
    ("garment", "named"),
    [
        ({"outline": t_fractions((110, 600), (200, 600), (200, 800))}, "garment 2"),
        ({"outline": t_fractions((110, 600), (200, 600))}, "garment 2"),
        ({"follow": "arm"}, "garment 2"),
        ({"follow": "left"}, "garment 2"),
        ({"length": 2}, "garment 2"),
        ({"fill": [0.1, 0.9, 0.2, 0.95]}, "garment 2"),
    ],
)
def test_a_garment_that_isnt_there(wear, tree, garment, named):
    """An outline (or a `fill` box) that holds nothing of the figure, or a hint out of shape: it names the garment."""
    code, said = wear(CLOSED, CLOSED | garment)
    assert code != 0 and named in said and not portrait_file(tree).exists()


@pytest.mark.parametrize("hem", [540, 800], ids=["over the knee", "over the shin"])
def test_a_shorter_and_a_longer_skirt(importer, tree, tmp_path, hem):
    """A hem over the knee leaves the shins as they are; one down the shin has the whole thigh made up, and the shin."""
    picture, pose = figure(tmp_path / "zoya.png", shirt=BLUE), skirt_pose(tmp_path / "t.png")
    shape = [(395, 390), (505, 390), (515, hem), (385, hem)]
    with Image.open(pose) as im:
        d = ImageDraw.Draw(im)
        d.rectangle((330, 391, 389, 670), fill=GREY)
        d.rectangle((511, 391, 570, 670), fill=GREY)
        d.rectangle((390, 391, 440, 700), fill=SKIN)
        d.rectangle((460, 391, 510, 700), fill=SKIN)
        d.rectangle((441, 391, 459, 700), fill=GREY)
        d.polygon(shape, fill=BLUE)
        im.save(pose)
    hints = {"garments": [CLOSED | {"outline": t_fractions(*shape)}], "hem": (hem + 8 - T_BOX[1]) / 900}
    path = write(tmp_path / "hints.json", {"t_pose": hints})
    code, said = importer(picture, "--t-pose", str(pose), "--hints", str(path))
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    for side in PT.SIDES:
        upper, lower = (p.parts["pieces"][f"{side}_{limb}_leg"] for limb in ("upper", "lower"))
        assert upper["y"] <= p.parts["joints"][f"{side}_hip"][1]
        assert lower["y"] <= p.parts["joints"][f"{side}_knee"][1] <= upper["y"] + len(upper["rows"])
        digits = {c for r in [*upper["rows"], *lower["rows"][:60]] for c in r} - {"."}
        assert all(c[0] > c[2] for c in rgb_of(p, digits))


def test_a_skirt_from_behind(wear, tree, tmp_path):
    """The back of a skirt has the front's own shape in its own colours, its thighs made up; the preview shows it too."""
    pose = skirt_pose(tmp_path / "b.png")
    with Image.open(pose) as im:
        ImageDraw.Draw(im).polygon(SKIRT, fill=GREEN)
        im.save(pose)
    out = tmp_path / "out.png"
    assert wear(CLOSED, more=("--t-pose-back", str(pose), "--preview", str(out)))[0] == 0
    assert not portrait_file(tree).exists()
    code, said = wear(CLOSED, more=("--t-pose-back", str(pose)))
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    [front], [back] = p.parts["garments"], p.parts["back"]["garments"]
    assert (front["x"], front["y"], set(back)) == (back["x"], back["y"], {"x", "y", "rows"})
    assert [[c == "." for c in r] for r in front["rows"]] == [[c == "." for c in r] for r in back["rows"]]
    [(r, g, b)] = rgb_of(p, commonest(back["rows"]))
    assert g > 1.5 * max(r, b)
    for side in PT.SIDES:
        leg = p.parts["back"]["pieces"][f"{side}_upper_leg"]
        assert leg["y"] <= p.parts["joints"][f"{side}_hip"][1]
        assert all(c[0] > c[2] and c[0] > c[1] for c in rgb_of(p, set("".join(leg["rows"])) - {"."}))
    with Image.open(out) as im:
        assert im.height > 2 * PM.ROWS * PM.SCALE


def test_no_hem(wear, tree):
    """Scenario "No hem": a garment and no `hem`: the command fails naming `hem`, and writes nothing."""
    code, said = wear(CLOSED, hem=False)
    assert code != 0 and "hem" in said and not portrait_file(tree).exists()


def test_no_leg_under_the_hem(importer, tree, tmp_path):
    """A `hem` at the feet: nothing to make the thighs up from: it names `hem`, and writes nothing."""
    path = write(tmp_path / "hints.json", {"t_pose": {"garments": [CLOSED], "hem": 1}})
    picture = figure(tmp_path / "zoya.png", shirt=BLUE)
    code, said = importer(picture, "--t-pose", str(skirt_pose(tmp_path / "t.png")), "--hints", str(path))
    assert code != 0 and "hem" in said and not portrait_file(tree).exists()


def test_the_preview_of_garments(wear, tree, tmp_path):
    """The preview shows the garments, by themselves and in the falls: more blue than the portrait has; nothing written."""
    out = tmp_path / "out.png"
    assert wear(FILLED, CLOSED, more=("--preview", str(out)))[0] == 0
    with Image.open(out) as im:
        a = np.asarray(im.convert("RGB")).astype(int)
    blue = (a[..., 2] > 1.5 * a[..., 0]).any(0)  # by column
    assert blue[-a.shape[1] // 3 :].any() and not portrait_file(tree).exists()


# =========================================================================== layers (torn-clothes)

TIGHTS, SUIT, SHOES = (62, 64, 74), (240, 240, 244), (18, 14, 14)
ANKLES = 860  # where the shoes start, in the drawn pictures
FIGURE_BOX = (*drawn_across()[:1], TOP, drawn_across()[1], FEET)


def dressed(d: ImageDraw.ImageDraw, legs: tuple, layer: int) -> None:
    """The legs of a drawn figure in tights and shoes (layer 1), in tights to the ankles (2), bare (3)."""
    for x0, x1 in legs:
        d.rectangle((x0, 390, x1, FEET - 1), fill=SKIN if layer == 3 else TIGHTS)  # noqa: PLR2004  the innermost
        if layer < 3:  # noqa: PLR2004
            d.rectangle((x0, ANKLES, x1, FEET - 1), fill=SHOES if layer == 1 else SKIN)


def dressed_figure(path: Path, layer: int) -> Path:
    """figure() in a blue dress over grey tights over a white swimsuit, with the first `layer` - 1 of them off."""
    with Image.open(figure(path, shirt=SUIT)) as im:
        d = ImageDraw.Draw(im)
        d.rectangle((190, 390, 310, FEET), fill=GREY)
        dressed(d, ((190, 246), (254, 310)), layer)
        d.rectangle((190, 390, 310, 450), fill=SUIT if layer > 1 else BLUE)
        if layer == 1:
            d.rectangle((190, 160, 310, 600), fill=BLUE)
            d.ellipse(FACE, fill=SKIN)
        im.save(path)
    return path


def dressed_pose(path: Path, layer: int, *, level: bool = True) -> Path:
    """t_pose() in the same clothes."""
    with Image.open(t_pose(path, level=level)) as im:
        d = ImageDraw.Draw(im)
        d.rectangle((390, 330, 510, FEET), fill=GREY)
        dressed(d, ((390, 446), (454, 510)), layer)
        d.rectangle((395, 171, 505, 430), fill=SUIT)
        if layer == 1:
            d.rectangle((395, 171, 505, 400), fill=BLUE)
            d.polygon(SKIRT, fill=BLUE)
        im.save(path)
    return path


LAYER_POSE = {  # figure()'s joints, in the picture
    "neck": (250, 160),
    "pelvis": (250, 430),
    **{f"{s}_{j}": at for s, j, at in (("left", "shoulder", (195, 185)), ("right", "shoulder", (320, 185)))},
    **{"left_elbow": (95, 300), "left_wrist": (190, 395), "right_elbow": (326, 330), "right_wrist": (326, 470)},
    **{f"left_{j}": (218, y) for j, y in (("hip", 440), ("knee", 650), ("ankle", 860))},
    **{f"right_{j}": (282, y) for j, y in (("hip", 440), ("knee", 650), ("ankle", 860))},
}


def layer_hints() -> dict:
    """The hints of the drawn layers."""
    dress = [t_fractions((395, 171), (505, 171), (505, 400), (395, 400)), CLOSED["outline"]]
    legs = t_fractions((385, 400), (515, 400), (515, FEET), (385, FEET))
    return {
        "t_pose": {"garments": [CLOSED], "hem": HEM},
        "layers": [
            {"name": "dress", "covers": [boxed(FIGURE_BOX, 190, 160, 310, 600)], "t_pose": {"covers": dress}},
            {"name": "tights", "covers": [boxed(FIGURE_BOX, 190, 450, 310, FEET)], "t_pose": {"covers": [legs]}},
            {"name": "swimsuit"},
        ],
        "shoes": {"from": (ANKLES - TOP) / (FEET - TOP), "fit": 1.5},
        "pose": {k: fraction(FIGURE_BOX, at)[0] for k, at in LAYER_POSE.items()},
    }


@pytest.fixture
def layers_in(importer, tmp_path):
    """Import the drawn figure with its layers.

    `bad`: the number of one whose T-pose has its arms down; `spoilt`: what is done to each picture, by its layer.
    """

    def run(
        *more: str,
        bad: int = 0,
        hints: dict | None = None,
        back: bool = True,
        inner: bool = True,
        spoilt: Callable[[Path, int], None] = lambda _path, _n: None,
    ) -> tuple[int, str]:
        sets = []
        for n in (1, 2, 3):
            pose = [dressed_pose(tmp_path / f"{side}{n}.png", n, level=n != bad) for side in ("t", "b")]
            sets.append([str(p) for p in (dressed_figure(tmp_path / f"z{n}.png", n), *pose)])
            for p in sets[-1]:
                spoilt(Path(p), n)
        path = write(tmp_path / "hints.json", hints or layer_hints())
        picture, front, behind = sets[0]
        args = ["--t-pose", front, *(["--t-pose-back", behind] if back else []), "--hints", str(path)]
        layers = [a for s in sets[1:] for a in ("--layer", *s)] if inner else []
        return importer(Path(picture), *args, *layers, *more)

    return run


def blue(p: PT.Portrait, digits: Iterable[str]) -> bool:
    return any(b > 1.5 * r and b > 90 for r, _, b in rgb_of(p, set(digits) - {"."}))  # noqa: PLR2004  not a dark grey


def near(p: PT.Portrait, digits: str, colour: tuple[int, int, int], by: int = 40) -> bool:
    return max(abs(a - b) for a, b in zip(rgb_of(p, [digits])[0], colour, strict=True)) < by


def three_layers(p: PT.Portrait) -> None:
    """The first's torso blue, the others without any; grey thighs under the dress; one palette."""
    layers = p.parts["layers"]
    assert [layer["name"] for layer in layers] == ["dress", "tights", "swimsuit"]
    assert len(p.palette) <= PT.MAX_COLOURS
    assert blue(p, commonest(p.parts["pieces"]["torso"]["rows"])) and blue(p, "".join(p.rows))
    for layer in layers[1:]:
        for side in ("pieces", "back"):
            assert not blue(p, "".join("".join(rows) for rows in layer[side].values()))
        assert not blue(p, "".join(layer["rows"]))
    for side in (p.parts["pieces"], p.parts["back"]["pieces"]):
        for leg in PT.SIDES:
            assert near(p, commonest(side[f"{leg}_upper_leg"]["rows"])[0], TIGHTS)
    for side in ("pieces", "back"):
        assert near(p, commonest(layers[1][side]["left_upper_leg"])[0], TIGHTS)
        assert near(p, commonest(layers[2][side]["left_upper_leg"])[0], SKIN, 60)
    assert layers[0]["covers"]["rows"] != layers[1]["covers"]["rows"] and "covers" not in layers[2]
    assert set(p.parts["pose"]) == set(PT.POSE_JOINTS)


def in_shoes(p: PT.Portrait) -> None:
    """The first layer's lower legs end in black and the second's in skin, from the row the hints say."""
    start = p.parts["shoes"]["from"]
    assert abs(start - (ANKLES - TOP) / (FEET - TOP) * PP.TALL) <= 1 and p.parts["shoes"]["fit"] == 1.5  # noqa: PLR2004
    for leg in ("left_lower_leg", "right_lower_leg"):
        piece = p.parts["pieces"][leg]
        foot = slice(start - piece["y"] + 2, None)
        assert near(p, commonest(piece["rows"][foot])[0], SHOES)
        assert near(p, commonest(p.parts["layers"][1]["pieces"][leg][foot])[0], SKIN, 60)


def test_layers_imported(layers_in, tree):
    """Scenarios "Three layers" and "Shoes", then "Imported again without the layers": it has none, and the command says
    so; and with them again, the same file."""
    code, said = layers_in()
    assert code == 0, said
    three_layers(PT.read(portrait_file(tree)))
    in_shoes(PT.read(portrait_file(tree)))
    first = portrait_file(tree).read_bytes()
    code, said = layers_in(inner=False)
    assert code == 0 and "no layers" in said
    assert "layers" not in PT.read(portrait_file(tree)).parts
    assert layers_in()[0] == 0 and portrait_file(tree).read_bytes() == first


def shod(path: Path, layer: int) -> None:
    """The second layer's pictures with the first's shoes still on."""
    if layer == 2:  # noqa: PLR2004  the tights
        x = 190 if path.name.startswith("z") else 390
        with Image.open(path) as im:
            for x0 in (x, x + 64):
                ImageDraw.Draw(im).rectangle((x0, ANKLES, x0 + 56, FEET - 1), fill=SHOES)
            im.save(path)


def shod_hints(behind: list | None = None) -> dict:
    """layer_hints() with the outlines of the second layer's shoes; `behind`: another outline for the back."""
    hints = layer_hints()
    tights = hints["layers"][1]
    tights["shoes"] = [boxed(FIGURE_BOX, 185, ANKLES, 315, FEET)]
    tights["t_pose"]["shoes"] = [t_fractions((385, ANKLES), (515, ANKLES), (515, FEET), (385, FEET))]
    if behind:
        tights["t_pose"]["back"] = {"shoes": [behind]}
    return hints


def test_shoes_kept_on(layers_in, tree):
    """Scenario "Shoes kept on": with their outlines the second layer is barefoot, in the portrait too."""
    code, said = layers_in(spoilt=shod, hints=shod_hints())
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    three_layers(p)
    in_shoes(p)
    assert near(p, commonest(p.parts["layers"][1]["rows"][-5:])[0], SKIN, 60)


def test_shoes_kept_on_behind(layers_in, tree):
    """The back's own outline: one round the left foot alone leaves the shoe on the right one."""
    left = t_fractions((385, ANKLES), (449, ANKLES), (449, FEET), (385, FEET))
    assert layers_in(spoilt=shod, hints=shod_hints(left))[0] == 0
    p = PT.read(portrait_file(tree))
    back = p.parts["layers"][1]["back"]
    foot = slice(p.parts["shoes"]["from"] - p.parts["pieces"]["left_lower_leg"]["y"] + 2, None)
    assert near(p, commonest(back["left_lower_leg"][foot])[0], SKIN, 60)
    assert near(p, commonest(back["right_lower_leg"][foot])[0], SHOES)


def necked() -> tuple[dict[str, np.ndarray], np.ndarray, np.ndarray]:
    """A small T-pose's masks, colours (0 hair, 1 skin, 2 cloth) and face: a neck 6 wide, a lock at each side of it."""
    masks = {n: np.zeros((60, 60), bool) for n in PT.PIECES}
    own, face = np.full((60, 60), 2), np.zeros((60, 60), bool)
    masks["head"][2:20, 20:40] = True
    masks["torso"][20:50, 20:40] = True
    masks["left_upper_arm"][28:34, 5:20] = masks["right_upper_arm"][28:34, 40:55] = True
    own[2:28, 20:40] = 0
    face[6:20, 25:35] = True
    own[face] = own[20:28, 27:33] = 1
    return masks, own, face


def test_the_neck_between_two_locks():
    """Scenario "Hair beside the neck": over the shoulders the torso is the neck alone; the locks are the head's."""
    masks, own, face = necked()
    PP.cleaned_outlined(masks, own, face)
    assert set(np.flatnonzero(masks["torso"][24])) == set(range(27, 33))
    assert masks["head"][24, 21:26].all() and masks["head"][24, 34:39].all()
    assert masks["torso"][40].sum() == 20  # noqa: PLR2004  the chest is as wide as it was


def test_a_shade_on_the_neck():
    """Scenario "A shade under the chin": of the hair's colour, inside `neck` it is the neck's, and skin's colour."""
    masks, own, face = necked()
    own[22:26, 27:29] = 0
    bare = np.zeros_like(face)
    bare[20:40, 27:33] = True
    own[28:40, 27:33] = 1
    ink = PP.cleaned_outlined(masks, own, face, bare)
    assert set(np.flatnonzero(masks["torso"][24])) == set(range(27, 33))
    assert set(ink[20:40, 27:33].ravel()) == {1}
    assert set(ink[40:50, 20:40].ravel()) == {2}


def test_the_chins_shadow():
    """Scenario "The chin's shadow": inside `neck` the shade right under the face stays; without it, it is filled in."""
    for given in (True, False):
        masks, own, face = necked()
        own[28:40, 27:33] = 1
        own[20:22, 27:33] = 3
        bare = np.zeros_like(face)
        bare[18:40, 27:33] = True
        ink = PP.cleaned_outlined(masks, own, face, bare if given else None)
        assert (ink[20:22, 29:31] == 3).all() == given  # noqa: PLR2004  the shade's colour


def test_a_lock_that_the_collar_hid():
    """Scenario "A braid behind the collar": a layer shows the lock that isn't in the first one's head."""
    masks, own, face = necked()
    on = np.any(list(masks.values()), 0)
    shapes = {**masks, "torso": masks["torso"] | masks["head"]}
    lab = PM.to_lab(np.array([(60, 35, 15), (222, 150, 130), (250, 250, 250)], float))
    head = masks["head"].copy()
    head[20:] = False
    neck = np.zeros_like(face)
    neck[20:40, 27:33] = own[28:40, 27:33] = True
    m = PM.Mosaic(on=on, v=lab[own], face=face, skin=own == 1)
    out = PL._front(m, shapes, face, lab, np.zeros(3, bool), neck, head)["torso"]
    assert (out[24, 21:26] == 0).all() and (out[24, 28:32] == 1).all()


def test_the_sleeve_of_a_raised_arm(monkeypatch):
    """Scenario of that name: over the neck a layer's portrait is the first's, but its own where the garment was."""
    monkeypatch.setattr(PL, "_pose", lambda *_: {"neck": [2, 3]})
    first = SimpleNamespace(rows=["0000", "2200", "2200", "2222"], width=4, height=4)
    own = np.ones((4, 4), int)
    on = np.ones((4, 4), bool)
    on[2, 0] = False
    layer = SimpleNamespace(card=PM.Mosaic(v=own, face=on, skin=on, on=on))
    monkeypatch.setattr(PM, "coloured", lambda m, *_: m.v)
    gone = np.zeros((4, 4), bool)
    gone[1:, :2] = True
    made = SimpleNamespace(portrait=first, corner=(0, 0))
    assert PL._card(made, layer, None, None, {}, gone) == ["0000", "1100", ".100", "1111"]


def test_the_nape():
    """Scenario "Hair beside the neck", from behind: over the shoulders no wider than from the front."""
    front, own, face = necked()
    behind = front["torso"].copy()
    PP.cleaned_outlined(front, own, face)
    nape = PP.naped(behind, front)
    assert np.array_equal(nape[:28], front["torso"][:28]) and np.array_equal(nape[28:], behind[28:])


def test_a_strap_beside_the_hair():
    """What the hair hid of the back is of the skin round it: the strap beside it isn't mirrored there."""
    own, torso, hair = np.ones((40, 40), int), np.ones((40, 40), bool), np.zeros((40, 40), bool)
    own[:, 8] = 2  # the strap
    own[5:30, 14:26] = 0
    hair[5:30, 14:26] = True
    assert set(PP.bared(own, torso & ~hair, hair)[hair]) == {1}


def test_layers_without_the_heels(layers_in, tree):
    """Scenario "Heels off": the layers under the first stand lower or higher in their pictures: the same file."""

    def lower(path: Path, n: int, by: int = 24) -> None:
        with Image.open(path) as im:
            moved = Image.new("RGB", im.size, im.getpixel((0, 0)))
            moved.paste(im, (0, {1: 0, 2: by, 3: -by}[n]))
        moved.save(path)

    assert layers_in()[0] == 0
    level = portrait_file(tree).read_bytes()
    code, said = layers_in(spoilt=lower)
    assert code == 0, said
    assert portrait_file(tree).read_bytes() == level


def test_a_layer_of_the_backdrops_colour(layers_in, tree):
    """Scenario "Stockings of the backdrop's colour": the leg that the innermost layer shows is whole in the second."""

    def lost(path: Path, n: int) -> None:
        if n == 2:  # noqa: PLR2004  the tights
            with Image.open(path) as im:
                ImageDraw.Draw(im).rectangle((0, 700, im.width, 740), fill=im.getpixel((0, 0)))
                im.save(path)

    code, said = layers_in(spoilt=lost)
    assert code == 0, said
    layers = PT.read(portrait_file(tree)).parts["layers"]
    for side in ("pieces", "back"):
        for leg in ("left_lower_leg", "right_lower_leg"):
            over, under = (["".join(layers[n][side][leg])] for n in (1, 2))
            assert not [1 for a, b in zip(over[0], under[0], strict=True) if a == "." != b]


def test_filled_in_its_own_colour():
    """Scenario "Stockings of the backdrop's colour", the colour: what is filled in is the figure's, not the backdrop's."""
    picture = np.full((60, 60, 3), 100, np.uint8)
    whole = np.zeros((60, 60), bool)
    whole[5:55, 20:40] = True
    mask = whole.copy()
    mask[40:48] = False
    picture[mask] = (200, 30, 30)
    assert (PL._painted(picture, mask, whole)[whole] == (200, 30, 30)).all()


def test_two_braids():
    """Hair behind in two patches is all of it; a speck beside them isn't."""
    on = np.zeros((40, 40), bool)
    on[5:35, 8:13] = on[5:33, 27:32] = on[20:22, 20:22] = True
    hair = PP._hair(on, on, np.ones_like(on))
    assert hair[20, 10] and hair[20, 29] and not hair[20:22, 20:22].any()


def test_the_preview_of_layers(layers_in, tree, tmp_path):
    """The preview shows each of them, front and back: a row for each; nothing written."""
    code, said = layers_in("--preview", str(tmp_path / "out.png"))
    assert code == 0, said
    with Image.open(tmp_path / "out.png") as im:
        a = np.asarray(im.convert("RGB")).astype(int)
    assert len(a) > 3 * PM.ROWS * PM.SCALE and not portrait_file(tree).exists()
    third = a[-PM.ROWS * PM.SCALE :]
    assert not (third[..., 2] > 1.5 * third[..., 0]).any()  # the innermost's has no blue


def test_a_layer_in_another_pose(layers_in, tree):
    """Scenario "Another pose": the second's arms hang down: it names layer 2, and writes nothing."""
    code, said = layers_in(bad=2)
    assert code != 0 and "layer 2" in said and not portrait_file(tree).exists()


def test_layers_without_a_back(layers_in, tree):
    """Scenario "Layers without a back": it says it needs --t-pose-back, and writes nothing."""
    code, said = layers_in(back=False)
    assert code != 0 and "--t-pose-back" in said and not portrait_file(tree).exists()


@pytest.mark.parametrize(
    ("change", "named"),
    [
        (lambda h: h["layers"].pop(), "layers"),
        (lambda h: h["layers"][0].pop("covers"), "layer 1"),
        (lambda h: h["layers"][1]["t_pose"].pop("covers"), "layer 2"),
        (lambda h: h["shoes"].pop("from"), "shoes"),
        (lambda h: h["layers"][1].update(shoes=[[[0, 0.9], [1, 0.9], [1, 1]]]), "layer 2 needs shoes"),
        (lambda h: h["layers"][2].update(shoes=[[[0, 0.9], [1, 0.9], [1, 1]]]), "layer 3"),
    ],
)
def test_bad_hints_for_the_layers(layers_in, tree, change, named):
    """Too few layers, one without the outlines of its garment, shoes with no place: named, nothing written."""
    hints = layer_hints()
    change(hints)
    code, said = layers_in(hints=hints)
    assert code != 0 and named in said and not portrait_file(tree).exists()


# =========================================================================== faces (fighter-faces)


def squares(value: str) -> list[str]:
    """A face's grid of one character."""
    return [value * PT.FACE_SIDE] * PT.FACE_SIDE


FLAT = {
    "palette": ["#d8a88c"],
    "rows": squares("0"),
    "parts": squares("s"),
    "closed": squares("."),
    "points": {"left_eye": [20, 26.5], "right_eye": [36, 26.5], "nose": [28, 35], "mouth": [28, 42], "chin": [28, 50]},
}


def test_a_face(portraits_in):
    """Scenario "A face": valid, written a row a line and read back, and not in what the map sends."""
    portraits_in("good", face=FLAT)
    p = PT.load("good")
    assert p.face == FLAT and "face" not in p.wire() and p.face_wire() == FLAT
    Path(portraits_in("again")).write_text(portraiter.file_text(p), encoding="utf-8")
    assert PT.load("again").face == FLAT


@pytest.mark.parametrize(
    ("changes", "named"),
    [
        ({"rows": squares("0")[1:]}, "rows"),
        ({"parts": squares("x")}, "x"),
        ({"rows": squares("1")}, "1"),
        ({"palette": ["#000000"] * 33}, "32"),
        ({"points": {"nose": [1, 2]}}, "left_eye"),
        ({"points": FLAT["points"] | {"chin": [28, 90]}}, "chin"),
        ({"closed": None}, "closed"),
        ({"smile": 1}, "nothing else"),
    ],
    ids=["rows", "a part", "a colour", "colours", "points missing", "a point outside", "no closed", "a key"],
)
def test_a_bad_face(portraits_in, changes, named):
    """Scenario "A bad face": refused naming the face and what is wrong, and the fighter is drawn without a portrait."""
    portraits_in("bad", face=FLAT | changes)
    assert "face" in PT.error("bad") and named in PT.error("bad")
    with pytest.raises(PT.PortraitError):
        PT.load("bad")


CLOSE = 900  # the drawn close-up's side; its eyes are 136 px apart, so a pixel of the face is about 8 of it
HEAD_SKIN, NECK_SKIN, LIPS, HAIRS, COLLAR = (222, 172, 148), (176, 128, 108), (184, 44, 52), (34, 26, 24), (70, 90, 150)
CLOSE_POINTS = {"left_eye": (382, 440), "right_eye": (518, 440), "nose": (450, 512), "mouth": (450, 570), "chin": (450, 640)}
HEAD = (270, 225, 630, CLOSE)  # the figure's box, which the hints' fractions are of
JAW, SHOULDERS = 640, 646
CHEEK = (365, 405, 470, 550)  # of the gradient: x from and to, y from and to


def close_up(path: Path, *, slant: float = 0, shade: int = 0, shift: int = 0) -> Path:
    """A head facing the camera on a grey backdrop: dark hair with a fringe over the brow, dark open eyes (their outer
    corners `slant` px higher), red lips, a darker neck and a blue collar; `shade` darkens the left cheek by a smooth
    gradient, `shift` moves red one way and blue the other, as a lens does."""
    im = Image.new("RGB", (CLOSE, CLOSE), GREY)
    d = ImageDraw.Draw(im)
    d.ellipse((HEAD[0], HEAD[1], HEAD[2], JAW), fill=HAIRS)
    d.rectangle((390, 560, 510, CLOSE), fill=NECK_SKIN)
    for x in (300, 510):
        d.rectangle((x, SHOULDERS, x + 90, CLOSE), fill=COLLAR)
    d.ellipse((325, 290, 575, JAW), fill=HEAD_SKIN)
    d.pieslice((300, 250, 600, 500), 180, 360, fill=HAIRS)
    if shade:
        px = im.load()
        for y in range(450, 620):
            for x in range(325, 450):
                if px[x, y] == HEAD_SKIN:
                    px[x, y] = tuple(v - int(shade * (450 - x) / 125) for v in HEAD_SKIN)
    for name, out in (("left_eye", -1), ("right_eye", 1)):
        x, y = CLOSE_POINTS[name]
        rise = [(x - out * 36, y + slant / 2), (x - out * 10, y - 15), (x + out * 12, y - 16), (x + out * 36, y - slant / 2), (x, y + 13)]
        d.polygon(rise, fill=(30, 22, 24))
        d.ellipse((x - 4, y - 7, x + 4, y + 1), fill=(240, 240, 240))
    d.polygon([(438, 515), (462, 515), (450, 522)], fill=(150, 100, 84))
    d.ellipse((410, 556, 490, 584), fill=LIPS)
    if shift:
        red, green, blue = (np.asarray(c) for c in im.split())
        im = Image.fromarray(np.stack([np.roll(red, shift, 1), green, np.roll(blue, -shift, 1)], -1))
    im.save(path)
    return path


def close_up_hints(path: Path) -> str:
    """The drawn close-up's hints: its points, and the outline of its face along the fringe."""
    outline = [(325, 440), (332, 378), (568, 378), (575, 440), (572, 500), (545, 580), (500, 628), (450, 642), (400, 628), (355, 580), (328, 500)]
    left, top, right, bottom = HEAD

    def part(at: tuple[int, int]) -> list[float]:
        return [(at[0] - left) / (right - left), (at[1] - top) / (bottom - top)]

    points = {k: part(at) for k, at in CLOSE_POINTS.items()}
    return str(write(path, {"close_up": {"points": points, "outline": [part(at) for at in outline]}}))


@pytest.fixture
def faced(tree, tmp_path, capsys):
    """Give Zoya, who has a portrait, the face of a drawn close-up: (exit code, what it said)."""
    write(portrait_file(tree), DUO | {"source": HINTS})

    def run(*args: str, hints: bool = True, **drawn: float) -> tuple[int, str]:
        picture = close_up(tmp_path / "face.png", **drawn)
        given = ["--hints", close_up_hints(tmp_path / "close_up.json")] if hints else []
        code = portraiter.main(["Zoya Mitchell", "--face", str(picture), *given, "--setting", "child", *args])
        said = capsys.readouterr()
        return code, said.out + said.err

    return run


class Face:
    """A face made from the drawn close-up, read by the drawing's own pixels."""

    def __init__(self, tree: Path) -> None:
        self.face = PT.read(portrait_file(tree)).face
        (ax, ay), (bx, _) = self.face["points"]["left_eye"], self.face["points"]["right_eye"]
        self.k = (bx - ax) / (CLOSE_POINTS["right_eye"][0] - CLOSE_POINTS["left_eye"][0])
        self.origin = ax - CLOSE_POINTS["left_eye"][0] * self.k, ay - CLOSE_POINTS["left_eye"][1] * self.k

    def at(self, x: float, y: float) -> tuple[int, int]:
        """The face's pixel (column, row) at a place of the drawing."""
        return int(self.origin[0] + x * self.k), int(self.origin[1] + y * self.k)

    def part(self, x: float, y: float) -> str:
        """What the face says is there."""
        col, row = self.at(x, y)
        return self.face["parts"][row][col]

    def colours(self, key: str = "rows") -> np.ndarray:
        """Each pixel's colour (a pixel with none: -1)."""
        rgb = [[int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in self.face["palette"]] + [[-1] * 3]
        return np.array([[rgb[int(c, 36)] if c != PT.EMPTY else rgb[-1] for c in row] for row in self.face[key]])

    def lash(self, name: str) -> list[int]:
        """The row of the lash's line in each column over that eye, from its left to its right: the darkest of `closed`,
        where there is one far darker than skin."""
        light = self.colours("closed").sum(-1)
        light[(light < 0) | (light > sum(HEAD_SKIN) / 1.7)] = sum(HEAD_SKIN)
        col = self.at(*CLOSE_POINTS[name])[0]
        return [int(light[:, x].argmin()) for x in range(col - 7, col + 8) if light[:, x].min() < sum(HEAD_SKIN)]


def a_look(size: int = 2, **changes: object) -> dict:
    """A patch of one character, `size` pixels a side, at 4,5."""
    return {"x": 4, "y": 5, "rows": ["0" * size] * size, "parts": ["m" * size] * size, "closed": ["." * size] * size} | changes


def test_a_face_with_looks(portraits_in, tmp_path):
    """Scenario "A face with looks": valid, written a row a line and read back, and on the bar."""
    face = FLAT | {"looks": {"limp": a_look(), "shock": a_look(3)}}
    portraits_in("looking", face=face)
    p = PT.load("looking")
    assert p.face == face and p.face_wire() == face
    Path(portraits_in("again")).write_text(portraiter.file_text(p), encoding="utf-8")
    assert PT.load("again").face == face
    portraits_in("calm", face=FLAT)
    assert "looks" not in PT.load("calm").face


@pytest.mark.parametrize(
    ("looks", "named"),
    [
        ({"smile": a_look()}, "smile"),
        ({"shock": a_look(parts=["mm"])}, "shock"),
        ({"shock": a_look(x=55)}, "shock"),
        ({"shock": a_look(rows=["03", "00"])}, "shock"),
        ({"shock": a_look(closed=None)}, "shock"),
    ],
    ids=["its name", "a row fewer", "past the edge", "a colour", "no closed"],
)
def test_a_bad_look(portraits_in, looks, named):
    """Scenario "A bad look": an error naming the file, the face and the look."""
    portraits_in("bad", face=FLAT | {"looks": looks})
    with pytest.raises(PT.PortraitError, match="bad") as found:
        PT.load("bad")
    assert "face" in str(found.value) and named in str(found.value)


def test_a_look_off_the_figure(portraits_in):
    """A patch's pixel where the face has nothing is refused."""
    bare = {k: ["." * PT.FACE_SIDE, *FLAT[k][1:]] for k in ("rows", "parts")}
    portraits_in("bad", face=FLAT | bare | {"looks": {"limp": a_look(y=0)}})
    assert "limp" in PT.error("bad")


TEETH, GORGE = (236, 232, 226), (44, 12, 16)
DROP = 18  # how far the jaw comes down: two pixels of the face


def expression(
    path: Path, *, shut: bool = False, half: bool = False, pale: bool = False, rings: bool = False, gape: bool = False, drop: int = 0, collar: bool = False, light: int = 0
) -> Path:
    """close_up() with its eyes `shut` (a dark lash line on a lid in shade) or `half` so (a pale lid over them), or green on a
    `pale` skin lighter than their white, or in wire `rings`, or its mouth open (`gape`: teeth over the dark, between
    red lips), or its chin `drop` px lower; a red `collar` right under the chin; its right side `light` levels lighter."""
    with Image.open(close_up(path)) as im:
        im = im.copy()
    d = ImageDraw.Draw(im)
    if collar:
        d.rectangle((390, 634, 510, CLOSE), fill=(170, 26, 30))
    if collar or drop:
        d.chord((325, 290, 575, JAW + drop), 20, 160, fill=HEAD_SKIN)
    if drop:
        d.ellipse((410, 556, 490, 584), fill=LIPS)
    if shut:
        for name in ("left_eye", "right_eye"):
            x, y = CLOSE_POINTS[name]
            d.ellipse((x - 38, y - 18, x + 38, y + 15), fill=(186, 136, 114))
            d.line([(x - 36, y + 2), (x - 14, y + 9), (x + 14, y + 9), (x + 36, y + 2)], fill=(40, 24, 22), width=7)
    if half:
        for name in ("left_eye", "right_eye"):
            x, y = CLOSE_POINTS[name]
            d.ellipse((x - 38, y - 18, x + 38, y + 15), fill=(226, 190, 178))
            d.chord((x - 30, y - 13, x + 30, y + 13), 0, 180, fill=(236, 234, 236))
            d.chord((x - 13, y - 11, x + 13, y + 11), 0, 180, fill=(112, 70, 24))
            d.line([(x - 32, y - 1), (x + 32, y - 1)], fill=(40, 24, 22), width=3)
    if pale:
        for name in ("left_eye", "right_eye"):
            x, y = CLOSE_POINTS[name]
            d.ellipse((x - 38, y - 18, x + 38, y + 18), fill=(40, 30, 30))
            d.ellipse((x - 34, y - 14, x + 34, y + 14), fill=(138, 138, 158))
            d.ellipse((x - 15, y - 14, x + 15, y + 14), fill=(104, 116, 66))
        a = np.asarray(im)
        im = Image.fromarray(np.where((a == np.array(HEAD_SKIN)).all(-1)[..., None], np.array([222, 204, 200]), a).astype(np.uint8))
        d = ImageDraw.Draw(im)
    if rings:
        for name in ("left_eye", "right_eye"):
            x, y = CLOSE_POINTS[name]
            d.ellipse((x - 52, y - 40, x + 52, y + 64), outline=(120, 124, 140), width=3)
    if gape:
        d.ellipse((408, 540, 492, 606), fill=LIPS)
        d.ellipse((418, 550, 482, 594), fill=GORGE)
        d.rectangle((426, 553, 474, 563), fill=TEETH)
    if light:
        a = np.asarray(im).astype(int)
        lit = (a == np.array(HEAD_SKIN)).all(-1) & (np.arange(CLOSE) > CLOSE // 2)
        im = Image.fromarray(np.where(lit[..., None], a + light, a).astype(np.uint8))
    im.save(path)
    return path


@pytest.fixture
def looked(faced, tree, tmp_path):
    """Give Zoya a face and looks: each a dict of expression()'s arguments, `neutral` the face's own; hints with `tones`."""

    def run(neutral: dict | None = None, tones: dict | None = None, glasses: object = None, **looks: dict) -> tuple[int, str]:
        hints = read(Path(close_up_hints(tmp_path / "h.json")))
        if glasses:
            hints["close_up"]["glasses"] = glasses
        if tones:
            hints["close_up"]["tones"] = tones
        args = ["--hints", str(write(tmp_path / "h.json", hints))]
        args += ["--face", str(expression(tmp_path / "neutral.png", **(neutral or {})))]  # the last --face is the one
        for name, drawn in looks.items():
            args += ["--look", name, str(expression(tmp_path / f"{name}.png", **drawn))]
        return faced(*args, hints=False)

    return run


def in_look(f: Face, name: str) -> dict[str, np.ndarray]:
    """The `rows`, the `parts` and the `closed` of a look of theirs, a character each."""
    return {k: np.array([list(r) for r in rows]) for k, rows in portraitface.looking(f.face, name).items()}


def test_two_looks(looked, tree):
    """Scenario "Two looks"."""
    assert looked(limp={"shut": True}, scream={"gape": True})[0] == 0
    f = Face(tree)
    assert list(f.face["looks"]) == ["limp", "scream"] and len(f.face["palette"]) <= PT.FACE_COLOURS
    rows = np.array([list(r) for r in f.face["rows"]])
    brow, lid, lips = (f.at(450, y)[1] for y in (400, 462, 530))
    for name in ("limp", "scream"):
        moved = in_look(f, name)["rows"] != rows
        assert moved[brow:].any() and not moved[:brow].any() and not moved[lid + 1 : lips - 1].any(), name
    limp, scream = (in_look(f, n)["rows"] != rows for n in ("limp", "scream"))
    assert limp[brow : lid + 1].any() and not scream[brow : lid + 1].any()
    assert scream[lips:].any() and not limp[lips:].any()


def test_an_open_mouth(looked, tree):
    """Scenario "An open mouth"; the shut mouth of the neutral face and of the other look has no `m`."""
    looked(limp={"shut": True}, scream={"gape": True})
    f = Face(tree)
    look = in_look(f, "scream")
    x, teeth = f.at(450, 558)
    deep, under = f.at(450, 580)[1], f.at(450, 601)[1]
    assert list(look["parts"][[teeth, deep, under], x]) == ["m", "m", "l"]
    tones = PM.to_lab(np.array([[int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in f.face["palette"]], float))[:, 0]
    assert tones[int(look["rows"][teeth, x], 36)] > tones[int(look["rows"][deep, x], 36)] + 0.3  # noqa: PLR2004  light on dark
    assert "m" not in "".join(f.face["parts"]) and not (in_look(f, "limp")["parts"] == "m").any()


def test_a_dropped_jaw(looked, tree):
    """Scenario "A dropped jaw"."""
    looked({"collar": True}, scream={"collar": True, "drop": DROP, "gape": True})
    f = Face(tree)
    x, chin = f.at(450, JAW)
    was = [f.face["parts"][y][x] for y in range(chin - 1, chin + 3)]
    now = list(in_look(f, "scream")["parts"][chin - 1 : chin + 3, x])
    assert now.count("s") >= was.count("s") + 2, (was, now)  # noqa: PLR2004  two pixels


def test_real_lids(looked, tree):
    """Scenario "Real lids": the scream's eyes close with the lids of limp, a dark line in them."""
    looked(limp={"shut": True}, scream={"gape": True})
    f = Face(tree)
    limp, scream = in_look(f, "limp"), in_look(f, "scream")
    lids = scream["closed"] != PT.EMPTY
    assert lids.any() and (scream["closed"][lids] == limp["rows"][lids]).all()
    tones = PM.to_lab(np.array([[int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in f.face["palette"]], float))[:, 0]
    for name in ("left_eye", "right_eye"):
        x, y = f.at(*CLOSE_POINTS[name])
        lid = [tones[int(c, 36)] for c in scream["closed"][y - 3 : y + 4, x] if c != PT.EMPTY]
        assert min(lid) < max(lid) - 0.15  # noqa: PLR2004  a line, not a flat patch


def test_half_shut_eyes(looked, tree):
    """The iris shows between the lids, and a lid paler than the skin isn't the white of the eye."""
    looked(limp={"shut": True}, spent={"half": True})
    f = Face(tree)
    look, tones = in_look(f, "spent"), [[int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in f.face["palette"]]
    for name in ("left_eye", "right_eye"):
        x, y = CLOSE_POINTS[name]
        iris, lid = (tones[int(look["rows"][f.at(x, v)[::-1]], 36)] for v in (y + 4, y - 8))
        assert iris[0] > iris[2] + 40 and sum(iris) < 360, (name, iris)  # noqa: PLR2004  brown, not white
        assert lid[0] > lid[2] + 12, (name, lid)  # noqa: PLR2004  skin: the white is grey


def test_green_eyes_on_pale_skin(looked, tree):
    """A skin lighter than the white of the eye: the green iris is found by its colour, and the white beside it."""
    looked({"pale": True}, scream={"pale": True, "gape": True})
    f = Face(tree)
    for name in ("left_eye", "right_eye"):
        x, y = CLOSE_POINTS[name]
        iris, white = (f.colours()[v][u].astype(int) for u, v in (f.at(x, y + 3), f.at(x + 25, y + 2)))
        assert iris[1] >= iris[0] and iris[1] > iris[2] + 20, (name, iris)  # noqa: PLR2004  green
        assert white[2] >= white[0] - 6 and white.sum() > iris.sum() + 90, (name, white)  # noqa: PLR2004  not skin


def test_thin_frames(looked, tree):
    """Scenario "Thin frames": wires narrower than a pixel are drawn dark, in every look; unasked, there are none."""
    x, y = CLOSE_POINTS["left_eye"]
    looked({"rings": True}, glasses="thin", scream={"rings": True, "gape": True})
    f = Face(tree)
    u, v = f.at(x, y + 62)
    for parts in (np.array([list(r) for r in f.face["parts"]]), in_look(f, "scream")["parts"]):
        assert "g" in parts[v - 1 : v + 2, u]
    assert all(c.sum() < 300 for c in f.colours()[np.array([list(r) for r in f.face["parts"]]) == "g"])  # noqa: PLR2004  dark
    looked({"rings": True}, scream={"rings": True, "gape": True})
    assert "g" not in "".join(Face(tree).face["parts"])


def test_a_tone_to_match(looked, tree):
    """Scenario "A tone to match"."""
    want = {"skin": "#9a6450", "hair": "#14100f"}
    looked({"light": 24}, want, limp={"shut": True, "light": 24})
    f = Face(tree)
    parts = np.array([list(r) for r in f.face["parts"]])
    for part, tone in (("s", want["skin"]), ("h", want["hair"])):
        middle = np.median(PM.to_lab(f.colours()[parts == part].astype(float)), 0)
        to = PM.to_lab(np.array([[int(tone[i : i + 2], 16) for i in (1, 3, 5)]], float))[0]
        assert np.abs(middle - to).max() < 0.06, part  # noqa: PLR2004  close
    shaded, lit = (f.colours()[y][x].sum() for x, y in (f.at(390, 540), f.at(510, 540)))
    assert lit > shaded


def test_no_looks(faced, tree):
    """`--face` without `--look` makes a face with no looks."""
    faced()
    assert "looks" not in Face(tree).face


@pytest.mark.parametrize(
    ("args", "names"),
    [
        (["--look", "limp", "LOOK"], "--face"),
        (["--face", "LOOK", "--look", "smile", "LOOK"], "smile"),
        (["--face", "LOOK", "--look", "limp", "LOOK", "--look", "limp", "LOOK"], "twice"),
        (["--face", "LOOK", "--look", "limp", "SMALL"], "--look limp"),
    ],
    ids=["alone", "no look", "twice", "another size"],
)
def test_a_look_refused(tree, tmp_path, capsys, args, names):
    """Scenario "A look alone" and the other refusals: each names what is wrong, and writes nothing."""
    before = write(portrait_file(tree), DUO | {"source": HINTS}).read_bytes()
    drawn = {"LOOK": close_up(tmp_path / "look.png"), "SMALL": tmp_path / "small.png"}
    with Image.open(drawn["LOOK"]) as im:
        im.crop((0, 0, CLOSE, CLOSE - 10)).save(drawn["SMALL"])
    hints = ["--hints", close_up_hints(tmp_path / "h.json"), "--setting", "child"]
    code = portraiter.main(["Zoya Mitchell", *(str(drawn.get(a, a)) for a in args), *hints])
    said = capsys.readouterr()
    assert code and names in said.out + said.err
    assert portrait_file(tree).read_bytes() == before


def test_a_face_added(faced, tree):
    """Scenario "A face added"."""
    before = PT.read(portrait_file(tree))
    assert faced()[0] == 0
    p = PT.read(portrait_file(tree))
    assert [len(r) for r in p.face["rows"]] == [PT.FACE_SIDE] * PT.FACE_SIDE
    assert len(p.face["palette"]) <= PT.FACE_COLOURS and set(p.face["points"]) == set(PT.FACE_POINTS)
    assert (p.rows, p.palette, p.parts) == (before.rows, before.palette, before.parts)
    assert p.source == HINTS | {"close_up": p.source["close_up"]}


def test_the_parts_of_a_face(faced, tree):
    """Scenario "The parts"."""
    faced()
    f = Face(tree)
    drawn = {"s": [(450, 480), (360, 530), (540, 530)], "h": [(450, 300), (450, 355), (285, 430)], "l": [(450, 570), (425, 570)]}
    drawn |= {"n": [(405, 654), (495, 654)], "c": [(330, 656), (570, 656)], "e": [CLOSE_POINTS["left_eye"], CLOSE_POINTS["right_eye"]]}
    drawn |= {PT.EMPTY: [(250, 300), (640, 600)]}
    for part, places in drawn.items():
        assert [f.part(*at) for at in places] == [part] * len(places), part


def test_closed_eyes(faced, tree):
    """Scenario "Closed eyes": only round the eyes, never on hair; at least three tones over each, and the lash's line
    lower in the middle than at its ends."""
    faced()
    f = Face(tree)
    shut = np.array([list(r) for r in f.face["closed"]]) != PT.EMPTY
    rows, cols = np.nonzero(shut)
    assert not (np.array([list(r) for r in f.face["parts"]])[shut] == "h").any()
    for name in ("left_eye", "right_eye"):
        x, y = f.at(*CLOSE_POINTS[name])
        near = (np.abs(cols - x) <= 8) & (np.abs(rows - y) <= 7)  # noqa: PLR2004  an eye's socket
        assert len({f.face["closed"][r][c] for r, c in zip(rows[near], cols[near], strict=True)}) >= 3  # noqa: PLR2004
        line = f.lash(name)
        assert line[len(line) // 2] > max(line[0], line[-1])
        cols, rows = cols[~near], rows[~near]
    assert not len(rows)  # nothing away from both eyes


def test_a_slanted_eye(faced, tree):
    """Scenario "A slanted eye": the outer corners higher, in the lash lines too."""
    faced(slant=22)
    f = Face(tree)
    left, right = f.lash("left_eye"), f.lash("right_eye")
    assert left[0] < left[-1] and right[-1] < right[0]


def test_flat_tones(faced, tree):
    """Scenario "Flat tones": a smooth gradient over the cheek is a few areas, and no pixel in it is alone."""
    faced(shade=70)
    f = Face(tree)
    (x0, y0), (x1, y1) = f.at(CHEEK[0], CHEEK[2]), f.at(CHEEK[1], CHEEK[3])
    grid = [row[x0 - 1 : x1 + 2] for row in f.face["rows"][y0 - 1 : y1 + 2]]
    assert 2 <= len({c for row in grid for c in row}) <= 8  # noqa: PLR2004  a few
    for y in range(1, len(grid) - 1):
        for x in range(1, len(grid[0]) - 1):
            around = [grid[b][a] for b in (y - 1, y, y + 1) for a in (x - 1, x, x + 1) if (a, b) != (x, y)]
            assert grid[y][x] in around


def test_the_fringe_of_a_face_undone(faced, tree):
    """Scenario "The fringe undone": with red and blue shifted, no blue and no orange where the hair meets the rest."""
    faced(shift=2)
    f = Face(tree)
    rgb, parts = f.colours(), np.array([list(r) for r in f.face["parts"]])
    red, _, blue = np.moveaxis(rgb[np.isin(parts, ("h", "s", "n"))], -1, 0)
    assert (blue <= red + 8).all()  # noqa: PLR2004  none bluer than it is red
    hair = rgb[parts == "h"]
    assert (hair.max(-1) - hair.min(-1)).max() < 60  # noqa: PLR2004  no saturated orange


def test_the_lips_own_tones(faced, tree):
    """Scenario "The lips' red": no pixel of the skin has a tone of the lips."""
    faced()
    face = Face(tree).face
    tones = {part: {c for row, ps in zip(face["rows"], face["parts"], strict=True) for c, p in zip(row, ps, strict=True) if p == part} for part in "sl"}
    assert tones["l"] and not tones["l"] & tones["s"]


def test_the_fringe_of_the_features():
    """Scenario "The fringe at the eyes": the channels are put back by what the features show, not the head's edge."""
    y, x = np.mgrid[0:200, 0:200]
    eyes = (np.hypot(x - 80, (y - 90) * 1.6) < 9) | (np.hypot(x - 120, (y - 90) * 1.6) < 9)  # noqa: PLR2004  the drawing
    true = np.where(eyes, 40.0, 210.0)
    head = np.hypot(x - 100, y - 100) < 85  # noqa: PLR2004  the drawing

    def channel(at_eyes: int, at_edge: int) -> np.ndarray:
        return np.where(np.roll(head, at_edge, 0), np.roll(true, at_eyes, 0), 20.0)

    rgb = np.dstack([channel(3, 1), channel(0, 0), channel(-3, -1)])
    window = slice(60, 120), slice(55, 145)
    off = [np.abs(np.ptp(a[window], axis=-1)).mean() for a in (rgb, portraitface.aligned(rgb, window))]
    assert off[1] < off[0] / 10


def test_the_body_imported_again(faced, importer, tree, tmp_path):
    """Scenario "The body imported again": the body is the new picture's, the face is left as it was."""
    faced()
    before = PT.read(portrait_file(tree))
    assert importer(figure(tmp_path / "zoya.png"))[0] == 0
    after = PT.read(portrait_file(tree))
    assert after.rows != before.rows and after.face == before.face
    assert after.source["close_up"] == before.source["close_up"]


def test_no_close_up(faced, tree):
    """Scenario "No points"."""
    before = portrait_file(tree).read_bytes()
    code, said = faced(hints=False)
    assert code and "close_up" in said
    assert portrait_file(tree).read_bytes() == before


def test_no_portrait_for_the_face(faced, tree):
    """A fighter with no portrait can't be given a face alone."""
    portrait_file(tree).unlink()
    code, said = faced()
    assert code and "PICTURE" in said and not portrait_file(tree).exists()


def test_only_a_preview_of_the_face(faced, tree, tmp_path):
    """Scenario "Only a preview of the face"."""
    before = portrait_file(tree).read_bytes(), sheet_file(tree).read_bytes()
    assert faced("--preview", str(tmp_path / "out.png"))[0] == 0
    with Image.open(tmp_path / "out.png") as im:
        assert im.format == "PNG"
    assert (portrait_file(tree).read_bytes(), sheet_file(tree).read_bytes()) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"points": None},
        {"glasses": "yes"},
        {"extra": 1},
        {"outline": [[0.1, 0.1]]},
        {"tones": {}},
        {"tones": {"skin": "red"}},
        {"tones": {"lips": "#aa2030"}},
    ],
    ids=["no points", "glasses", "a key", "an outline of one point", "no tones", "no colour", "a tone of no part"],
)
def test_bad_close_up_hints(faced, tree, tmp_path, changes):
    """A `close_up` out of shape is refused, naming it."""
    hints = read(Path(close_up_hints(tmp_path / "h.json")))
    hints["close_up"] |= changes
    path = write(tmp_path / "bad.json", hints)
    code, said = faced("--hints", str(path), hints=False)
    assert code and "close_up" in said
