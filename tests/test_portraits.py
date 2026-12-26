"""Fighters' portraits (fighter-portraits): the file, the sheet's field, the map node's, and the importer.

The fixture data root has three, tests/fixtures/data/portraits/: `duo` (2 x 2, with a `source`), `halves` (32 x 96,
red and white) and `jointed` (boxes for a head, a torso and limbs, with `parts`: map-3d-ragdoll). The importer runs on figures drawn here (figure()): no render is in the repository. Its data root is a
copy of the settings fixture (test_settings.py's tree: Zoya's sheet is base's, child extends base).
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from fights import portraiter
from fights import portraitmaker as PM
from fights.engine import balance as B
from fights.engine import paths
from fights.engine import portraits as PT
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present.editor import fields as FD
from test_creature_icons import plain
from test_settings import TREE, ZOYA, read, set_hide, use, write
from test_web_mapview import fire_fight, map_node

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
    assert PT.names() == ["duo", "halves", "jointed"]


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
        {"palette": []},
        {"palette": ["#101010"] * 17},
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
    "changes", [{"scale": 3}, {"joints": {}}, {"stand": {"tail": 3}}, {"stand": {"head": "up"}}, {"pieces": []}, {"x": 1}]
)
def test_parts_out_of_shape(portraits_in, changes):
    """Another scale, joints or angles out of shape, an unknown key: an error naming the file."""
    path = portraits_in("bad", **jointed(**changes))
    assert path in (PT.error("bad") or "")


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
    who = [(portrait_sheet(tmp_path, "aida_grassi", "jointed"), (4, 3)), (portrait_sheet(tmp_path, "zoie_ross", "duo"), (8, 3))]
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
    """Scenario "A drawn figure": 96 rows, at most 16 colours, an empty corner, the file in the sheet's own setting and
    the sheet naming it, its other keys as they were."""
    before = read(sheet_file(tree))
    code, said = importer(figure(tmp_path / "zoya.png"))
    assert code == 0, said
    p = PT.read(portrait_file(tree))
    assert p.height == PM.ROWS == len(p.rows) and len(p.palette) <= PT.MAX_COLOURS
    assert p.rows[0][0] == PT.EMPTY and p.rows[-1].strip(PT.EMPTY)
    assert any(r[0] != PT.EMPTY for r in p.rows) and any(r[-1] != PT.EMPTY for r in p.rows)  # cropped to the figure
    assert read(sheet_file(tree)) == before | {"portrait": "zoya_mitchell"}
    assert B.portrait_errors(read(sheet_file(tree))) == []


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
    "hints", [[], {"eyes": []}, {"face": [0.5, 0.1, 0.4, 0.2]}, {"face": [0, 0, 2, 1]}, {"cloth": [[[0, 0], [1, 1]]]}]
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
    lab = PM.to_lab(np.array([list(bytes.fromhex(p.palette[int(c, 16)][1:])) for c in inside], float))
    assert (lab[:, 0] > 0.6).all()  # noqa: PLR2004  the hair's is under 0.3, a blend's between
    assert (lab[:, 1] > PM.SKIN_A).all()
    assert pixel(p, 212, 100) != pixel(p, 250, 110)  # the hair beside it is not the face's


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
    lab = PM.to_lab(np.array([list(bytes.fromhex(p.palette[int(c, 16)][1:])) for c in digits], float))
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
    assert {int(c, 16) for p in pieces.values() for r in p["rows"] for c in r if c != "."} < set(range(len(cut_out.palette)))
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
    spots = [(int((x - T_BOX[0]) * px) - left, int((y - T_BOX[1]) * px) - top) for x in range(434, 468, 4) for y in range(76, 136, 4)]
    face = "".join(rows[row][column] for column, row in spots)
    light = lightness(cut_out, face.replace(".", ""))
    assert "." not in face and min(light) > 0.6  # noqa: PLR2004  the eyes' black is under 0.3


def test_not_a_t_pose(importer, tree, tmp_path):
    """Scenario "Not a T-pose": the arms hang: the command fails naming the piece, and writes nothing."""
    code, said = importer(
        figure(tmp_path / "zoya.png"), "--t-pose", str(t_pose(tmp_path / "t.png", level=False))
    )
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
    "hints", [[], {"nose": 1}, {"joints": {"tail": [0, 0]}}, {"stand": {"head": "up"}}, {"outlines": {"head": [[0, 0]]}}]
)
def test_bad_t_pose_hints(importer, tree, tmp_path, hints):
    """The T-pose's hints out of shape: a message, nothing written."""
    path = write(tmp_path / "hints.json", {"t_pose": hints})
    code, said = importer(figure(tmp_path / "zoya.png"), "--hints", str(path))
    assert code != 0 and "hints" in said and not portrait_file(tree).exists()
