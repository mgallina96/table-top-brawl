"""A portrait's `parts` from a T-pose: the second picture of `fights-portrait --t-pose` (map-3d-ragdoll).

`cut(rgb, hints, palette)` runs the portrait's own steps (`fights.portraitmaker`) at SCALE times the detail, in the
portrait's palette, then cuts the ten pieces out along OUTLINES and names the JOINTS between them, both fractions of the
figure's box: a T-pose is regular enough for one set, and hints replace what differs. The hair over the shoulders goes
with the head and what it covered on the torso is filled in; bare arms keep skin alone; each piece is its largest patch.
The face follows the portrait's rule: soft skin tones, no eye, brow or mouth.

`preview()` shows the pieces, and the figure in some of the falls' poses. The falls themselves are the web client's
(`web/client/src/map3d/ragdoll.ts`); POSES are angles taken from it.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from fights import portraitmaker as PM
from fights.engine.portraits import EMPTY, MAX_PART, PIECES, SCALE, Portrait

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
LEAST = 12  # a piece of fewer pixels is none
LEVEL = 1.5  # an arm held out level is this many times longer than thick

# the preview: the pieces' turns from the T-pose, in degrees, in some falls of Hatsumi's parts (the client's solver: one
# from standing at 0.3 and 0.5 s and at rest, then another from standing and two from lying, at rest)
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


def cut(rgb: np.ndarray, hints: Mapping, palette: Sequence[str]) -> dict:
    """The parts of the figure in a T-pose's picture, in the portrait's `palette`, with the hints' `t_pose`.

    PictureError: no figure, or a piece that isn't there (not a T-pose), named.
    """
    fig = PM.figure_of(rgb)
    face = PM.face_box(fig, hints.get("face"))
    colours = PM.tones(fig, hints, face)
    area = PM.face_area(PM.Figure(colours, fig.cover), face)
    v, is_face, on = PM.reduce(colours, fig.cover, None, area, TALL)
    lab = PM.to_lab(np.array([list(bytes.fromhex(c[1:])) for c in palette], float))
    own = PM.nearest(v, lab)
    if on.shape[1] > MAX_PART:
        msg = f"the T-pose is too wide for its height: {on.shape[1]} pixels across, {MAX_PART} at most"
        raise PM.PictureError(msg)
    scale = np.array([fig.cover.shape[1], fig.cover.shape[0]]) / (PM.WORK_H / TALL)  # a fraction of the box, in pixels
    outlines = {**OUTLINES, **{n: tuple(map(tuple, o)) for n, o in hints.get("outlines", {}).items()}}
    masks = {n: _inside(outlines[n], scale, on.shape) & on for n in PIECES}
    under = _clean(masks, own, is_face, lab)
    pieces = {n: _piece(n, masks[n], under if n == "torso" else own) for n in PIECES}
    joints = JOINTS | {n: tuple(at) for n, at in hints.get("joints", {}).items()}
    return {
        "scale": SCALE,
        "joints": {n: [round(float(x), 1) for x in np.array(at) * scale] for n, at in joints.items()},
        "stand": dict(hints.get("stand", STAND)),
        "pieces": pieces,
    }


def _inside(outline: Sequence[tuple[float, float]], scale: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """The pixels inside an outline."""
    m = Image.new("L", (shape[1], shape[0]))
    ImageDraw.Draw(m).polygon([tuple(np.array(p) * scale) for p in outline], fill=1)
    return np.asarray(m) > 0


def _clean(masks: dict[str, np.ndarray], own: np.ndarray, is_face: np.ndarray, lab: np.ndarray) -> np.ndarray:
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


def _piece(name: str, mask: np.ndarray, own: np.ndarray) -> dict:
    """A piece as the file has it: the largest patch of its mask. PictureError: there is none, or no level arm."""
    labels, n = ndi.label(mask, np.ones((3, 3)))
    patch = labels == 1 + np.argmax(np.bincount(labels.ravel())[1:]) if n else mask
    ys, xs = np.flatnonzero(patch.any(1)), np.flatnonzero(patch.any(0))
    words = name.replace("_", " ")
    if np.count_nonzero(patch) < LEAST:
        msg = f"the T-pose has no {words}: it needs a full-body figure with the arms held out level"
        raise PM.PictureError(msg)
    if name.endswith("arm") and len(xs) < LEVEL * len(ys):
        msg = f"the T-pose's {words} isn't held out level: it needs a full-body figure with the arms held out"
        raise PM.PictureError(msg)
    rows = [
        "".join(f"{own[y, x]:x}" if patch[y, x] else EMPTY for x in range(xs[0], xs[-1] + 1))
        for y in range(ys[0], ys[-1] + 1)
    ]
    return {"x": int(xs[0]), "y": int(ys[0]), "rows": rows}


# --------------------------------------------------------------------------- the preview


def preview(portrait: Portrait) -> Image.Image:
    """The portrait, its pieces, and the figure standing in the portrait's pose and in some falls, side by side."""
    pictures = [PM.preview(portrait)]
    pieces = portrait.parts["pieces"]
    pictures += [PM.enlarged(pieces[n]["rows"], portrait.palette).reduce(SCALE) for n in PIECES]
    pictures += [PM.enlarged(posed(portrait, pose), portrait.palette) for pose in (portrait.parts["stand"], *POSES)]
    tall = max(p.height for p in pictures)
    sheet = Image.new("RGB", (sum(p.width for p in pictures), tall), PM.FLOOR)
    x = 0
    for p in pictures:
        sheet.paste(p, (x, tall - p.height))
        x += p.width
    return sheet


def posed(portrait: Portrait, turns: Mapping[str, float]) -> list[str]:
    """The figure's rows with its pieces turned about their joints (degrees, each against the one it hangs from).

    As the client draws one: SCALE x SCALE samples a pixel, half of them on a piece, the commonest colour.
    """
    parts = portrait.parts
    joints = {n: complex(*at) for n, at in parts["joints"].items()}
    middle = joints["pelvis"]
    side = TALL * 5 // 4 * 2  # the pose may reach any way from the pelvis
    at = np.arange(side) - side / 2 + 0.5
    points = at[None, :] + 1j * at[:, None] + middle
    drawn = np.full((side, side), -1)
    for name in ORDER:
        turn, shift = _placed(name, turns, joints)
        back = (points - shift) / turn
        piece = parts["pieces"][name]
        own = np.array([[-1 if c == EMPTY else int(c, 16) for c in row] for row in piece["rows"]])
        u, v = np.floor(back.real).astype(int) - piece["x"], np.floor(back.imag).astype(int) - piece["y"]
        there = (u >= 0) & (v >= 0) & (u < own.shape[1]) & (v < own.shape[0])
        seen = np.full_like(drawn, -1)
        seen[there] = own[v[there], u[there]]
        drawn = np.where(seen >= 0, seen, drawn)
    half = side // SCALE
    votes = drawn.reshape(half, SCALE, half, SCALE).swapaxes(1, 2).reshape(half, half, SCALE**2)
    counts = (votes[..., None] == np.arange(len(portrait.palette))).sum(2)
    ink = counts.sum(-1) >= SCALE
    rows, cols = np.flatnonzero(ink.any(1)), np.flatnonzero(ink.any(0))
    best = counts.argmax(-1)
    return [
        "".join(f"{best[y, x]:x}" if ink[y, x] else EMPTY for x in range(cols[0], cols[-1] + 1))
        for y in range(rows[0], rows[-1] + 1)
    ]


def _placed(name: str, turns: Mapping[str, float], joints: Mapping[str, complex]) -> tuple[complex, complex]:
    """A piece's turn and shift, as complex numbers: a point p of the T-pose goes to turn * p + shift."""
    parent, joint = HANGS[name]
    angle = math.radians(turns.get(name, 0))
    turn = complex(math.cos(angle), math.sin(angle))
    shift = joints[joint] * (1 - turn)
    if parent is None:
        return turn, shift
    above, moved = _placed(parent, turns, joints)
    return above * turn, above * shift + moved
