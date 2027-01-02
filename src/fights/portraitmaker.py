"""A fighter's portrait from a full-body picture on a plain backdrop: the picture work of `fights-portrait`.

`make(picture, hints)` cuts the figure out (cut_out()), strips the lens fringe (figure_of()), puts skin and cloth on
their own tones in OKLab (tones()), and reduces it to ROWS rows and a small palette (reduce()). The face is only
suggested: each pixel is face or hair, never a blend, the face only soft skin tones from the render's own shading. No
eye, brow or mouth is ever drawn: at this size they read as a cartoon smile (docs/dev/web.md). A share of the palette is
the face's own.

Skin is told from cloth in one of two ways (tones()): by its colour, but for the `cloth` outlines of the hints; or, with
`skin` outlines, by place alone, which clothes of skin's colour need (a tan coat, white sleeves).

The numbers were tuned by eye on three renders, those of the cut on one whose figure is TUNED_H pixels tall. Every
figure is worked on WORK_H tall, so a length in "work pixels" means the same on any picture.

`fights.portraitparts` cuts the body's parts from a second picture with the same steps. Only `fights.portraiter`
imports this module, when it runs: Pillow, NumPy and SciPy are the extra `portraits`.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from fights.engine.portraits import (
    COLOUR,
    DIGITS,
    EMPTY,
    FACE_POINTS,
    FOLLOWS,
    GARMENT_FLAGS,
    JOINTS,
    LAYERS,
    MAX_RAISED,
    MAX_SIDE,
    OWN_COLOURS,
    PIECES,
    POSE_JOINTS,
    Portrait,
    digits_of,
)
from fights.engine.portraits import SCALE as PARTS_SCALE

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence
    from pathlib import Path

ROWS = 128  # a portrait's height: at 96 hands and lapels are a few blocks, at 192 it is no mosaic and the eyes show
WORK_H = 938  # the figure's height while it is worked on
TUNED_H = 1876  # the tuned render's figure: the cut's lengths are in its pixels
LIGHTNESS, A, B = 0, 1, 2  # OKLab's channels

# the cut
EDGE = 8  # the picture's border, read for the backdrop's colour
BACKDROP = 14  # a channel this far from the backdrop's is not backdrop
FLAT = 2.5  # ... and this near it is exactly backdrop (a hole's: grey cloth has texture)
HOLE = 1500  # a flat hole at least this large (TUNED_H's pixels) shows the backdrop, between an arm and the waist
PIECE = 0.01  # a loose piece under this share of the figure is dirt on the backdrop
FRINGE = 6  # the lens fringe's depth (TUNED_H's pixels): its colour is taken from further in
FILL = (3, 8, 20)  # ... from the nearest of these radii that has some (work pixels)
MIN_H = ROWS  # a figure under this is no figure
STRETCH = 0.1  # a T-pose's two pictures differ in width by a hair: the second is brought to the first's by this at most

# skin and cloth
SKIN_L, SKIN_A = 0.5, 0.012  # skin is lighter and redder than this
OWN_L = 0.3  # ... with `own_skin`, lighter than this
FACE_SHARE = 7  # with no hint the face is looked for in the figure's top 1/7
FACE_L = 0.6  # the lit skin whose median is the skin's hue
HUES = (40, 58)  # ... kept in this range, in degrees
SKIN_FROM, SKIN_SPAN = 0.55, 0.37  # the lightness laid on the skin's ramp
SKIN_DARK, SKIN_RISE = 0.58, 0.29  # the ramp's lightness, and
SKIN_CHROMA, SKIN_FADE = 0.074, 0.03  # its chroma, which falls as it lightens
CLOTH_L = 0.5  # pale cloth is lighter than this: its tint is mostly dropped
HAIR_FROM, HAIR_SPAN = 0.065, 0.12  # the lightnesses that the sheen of the `dark_hair` lies in, black in the picture,
HAIR_RISE, HAIR_BEND = 0.14, 0.55  # ... how much lighter its lightest gets, and the curve of what is between
HAIR_LINE, HAIR_SOFT = 5, 1.5  # ... a line of it is made this much wider, or the mosaic breaks it, and softened,
HAIR_RIM = 8  # ... so near the figure's edge it fades: the light there is the backdrop's (work pixels)
SHADE_GAIN, SHADE_REACH = 4, 0.1  # in `shade` a lightness this near the middle one's is this many times as far from it,
SHADE_DOWN, SHADE_UP, SHADE_SOFT = 0.2, 0.05, 6  # ... to so much darker or lighter, softened (work pixels)
HAIR_TINT = 0.3  # ... and of its colour this share is kept
PLAIN, STRAY = 15, 0.2  # a line in `plain_hair` thinner than this (work pixels) and lighter than this isn't hair,
PLAIN_CHROMA, PLAIN_ENDS = 0.04, 0.5  # ... nor is what has less colour than this and isn't as light as white cloth
HAIR_ENDS = (0.25, 0.4)  # ... and what is lighter than these, skin beside the hair, is less and less raised
CHROMA_CAP, CHROMA_OVER = 0.075, 0.35  # a chroma over the cap keeps this share of the excess

# with the `skin` outlines
CLOTHS = 12  # the like colours the tint is evened among
CLOTH_APART = np.array([0.6, 2.5, 2.5])  # how much a difference in each channel counts between two cloths
CLOTH_REACH = 0.06  # ... and how far apart they are still alike
VIVID_CAP, VIVID_OVER = 0.12, 0.5  # CHROMA_CAP and CHROMA_OVER here: a red stays red
WHITE_L = (
    0.8,
    0.86,
)  # cloth whose lightness about here is between these is more and more a white one: beige is under them
WHITE_TINT = (0.03, 0.06)  # ... and there a chroma under the first is dropped, over the second kept
WHITE_REACH = 14  # ... "about here": this far (work pixels)
HAND_CHROMA = 0.022  # skin in the outlines is more coloured than this: a cuff in one isn't skin
EVEN = 14  # the face's middling light is that of the skin this far about (work pixels)
DEEPEST = 0.3  # ... and no eye, brow or glasses is darker than it by more than this
FACE_LIT, FACE_RAISE = 0.8, 0.2  # a dim face's skin is lifted to this lightness, by this at most

# the reduction
LIFT = 0.13  # the darkest lightness: black clothes show on a dark floor
CONTRAST, FACE_CONTRAST = 0.35, 0.7  # the local contrast added, and in the face's box
COVERED = 0.45  # a pixel the figure covers more than this is drawn
STEPS = 5  # the pixel grid's offsets tried, a side
FACE_GAIN = 0.8  # the face's own light and shade kept
FACE_FLOOR, FACE_CEILING = 0.11, 0.05  # ... at most this far under and over its middle tone
DARK_FLOOR, DARK_GAIN = 0.05, 0.45  # ... and a dark skin's, where the same shade is a line across the face
FACE_LIFT = 0.055
FACE_SOFT = 0.35  # the face's light blurred over this many pixels for each SOFT_ROWS the figure has over SOFT_ROWS
SOFT_ROWS = 96
FACE_COLOURS = round(OWN_COLOURS * 5 / 16)  # the palette's share for the face: many browns left it two tones
LIT = 0.72  # the lit skin the face's hue is read from
MIN_LIT = 20  # ... when the face has this many such pixels, else its lighter half
APART = np.array([1, 2.2, 2.2])  # how much a difference in each channel counts
SEED = 1

# the preview
SCALE = 8
FLOOR = (38, 40, 44)

_LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
_LAB = np.array(
    [
        [0.2104542553, 0.793617785, -0.0040720468],
        [1.9779984951, -2.428592205, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.808675766],
    ]
)


class Mosaic(NamedTuple):
    """The figure on the mosaic's grid (reduce())."""

    v: np.ndarray  # each pixel's OKLab colour
    face: np.ndarray  # which are the face's,
    skin: np.ndarray  # mostly in the hints' `skin` outlines,
    on: np.ndarray  # drawn


class Made(NamedTuple):
    """A portrait, which colours of its palette were made for the face, and where on its mosaic's grid it was cut."""

    portrait: Portrait
    face: np.ndarray
    offset: tuple[float, float]  # the grid's (reduce())
    corner: tuple[int, int]  # the mosaic's row and column of the portrait's first


class PictureError(ValueError):
    """A picture no portrait can be made from, or bad hints; the message says why."""


class Box(NamedTuple):
    """The face's box, in work pixels."""

    x0: int
    y0: int
    x1: int
    y1: int


class Figure(NamedTuple):
    """The figure alone, WORK_H tall: its colours in OKLab, and how much of each pixel it covers (0 to 1)."""

    lab: np.ndarray
    cover: np.ndarray


def to_lab(rgb: np.ndarray) -> np.ndarray:
    """Colours in OKLab from sRGB (0 to 255)."""
    c = rgb / 255
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)  # noqa: PLR2004  sRGB's curve
    return np.cbrt(linear @ _LMS.T) @ _LAB.T


def to_rgb(lab: np.ndarray) -> np.ndarray:
    """Colours in sRGB (whole, 0 to 255) from OKLab."""
    linear = np.clip(((lab @ np.linalg.inv(_LAB).T) ** 3) @ np.linalg.inv(_LMS).T, 0, 1)
    c = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)  # noqa: PLR2004  sRGB's curve
    return (np.clip(c, 0, 1) * 255).round().astype(np.uint8)


# the hints both pictures take
LOOK = (
    "face",
    "face_outline",
    "face_light",
    "cloth",
    "skin",
    "own_skin",
    "lit_skin",
    "dark_hair",
    "sheen",
    "plain_hair",
    "grey",
    "shade",
)
BEHIND = (
    "cloth",
    "skin",
    "own_skin",
    "lit_skin",
    "dark_hair",
    "sheen",
    "plain_hair",
    "grey",
    "shade",
    "hair",
)  # ... and the T-pose from behind
WORN = ("layers", "shoes", "pose")  # ... and those of the layers, over all of their pictures


def _listed(names: Iterable[str]) -> str:
    """Those names as a message shows them."""
    return ", ".join(f"`{n}`" for n in names)


def check_hints(hints: object) -> dict:
    """A hints file's content, checked and rounded as `source` keeps it.

    `face`: the face's rough box, [left, top, right, bottom], and `face_outline`: exactly where it is; `face_light`:
    how light a dim one is made (0 to 1; FACE_LIT); outlines are lists of [x, y]; `cloth`: outlines round the cloth
    pale enough to be taken for skin, or `skin`: round the bare skin but the face's, everything else being cloth;
    `own_skin`: true, with `skin`: it keeps its own colour; `lit_skin`: true: skin so lit that the picture has it white
    is skin too, so no white cloth may be in its outlines; `dark_hair`: outlines round hair so dark that its sheen and
    its strands are lost: they are brought out, by the share `sheen` (0 to 1; 1) of the usual; `shade`: round cloth so
    bright that its folds are lost, brought out; `plain_hair`: round dark hair that the scalp or the backdrop shows
    through in thin lines: they become hair; `grey`: round what has no colour of its own, which the lens tinted;
    `t_pose`: the second picture's, and under it the third's, `back` (portraitparts.py); `layers`, `shoes` and `pose`:
    those of the sets of pictures with one garment less (portraitlayers.py); `close_up`: those of the face's own picture
    (portraitface.py), which the others don't read. All places are fractions of the figure's
    box. PictureError: anything else.
    """
    if not isinstance(hints, dict) or set(hints) - {*LOOK, "crown", "t_pose", "close_up", *WORN}:
        msg = f"hints: an object with {_listed(LOOK)}, `crown`, `t_pose`, `close_up`, {_listed(WORN)} only"
        raise PictureError(msg)
    out = _look_hints(hints)
    if "crown" in hints:
        [out["crown"]] = _fractions([hints["crown"]], 1, "crown")
        if _raised(out["crown"]) > MAX_RAISED:
            msg = "hints: crown is how far down the picture the top of the head is, a third at most"
            raise PictureError(msg)
    if "t_pose" in hints:
        out["t_pose"] = _t_pose_hints(hints["t_pose"])
    if "layers" in hints:
        if not isinstance(hints["layers"], list) or len(hints["layers"]) not in LAYERS:
            msg = f"hints: layers is a list of {LAYERS[0]} to {LAYERS[-1]}, from the outermost in"
            raise PictureError(msg)
        out["layers"] = [_layer_hint(v, n, len(hints["layers"])) for n, v in enumerate(hints["layers"], 1)]
    if "shoes" in hints:
        out["shoes"] = _shoes_hint(hints["shoes"])
    if "pose" in hints:
        pose = hints["pose"]
        if not isinstance(pose, dict) or set(pose) - set(POSE_JOINTS):
            msg = f"hints: pose is an object by joint: {', '.join(POSE_JOINTS)}"
            raise PictureError(msg)
        out["pose"] = {name: _fractions(v, 2, name) for name, v in pose.items()}
    if "close_up" in hints:
        out["close_up"] = _close_up_hint(hints["close_up"])
    return out


def _close_up_hint(hint: object) -> dict:
    """The hints of the face's own picture: its `points`, its `outline`, and maybe `glasses` and `tones`.

    `glasses`: true, dark frames, or "thin", ones thinner than a pixel of the face.
    `tones`: the `skin` and the `hair` to bring the picture's to.
    """
    if not isinstance(hint, dict) or set(hint) - {"glasses", "tones"} != {"points", "outline"}:
        msg = "hints: close_up is an object with `points` and `outline`, and maybe `glasses` and `tones`"
        raise PictureError(msg)
    points = hint["points"]
    if not isinstance(points, dict) or set(points) != set(FACE_POINTS):
        msg = f"hints: close_up: points is an object with {_listed(FACE_POINTS)}"
        raise PictureError(msg)
    out = {
        "points": {name: _fractions(points[name], 2, f"close_up's {name}") for name in FACE_POINTS},
        "outline": _outline(hint["outline"], "close_up's outline"),
    }
    at = out["points"]
    if at["left_eye"][0] >= at["right_eye"][0] or at["chin"][1] <= max(at["left_eye"][1], at["right_eye"][1]):
        msg = "hints: close_up: the chin is under the eyes, and the left eye (the picture's) left of the right one"
        raise PictureError(msg)
    if "glasses" in hint:
        if not isinstance(hint["glasses"], bool) and hint["glasses"] != "thin":
            msg = 'hints: close_up: glasses is true, false or "thin"'
            raise PictureError(msg)
        out["glasses"] = hint["glasses"]
    if "tones" in hint:
        tones = hint["tones"]
        if (
            not isinstance(tones, dict)
            or not tones
            or set(tones) - {"skin", "hair"}
            or not all(isinstance(c, str) and COLOUR.fullmatch(c) for c in tones.values())
        ):
            msg = "hints: close_up: tones is an object with `skin` and `hair`, or one of them, each #rrggbb"
            raise PictureError(msg)
        out["tones"] = dict(tones)
    return out


def _layer_hint(hint: object, n: int, of: int) -> dict:
    """The hints of layer `n` of so many: its `name`, what its garment `covers` in the portrait and in the T-pose.

    A layer but the first may have its own `cloth` or `skin` in each picture (without: the first's), and one between
    the first and the last `shoes`, round those it still wears, in both (and in the `back`, if they differ there).
    PictureError names the layer.
    """
    where = f"layer {n}"
    look = () if n == 1 else ("cloth", "skin")
    shod = ("shoes",) if 1 < n < of else ()

    def place(given: object, what: str, more: tuple[str, ...]) -> dict:
        if not isinstance(given, dict) or set(given) - {*look, *more}:
            msg = f"hints: {what} is an object with {_listed([*more, *look])} only"
            raise PictureError(msg)
        if {"cloth", "skin"} <= set(given):
            msg = f"hints: {what} has cloth or skin, not both"
            raise PictureError(msg)
        out = {k: [_outline(o, f"{what}'s {k}") for o in _some(given[k], what, k)] for k in look if k in given}
        if "covers" in more and n < of:
            if not given.get("covers"):
                msg = f"hints: {what} has no covers, the outlines of what its garment covers"
                raise PictureError(msg)
            out["covers"] = [_outline(o, f"{what}'s covers") for o in _some(given["covers"], what, "covers")]
        if given.get("shoes"):
            out["shoes"] = [_outline(o, f"{what}'s shoes") for o in _some(given["shoes"], what, "shoes")]
        return out

    out = place(hint, where, ("name", "covers", "t_pose", *shod))
    out["t_pose"] = place(hint.get("t_pose", {}), f"{where}'s t_pose", ("covers", "back", *shod))
    if ("shoes" in out) != ("shoes" in out["t_pose"]):
        msg = f"hints: {where} needs shoes in the portrait and in its t_pose"
        raise PictureError(msg)
    if look and "back" in hint.get("t_pose", {}):
        out["t_pose"]["back"] = place(hint["t_pose"]["back"], f"{where}'s back", shod)
    if "name" in hint:
        if not isinstance(hint["name"], str):
            msg = f"hints: {where}: its name must be a string"
            raise PictureError(msg)
        out["name"] = hint["name"]
    return out


def _some(v: object, where: str, key: str) -> list:
    """A list of the hints. PictureError: it isn't one."""
    if not isinstance(v, list):
        msg = f"hints: {where}: {key} must be a list of outlines"
        raise PictureError(msg)
    return v


def _shoes_hint(hint: object) -> dict:
    """The hints' `shoes`: how far down the T-pose they start (`from`), and maybe how firmly they sit (`fit`)."""
    if not isinstance(hint, dict) or "from" not in hint or set(hint) - {"from", "fit"}:
        msg = "hints: shoes is an object with `from`, how far down the T-pose they start, and maybe `fit`"
        raise PictureError(msg)
    out = {"from": _fractions([hint["from"]], 1, "shoes")[0]}
    if "fit" in hint:
        fit = hint["fit"]
        if not isinstance(fit, int | float) or isinstance(fit, bool) or not math.isfinite(fit) or fit <= 0:
            msg = "hints: shoes: fit must be a number above 0 (1: a slip-on, 1.8: a laced boot)"
            raise PictureError(msg)
        out["fit"] = fit
    return out


def _raised(crown: float) -> int:
    """How many rows an arm held up adds over the ROWS of the body, the head's top `crown` of the way down (0 to 1)."""
    return round(ROWS * crown / max(1 - crown, 1e-3))


def _look_hints(hints: dict) -> dict:
    """The LOOK of hints, a picture's own."""
    out: dict = {}
    if "face" in hints:
        out["face"] = _box(hints["face"], "face")
    if "face_outline" in hints:
        out["face_outline"] = _outline(hints["face_outline"], "face_outline")
    for key in ("cloth", "skin", "dark_hair", "plain_hair", "grey", "shade"):
        if key not in hints:
            continue
        if not isinstance(hints[key], list):
            msg = f"hints: {key} must be a list of outlines"
            raise PictureError(msg)
        out[key] = [_outline(o, key) for o in hints[key]]
    for key in ("sheen", "face_light"):
        if key in hints:
            [out[key]] = _fractions([hints[key]], 1, key)
    if "own_skin" in hints:
        if not isinstance(hints["own_skin"], bool) or "skin" not in hints:
            msg = "hints: own_skin is true or false, and needs skin, the outlines of the bare skin"
            raise PictureError(msg)
        out["own_skin"] = hints["own_skin"]
    if "lit_skin" in hints:
        if not isinstance(hints["lit_skin"], bool):
            msg = "hints: lit_skin is true or false"
            raise PictureError(msg)
        out["lit_skin"] = hints["lit_skin"]
    return out


def _outline(v: object, where: str) -> list[list[float]]:
    """An outline of the hints. PictureError: it isn't one."""
    if not isinstance(v, list) or len(v) < 3:  # noqa: PLR2004  a triangle at least
        msg = f"hints: {where} needs outlines of at least three [x, y] points"
        raise PictureError(msg)
    return [_fractions(p, 2, where) for p in v]


def _box(v: object, where: str) -> list[float]:
    """A box of the hints. PictureError: it isn't one."""
    x0, y0, x1, y1 = _fractions(v, 4, where)
    if x0 >= x1 or y0 >= y1:
        msg = f"hints: {where} must be [left, top, right, bottom]"
        raise PictureError(msg)
    return [x0, y0, x1, y1]


def _t_pose_hints(hints: object) -> dict:
    """The T-pose's hints.

    Its own LOOK, what differs from the usual `joints`, `outlines` and `stand`, the `garments` with their `hem` (how far
    down the legs the cloth ends), and the hints of the picture from behind, `back`.
    """
    known = {"joints": JOINTS, "outlines": PIECES, "stand": PIECES}
    if not isinstance(hints, dict) or set(hints) - {*LOOK, *known, "neck", "garments", "hem", "back"}:
        msg = f"hints: t_pose is an object with {_listed([*LOOK, *known, 'neck', 'garments', 'hem', 'back'])} only"
        raise PictureError(msg)
    out = _look_hints(hints)
    for key, names in known.items():
        if key not in hints:
            continue
        given = hints[key]
        if not isinstance(given, dict) or set(given) - set(names):
            msg = f"hints: t_pose's {key} are an object by name: {', '.join(names)}"
            raise PictureError(msg)
        out[key] = {name: _t_pose_hint(key, name, v) for name, v in given.items()}
    if "neck" in hints:
        out["neck"] = _outline(hints["neck"], "neck")
    if "hem" in hints:
        out["hem"] = _fractions([hints["hem"]], 1, "hem")[0]
    if "garments" in hints:
        garments = hints["garments"]
        if not isinstance(garments, list):
            msg = "hints: garments must be a list, from the back to the front"
            raise PictureError(msg)
        if garments and "hem" not in hints:
            msg = "hints: garments need hem, how far down the legs their cloth ends"
            raise PictureError(msg)
        out["garments"] = [_garment_hint(g, f"garment {n}") for n, g in enumerate(garments, 1)]
    if "back" in hints:
        out["back"] = _back_hints(hints["back"])
    return out


def _back_hints(hints: object) -> dict:
    """The hints of the T-pose from behind: its skin and cloth, and the outline of the hair that hangs over the back.

    Their places are on the picture mirrored, as the front has them.
    """
    if not isinstance(hints, dict) or set(hints) - set(BEHIND):
        msg = f"hints: back is an object with {_listed(BEHIND)} only"
        raise PictureError(msg)
    out = _look_hints(hints)
    if "hair" in hints:
        out["hair"] = _outline(hints["hair"], "hair")
    return out


def _garment_hint(garment: object, where: str) -> dict:
    """One garment of the hints: `outline`, `follow`, maybe `fill` (a box) and the file's flags."""
    known = {"outline", "follow", "fill", *GARMENT_FLAGS}
    if not isinstance(garment, dict) or set(garment) - known or not {"outline", "follow"} <= set(garment):
        msg = f"hints: {where} is an object with `outline`, `follow`, and maybe `fill`, {_listed(GARMENT_FLAGS)}"
        raise PictureError(msg)
    if garment["follow"] not in FOLLOWS:
        msg = f"hints: {where}: follow must be one of {', '.join(FOLLOWS)}"
        raise PictureError(msg)
    out = {"outline": _outline(garment["outline"], where), "follow": garment["follow"]}
    if "fill" in garment:
        out["fill"] = _box(garment["fill"], f"{where}'s fill")
    for flag in GARMENT_FLAGS:
        if not isinstance(garment.get(flag, False), bool):
            msg = f"hints: {where}: {flag} must be true or false"
            raise PictureError(msg)
        if garment.get(flag):
            out[flag] = True
    if out.get("closed") and (out["follow"] != "both" or "behind" in out):
        msg = f"hints: {where}: a closed one follows both legs and isn't behind them"
        raise PictureError(msg)
    return out


def _t_pose_hint(key: str, name: str, v: object) -> list | float:
    """One of the T-pose's hints: a joint's place, a piece's outline, or its angle in the portrait's pose."""
    if key == "joints":
        return _fractions(v, 2, name)
    if key == "stand":
        if not isinstance(v, int | float) or isinstance(v, bool) or not math.isfinite(v):
            msg = f"hints: stand's {name} must be an angle in degrees, not {v!r}"
            raise PictureError(msg)
        return v
    return _outline(v, name)


def _fractions(v: object, n: int, where: str) -> list[float]:
    """`v` as `n` numbers from 0 to 1, rounded. PictureError: anything else."""
    if (
        not isinstance(v, list)
        or len(v) != n
        or not all(isinstance(x, int | float) and not isinstance(x, bool) and 0 <= x <= 1 for x in v)
    ):
        msg = f"hints: {where} needs {n} fractions of the figure's box, from 0 to 1, not {v!r}"
        raise PictureError(msg)
    return [round(float(x), 5) for x in v]


def open_picture(path: str | Path) -> np.ndarray:
    """The picture's sRGB pixels, a transparent one laid on grey. PictureError: not a picture."""
    try:
        with Image.open(path) as im:
            rgba = im.convert("RGBA")
    except (OSError, Image.DecompressionBombError) as e:
        msg = f"{path}: can't read the picture ({e})"
        raise PictureError(msg) from e
    grey = Image.new("RGBA", rgba.size, (128, 128, 128, 255))
    return np.asarray(Image.alpha_composite(grey, rgba).convert("RGB"))


def _labelled(mask: np.ndarray, keep: Iterable[int], labels: np.ndarray) -> np.ndarray:
    """The pixels of `mask` whose label in `labels` is in `keep`."""
    chosen = np.zeros(labels.max() + 1, bool)
    chosen[list(keep)] = True
    return chosen[labels] & mask


def cut_out(rgb: np.ndarray) -> np.ndarray:
    """Where the figure is in the picture: what is not the backdrop's colour connected to the border.

    Large flat holes of exactly the backdrop's colour are out too, and so are loose specks. PictureError: no figure.
    """
    a = rgb.astype(np.float32)
    border = [a[:EDGE], a[-EDGE:], a[:, :EDGE], a[:, -EDGE:]]
    off = np.abs(a - np.median(np.concatenate([b.reshape(-1, 3) for b in border]), 0)).max(2)
    near = off <= BACKDROP
    labels, _ = ndi.label(near)
    outside = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    figure = ~_labelled(near, outside[outside > 0], labels)
    rows = np.flatnonzero(figure.any(1))
    if len(rows) < MIN_H:
        msg = "found no figure in the picture: it needs a full-body figure on a plain backdrop of another colour"
        raise PictureError(msg)
    scale = (rows[-1] + 1 - rows[0]) / TUNED_H
    flat = (off <= FLAT) & figure
    labels, _ = ndi.label(flat)
    large = np.flatnonzero(np.bincount(labels.ravel()) > HOLE * scale**2)
    holes = _labelled(flat, large[large > 0], labels)
    if holes.any():
        figure &= ~ndi.binary_dilation(holes, iterations=max(1, round(2 * scale)), mask=near)
    figure = ndi.binary_opening(figure)
    labels, _ = ndi.label(figure)
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    figure = _labelled(figure, np.flatnonzero(sizes > PIECE * sizes.max()), labels)
    if np.count_nonzero(figure.any(1)) < MIN_H:
        msg = f"found no figure in the picture: what stands out of the backdrop is under {MIN_H} pixels tall"
        raise PictureError(msg)
    return figure


def _blur(a: np.ndarray, r: float) -> np.ndarray:
    """`a` (rows, columns, channels) blurred across the picture."""
    return ndi.gaussian_filter(a.astype(np.float32), (r, r, 0), truncate=2.5)


def _resized(a: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """An 8-bit picture at `size` (width, height), each pixel the mean of what it covers."""
    return np.asarray(Image.fromarray(a).resize(size, Image.Resampling.BOX)).astype(float)


def box_of(mask: np.ndarray) -> Box:
    """The box round a mask, its far edges past its last row and column."""
    ys, xs = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    return Box(int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1)


def figure_of(
    rgb: np.ndarray, tall: int = WORK_H, wide: int | None = None, box: Box | None = None, mask: np.ndarray | None = None
) -> Figure:
    """The figure cut out, `tall` pixels tall, its outer pixels' colour taken from inside it.

    The lens leaves coloured edges. `wide`: the width it is brought to, if its own is within STRETCH of it. `box`: the
    part of the picture that is `tall` (None: the figure's own box). `mask`: where the figure is (None: cut_out()).
    """
    mask = cut_out(rgb) if mask is None else mask
    box = box or box_of(mask)
    here = np.s_[box.y0 : box.y1, box.x0 : box.x1]
    scale = (box.y1 - box.y0) / TUNED_H
    mask, rgb = mask[here], rgb[here]
    h, w = mask.shape
    across = max(1, round(w * tall / h))
    size = (wide if wide and abs(wide / across - 1) <= STRETCH else across, tall)
    deep = 2 * max(1, round(FRINGE * scale)) + 1
    inner = ndi.minimum_filter(mask, deep, mode="constant", cval=False)
    lab = to_lab(_resized(rgb, size))
    core = (_resized(inner.astype(np.uint8) * 255, size)[..., None] / 255 > 0.99) * 1.0  # noqa: PLR2004  wholly inside
    out, known = lab * core, core.copy()
    for r in FILL:
        colour, weight = _blur(lab * core, r), _blur(core, r)
        need = (known[..., 0] == 0) & (weight[..., 0] > 0.01)  # noqa: PLR2004  enough of the inside in reach
        out[need] = (colour / np.maximum(weight, 1e-6))[need]
        known[need] = 1
    left = known[..., 0] == 0
    out[left] = lab[left]
    return Figure(out, _resized(mask.astype(np.uint8) * 255, size) / 255)


def _skin_like(fig: Figure) -> np.ndarray:
    """The figure's pixels as light and as red as skin."""
    return (fig.lab[..., LIGHTNESS] > SKIN_L) & (fig.lab[..., A] > SKIN_A) & (fig.cover > 0.5)  # noqa: PLR2004  mostly figure


def _largest(mask: np.ndarray) -> np.ndarray | None:
    """The largest connected area of `mask` (None: it is empty)."""
    labels, n = ndi.label(mask)
    return labels == 1 + np.argmax(np.bincount(labels.ravel())[1:]) if n else None


def face_box(fig: Figure, hint: list[float] | None) -> Box | None:
    """The face's box: the hint's, else round the largest skin area of the figure's top 1/FACE_SHARE (None: none)."""
    h, w = fig.cover.shape
    if hint is not None:
        x0, y0, x1, y1 = hint
        return Box(int(x0 * w), int(y0 * h), max(int(x1 * w), int(x0 * w) + 1), max(int(y1 * h), int(y0 * h) + 1))
    top = _skin_like(fig)
    top[h // FACE_SHARE :] = False
    area = _largest(top)
    if area is None:
        return None
    ys, xs = np.nonzero(area)
    return Box(int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def _calm(fig: Figure) -> np.ndarray:
    """The colours with their tint evened over about three mosaic pixels among like lightnesses: the shading stays."""
    r = WORK_H / ROWS * 2.2
    light = fig.lab[..., LIGHTNESS]
    total, weight = np.zeros((*light.shape, 2)), np.zeros((*light.shape, 1))
    for at in np.linspace(0, 1, 9):
        like = np.exp(-(((light - at) / 0.09) ** 2))[..., None]
        inside = like * (fig.cover > 0.5)[..., None]  # noqa: PLR2004  mostly figure
        total += like * _blur(fig.lab[..., A:] * inside, r)
        weight += like * _blur(inside, r)
    tint = total / np.maximum(weight, 1e-6)
    chroma = np.hypot(tint[..., 0], tint[..., 1])[..., None]
    capped = tint / np.maximum(chroma, 1e-6) * (CHROMA_CAP + (chroma - CHROMA_CAP) * CHROMA_OVER)
    tint = np.where(chroma > CHROMA_CAP, capped, tint)
    tint *= np.clip((light - 0.2) / 0.35, 0.15, 1)[..., None]  # darks near neutral
    return np.concatenate([fig.lab[..., :1], tint], -1)


def _calm_by_cloth(fig: Figure) -> np.ndarray:
    """The colours with their tint evened among like colours, CLOTHS of them.

    A red jumper beside a brown coat as light as it stays red, where _calm() makes both one brown. The low tint of
    near-white cloth is dropped.
    """
    light = fig.lab[..., :1]
    on = fig.cover > 0.5  # noqa: PLR2004  mostly figure
    apart = fig.lab * CLOTH_APART
    some = apart[on][::7]  # enough to find the cloths by
    middles = [some[np.argmin(some[:, LIGHTNESS])]]
    while len(middles) < CLOTHS:
        middles.append(some[((some[:, None] - np.array(middles)) ** 2).sum(-1).min(1).argmax()])
    middles = np.array(middles)
    for _ in range(8):
        own = ((some[:, None] - middles) ** 2).sum(-1).argmin(1)
        middles = np.array([some[own == k].mean(0) if (own == k).any() else m for k, m in enumerate(middles)])
    r = WORK_H / ROWS * 1.5
    total, weight = 0, 0
    for middle in middles:
        like = np.exp(-((apart - middle) ** 2).sum(-1) / CLOTH_REACH**2)[..., None]
        inside = like * on[..., None]
        total = total + like * _blur(fig.lab[..., A:] * inside, r)
        weight = weight + like * _blur(inside, r)
    tint = np.where(weight > 1e-4, total / np.maximum(weight, 1e-6), fig.lab[..., A:])  # noqa: PLR2004  nothing like it near
    chroma = np.hypot(tint[..., 0], tint[..., 1])[..., None]
    capped = tint / np.maximum(chroma, 1e-6) * (VIVID_CAP + (chroma - VIVID_CAP) * VIVID_OVER)
    tint = np.where(chroma > VIVID_CAP, capped, tint)
    solid = on[..., None] * 1.0
    about = _blur(light * solid, WHITE_REACH) / np.maximum(_blur(solid, WHITE_REACH), 1e-3)
    white = np.clip((about - WHITE_L[0]) / (WHITE_L[1] - WHITE_L[0]), 0, 1)
    low = 1 - np.clip((chroma - WHITE_TINT[0]) / (WHITE_TINT[1] - WHITE_TINT[0]), 0, 1)
    tint = tint * (1 - white * low) * np.clip((light - 0.1) / 0.2, 0.15, 1)  # and darks near neutral
    return np.concatenate([light, tint], -1)


def within(fig: Figure, outlines: Iterable[Sequence[Sequence[float]]]) -> np.ndarray:
    """The figure's pixels inside outlines given as fractions of its box."""
    h, w = fig.cover.shape
    m = Image.new("L", (w, h))
    for outline in outlines:
        ImageDraw.Draw(m).polygon([(x * w, y * h) for x, y in outline], fill=255)
    return np.asarray(m) > 0


def plain(fig: Figure, hints: Mapping) -> Figure:
    """The figure with its `plain_hair` without the thin light lines in it, and what is in `grey` without colour.

    Those lines are the scalp's or the backdrop's, seen between the locks: they take the hair's own colour.
    """
    lab = fig.lab
    if hints.get("plain_hair"):
        face = within(fig, [hints["face_outline"]] if "face_outline" in hints else [])
        hair = within(fig, hints["plain_hair"]) & ~face
        light = lab[..., LIGHTNESS]
        dark = hair & (light < HAIR_ENDS[0])
        if dark.any():
            thin = ndi.grey_opening(np.where(hair, light, 0), (PLAIN, PLAIN)) < HAIR_ENDS[0]
            stray = hair & ndi.binary_dilation(hair & (light >= STRAY) & thin, iterations=2)
            grey = np.hypot(lab[..., A], lab[..., B]) < PLAIN_CHROMA  # the backdrop, between a lock and the cheek
            stray |= hair & ndi.binary_dilation(hair & (light >= STRAY) & (light < PLAIN_ENDS) & grey, iterations=2)
            lab = np.where(stray[..., None], np.median(lab[dark], 0), lab)
    if hints.get("grey"):
        lab = np.where(within(fig, hints["grey"])[..., None], lab * [1, 0, 0], lab)
    for outline in hints.get("shade", ()):
        lab = _shaded(lab, within(fig, [outline]) & (fig.cover > 0.9))  # noqa: PLR2004  all figure
    return Figure(lab, fig.cover)


def _shaded(lab: np.ndarray, cloth: np.ndarray) -> np.ndarray:
    """The figure's colours with the small differences of light in this `cloth` made larger: a red at its brightest.

    What is far from its middle lightness (a white edge, a black lace) stays as it is.
    """
    if not cloth.any():
        return lab
    light = lab[..., LIGHTNESS]
    middle = np.median(light[cloth])
    near = cloth & (np.abs(light - middle) < SHADE_REACH)
    solid = near[..., None] * 1.0
    soft = _blur(light[..., None] * solid, SHADE_SOFT) / np.maximum(_blur(solid, SHADE_SOFT), 1e-3)
    moved = np.clip((soft[..., 0] - middle) * SHADE_GAIN, -SHADE_DOWN, SHADE_UP)
    out = lab.copy()
    out[..., LIGHTNESS] = np.where(near, middle + moved, light)
    return out


def combed(fig: Figure, hints: Mapping) -> Figure:
    """The figure after plain(), with the sheen of its `dark_hair`, nearly black in the picture, made lighter."""
    fig = plain(fig, hints)
    if not hints.get("dark_hair"):
        return fig
    light = fig.lab[..., LIGHTNESS]
    face = within(fig, [hints["face_outline"]] if "face_outline" in hints else [])
    hair = within(fig, hints["dark_hair"]) & ~face
    hair = hair * (1 - np.clip((light - HAIR_ENDS[0]) / (HAIR_ENDS[1] - HAIR_ENDS[0]), 0, 1))
    sheen = np.clip((light - HAIR_FROM) / HAIR_SPAN, 0, 1) * hair
    sheen = _blur(ndi.grey_dilation(sheen, (HAIR_LINE, HAIR_LINE))[..., None], HAIR_SOFT)[..., 0]
    solid = np.pad(fig.cover > 0.9, 1)  # noqa: PLR2004  all figure
    inner = np.clip(ndi.distance_transform_edt(solid)[1:-1, 1:-1] / HAIR_RIM, 0, 1)
    lab = fig.lab * np.stack([np.ones_like(hair), *[1 - (1 - HAIR_TINT) * hair] * 2], -1)
    lab[..., LIGHTNESS] += hints.get("sheen", 1) * HAIR_RISE * sheen**HAIR_BEND * hair * inner
    return Figure(lab, fig.cover)


def _lit(fig: Figure, face: np.ndarray) -> np.ndarray:
    """The lit skin of a face's pixels: neither its shadows and features nor its lips."""
    light, a, _ = np.moveaxis(fig.lab, -1, 0)
    return face & (light > np.median(light[face]) - 0.09) & (a < np.median(a[face]) + 0.03)


def skin_hue(fig: Figure, area: np.ndarray | None) -> float | None:
    """The hue of the skin of a figure whose face is `area`, for its picture from behind (None: no face)."""
    return _hue(np.median(fig.lab[_lit(fig, area)], 0)) if area is not None and area.any() else None


def look(
    fig: Figure, hints: Mapping, face: Box | None, hue: float | None = None
) -> tuple[np.ndarray, np.ndarray | None]:
    """The figure's colours, skin and cloth told apart, and the face's own pixels (None: no face).

    `hue`: its skin's where no face is seen to tell it (skin_hue()).
    """
    fig = combed(fig, hints)
    own = within(fig, [hints["face_outline"]]) & (fig.cover > 0.5) if "face_outline" in hints else None  # noqa: PLR2004  mostly figure
    if "skin" in hints:
        area = own if own is not None else face_area(fig, face)
        how = {"own": hints.get("own_skin", False), "white": hints.get("lit_skin", False)}
        how["face_light"] = hints.get("face_light", FACE_LIT)
        return _outlined(fig, within(fig, hints["skin"]), area, hue=hue, **how), area
    colours = tones(fig, hints, face, hue)
    return colours, own if own is not None else face_area(Figure(colours, fig.cover), face)


def look_beside(
    fig: Figure,
    cloth: Sequence,
    area: np.ndarray | None,
    hue: float | None = None,
    *,
    own: bool = False,
    white: bool = False,
) -> np.ndarray:
    """The figure's colours when the hints say where cloth is (`cloth`, outlines): all else of skin's colour is skin.

    `own`: it keeps its own colour; `white`: it is skin where the light leaves it no colour too.
    """
    return _outlined(fig, ~within(fig, cloth), area, own=own, hue=hue, white=white)


def _ramp(light: np.ndarray, hue: float) -> np.ndarray:
    """Skin's tones: the lightness laid on the skin's ramp, of one hue (radians)."""
    t = np.clip((light - SKIN_FROM) / SKIN_SPAN, 0, 1)
    chroma = SKIN_CHROMA - SKIN_FADE * t
    return np.stack([SKIN_DARK + SKIN_RISE * t, chroma * math.cos(hue), chroma * math.sin(hue)], -1)


def _hue(colour: np.ndarray) -> float:
    """The hue of a skin's colour, in radians, kept within HUES."""
    return min(max(math.atan2(colour[B], colour[A]), math.radians(HUES[0])), math.radians(HUES[1]))


def _outlined(
    fig: Figure,
    places: np.ndarray,
    area: np.ndarray | None,
    *,
    own: bool = False,
    hue: float | None = None,
    white: bool = False,
    face_light: float = FACE_LIT,
) -> np.ndarray:
    """The figure's colours when the hints say where skin is.

    The skin of `places` and the face, `area`, go on skin's tones, everything else keeps its own colour. Those tones
    are a fair skin's: with `own` skin keeps its colour too, and the face is of its own, no lighter. `hue`: the skin's
    where there is no face. `white`: what the light left without a colour in `places` is skin too, not a cuff.
    `face_light`: a dimmer face is lifted to it.

    What is darker than the face's skin about it (eyes, brows, glasses) keeps only a shade of it, softly: no feature is
    drawn, and the face isn't flat.
    """
    light, a, b = np.moveaxis(fig.lab, -1, 0)
    face = area if area is not None else np.zeros_like(places)
    calm = _calm_by_cloth(fig)
    hue, tint = math.radians(sum(HUES) / 2) if hue is None else hue, np.zeros(2)
    if face.any():
        lit = _lit(fig, face)
        middle = np.median(fig.lab[lit], 0)
        hue, tint = _hue(middle), np.median(calm[lit], 0)[A:]
        some = lit[..., None] * 1.0
        even = (_blur(light[..., None] * some, EVEN) / np.maximum(_blur(some, EVEN), 1e-3))[..., 0]
        lift = 0 if own else min(max(face_light - middle[LIGHTNESS], 0), FACE_RAISE)
        light = np.where(face, np.maximum(light, even - DEEPEST) + lift, light)
    bare = places & (light > (OWN_L if own else SKIN_L))
    if not white:
        bare &= (a > SKIN_A) & (np.hypot(a, b) > HAND_CHROMA)
    if own:
        if bare.any():  # a face lit in a stronger colour than the body's is brought to its
            tint = tint * min(1, np.median(np.hypot(*calm[bare][:, A:].T)) / max(np.hypot(*tint), 1e-3))
        flat = np.concatenate([light[..., None], np.broadcast_to(tint, (*light.shape, 2))], -1)
        return np.where(face[..., None], flat, calm)
    bare = (bare | face) & (fig.cover > 0.5)  # noqa: PLR2004  mostly figure
    skin = np.where(face, 1, _blur(bare[..., None] * 1.0, 1.5)[..., 0])[..., None]
    return calm * (1 - skin) + _ramp(light, hue) * skin


def tones(fig: Figure, hints: Mapping, face: Box | None, hue: float | None = None) -> np.ndarray:
    """The figure's colours calmed, and with hints skin, found by its colour, and pale cloth told apart.

    The skin then goes on one ramp of the face's hue and the pale cloth near neutral. By colour alone a pale top and
    the skin beside it are the same thing, so without hints this step is left out.
    """
    calm = _calm(fig)
    if not hints:
        return calm
    cloth = within(fig, hints.get("cloth", ()))
    light = fig.lab[..., LIGHTNESS]
    hue = math.radians(sum(HUES) / 2) if hue is None else hue
    if face is not None:
        lit = fig.lab[face.y0 : face.y1, face.x0 : face.x1]
        lit = lit[lit[..., LIGHTNESS] > FACE_L]
        if len(lit):
            hue = _hue(np.median(lit, 0))
    bare = (~cloth & (light > SKIN_L) & (fig.cover > 0.5))[..., None] * 1.0  # noqa: PLR2004  mostly figure
    skin = _blur(bare, 1.5) * ~cloth[..., None]
    pale = (cloth & (light > CLOTH_L))[..., None]
    return np.where(pale, calm * [1, 0.45, 0.6] + [0.02, 0, 0], calm) * (1 - skin) + _ramp(light, hue) * skin


def face_area(fig: Figure, face: Box | None) -> np.ndarray | None:
    """The face's own pixels: the largest skin area about its box, its eyes and mouth filled in (None: no face)."""
    if face is None:
        return None
    h, w = fig.cover.shape
    about = np.s_[max(0, face.y0 - 8) : min(h, face.y1 + 8), max(0, face.x0 - 8) : min(w, face.x1 + 8)]
    skin = np.zeros_like(fig.cover, bool)
    skin[about] = _skin_like(fig)[about]
    area = _largest(skin)
    if area is None:
        return None
    y, x = np.mgrid[-13:14, -13:14]
    return ndi.binary_fill_holes(ndi.binary_closing(area, x * x + y * y <= 13 * 13))


class Grid:
    """The mosaic's pixel grid laid over the figure at an offset: mean() reads a picture's pixels through it."""

    def __init__(self, shape: tuple[int, int], dx: float, dy: float, tall: int = ROWS) -> None:
        """The grid, `tall` rows over a figure of this shape, the figure `dx`, `dy` work pixels into it."""
        h, w = shape
        self.px = h / tall
        self.dx, self.dy = dx, dy
        self.cols = math.ceil(w / self.px) + 1
        self.ys = np.clip((np.arange(tall + 2) * self.px - dy).astype(int), 0, h)
        self.xs = np.clip((np.arange(self.cols + 1) * self.px - dx).astype(int), 0, w)

    def mean(self, total: np.ndarray) -> np.ndarray:
        """The mean of each mosaic pixel, of a picture given as its running sums (sums())."""
        rows = total[self.ys[1:]] - total[self.ys[:-1]]
        return (rows[:, self.xs[1:]] - rows[:, self.xs[:-1]]) / self.px**2

    def row(self, y: float) -> int:
        """The row of the mosaic a work pixel's row falls in."""
        return int((y + self.dy) / self.px)

    def col(self, x: float) -> int:
        """The column of the mosaic a work pixel's column falls in."""
        return int((x + self.dx) / self.px)


def sums(a: np.ndarray) -> np.ndarray:
    """The running sums of `a` down and across, a row and a column of zeros first (Grid.mean())."""
    return np.pad(a.cumsum(0).cumsum(1), ((1, 0), (1, 0), (0, 0)))


def reduce(
    toned: Figure, face: Box | None, area: np.ndarray | None, skin: np.ndarray | None = None, tall: int = ROWS
) -> Mosaic:
    """The figure on the mosaic's grid (reduced(), without the offset)."""
    return reduced(toned, face, area, skin, tall)[0]


def reduced(  # noqa: PLR0917  the figure, its face, its skin and the grid
    toned: Figure,
    face: Box | None,
    area: np.ndarray | None,
    skin: np.ndarray | None = None,
    tall: int = ROWS,
    offset: tuple[float, float] | None = None,
) -> tuple[Mosaic, tuple[float, float]]:
    """The figure on the mosaic's grid, its face `area` suggested; `skin`: the hints' outlines of it.

    Of the grid's offsets the one that shows the most contrast in the face is kept (`face` None: no offset, or the
    `offset` given: another picture's, for the same grid); it comes back too. `tall`: the rows the figure takes.
    """
    colours, cover = toned
    px = cover.shape[0] / tall
    solid = cover[..., None]
    around = _blur(colours * solid, px * 1.6) / np.maximum(_blur(solid, px * 1.6), 1e-3)
    contrast = np.full(cover.shape, CONTRAST)
    if face is not None:
        contrast[face.y0 : face.y1, face.x0 : face.x1] = FACE_CONTRAST
    crisp = colours + (colours - around) * contrast[..., None] * [1, 0.15, 0.15]
    covered, painted = sums(solid), sums(crisp * solid)
    best = None
    offsets = np.arange(0, px, max(1, px / STEPS)) if face is not None else (0.0,)
    downs, acrosses = (offsets, offsets) if offset is None else ((offset[0],), (offset[1],))
    for dy in downs:
        for dx in acrosses:
            grid = Grid(cover.shape, dx, dy, tall)
            on = grid.mean(covered)[..., 0]
            if offset is None and np.count_nonzero((on > COVERED).any(1)) > tall:
                continue  # the offset spreads the figure over one row more
            v = grid.mean(painted) / np.maximum(on, 1e-3)[..., None]
            rows, cols = slice(0, 0), slice(0, 0)
            if face is not None:
                rows = slice(grid.row(face.y0), grid.row(face.y1) + 1)
                cols = slice(grid.col(face.x0), grid.col(face.x1) + 1)
            score = v[rows, cols, LIGHTNESS].std() if face is not None else 0
            if best is None or score > best[0]:
                best = (score, v, on, grid)
    _, v, on, grid = best  # the first offset, none, always fits
    v[..., LIGHTNESS] = np.clip(v[..., LIGHTNESS], 0, 1.02)
    v[..., LIGHTNESS] = LIFT + (1 - LIFT) * v[..., LIGHTNESS]
    drawn = on > COVERED
    none = np.zeros_like(drawn)
    places = none if skin is None else grid.mean(sums(skin[..., None] * 1.0))[..., 0] >= 0.5  # noqa: PLR2004  mostly inside
    if area is None:
        return Mosaic(v, none, places, drawn), (grid.dy, grid.dx)
    return Mosaic(*_suggest(v, toned, area, grid, soft=FACE_SOFT * (WORK_H / px / SOFT_ROWS - 1)), places, drawn), (
        grid.dy,
        grid.dx,
    )


def _suggest(
    v: np.ndarray, toned: Figure, area: np.ndarray, grid: Grid, *, soft: float
) -> tuple[np.ndarray, np.ndarray]:
    """`v` with the face suggested: (the colours, which pixels are the face's).

    A pixel the face touches is all face or all what is round it, whichever covers more of it; a face pixel is a skin
    tone, its lightness the render's own, softened and kept near the middle one; `soft` (mosaic pixels) blurs it
    more: at a finer detail than the portrait's the eyes and the mouth would come through as features.
    """
    colours, cover = toned
    inside, outside = (area * cover)[..., None], (cover * ~area)[..., None]
    has_in, has_out = grid.mean(sums(inside)), grid.mean(sums(outside))
    skin = grid.mean(sums(colours * inside)) / np.maximum(has_in, 1e-3)
    other = grid.mean(sums(colours * outside)) / np.maximum(has_out, 1e-3)
    touched = has_in[..., 0] > 0.02  # noqa: PLR2004  a trace of the face
    is_face = touched & (has_in >= has_out)[..., 0]
    light = skin[..., LIGHTNESS]
    if soft:
        own = is_face * 1.0
        light = ndi.gaussian_filter(light * own, soft) / np.maximum(ndi.gaussian_filter(own, soft), 1e-3)
    middle = np.median(light[is_face]) if is_face.any() else SKIN_L
    lit = colours[area & (colours[..., LIGHTNESS] > LIT)]
    dark = len(lit) < MIN_LIT
    floor, gain = (DARK_FLOOR, DARK_GAIN) if dark else (FACE_FLOOR, FACE_GAIN)
    light = np.clip(middle + (light - middle) * gain, middle - floor, middle + FACE_CEILING) + FACE_LIFT
    if dark:  # a darker skin: its lighter half
        lit = colours[area]
        lit = lit[lit[..., LIGHTNESS] >= np.median(lit[..., LIGHTNESS])]
    hue = math.atan2(np.median(lit[:, B]), np.median(lit[:, A]))
    chroma = np.median(np.hypot(lit[:, A], lit[:, B]))
    # a fair skin's shade is redder; a dark one's would look like blood: it only darkens
    chroma = chroma * light / (middle + FACE_LIFT) if dark else chroma + (middle + FACE_LIFT - light) * 0.16
    tone = np.stack([light, chroma * math.cos(hue), chroma * math.sin(hue)], -1)
    out = np.where(touched[..., None], np.where(is_face[..., None], tone, other), v)
    out[touched, LIGHTNESS] = LIFT + (1 - LIFT) * out[touched, LIGHTNESS]
    return out, is_face


def _palettes(m: Mosaic, others: Sequence[Mosaic] = ()) -> tuple[np.ndarray, np.ndarray]:
    """The palette of a mosaic (OKLab), of these `others` too, and which of its colours are the face's own.

    The others are at the parts' detail: the first's pixels count as many times.
    """
    times = PARTS_SCALE**2 if others else 1
    face = np.concatenate([np.repeat(m.v[m.face & m.on], times, 0), *(o.v[o.face & o.on] for o in others)])
    rest = np.concatenate([np.repeat(m.v[~m.face & m.on], times, 0), *(o.v[~o.face & o.on] for o in others)])
    own = palette_for(face, FACE_COLOURS)
    others = palette_for(rest, OWN_COLOURS - len(own))
    return np.concatenate([own, others]), np.arange(len(own) + len(others)) < len(own)


def palette_for(colours: np.ndarray, most: int) -> np.ndarray:
    """At most `most` colours for these pixels, by k-means in OKLab from a fixed seed (the same every time)."""
    y = colours * APART
    if not len(y):
        return y
    seeds = [y[0]]
    while len(seeds) < most:
        apart = ((y[:, None] - np.array(seeds)) ** 2).sum(-1).min(1)
        if apart.max() <= 0:
            break  # fewer colours than that
        seeds.append(y[apart.argmax()])
    middles = np.array(seeds)
    for _ in range(25):
        own = ((y[:, None] - middles) ** 2).sum(-1).argmin(1)
        middles = np.array([y[own == i].mean(0) if (own == i).any() else m for i, m in enumerate(middles)])
    return middles / APART


def digits(ink: np.ndarray, on: np.ndarray) -> list[str]:
    """A picture's rows as a portrait's file has them: a digit for each pixel's palette number, EMPTY where not `on`."""
    return [
        "".join(DIGITS[i] if there else EMPTY for i, there in zip(*row, strict=True))
        for row in zip(ink, on, strict=True)
    ]


def nearest(v: np.ndarray, palette: np.ndarray) -> np.ndarray:
    """The number of the palette's colour nearest to each of `v`'s (both OKLab)."""
    return (((v[..., None, :] - palette) * APART) ** 2).sum(-1).argmin(-1)


def coloured(m: Mosaic, palette: np.ndarray, own: np.ndarray) -> np.ndarray:
    """The number of each pixel's colour in the palette (OKLab).

    It is the nearest, a face's pixel among the face's `own` and any other among the rest, but in the outlines of skin,
    where a hand may take the face's.
    """
    far = (((m.v[..., None, :] - palette) * APART) ** 2).sum(-1)
    barred = m.face[..., None] != own
    barred[m.skin & ~m.face] = False
    return np.where(barred, np.inf, far).argmin(-1)


def make(rgb: np.ndarray, hints: Mapping | None = None, others: Sequence[Mosaic] = ()) -> Made:
    """The portrait of the figure in the picture, with the hints (check_hints()'s) in its `source`.

    From the head's top down it takes ROWS rows; an arm over it (the hints' `crown`) takes more, `raised`. `others`:
    more pictures of the fighter that will be drawn in its palette, chosen from them all. PictureError: no figure in it,
    or one too wide.
    """
    hints = dict(hints or {})
    raised = _raised(hints.get("crown", 0))
    tall = ROWS + raised
    fig = figure_of(rgb, round(WORK_H * tall / ROWS))
    face = face_box(fig, hints.get("face"))
    colours, area = look(fig, hints, face)
    mosaic, offset = reduced(Figure(colours, fig.cover), face, area, within(fig, hints.get("skin", ())), tall)
    drawn = mosaic.on
    palette, faces = _palettes(mosaic, others)
    own = coloured(mosaic, palette, faces)
    ys, xs = np.flatnonzero(drawn.any(1)), np.flatnonzero(drawn.any(0))
    width = int(xs[-1] - xs[0]) + 1
    if width > MAX_SIDE:
        msg = f"the figure is too wide for its height: {width} pixels across at {ROWS} tall, {MAX_SIDE} at most"
        raise PictureError(msg)
    pixels = [
        [f"#{r:02x}{g:02x}{b:02x}" if on else EMPTY for (r, g, b), on in zip(line, there, strict=True)]
        for line, there in zip(to_rgb(palette)[own], drawn, strict=True)
    ]
    face_colours = {f"#{r:02x}{g:02x}{b:02x}" for r, g, b in to_rgb(palette[faces])}
    cropped = [line[xs[0] : xs[-1] + 1] for line in pixels[ys[0] : ys[-1] + 1]]
    # a head thinner than a pixel leaves the first row empty: the feet stay on the last
    above = tall - len(cropped)
    cropped = [[EMPTY] * width] * above + cropped
    seen = {f"#{r:02x}{g:02x}{b:02x}" for r, g, b in to_rgb(palette)} if others else {c for r in cropped for c in r}
    used = sorted(seen - {EMPTY}, key=lambda c: (_light(c), c))
    digit = {EMPTY: EMPTY, **{c: DIGITS[i] for i, c in enumerate(used)}}
    rows = tuple("".join(digit[c] for c in line) for line in cropped)
    portrait = Portrait(width, tall, tuple(used), rows, source=hints, raised=raised)
    corner = (int(ys[0]) - above, int(xs[0]))
    return Made(portrait, np.array([c in face_colours for c in used]), offset, corner)


def _light(colour: str) -> float:
    """The lightness of a `#rrggbb` colour (the palette's order)."""
    return float(to_lab(np.array(list(bytes.fromhex(colour[1:])), float))[LIGHTNESS])


def preview(portrait: Portrait) -> Image.Image:
    """The portrait enlarged on a floor's grey, with a card's black rim."""
    return enlarged(portrait.rows, portrait.palette)


def enlarged(rows: Sequence[str], palette: Sequence[str]) -> Image.Image:
    """A picture's rows of palette digits enlarged on a floor's grey, with a card's black rim."""
    size = (len(rows[0]) + 2, len(rows) + 2)
    ink = np.full((size[1], size[0], 3), FLOOR, np.uint8)
    on = np.array([[False] * size[0], *([False, *(c != EMPTY for c in r), False] for r in rows), [False] * size[0]])
    ink = np.kron(ink, np.ones((SCALE, SCALE, 1), np.uint8))
    big = np.kron(on, np.ones((SCALE, SCALE), bool))
    ink[ndi.binary_dilation(big, np.ones((3, 3), bool), iterations=SCALE // 2)] = 0
    image = Image.fromarray(ink)
    numbers = digits_of(len(palette))
    for y, row in enumerate(rows, 1):
        for x, c in enumerate(row, 1):
            if c != EMPTY:
                box = [x * SCALE, y * SCALE, (x + 1) * SCALE - 1, (y + 1) * SCALE - 1]
                ImageDraw.Draw(image).rectangle(box, fill=palette[numbers[c]])
    return image
