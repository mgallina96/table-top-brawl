"""Fighters' portraits (fighter-portraits): `<setting>/portraits/<name>.json`, small pictures of palette-indexed pixels.

A sheet's `portrait` names one; the web client's 3D view draws it on the fighter's card (`cards.ts`), sent with the map
by `fights.present.map.layers.ground_layers()`. The file is made by `fights-portrait` (`fights.portraiter`): `width`,
`height`, `palette` (`#rrggbb` colours), `rows` (a string a row: one of DIGITS a pixel, EMPTY for nothing), maybe
`raised` (how many of the rows are above the head: an arm held up, which must not make the fighter smaller),
`parts` (map-3d-ragdoll: the body in ten PIECES at SCALE times the detail, with the JOINTS between them, and maybe the
`garments` over its legs, a skirt or a coat's panels, for the 3D view's falls, and its `back`, the same seen from
behind, for the bodies dragged about: map-3d-drag, and its `layers`, the same pictures with one garment less each, for
the clothes its rips tear, with the `shoes` and the `pose` they need: torn-clothes), `face` (fighter-faces: a close-up
for the fighters' bar, never sent with the map) and `source` (the hints it was made with, which only the importer
reads).

Display only, and read with the standard library alone: the importer's packages never load in a game.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from fights.engine import paths
from fights.engine import settings as SET

PORTRAITS_PATH = paths.PORTRAITS  # settings.activate() points it at the active setting's layers
SUFFIX = ".json"
MAX_SIDE = 128  # a portrait's width, and its height from the head's top down, at most, in pixels
MAX_RAISED = 64  # its rows above the head, at most
OWN_COLOURS = 32  # the most a portrait's own picture is made with; up to here a capital reads as its small letter
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"  # a pixel's colour, by its number
MAX_COLOURS = len(DIGITS)  # one digit a pixel
EMPTY = "."  # a pixel of nothing
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
KEYS = ("width", "height", "palette", "rows")  # what a file must have; OPTIONAL may follow
OPTIONAL = ("raised", "parts", "face", "source")
SCALE = 2  # the parts' pixels to one of the portrait's
MAX_PART = (
    384  # how far a piece or a joint can be from the corner, in the parts' pixels: a T-pose may be wider than tall
)
SIDES = ("left", "right")  # the picture's, not the fighter's
JOINTS = ("neck", "pelvis", *(f"{side}_{j}" for side in SIDES for j in ("shoulder", "elbow", "hip", "knee")))
LIMBS = ("upper_arm", "lower_arm", "upper_leg", "lower_leg")
PIECES = ("head", "torso", *(f"{side}_{limb}" for side in SIDES for limb in LIMBS))
FOLLOWS = (*SIDES, "both")  # the thighs a garment hangs on
GARMENT = {"x", "y", "rows", "follow"}  # what a garment must have; GARMENT_FLAGS may follow
GARMENT_FLAGS = ("behind", "closed")
PICTURE = ("x", "y", "rows")  # a picture among the parts: its place and its rows
LAYERS = range(2, 7)  # how many layers a body may have, the outermost first
COVERED = "1"  # a pixel its layer's garment covers, in `covers`
POSE_JOINTS = (*JOINTS, *(f"{side}_{j}" for side in SIDES for j in ("wrist", "ankle")))  # the portrait's own
FACE_SIDE = 56  # a face's width and height
FACE_COLOURS = 32  # its palette's colours, at most
FACE_PARTS = "snhelgcm"  # its pixels: the face's skin, the neck, hair, an eye, a lip, glasses, cloth, an open mouth
FACE_POINTS = ("left_eye", "right_eye", "nose", "mouth", "chin")  # where its wounds are placed by; the picture's sides
FACE_KEYS = ("palette", "rows", "parts", "closed", "points")  # what a face must have; `looks` may follow
LOOKS = ("limp", "shock", "wince", "spent", "scream", "fierce")  # the looks a face may have beside its own, neutral
PATCH_GRIDS = ("rows", "parts", "closed")  # what a look changes of the face, in one place
PATCH_KEYS = ("x", "y", *PATCH_GRIDS)
_CACHE: dict[tuple[str, int], Portrait] = {}  # (file, mtime) -> the portrait


class PortraitError(ValueError):
    """A portrait file that can't be read or isn't valid; the message names the file and what is wrong."""


@dataclass(frozen=True)
class Portrait:
    """A portrait: its size in pixels, its colours, its rows from the top, its parts and the hints it was made with.

    `parts` as in the file (None: none): `scale`, `joints`, `stand`, `pieces`, `garments`, `back`, `layers`, `shoes` and
    `pose`. `raised`: its rows above the head. `face` as in the file (None: none): `palette`, `rows`, `parts`, `closed`
    and `points`, and maybe `looks`.
    """

    width: int
    height: int
    palette: tuple[str, ...]
    rows: tuple[str, ...]
    parts: dict | None = None
    source: dict = field(default_factory=dict, compare=False)
    raised: int = 0
    face: dict | None = None

    def wire(self) -> dict:
        """What a client draws it from on the map (the file without its `source` and its `face`)."""
        out = {"width": self.width, "height": self.height, "palette": list(self.palette), "rows": list(self.rows)}
        return out | {k: v for k, v in (("raised", self.raised), ("parts", self.parts)) if v}

    def face_wire(self) -> dict | None:
        """What a client draws the face on the fighters' bar from (fighter-faces); None: it has none."""
        return self.face


def digits_of(colours: int) -> dict[str, int]:
    """The digits of a palette of so many `colours`, each with its colour's number.

    A capital is a colour of its own, but in a palette of OWN_COLOURS or fewer, where it reads as its small letter.
    """
    known = {d: i for i, d in enumerate(DIGITS[:colours])}
    return known | {d.upper(): i for d, i in known.items()} if colours <= OWN_COLOURS else known


def find(name: str) -> Path | None:
    """The file of portrait `name`: that of the first setting along the chain that has it (None: none)."""
    return SET.find_named(PORTRAITS_PATH, name, SUFFIX)


def names() -> list[str]:
    """Every portrait along the active chain, sorted."""
    return SET.names_in(PORTRAITS_PATH, SUFFIX)


def load(name: str) -> Portrait:
    """Portrait `name`, cached while its file is unchanged. PortraitError: none, or an invalid file."""
    path = find(name)
    if path is None:
        msg = f"no portrait {name!r} (portraits/{name}{SUFFIX} along the setting's chain)"
        raise PortraitError(msg)
    return read(path)


def read(path: str | Path) -> Portrait:
    """The portrait of the file at `path`, cached while the file is unchanged. PortraitError: invalid."""
    path = Path(path)
    try:
        key = (str(path.resolve()), path.stat().st_mtime_ns)
        if key not in _CACHE:
            _CACHE[key] = parse(json.loads(path.read_text(encoding="utf-8")), str(path))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        msg = f"{path}: can't read the portrait ({e})"
        raise PortraitError(msg) from e
    return _CACHE[key]


def error(name: str) -> str | None:
    """Why portrait `name` can't be drawn (not found, or invalid), else None."""
    try:
        load(name)
    except PortraitError as e:
        return str(e)
    return None


def parse(data: object, where: str = "portrait") -> Portrait:
    """A portrait file's content, checked; `where` names it in the errors."""
    if problem := _problem(data):
        msg = f"{where}: {problem}"
        raise PortraitError(msg)
    d: dict = data  # type: ignore[assignment]  checked above
    size, source = (d["width"], d["height"]), d.get("source", {})
    return Portrait(
        *size, tuple(d["palette"]), tuple(d["rows"]), d.get("parts"), source, d.get("raised", 0), d.get("face")
    )


def _problem(data: object) -> str | None:
    """What is wrong with a portrait file's content (None: nothing)."""
    if not isinstance(data, dict):
        return "not a JSON object"
    if missing := [k for k in KEYS if k not in data]:
        return f"no {', '.join(missing)}"
    if extra := sorted(set(data) - {*KEYS, *OPTIONAL}):
        return f"unknown {', '.join(extra)}"
    if not isinstance(data.get("source", {}), dict):
        return "source must be an object"
    return (
        _size_problem(data)
        or _palette_problem(data["palette"])
        or _rows_problem(data["rows"], data["width"], data["height"], len(data["palette"]))
        or ("parts" in data and _parts_problem(data["parts"], len(data["palette"])))
        or ("layers" in data.get("parts", {}) and _layers_problem(data))
        or ("face" in data and _face_problem(data["face"]))
        or None
    )


def _size_problem(data: dict) -> str | None:
    """What is wrong with a portrait's width, its height or its rows above the head (None: nothing)."""
    raised = data.get("raised", 0)
    if type(raised) is not int or not 0 <= raised <= MAX_RAISED:
        return f"raised must be a whole number from 0 to {MAX_RAISED}"
    for side, least in (("width", 0), ("height", raised)):
        if type(data[side]) is not int or not 1 <= data[side] - least <= MAX_SIDE:
            return f"{side} must be a whole number from {least + 1} to {least + MAX_SIDE}"
    return None


def _palette_problem(palette: object) -> str | None:
    """What is wrong with a portrait's palette (None: nothing)."""
    if not isinstance(palette, list) or not 1 <= len(palette) <= MAX_COLOURS:
        return f"palette must be a list of 1 to {MAX_COLOURS} colours"
    if bad := [c for c in palette if not isinstance(c, str) or not COLOUR.fullmatch(c)]:
        return f"palette: {bad[0]!r} is not a #rrggbb colour"
    return None


def _rows_problem(rows: object, width: int, height: int, colours: int) -> str | None:
    """What is wrong with a portrait's rows (None: nothing), naming the row, counted from 1."""
    if not isinstance(rows, list) or len(rows) != height:
        return f"rows must be a list of {height} strings (the height)"
    known = {EMPTY, *digits_of(colours)}
    for n, row in enumerate(rows, 1):
        if not isinstance(row, str) or len(row) != width:
            return f"row {n} must be a string of {width} characters (the width)"
        if bad := sorted(set(row) - known):
            return f"row {n} holds {bad[0]!r}, which is neither {EMPTY!r} nor one of the palette's {colours} colours"
    return None


def _face_problem(face: object) -> str | None:  # noqa: PLR0911  one return a problem
    """What is wrong with a portrait's face (None: nothing)."""
    if not isinstance(face, dict) or set(face) - {"looks"} != set(FACE_KEYS):
        return f"face must have {', '.join(FACE_KEYS)}, maybe looks, and nothing else"
    palette, points = face["palette"], face["points"]
    if problem := _palette_problem(palette):
        return f"face: {problem}"
    if len(palette) > FACE_COLOURS:
        return f"face: palette must be a list of 1 to {FACE_COLOURS} colours"
    for key in ("rows", "closed"):
        if problem := _rows_problem(face[key], FACE_SIDE, FACE_SIDE, len(palette)):
            return f"face: {key}: {problem}"
    parts = face["parts"]
    if not isinstance(parts, list) or [isinstance(r, str) and len(r) for r in parts] != [FACE_SIDE] * FACE_SIDE:
        return f"face: parts must be {FACE_SIDE} strings of {FACE_SIDE} characters"
    for n, (row, part, closed) in enumerate(zip(face["rows"], parts, face["closed"], strict=True), 1):
        if bad := sorted(set(part) - {EMPTY, *FACE_PARTS}):
            return f"face: parts: row {n} holds {bad[0]!r}, which is neither {EMPTY!r} nor one of {FACE_PARTS}"
        if [c == EMPTY for c in part] != [c == EMPTY for c in row]:
            return f"face: parts: row {n} must be {EMPTY!r} exactly where the face's is"
        if any(c != EMPTY and r == EMPTY for c, r in zip(closed, row, strict=True)):
            return f"face: closed: row {n} has a pixel off the face"
    if problem := _names_problem("point", points, FACE_POINTS):
        return problem.replace("parts:", "face:", 1)
    off = [n for n, at in points.items() if not isinstance(at, list) or [_on_face(v) for v in at] != [True, True]]
    if off:
        return f"face: the point {off[0]} must be [x, y], from 0 to {FACE_SIDE}"
    return _looks_problem(face["looks"], face["rows"], len(palette)) if "looks" in face else None


def _looks_problem(looks: object, rows: list[str], colours: int) -> str | None:
    """What is wrong with the looks of a face of those `rows` (None: nothing), naming the look."""
    if not isinstance(looks, dict):
        return "face: looks must be an object by name"
    for name, patch in looks.items():
        if name not in LOOKS:
            return f"face: unknown look {name!r}: it is one of {', '.join(LOOKS)}"
        if problem := _patch_problem(patch, rows, colours):
            return f"face: the look {name}: {problem}"
    return None


def _patch_problem(patch: object, face: list[str], colours: int) -> str | None:  # noqa: PLR0911  one return a problem
    """What is wrong with a look's patch on a face of those rows (None: nothing)."""
    if not isinstance(patch, dict) or set(patch) != set(PATCH_KEYS):
        return f"it must have {', '.join(PATCH_KEYS)}, and nothing else"
    x, y, rows = patch["x"], patch["y"], patch["rows"]
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], str) or not rows[0]:
        return "its rows must be a list of strings"
    width, height = len(rows[0]), len(rows)
    for at, side in ((x, width), (y, height)):
        if type(at) is not int or not 0 <= at <= FACE_SIDE - side:
            return f"its place and size must be whole numbers within {FACE_SIDE} pixels"
    for key in PATCH_GRIDS:
        known = {EMPTY, *(FACE_PARTS if key == "parts" else digits_of(colours))}
        grid = patch[key]
        if not isinstance(grid, list) or [isinstance(r, str) and len(r) for r in grid] != [width] * height:
            return f"its {key} must be {height} strings of {width} characters, as its rows"
        for n, (row, under) in enumerate(zip(grid, face[y : y + height], strict=True), 1):
            if bad := sorted(set(row) - known):
                return f"{key}: row {n} holds {bad[0]!r}, which is not one of them"
            if any(c != EMPTY and u == EMPTY for c, u in zip(row, under[x : x + width], strict=True)):
                return f"{key}: row {n} has a pixel off the face"
    return None


def _on_face(v: object) -> bool:
    """Whether `v` is a point's place across or down the face."""
    return _number(v) and 0 <= v <= FACE_SIDE


def _parts_problem(parts: object, colours: int) -> str | None:  # noqa: PLR0911  one return a problem
    """What is wrong with a portrait's parts (None: nothing), naming the piece, the joint or the garment."""
    known = {"scale", "joints", "pieces"}
    maybe = {"stand", "garments", "back", "layers", "shoes", "pose"}
    if not isinstance(parts, dict) or set(parts) - maybe != known or parts["scale"] != SCALE:
        return (
            f"parts must have scale ({SCALE}), joints and pieces, maybe stand, garments, back, layers, shoes and pose, "
            "and nothing else"
        )
    if "layers" not in parts and (alone := {"shoes", "pose"} & set(parts)):
        return f"parts: {', '.join(sorted(alone))} without layers"
    joints, stand, pieces = parts["joints"], parts.get("stand", {}), parts["pieces"]
    if problem := _names_problem("joint", joints, JOINTS) or _names_problem("piece", pieces, PIECES):
        return problem
    off = [n for n, at in joints.items() if not isinstance(at, list) or [_on_picture(v) for v in at] != [True, True]]
    if off:
        return f"parts: the joint {off[0]} must be [x, y], from 0 to {MAX_PART}"
    if not isinstance(stand, dict) or set(stand) - set(PIECES) or not all(map(_number, stand.values())):
        return "parts: stand must be an angle in degrees by piece"
    for name, piece in pieces.items():
        if problem := _piece_problem(piece, colours):
            return f"parts: the piece {name}: {problem}"
    garments = parts.get("garments", [])
    return _garments_problem(garments, colours) or (
        _back_problem(parts["back"], len(garments), colours) if "back" in parts else None
    )


def _back_problem(back: object, garments: int, colours: int) -> str | None:
    """What is wrong with the back of a portrait's parts, whose front wears so many `garments` (None: nothing)."""
    if not isinstance(back, dict) or set(back) - {"garments", "hair"} != {"pieces"}:
        return "parts: back must have pieces, maybe garments and hair, and nothing else"
    if problem := _names_problem("piece", back["pieces"], PIECES):
        return problem.replace("parts:", "parts: back:", 1)
    worn = back.get("garments", [])
    if not isinstance(worn, list) or len(worn) != garments:
        return f"parts: back: garments must be a list of {garments}, one for each of the parts', in their order"
    pictures = [(f"the piece {name}", piece) for name, piece in back["pieces"].items()]
    pictures += [(f"garment {n}", garment) for n, garment in enumerate(worn, 1)]
    pictures += [("hair", back["hair"])] if "hair" in back else []
    for what, picture in pictures:
        if problem := _piece_problem(picture, colours):
            return f"parts: back: {what}: {problem}"
    return None


def _layers_problem(data: dict) -> str | None:  # noqa: PLR0911  the same
    """What is wrong with the layers of a portrait's parts, its shoes or its pose (None: nothing); the rest is sound."""
    parts, colours = data["parts"], len(data["palette"])
    layers = parts["layers"]
    if not isinstance(layers, list) or len(layers) not in LAYERS:
        return f"parts: layers must be a list of {LAYERS[0]} to {LAYERS[-1]}, from the outermost in"
    fronts = {n: (len(p["rows"][0]), len(p["rows"])) for n, p in parts["pieces"].items()}
    backs = {n: (len(p["rows"][0]), len(p["rows"])) for n, p in parts.get("back", {}).get("pieces", {}).items()}
    sizes = {"rows": (data["width"], data["height"]), "pieces": fronts} | ({"back": backs} if backs else {})
    for n, layer in enumerate(layers, 1):
        where = f"parts: layer {n}"
        if not isinstance(layer, dict) or not isinstance(layer.get("name", ""), str):
            return f"{where} must be an object, its name a string"
        if extra := sorted(set(layer) - {"name", "covers", *sizes}):
            return f"{where}: unknown {', '.join(extra)}"
        needed = {} if n == 1 else sizes  # the first's are the portrait's own
        if problem := _layer_pictures(layer, {k: v for k, v in sizes.items() if k in needed or k in layer}, colours):
            return f"{where}: {problem}"
        if n == len(layers):
            if "covers" in layer:
                return f"{where}: covers: the innermost never tears, so it has none"
        elif not isinstance(layer.get("covers"), dict) or set(layer["covers"]) != {"rows", "pieces"}:
            return f"{where}: no covers, or not its rows and its pieces alone"
        elif problem := _layer_pictures(layer["covers"], {k: sizes[k] for k in ("rows", "pieces")}, None):
            return f"{where}: covers: {problem}"
    return _shoes_problem(parts.get("shoes")) or _pose_problem(parts.get("pose"), data["width"], data["height"])


def _layer_pictures(  # noqa: PLR0911  the same
    layer: dict, sizes: dict, colours: int | None
) -> str | None:
    """What is wrong with the pictures, sized as `sizes`, of a layer or its covers (`colours` None); None: nothing."""
    for what, size in sizes.items():
        found = layer.get(what)
        if what == "rows":
            if found is None:
                return "no rows"
            if problem := _picture_problem(found, size, colours):
                return problem
            continue
        side = "the back's piece" if what == "back" else "the piece"
        if not isinstance(found, dict):
            return f"no {what}"
        if missing := [name for name in PIECES if name not in found]:
            return f"no {side[4:]} {', '.join(missing)}"
        if extra := sorted(set(found) - set(PIECES)):
            return f"unknown {side[4:]} {', '.join(extra)}"
        for name, rows in found.items():
            if problem := _picture_problem(rows, size[name], colours):
                return f"{side} {name}: {problem}"
    return None


def _picture_problem(rows: object, size: tuple[int, int], colours: int | None) -> str | None:
    """What is wrong with rows of the palette's `colours`, or of COVERED (None), sized `size` (None: nothing)."""
    if colours is not None:
        return _rows_problem(rows, *size, colours)
    width, height = size
    if not isinstance(rows, list) or [isinstance(r, str) and len(r) for r in rows] != [width] * height:
        return f"must be {height} rows of {width} characters"
    if set("".join(rows)) - {EMPTY, COVERED}:
        return f"its rows hold only {COVERED!r}, where the garment is, and {EMPTY!r}"
    return None


def _shoes_problem(shoes: object) -> str | None:
    """What is wrong with the shoes of a portrait's parts (None: nothing, or none)."""
    if shoes is None:
        return None
    if not isinstance(shoes, dict) or "from" not in shoes or set(shoes) - {"from", "fit"}:
        return "parts: shoes must have from, maybe fit, and nothing else"
    if type(shoes["from"]) is not int or not 0 <= shoes["from"] <= MAX_PART:
        return f"parts: shoes: from must be a row of the parts, from 0 to {MAX_PART}"
    if not _number(shoes.get("fit", 1)) or shoes.get("fit", 1) <= 0:
        return "parts: shoes: fit must be a number above 0"
    return None


def _pose_problem(pose: object, width: int, height: int) -> str | None:
    """What is wrong with the joints of the portrait's own pose, that its layers need (None: nothing)."""
    if not isinstance(pose, dict):
        return "parts: no pose, which the layers need"
    if problem := _names_problem("joint", pose, POSE_JOINTS):
        return problem.replace("parts:", "parts: pose:", 1)
    for name, at in pose.items():
        inside = isinstance(at, list) and [
            _number(v) and 0 <= v <= m for v, m in zip(at, (width, height), strict=False)
        ]
        if inside != [True, True] or len(at) != len(inside):
            return f"parts: pose: the joint {name} must be [x, y], in the portrait's pixels"
    return None


def _garments_problem(garments: object, colours: int) -> str | None:
    """What is wrong with the garments of a portrait's parts (None: nothing), naming the garment, counted from 1."""
    if not isinstance(garments, list):
        return "parts: garments must be a list, from the back to the front"
    for n, garment in enumerate(garments, 1):
        if problem := _garment_problem(garment, colours):
            return f"parts: garment {n}: {problem}"
    return None


def _garment_problem(garment: object, colours: int) -> str | None:
    """What is wrong with one garment (None: nothing)."""
    if not isinstance(garment, dict) or set(garment) - set(GARMENT_FLAGS) != GARMENT:
        return "it must have x, y, rows and follow, maybe behind and closed, and nothing else"
    if garment["follow"] not in FOLLOWS:
        return f"follow must be one of {', '.join(FOLLOWS)}, not {garment['follow']!r}"
    if not all(isinstance(garment.get(k, False), bool) for k in GARMENT_FLAGS):
        return "behind and closed must be true or false"
    if garment.get("closed") and (garment["follow"] != "both" or garment.get("behind")):
        return "a closed one must follow both legs and not be behind them"
    return _piece_problem({k: garment[k] for k in PICTURE}, colours)


def _names_problem(what: str, found: object, names: tuple[str, ...]) -> str | None:
    """What is wrong with the names of the parts' joints or pieces (None: they are exactly `names`)."""
    if not isinstance(found, dict):
        return f"parts: the {what}s must be an object by name"
    if missing := [n for n in names if n not in found]:
        return f"parts: no {what} {', '.join(missing)}"
    if extra := sorted(set(found) - set(names)):
        return f"parts: unknown {what} {', '.join(extra)}"
    return None


def _piece_problem(piece: object, colours: int) -> str | None:
    """What is wrong with one piece of a portrait's parts (None: nothing)."""
    if not isinstance(piece, dict) or set(piece) != set(PICTURE):
        return "it must have x, y and rows, and nothing else"
    rows = piece["rows"]
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], str) or not rows[0]:
        return "its rows must be a list of strings"
    width = len(rows[0])
    for at, side in ((piece["x"], width), (piece["y"], len(rows))):
        if type(at) is not int or not 0 <= at <= MAX_PART - side:
            return f"its place and size must be whole numbers within {MAX_PART} pixels"
    return _rows_problem(rows, width, len(rows), colours)


def _on_picture(v: object) -> bool:
    """Whether `v` is a joint's place across or down."""
    return _number(v) and 0 <= v <= MAX_PART


def _number(v: object) -> bool:
    """Whether `v` is a finite number."""
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
