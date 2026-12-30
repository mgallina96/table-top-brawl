"""A portrait's `parts` from a T-pose: the second picture of `fights-portrait --t-pose` (map-3d-ragdoll).

`mosaic_of(rgb, hints)` runs the portrait's own steps (`fights.portraitmaker`) at SCALE times the detail, and
`cut(pose, hints, palette)` puts it in the portrait's palette, then cuts the ten pieces out along OUTLINES and names the
JOINTS between them, both fractions of the figure's box: a T-pose is regular enough for one set, and hints replace what
differs. The hair over the shoulders goes with the head and what it covered on the torso is filled in; bare arms keep
skin alone; each piece is its largest patch. The face follows the portrait's rule: soft skin tones, no eye, brow or
mouth.

What hangs from the hips (a skirt, a coat's panels and its lining) is cut too, by the hints alone, as `garments`; the
thighs it hides are made up from the leg just under it (_Under).

A third picture, the T-pose from behind (`--t-pose-back`, real-backs), gives the same body's back. It is mirrored
(`behind()`), so one set of outlines, joints and garment nets serves both sides, and each piece is moved the few pixels
that make it cover its front best: two renders of one pose are never quite the same.

`preview()` shows the pieces, and the figure in some of the falls' poses. The falls themselves are the web client's
(`web/client/src/map3d/ragdoll.ts`); POSES are angles taken from it.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from fights import portraitmaker as PM
from fights.engine.portraits import DIGITS, EMPTY, GARMENT_FLAGS, MAX_PART, PIECES, SCALE, SIDES, Portrait

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

TALL = PM.ROWS * SCALE  # the T-pose's height, in the parts' pixels
# where the parts turn, and round what each piece is cut: fractions of the figure's box, tuned on one T-pose. The
# outlines overlap past each joint, or a gap opens where it bends
JOINTS = {
    "neck": (0.504, 0.148),
    "pelvis": (0.504, 0.397),
    "left_shoulder": (0.431, 0.176),
    "left_elbow": (0.227, 0.178),
    "left_hip": (0.455, 0.425),
    "left_knee": (0.45, 0.702),
    "right_shoulder": (0.577, 0.176),
    "right_elbow": (0.782, 0.178),
    "right_hip": (0.554, 0.425),
    "right_knee": (0.56, 0.702),
}
OUTLINES = {
    "head": (
        *((0.388, -0.008), (0.62, -0.008), (0.62, 0.154), (0.568, 0.174)),
        *((0.539, 0.134), (0.469, 0.134), (0.44, 0.174), (0.388, 0.154)),
    ),
    "torso": (
        *((0.427, 0.12), (0.581, 0.12), (0.594, 0.217), (0.62, 0.391), (0.62, 0.441)),
        *((0.504, 0.494), (0.388, 0.441), (0.388, 0.391), (0.414, 0.217)),
    ),
    "left_upper_arm": ((0.212, 0.142), (0.442, 0.142), (0.427, 0.205), (0.212, 0.205)),
    "left_lower_arm": ((-0.017, 0.142), (0.242, 0.142), (0.242, 0.217), (-0.017, 0.217)),
    "left_upper_leg": ((0.373, 0.397), (0.504, 0.397), (0.504, 0.718), (0.373, 0.718)),
    "left_lower_leg": ((0.373, 0.687), (0.505, 0.687), (0.505, 1.026), (0.373, 1.026)),
    "right_upper_arm": ((0.797, 0.142), (0.566, 0.142), (0.581, 0.205), (0.797, 0.205)),
    "right_lower_arm": ((1.033, 0.142), (0.767, 0.142), (0.767, 0.217), (1.033, 0.217)),
    "right_upper_leg": ((0.505, 0.397), (0.635, 0.397), (0.635, 0.718), (0.505, 0.718)),
    "right_lower_leg": ((0.506, 0.687), (0.635, 0.687), (0.635, 1.026), (0.506, 1.026)),
}
STAND = {"left_upper_arm": -80, "right_upper_arm": 80}  # with no hint: the arms hang down
HAIR_ENDS = 0.254  # hair below this is not looked for: under the shoulders the same colour is a belt
CHEST_ENDS = 0.34  # the chest, from there to here
HAIR_SHARE = 0.01  # a colour is the hair's when it takes this share of the head outside the face
SAME_CLOTH = 0.5  # the chest under the hair is this much in its colours: cloth and hair can't be told apart
BARE = 0.5  # an arm is bare when this share of it is skin
SKIN_CHROMA, SKIN_LIGHT = 0.025, 0.5  # skin is more coloured and lighter than this
COLLAR = 0.8  # ... and the hair's colours are read down to this share of the face's height
VOTERS = 7  # what the hair hid is filled in with the commonest colour of squares this wide
HAIR_EDGE = 3  # with `skin` hints: the torso's pixels this near the hair or the face are filled in too
LEAST = 12  # a piece of fewer pixels is none
REACH = 7  # a back's piece is moved by this many pixels at most, each way,
NEARER = 0.0005  # ... and a pixel more must gain this much of the cover
MATCH = 0.5  # one that covers less than this of its front is of another pose
LOCK = 0.3  # a patch of hair at least this share of the largest is hair too: two braids
LOCKS = 3  # what the hair hid of the back is filled in this far past its edge too
LEVEL = 1.5  # an arm held out level is this many times longer than thick
# the made-up thighs, in pixels of the parts at 96 rows a portrait, and the lining
PER = TALL / (96 * SCALE)
UNDER = round(2 * PER)  # the leg is read from this far under the hem: the cloth's edge and shadow are over it,
FOLD = round(8 * PER)  # ... in a stretch this long, back and forth, so no seam shows
TRIM = round(2 * PER)  # ... without its edges
LINING_HEM, LINING_DARK = 0.022, 0.12  # a lining's bottom (a share of the figure's height) is this much darker
# the preview: the pieces' turns from the T-pose, in degrees, in some falls of Hatsumi's parts (the client's solver: one
# from standing at 0.3 and 0.5 s and at rest, then another from standing and two from lying, at rest)
COVERED = 0.6  # a skirt hides at most this share of an upper leg, not drawn,
ABOVE_HEM = 2 / 3  # ... and this share of what lies above its hem, as in the client
ORDER = (  # as the client draws them: the arms in front of the torso, the head last
    *("left_lower_leg", "left_upper_leg", "right_lower_leg", "right_upper_leg", "torso"),
    *("left_lower_arm", "left_upper_arm", "right_lower_arm", "right_upper_arm", "head"),
)
HANGS = {"head": ("torso", "neck"), "torso": (None, "pelvis")} | {
    f"{side}_{limb}": (parent if parent == "torso" else f"{side}_{parent}", f"{side}_{joint}")
    for side in ("left", "right")
    for limb, parent, joint in (
        ("upper_arm", "torso", "shoulder"),
        ("lower_arm", "upper_arm", "elbow"),
        ("upper_leg", "torso", "hip"),
        ("lower_leg", "upper_leg", "knee"),
    )
}
POSES: tuple[dict[str, int], ...] = (
    {
        "torso": 59,
        "head": -39,
        "left_upper_arm": -105,
        "left_lower_arm": -130,
        "right_upper_arm": -45,
        "right_lower_arm": 89,
        "left_upper_leg": -29,
        "left_lower_leg": -5,
        "right_upper_leg": -21,
        "right_lower_leg": -35,
    },
    {
        "torso": 83,
        "head": -28,
        "left_upper_arm": -99,
        "left_lower_arm": -128,
        "right_upper_arm": -70,
        "right_lower_arm": 50,
        "left_upper_leg": -25,
        "left_lower_leg": -42,
        "right_upper_leg": -23,
        "right_lower_leg": -35,
    },
    {
        "torso": 88,
        "head": 38,
        "left_upper_arm": -96,
        "left_lower_arm": -130,
        "right_upper_arm": -66,
        "right_lower_arm": -20,
        "left_upper_leg": 0,
        "left_lower_leg": -27,
        "right_upper_leg": -1,
        "right_lower_leg": -3,
    },
    {
        "torso": -76,
        "head": -12,
        "left_upper_arm": 66,
        "left_lower_arm": -42,
        "right_upper_arm": 105,
        "right_lower_arm": 1,
        "left_upper_leg": 31,
        "left_lower_leg": -31,
        "right_upper_leg": 20,
        "right_lower_leg": -17,
    },
    {
        "torso": 101,
        "head": -1,
        "left_upper_arm": -104,
        "left_lower_arm": -130,
        "right_upper_arm": -42,
        "right_lower_arm": 5,
        "left_upper_leg": 8,
        "left_lower_leg": 32,
        "right_upper_leg": 24,
        "right_lower_leg": 16,
    },
    {
        "torso": 241,
        "head": -40,
        "left_upper_arm": -105,
        "left_lower_arm": -129,
        "right_upper_arm": -15,
        "right_lower_arm": -6,
        "left_upper_leg": 59,
        "left_lower_leg": -1,
        "right_upper_leg": -24,
        "right_lower_leg": 103,
    },
)


class Inked(NamedTuple):
    """The T-pose's figure in the portrait's palette."""

    own: np.ndarray  # each pixel's colour's number
    on: np.ndarray  # drawn
    lab: np.ndarray  # the palette, in OKLab
    cloths: np.ndarray  # the numbers of its colours that aren't the face's
    scale: np.ndarray  # a fraction of the figure's box, in pixels


class Pose(NamedTuple):
    """A T-pose's picture on the parts' grid."""

    mosaic: PM.Mosaic
    wide: int  # the figure's width, in work pixels
    hue: float | None  # its skin's, which the picture from behind has no face to tell


def mosaic_of(rgb: np.ndarray, hints: Mapping) -> Pose:
    """The figure in a T-pose's picture, with the hints' `t_pose`. PictureError: no figure, or one too wide."""
    fig = PM.figure_of(rgb)
    face = PM.face_box(fig, hints.get("face"))
    colours, area = PM.look(fig, hints, face)
    mosaic = PM.reduce(PM.Figure(colours, fig.cover), None, area, PM.within(fig, hints.get("skin", ())), TALL)
    across = mosaic.on.shape[1]
    if across > MAX_PART:
        msg = f"the T-pose is too wide for its height: {across} pixels across, {MAX_PART} at most"
        raise PM.PictureError(msg)
    return Pose(mosaic, fig.cover.shape[1], PM.skin_hue(fig, area))


def behind(rgb: np.ndarray, hints: Mapping, front: Pose) -> PM.Mosaic:
    """The figure in the picture of the T-pose from behind, mirrored, on the `front`'s grid, with the hints' `back`."""
    seen = PM.figure_of(rgb, wide=front.wide)
    fig = PM.Figure(seen.lab[:, ::-1], seen.cover[:, ::-1])
    colours, _ = PM.look(fig, hints, None, front.hue)
    return on_grid(
        PM.reduce(PM.Figure(colours, fig.cover), None, None, PM.within(fig, hints.get("skin", ())), TALL), front
    )


def on_grid(m: PM.Mosaic, front: Pose) -> PM.Mosaic:
    """A mosaic as wide as the `front`'s."""
    # as wide as the front's: another pose's may be far from it, and then its pieces cover nothing
    across = front.mosaic.on.shape[1]
    more = max(0, across - m.on.shape[1])
    return PM.Mosaic(*(np.pad(a[:, :across], [(0, 0), (0, more), (0, 0)][: a.ndim]) for a in m))


def inked(mosaic: PM.Mosaic, hints: Mapping, lab: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Each pixel's colour's number in the palette."""
    return PM.coloured(mosaic, lab, faces) if "skin" in hints else PM.nearest(mosaic.v, lab)


def neck_of(hints: Mapping, scale: np.ndarray, grid: tuple[int, int]) -> np.ndarray | None:
    """What the T-pose's hints have inside `neck` (None: they have none)."""
    return filling(hints["neck"], scale, grid) if "neck" in hints else None


def cut(pose: Pose, hints: Mapping, palette: Sequence[str], faces: np.ndarray, back: PM.Mosaic | None = None) -> dict:
    """The parts of the figure in a T-pose (mosaic_of()'s), in the portrait's `palette`, with the hints' `t_pose`.

    `faces`: which of the palette's colours are the face's own: with `skin` in the hints nothing else takes one. `back`:
    behind()'s, for their back. PictureError: a piece that isn't there (not a T-pose) or a garment that isn't, named, or
    a back that doesn't match.
    """
    mosaic, wide, _ = pose
    on = mosaic.on
    lab = PM.to_lab(np.array([list(bytes.fromhex(c[1:])) for c in palette], float))
    own = inked(mosaic, hints, lab, faces)
    scale = np.array([wide, PM.WORK_H]) / (PM.WORK_H / TALL)  # a fraction of the box, in pixels
    shapes = shapes_of(hints, scale, on.shape)
    masks = {n: shapes[n] & on for n in PIECES}
    joints = {n: np.array(at) * scale for n, at in (JOINTS | hints.get("joints", {})).items()}
    face = mosaic.face
    bare = neck_of(hints, scale, on.shape)
    under = cleaned_outlined(masks, own, face, bare) if "skin" in hints else cleaned(masks, own, face, lab)
    inks = dict.fromkeys(PIECES, own) | {"torso": under}
    figure = Inked(own, on, lab, np.flatnonzero(~faces), scale)
    garments = [_garment(f"garment {n}", hint, figure) for n, hint in enumerate(hints.get("garments", ()), 1)]
    if garments:
        _make_up(masks, inks, shapes, joints, hints)
    pieces = {n: _piece(n, masks[n], inks[n]) for n in PIECES}
    parts = {
        "scale": SCALE,
        "joints": {n: [round(float(x), 1) for x in at] for n, at in joints.items()},
        "stand": dict(hints.get("stand", STAND)),
        "pieces": pieces,
        **({"garments": garments} if garments else {}),
    }
    if back is None:
        return parts
    seen = Inked(inked(back, hints.get("back", {}), lab, faces), back.on, lab, figure.cloths, scale)
    return parts | {"back": _back(seen, on, shapes, joints, hints, garments, masks)}


def shapes_of(hints: Mapping, scale: np.ndarray, shape: tuple[int, int]) -> dict[str, np.ndarray]:
    """Where each piece is looked for on the T-pose: inside its outline, the hints' or the usual one."""
    outlines = {**OUTLINES, **{n: tuple(map(tuple, o)) for n, o in hints.get("outlines", {}).items()}}
    return {n: filling(outlines[n], scale, shape) for n in PIECES}


def _make_up(
    masks: dict[str, np.ndarray],
    inks: dict[str, np.ndarray],
    shapes: Mapping[str, np.ndarray],
    joints: Mapping[str, np.ndarray],
    hints: Mapping,
) -> None:
    """What the garments hide of the legs made up from the leg just under the hem, in `masks` and `inks`."""
    for side in SIDES:
        thigh, shin = names = [f"{side}_upper_leg", f"{side}_lower_leg"]
        under = _Under(masks[thigh] | masks[shin], int(hints["hem"] * TALL))
        hip = (joints[f"{side}_hip"][0], joints["pelvis"][1])
        for name in names:
            top, bottom = np.flatnonzero(shapes[name].any(1))[[0, -1]]
            if top >= under.hem:
                continue  # nothing hides it
            # a thigh's outline in the hints is where it is under the cloth, the usual one only goes round it
            given = name == thigh and name in hints.get("outlines", {})
            above = shapes[name].copy() if given else under.shape(*(hip if name == thigh else (None, top)))
            above[bottom + 1 :] = False
            masks[name], inks[name] = under.laid(masks[name], inks[name], above)


# --------------------------------------------------------------------------- the back


def _back(  # noqa: PLR0917  the front's five and the picture
    seen: Inked,
    front: np.ndarray,
    shapes: Mapping[str, np.ndarray],
    joints: Mapping[str, np.ndarray],
    hints: Mapping,
    garments: Sequence[Mapping],
    whole: Mapping[str, np.ndarray],
) -> dict:
    """The parts' `back`, from the picture from behind (`seen`), cut along the front's outlines (`shapes`).

    `front`: where the front's figure is; `garments`: the front's; `whole`: its pieces. PictureError: a piece that
    covers too little of its front.
    """
    moves = back_moves(shapes, seen.on, front, skirted=bool(garments))
    masks = {n: shifted(seen.on, moves[n]) & shapes[n] for n in PIECES}
    inks = {n: shifted(seen.own, moves[n]) for n in PIECES}
    out: dict = {}
    neck = joints["neck"][1]
    back_hints = hints.get("back", {})
    outline = filling(back_hints["hair"], seen.scale, front.shape) if "hair" in back_hints else np.zeros_like(front)
    hairy = _hairy(inks["head"], masks["head"], neck, masks["torso"] & ~outline, seen.lab)
    collar = np.arange(len(front))[:, None] >= round(neck * COLLAR)
    masks["head"] &= hairy | ~collar  # a collar and the shoulders are the torso's
    if "hair" in back_hints:
        hairy = _hairy(seen.own, seen.on & shapes["head"], neck, seen.on & shapes["torso"] & ~outline, seen.lab)
        hair = shifted(_hair(seen.on, hairy, outline), moves["torso"])
        out["hair"] = _cropped(hair, inks["torso"])
        inks["torso"] = bared(inks["torso"], naped(masks["torso"], whole), hair)
        masks["torso"] |= hair & shapes["torso"]
    masks["torso"] = naped(masks["torso"], whole)
    if garments:
        _make_up(masks, inks, shapes, joints, hints)
        out["garments"] = [_lined(f"garment {n}", g, seen, front) for n, g in enumerate(garments, 1)]
    return {"pieces": {n: _cropped(largest(masks[n]), inks[n]) for n in PIECES}} | out


def back_moves(
    shapes: Mapping[str, np.ndarray], on: np.ndarray, front: np.ndarray, *, skirted: bool
) -> dict[str, tuple[int, int]]:
    """How far each piece of the back (`on`) is moved onto its `front` (moves_onto()); `skirted`: it has garments."""
    found = moves_onto({n.replace("_", " "): shapes[n] for n in PIECES}, on, front)
    moves = dict(zip(PIECES, found, strict=True))
    if skirted:  # the cloth hides the thigh, which is made up from the leg under it: they stay together
        moves |= {f"{side}_upper_leg": moves[f"{side}_lower_leg"] for side in SIDES}
    return moves


def shifted(a: np.ndarray, move: tuple[int, int]) -> np.ndarray:
    """A picture moved by so many rows and columns; what comes in is nothing (0)."""
    out = np.zeros_like(a)
    to, of = zip(
        *(
            (slice(max(0, by), n + min(0, by)), slice(max(0, -by), n - max(0, by)))
            for by, n in zip(move, a.shape, strict=True)
        ),
        strict=True,
    )
    out[to] = a[of]
    return out


def moves_onto(shapes: Mapping[str, np.ndarray], on: np.ndarray, front: np.ndarray) -> list[tuple[int, int]]:
    """The rows and columns the back's figure (`on`) is moved by to cover the front's best, inside each of `shapes`.

    PictureError: it covers less than MATCH of the front's there, named.
    """
    steps = range(-REACH, REACH + 1)
    ways = sorted(((y, x) for y in steps for x in steps), key=lambda way: math.hypot(*way))
    moves, bad = [], []
    for name, shape in shapes.items():
        there = front & shape
        best, cover = (0, 0), -1.0
        for way in ways:
            back = shifted(on, way) & shape
            both = np.count_nonzero(there & back) / max(1, np.count_nonzero(there | back)) - NEARER * math.hypot(*way)
            if both > cover:
                best, cover = way, both
        moves.append(best)
        if np.count_nonzero(shifted(on, best) & there) < MATCH * np.count_nonzero(there):
            bad.append(name)
    if bad:
        msg = f"the T-pose from behind isn't in the pose of the one from the front, at the {', '.join(bad)}"
        raise PM.PictureError(msg)
    return moves


def _hairy(own: np.ndarray, head: np.ndarray, neck: float, beside: np.ndarray, lab: np.ndarray) -> np.ndarray:
    """Where the hair's colours are: those of the head, which from behind is all hair, but by the `neck`'s collar.

    So is a colour nearer to one of them than to those of what is `beside` the hair.
    """
    top = head.copy()
    top[round(neck * COLLAR) :] = False
    hair, other = (np.bincount(own[m], minlength=len(lab)) for m in (top, beside))
    hair, other = hair > HAIR_SHARE * max(1, hair.sum()), other > HAIR_SHARE * max(1, other.sum())
    far = np.linalg.norm(lab[:, None] - lab[None], axis=-1)
    to_hair = np.where(hair, far, np.inf).min(1)
    return (to_hair <= np.where(other & ~hair, far, np.inf).min(1))[own] & hair.any()


def _hair(on: np.ndarray, hairy: np.ndarray, outline: np.ndarray) -> np.ndarray:
    """The hair inside its outline, in one patch or in some as large (LOCK). PictureError: there is none."""
    patches, n = ndi.label(ndi.binary_closing(outline & on & hairy, iterations=2) & outline & on)
    sizes = np.bincount(patches.ravel(), minlength=n + 1)[1:]
    hair = np.isin(patches, 1 + np.flatnonzero(sizes >= LOCK * max(sizes, default=0)))
    if np.count_nonzero(hair) < LEAST:
        msg = "hair: its outline holds nothing of the hair's colours on the T-pose from behind"
        raise PM.PictureError(msg)
    return hair


def bared(own: np.ndarray, torso: np.ndarray, hair: np.ndarray) -> np.ndarray:
    """The torso's colours with what the hair hid filled in from beside it, mirrored about its edge.

    Each filled pixel then takes the colour most of those round it have: a strap beside the hair isn't mirrored too.
    """
    out = own.copy()
    filled = np.zeros_like(torso)
    over = ndi.binary_dilation(hair, iterations=LOCKS)
    for y in np.flatnonzero((over & (torso | hair)).any(1)):
        seen = np.flatnonzero(torso[y] & ~over[y])
        if not len(seen):
            continue
        known = set(seen.tolist())
        for x in np.flatnonzero(over[y]):
            edge = seen[np.abs(seen - x).argmin()]
            across = 2 * edge - x
            out[y, x] = own[y, across if across in known else edge]
            filled[y, x] = True
    votes = np.stack([ndi.uniform_filter(((out == c) & filled).astype(float), VOTERS) for c in range(out.max() + 1)])
    return np.where(filled, votes.argmax(0), out)


def _lined(name: str, garment: Mapping, seen: Inked, front: np.ndarray) -> dict:
    """A garment's other side: the front's own shape, in the colours it has from behind.

    A coat's lining is its outside there. Where the picture is a hair short of the shape, the nearest colour.
    """
    rows = garment["rows"]
    shape = np.zeros_like(front)
    y, x = garment["y"], garment["x"]
    shape[y : y + len(rows), x : x + len(rows[0])] = numbers_of(rows) >= 0
    [move] = moves_onto({name: shape}, seen.on, front)
    known = shifted(seen.on, move) & shape
    ys, xs = ndi.distance_transform_edt(~known, return_distances=False, return_indices=True)
    return _cropped(shape, shifted(seen.own, move)[ys, xs])


def filling(outline: Sequence[tuple[float, float]], scale: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """The pixels inside an outline."""
    return _filled([tuple(np.array(p) * scale) for p in outline], shape)


def _filled(points: Sequence[tuple[float, float]], shape: tuple[int, int]) -> np.ndarray:
    """The pixels inside an outline given in pixels."""
    m = Image.new("L", (shape[1], shape[0]))
    ImageDraw.Draw(m).polygon(list(points), fill=1)
    return np.asarray(m) > 0


def cleaned(masks: dict[str, np.ndarray], own: np.ndarray, is_face: np.ndarray, lab: np.ndarray) -> np.ndarray:
    """The pieces' masks cleaned of what isn't theirs (in place); the torso's colours, those the hair hid filled in."""
    skin = ((np.hypot(lab[:, 1], lab[:, 2]) > SKIN_CHROMA) & (lab[:, 0] > SKIN_LIGHT))[own]
    # the hair's colours: those of the head outside the face, down to the face's end
    ends = np.flatnonzero(is_face.any(1))
    top = masks["head"] & ~is_face & ~skin
    if len(ends):
        top[ends[-1] + 1 :] = False
    counts = np.bincount(own[top], minlength=len(lab))
    hair = (counts > HAIR_SHARE * max(1, counts.sum()))[own]
    torso = masks["torso"]
    hair_ends, chest_ends = round(HAIR_ENDS * TALL), round(CHEST_ENDS * TALL)
    chest = torso & ~skin
    chest[:hair_ends] = chest[chest_ends:] = False
    locks = hair & (masks["head"] | torso)
    locks[hair_ends:] = False
    over = torso & ndi.binary_dilation(locks, np.ones((3, 3)))  # and the pixels at its edge, half hair themselves
    under = own
    if not chest.any() or hair[chest].mean() < SAME_CLOTH:
        seen = torso & ~hair & ~over
        if over.any() and seen.any():
            rows, cols = ndi.distance_transform_edt(~seen, return_distances=False, return_indices=True)
            under = np.where(over, own[rows, cols], own)
    masks["head"] &= ndi.binary_fill_holes(masks["head"] & (hair | is_face))
    for n in PIECES:
        if n.endswith("arm") and masks[n].any() and skin[masks[n]].mean() > BARE:
            masks[n] &= skin
    return under


def cleaned_outlined(
    masks: dict[str, np.ndarray], own: np.ndarray, is_face: np.ndarray, bare: np.ndarray | None = None
) -> np.ndarray:
    """cleaned() when the hints say where skin is: the hair may be of any colour, skin's too, an arm a sleeve.

    The hair's colours are those of the head beside the face, but by the chin, where a collar begins. The head is
    the face and the hair inside its outline. `bare`: the hints' `neck`, never hair: where it has a colour more the
    hair's than its own, a shade under the chin, it takes the skin's beside it, and the shadow next to the face stays.
    """
    head = masks["head"]
    rows = np.flatnonzero((head & is_face).any(1))
    beside = head & ~is_face
    if len(rows):
        beside[round(rows[0] + (rows[-1] - rows[0]) * COLLAR) :] = False
    counts = np.bincount(own[beside], minlength=own.max() + 1)
    hair = (counts > HAIR_SHARE * max(1, counts.sum()))[own]
    neckline = np.zeros_like(head) if bare is None else bare
    bare = neckline & ~is_face
    skins = np.bincount(own[bare & masks["torso"]], minlength=len(counts))
    shade = hair & bare & (counts / max(1, counts.sum()) > skins / max(1, skins.sum()))[own]
    hair &= ~bare
    locks = head & (hair | is_face)
    masks["head"] = head & ndi.binary_fill_holes(ndi.binary_opening(locks, np.ones((2, 2))))
    for n in PIECES:
        if n.endswith("arm"):
            masks[n] &= ~locks
    torso, neck = masks["torso"], np.s_[: shoulders(masks)]
    beside = np.zeros_like(torso)  # over the shoulders the hair hangs beside the neck, not before it: it is the head's
    beside[neck] = ((head | torso) & hair & ~is_face)[neck]
    beside &= locks.any(0)  # no further out than the head's: there it is a sleeve
    beside = ndi.binary_opening(ndi.binary_propagation(locks & beside, mask=beside), np.ones((2, 2)))
    locks |= beside
    masks["head"] |= beside
    torso[neck] = ndi.binary_fill_holes(torso & ~beside)[neck]
    edge = ndi.binary_dilation(locks, np.ones((3, 3)), iterations=HAIR_EDGE)
    edge = np.where(neckline, ndi.binary_dilation(locks & ~is_face, np.ones((3, 3))), edge)  # the chin's shadow stays
    over = torso & (shade | edge)
    seen = torso & ~over
    if not seen.any():
        return own
    out = own.copy()
    for part in (neckline, ~neckline):  # skin from skin, cloth from cloth
        known = seen & part if (seen & part).any() else seen
        ys, xs = ndi.distance_transform_edt(~known, return_distances=False, return_indices=True)
        out = np.where(over & part, own[ys, xs], out)
    return out


def shoulders(masks: Mapping[str, np.ndarray]) -> int:
    """The row of the shoulders' top, that of the arms held out level: what is over it of the torso is the neck."""
    arms = masks["left_upper_arm"] | masks["right_upper_arm"]
    across = arms.any(0)
    return int(np.median(arms.argmax(0)[across])) if across.any() else 0


def naped(torso: np.ndarray, front: Mapping[str, np.ndarray]) -> np.ndarray:
    """The torso from behind, over the shoulders no wider than the `front`'s: beside the neck hangs the hair."""
    top = shoulders(front)
    out = torso.copy()
    out[:top] &= front["torso"][:top]
    return out


def _garment(name: str, hint: Mapping, figure: Inked) -> dict:
    """A garment as the file has it, from its hint.

    It is what its outline holds of the figure, or the outline filled with its `fill` box's commonest colour, darker
    along the bottom. PictureError: the outline, or the box, holds nothing of the figure.
    """
    own, on, lab, cloths, scale = figure
    mask, ink = filling(hint["outline"], scale, on.shape), own
    if np.count_nonzero(mask & on) < LEAST:
        msg = f"{name}: its outline holds nothing of the T-pose's figure"
        raise PM.PictureError(msg)
    if "fill" in hint:
        (x0, y0), (x1, y1) = (np.array(hint["fill"]).reshape(2, 2) * scale).astype(int)
        inside = np.s_[y0 : y1 + 1, x0 : x1 + 1]
        if not on[inside].any():
            msg = f"{name}: its fill holds nothing of the T-pose's figure"
            raise PM.PictureError(msg)
        colour = np.bincount(own[inside][on[inside]]).argmax()
        ink = np.full_like(own, colour)
        hem = round(np.flatnonzero(mask.any(1))[-1] + 1 - LINING_HEM * TALL)
        ink[hem:] = cloths[PM.nearest(lab[colour] - [LINING_DARK, 0, 0], lab[cloths])]
    else:
        mask &= on
    flags = {k: True for k in GARMENT_FLAGS if hint.get(k)}
    return {**_cropped(largest(mask), ink), "follow": hint["follow"], **flags}


class _Under:
    """The leg just under the hem, which what the cloth hides of it is made up from."""

    def __init__(self, leg: np.ndarray, hem: int) -> None:
        """The leg's rows from the hem on: FOLD of them, without their edges. PictureError: there are none."""
        self.hem = hem
        across = np.flatnonzero(leg[hem : hem + UNDER + 1].any(0))
        first = hem + UNDER
        self.rows = [np.flatnonzero(row)[TRIM:-TRIM] for row in leg[first : first + FOLD + 1]]
        if not len(across) or len(self.rows) <= FOLD or not all(map(len, self.rows)):
            msg = "hem: there is no leg to see just under it on the T-pose's figure"
            raise PM.PictureError(msg)
        self.left, self.right = int(across[0]), int(across[-1])
        self.size = leg.shape

    def shape(self, x: float | None, top: float) -> np.ndarray:
        """The leg over the hem when no outline says where: as wide as here, up to `top` (`x`: its middle there)."""
        shift = 0 if x is None else x - (self.left + self.right) / 2
        corners = [(self.left + shift, top), (self.right + shift, top), (self.right, self.hem), (self.left, self.hem)]
        return _filled(corners, self.size)

    def laid(self, mask: np.ndarray, own: np.ndarray, above: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """A part's mask and colours, over the hem those of `above` and of these rows, laid back and forth."""
        ink, mask = own.copy(), mask.copy()
        mask[: self.hem] = above[: self.hem]
        for y in range(self.hem):
            across = np.flatnonzero(above[y])
            down = abs((self.hem - y) % (2 * FOLD) - FOLD)
            source = self.rows[down]
            at = np.arange(len(across)) * len(source) // max(1, len(across))
            ink[y, across] = own[self.hem + UNDER + down, source[at]]
        return mask, ink


def largest(mask: np.ndarray) -> np.ndarray:
    """The largest patch of a mask (itself when it is empty)."""
    labels, n = ndi.label(mask, np.ones((3, 3)))
    return labels == 1 + np.argmax(np.bincount(labels.ravel())[1:]) if n else mask


def _cropped(mask: np.ndarray, ink: np.ndarray) -> dict:
    """A mask's pixels as the file has a piece: its place and its rows."""
    ys, xs = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    here = np.s_[ys[0] : ys[-1] + 1, xs[0] : xs[-1] + 1]
    return {"x": int(xs[0]), "y": int(ys[0]), "rows": PM.digits(ink[here], mask[here])}


def _piece(name: str, mask: np.ndarray, own: np.ndarray) -> dict:
    """A piece as the file has it: the largest patch of its mask. PictureError: there is none, or no level arm."""
    patch = largest(mask)
    ys, xs = np.flatnonzero(patch.any(1)), np.flatnonzero(patch.any(0))
    words = name.replace("_", " ")
    if np.count_nonzero(patch) < LEAST:
        msg = f"the T-pose has no {words}: it needs a full-body figure with the arms held out level"
        raise PM.PictureError(msg)
    if name.endswith("arm") and len(xs) < LEVEL * len(ys):
        msg = f"the T-pose's {words} isn't held out level: it needs a full-body figure with the arms held out"
        raise PM.PictureError(msg)
    return _cropped(patch, own)


# --------------------------------------------------------------------------- the preview


def preview(portrait: Portrait) -> Image.Image:
    """The portrait, its pieces, and the figure standing in the portrait's pose and in some falls, side by side.

    With a back, the same of it on a second row.
    """
    parts = portrait.parts
    fronts = [PM.preview(portrait), *_cuttings(portrait, parts)]
    fronts += [PM.enlarged(posed(portrait, pose), portrait.palette) for pose in (parts["stand"], *POSES)]
    if "back" not in parts:
        return side_by_side(fronts)
    backs = [Image.new("RGB", fronts[0].size, PM.FLOOR), *_cuttings(portrait, parts["back"])]
    backs += [PM.enlarged(posed(portrait, p, back=True), portrait.palette) for p in (parts["stand"], *POSES)]
    rows = [side_by_side(fronts), side_by_side(backs)]
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)), PM.FLOOR)
    for row, y in zip(rows, (0, rows[0].height), strict=True):
        sheet.paste(row, (0, y))
    return sheet


def _cuttings(portrait: Portrait, parts: Mapping) -> list[Image.Image]:
    """The parts' pieces, or their back's, their garments and hair, each by itself."""
    cuttings = [*(parts["pieces"][n] for n in PIECES), *parts.get("garments", ())]
    cuttings += [parts["hair"]] if "hair" in parts else []
    return [PM.enlarged(c["rows"], portrait.palette).reduce(SCALE) for c in cuttings]


def side_by_side(pictures: Sequence[Image.Image]) -> Image.Image:
    """Pictures side by side, their feet on one line."""
    tall = max(p.height for p in pictures)
    sheet = Image.new("RGB", (sum(p.width for p in pictures), tall), PM.FLOOR)
    x = 0
    for p in pictures:
        sheet.paste(p, (x, tall - p.height))
        x += p.width
    return sheet


def posed(portrait: Portrait, turns: Mapping[str, float], *, back: bool = False) -> list[str]:
    """The figure's rows with its pieces turned about their joints (degrees, each against the one it hangs from).

    `back`: the same pose seen from behind, the arms under the torso, the hair over it.

    As the client draws one: SCALE x SCALE samples a pixel, half of them on a piece, the commonest colour. The garments
    hang plainly from the torso and the thighs: how they lag, fold and shade is the client's alone.
    """
    parts = portrait.parts
    joints = {n: complex(*at) for n, at in parts["joints"].items()}
    middle = joints["pelvis"]
    side = TALL * 5 // 4 * 2  # the pose may reach any way from the pelvis
    at = np.arange(side) - side / 2 + 0.5
    points = at[None, :] + 1j * at[:, None] + middle
    drawn = np.full((side, side), -1)
    garments = parts.get("garments", ())
    pictures, order = parts["pieces"], ORDER
    if back:
        pictures = parts["back"]["pieces"]
        garments = [g | b for g, b in zip(garments, parts["back"].get("garments", ()), strict=True)]
        order = (*(n for n in ORDER if n.endswith("arm")), *(n for n in ORDER if not n.endswith("arm")))
    hems = [g["y"] + len(g["rows"]) for g in garments if g.get("closed")]
    for garment in garments:
        if garment.get("behind") and not back:
            _hung(drawn, garment, turns, joints)
    for name in order:
        turn, shift = placed(name, turns, joints)
        source = (points - shift) / turn
        piece = pictures[name]
        own = numbers_of(piece["rows"])
        if hems and name.endswith("upper_leg"):
            own[: round(min(len(own) * COVERED, max(0, max(hems) - piece["y"]) * ABOVE_HEM))] = -1
        u, v = np.floor(source.real).astype(int) - piece["x"], np.floor(source.imag).astype(int) - piece["y"]
        there = (u >= 0) & (v >= 0) & (u < own.shape[1]) & (v < own.shape[0])
        seen = np.full_like(drawn, -1)
        seen[there] = own[v[there], u[there]]
        drawn[seen >= 0] = seen[seen >= 0]
        if name == "torso":
            for garment in garments:
                if back or not garment.get("behind"):
                    _hung(drawn, garment, turns, joints)
    if back:
        if "hair" in parts["back"]:
            _laid(drawn, parts["back"]["hair"], placed("torso", turns, joints), joints["pelvis"])
        drawn = drawn[:, ::-1]
    half = side // SCALE
    votes = drawn.reshape(half, SCALE, half, SCALE).swapaxes(1, 2).reshape(half, half, SCALE**2)
    counts = (votes[..., None] == np.arange(len(portrait.palette))).sum(2)
    ink = counts.sum(-1) >= SCALE
    rows, cols = np.flatnonzero(ink.any(1)), np.flatnonzero(ink.any(0))
    best = counts.argmax(-1)
    here = np.s_[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
    return PM.digits(best[here], ink[here])


def _laid(drawn: np.ndarray, piece: Mapping, placed: tuple[complex, complex], middle: complex) -> None:
    """A picture put on the samples `drawn`, moved as a piece `placed` so is."""
    turn, shift = placed
    own = np.kron(numbers_of(piece["rows"]), np.ones((SCALE, SCALE), int))  # more points than samples: no holes
    v, u = np.nonzero(own >= 0)
    at = turn * ((u + 0.5) / SCALE + piece["x"] + 1j * ((v + 0.5) / SCALE + piece["y"])) + shift - middle
    half = len(drawn) / 2
    rows, cols = np.floor(at.imag + half).astype(int), np.floor(at.real + half).astype(int)
    there = (rows >= 0) & (cols >= 0) & (rows < len(drawn)) & (cols < len(drawn))
    drawn[rows[there], cols[there]] = own[v, u][there]


def numbers_of(rows: Sequence[str]) -> np.ndarray:
    """A picture's rows as palette numbers (-1: nothing)."""
    return np.array([[-1 if c == EMPTY else DIGITS.index(c) for c in row] for row in rows])


def _hung(drawn: np.ndarray, garment: Mapping, turns: Mapping[str, float], joints: Mapping[str, complex]) -> None:
    """A garment put on the samples `drawn`: its top moves with the torso, its lower half with the thighs it follows."""
    own = np.kron(numbers_of(garment["rows"]), np.ones((SCALE, SCALE), int))  # more points than samples: no holes
    v, u = np.nonzero(own >= 0)
    points = (u + 0.5) / SCALE + garment["x"] + 1j * ((v + 0.5) / SCALE + garment["y"])
    down = np.clip(2 * v / len(own), 0, 1)
    leg = down * down * (3 - 2 * down)
    hips = [joints[f"{side}_hip"].real for side in SIDES]
    z = np.clip((points.real - sum(hips) / 2) / (1.3 * (hips[1] - hips[0])) + 0.5, 0, 1)
    right = {"left": 0, "right": 1, "both": z * z * (3 - 2 * z)}[garment["follow"]]
    torso, *thighs = (placed(n, turns, joints) for n in ("torso", "left_upper_leg", "right_upper_leg"))
    at = [turn * points + shift for turn, shift in (torso, *thighs)]
    moved = at[0] * (1 - leg) + leg * (at[1] * (1 - right) + at[2] * right) - joints["pelvis"]
    half = len(drawn) / 2
    rows, cols = np.floor(moved.imag + half).astype(int), np.floor(moved.real + half).astype(int)
    there = (rows >= 0) & (cols >= 0) & (rows < len(drawn)) & (cols < len(drawn))
    drawn[rows[there], cols[there]] = own[v, u][there]


def placed(name: str, turns: Mapping[str, float], joints: Mapping[str, complex]) -> tuple[complex, complex]:
    """A piece's turn and shift, as complex numbers: a point p of the T-pose goes to turn * p + shift."""
    parent, joint = HANGS[name]
    angle = math.radians(turns.get(name, 0))
    turn = complex(math.cos(angle), math.sin(angle))
    shift = joints[joint] * (1 - turn)
    if parent is None:
        return turn, shift
    above, moved = placed(parent, turns, joints)
    return above * turn, above * shift + moved
