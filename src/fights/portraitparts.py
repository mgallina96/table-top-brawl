"""A portrait's `parts` from a T-pose: the second picture of `fights-portrait --t-pose` (map-3d-ragdoll).

`cut(rgb, hints, palette)` runs the portrait's own steps (`fights.portraitmaker`) at SCALE times the detail, in the
portrait's palette, then cuts the ten pieces out along OUTLINES and names the JOINTS between them, both fractions of the
figure's box: a T-pose is regular enough for one set, and hints replace what differs. The hair over the shoulders goes
with the head and what it covered on the torso is filled in; bare arms keep skin alone; each piece is its largest patch.
The face follows the portrait's rule: soft skin tones, no eye, brow or mouth.

What hangs from the hips (a skirt, a coat's panels and its lining) is cut too, by the hints alone, as `garments`; the
thighs it hides are made up from the leg just under it (_Under).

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
HAIR_EDGE = 3  # with `skin` hints: the torso's pixels this near the hair or the face are filled in too
LEAST = 12  # a piece of fewer pixels is none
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


def cut(rgb: np.ndarray, hints: Mapping, palette: Sequence[str], faces: np.ndarray) -> dict:
    """The parts of the figure in a T-pose's picture, in the portrait's `palette`, with the hints' `t_pose`.

    `faces`: which of the palette's colours are the face's own: with `skin` in the hints nothing else takes one.
    PictureError: no figure, a piece that isn't there (not a T-pose) or a garment that isn't, named.
    """
    fig = PM.figure_of(rgb)
    face = PM.face_box(fig, hints.get("face"))
    colours, area = PM.look(fig, hints, face)
    mosaic = PM.reduce(PM.Figure(colours, fig.cover), None, area, PM.within(fig, hints.get("skin", ())), TALL)
    on = mosaic.on
    lab = PM.to_lab(np.array([list(bytes.fromhex(c[1:])) for c in palette], float))
    own = PM.coloured(mosaic, lab, faces) if "skin" in hints else PM.nearest(mosaic.v, lab)
    if on.shape[1] > MAX_PART:
        msg = f"the T-pose is too wide for its height: {on.shape[1]} pixels across, {MAX_PART} at most"
        raise PM.PictureError(msg)
    scale = np.array([fig.cover.shape[1], fig.cover.shape[0]]) / (PM.WORK_H / TALL)  # a fraction of the box, in pixels
    outlines = {**OUTLINES, **{n: tuple(map(tuple, o)) for n, o in hints.get("outlines", {}).items()}}
    masks = {n: _inside(outlines[n], scale, on.shape) & on for n in PIECES}
    joints = {n: np.array(at) * scale for n, at in (JOINTS | hints.get("joints", {})).items()}
    face = mosaic.face
    under = _clean_outlined(masks, own, face) if "skin" in hints else _clean(masks, own, face, lab)
    inks = dict.fromkeys(PIECES, own) | {"torso": under}
    figure = Inked(own, on, lab, np.flatnonzero(~faces), scale)
    garments = [_garment(f"garment {n}", hint, figure) for n, hint in enumerate(hints.get("garments", ()), 1)]
    if garments:
        for side in SIDES:
            thigh, shin = names = [f"{side}_upper_leg", f"{side}_lower_leg"]
            under = _Under(masks[thigh] | masks[shin], int(hints["hem"] * TALL))
            hip = (joints[f"{side}_hip"][0], joints["pelvis"][1])
            for name in names:
                shape = _inside(outlines[name], scale, on.shape)
                top, bottom = np.flatnonzero(shape.any(1))[[0, -1]]
                if top >= under.hem:
                    continue  # nothing hides it
                # a thigh's outline in the hints is where it is under the cloth, the usual one only goes round it
                given = name == thigh and name in hints.get("outlines", {})
                above = shape if given else under.shape(*(hip if name == thigh else (None, top)))
                above[bottom + 1 :] = False
                masks[name], inks[name] = under.laid(masks[name], own, above)
    pieces = {n: _piece(n, masks[n], inks[n]) for n in PIECES}
    return {
        "scale": SCALE,
        "joints": {n: [round(float(x), 1) for x in at] for n, at in joints.items()},
        "stand": dict(hints.get("stand", STAND)),
        "pieces": pieces,
        **({"garments": garments} if garments else {}),
    }


def _inside(outline: Sequence[tuple[float, float]], scale: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """The pixels inside an outline."""
    return _filled([tuple(np.array(p) * scale) for p in outline], shape)


def _filled(points: Sequence[tuple[float, float]], shape: tuple[int, int]) -> np.ndarray:
    """The pixels inside an outline given in pixels."""
    m = Image.new("L", (shape[1], shape[0]))
    ImageDraw.Draw(m).polygon(list(points), fill=1)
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


def _clean_outlined(masks: dict[str, np.ndarray], own: np.ndarray, is_face: np.ndarray) -> np.ndarray:
    """_clean() when the hints say where skin is: the hair may be of any colour, skin's too, and an arm may be a sleeve.

    The hair's colours are those of the head beside the face, but by the chin, where a collar begins. The head is
    the face and the hair inside its outline.
    """
    head = masks["head"]
    rows = np.flatnonzero((head & is_face).any(1))
    beside = head & ~is_face
    if len(rows):
        beside[round(rows[0] + (rows[-1] - rows[0]) * COLLAR) :] = False
    counts = np.bincount(own[beside], minlength=own.max() + 1)
    hair = (counts > HAIR_SHARE * max(1, counts.sum()))[own]
    locks = head & (hair | is_face)
    masks["head"] = head & ndi.binary_fill_holes(ndi.binary_opening(locks, np.ones((2, 2))))
    torso = masks["torso"]
    over = torso & ndi.binary_dilation(locks, np.ones((3, 3)), iterations=HAIR_EDGE)
    seen = torso & ~over
    for n in PIECES:
        if n.endswith("arm"):
            masks[n] &= ~locks
    if not seen.any():
        return own
    ys, xs = ndi.distance_transform_edt(~seen, return_distances=False, return_indices=True)
    return np.where(over, own[ys, xs], own)


def _garment(name: str, hint: Mapping, figure: Inked) -> dict:
    """A garment as the file has it, from its hint.

    It is what its outline holds of the figure, or the outline filled with its `fill` box's commonest colour, darker
    along the bottom. PictureError: the outline, or the box, holds nothing of the figure.
    """
    own, on, lab, cloths, scale = figure
    mask, ink = _inside(hint["outline"], scale, on.shape), own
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
    return {**_cropped(_patch(mask), ink), "follow": hint["follow"], **flags}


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


def _patch(mask: np.ndarray) -> np.ndarray:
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
    patch = _patch(mask)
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
    """The portrait, its pieces, and the figure standing in the portrait's pose and in some falls, side by side."""
    pictures = [PM.preview(portrait)]
    pieces = portrait.parts["pieces"]
    pictures += [PM.enlarged(pieces[n]["rows"], portrait.palette).reduce(SCALE) for n in PIECES]
    pictures += [PM.enlarged(g["rows"], portrait.palette).reduce(SCALE) for g in portrait.parts.get("garments", ())]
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
    hems = [g["y"] + len(g["rows"]) for g in garments if g.get("closed")]
    for garment in garments:
        if garment.get("behind"):
            _hung(drawn, garment, turns, joints)
    for name in ORDER:
        turn, shift = _placed(name, turns, joints)
        back = (points - shift) / turn
        piece = parts["pieces"][name]
        own = _numbers(piece["rows"])
        if hems and name.endswith("upper_leg"):
            own[: round(min(len(own) * COVERED, max(0, max(hems) - piece["y"]) * ABOVE_HEM))] = -1
        u, v = np.floor(back.real).astype(int) - piece["x"], np.floor(back.imag).astype(int) - piece["y"]
        there = (u >= 0) & (v >= 0) & (u < own.shape[1]) & (v < own.shape[0])
        seen = np.full_like(drawn, -1)
        seen[there] = own[v[there], u[there]]
        drawn[seen >= 0] = seen[seen >= 0]
        if name == "torso":
            for garment in garments:
                if not garment.get("behind"):
                    _hung(drawn, garment, turns, joints)
    half = side // SCALE
    votes = drawn.reshape(half, SCALE, half, SCALE).swapaxes(1, 2).reshape(half, half, SCALE**2)
    counts = (votes[..., None] == np.arange(len(portrait.palette))).sum(2)
    ink = counts.sum(-1) >= SCALE
    rows, cols = np.flatnonzero(ink.any(1)), np.flatnonzero(ink.any(0))
    best = counts.argmax(-1)
    here = np.s_[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
    return PM.digits(best[here], ink[here])


def _numbers(rows: Sequence[str]) -> np.ndarray:
    """A picture's rows as palette numbers (-1: nothing)."""
    return np.array([[-1 if c == EMPTY else DIGITS.index(c.lower()) for c in row] for row in rows])


def _hung(drawn: np.ndarray, garment: Mapping, turns: Mapping[str, float], joints: Mapping[str, complex]) -> None:
    """A garment put on the samples `drawn`: its top moves with the torso, its lower half with the thighs it follows."""
    own = np.kron(_numbers(garment["rows"]), np.ones((SCALE, SCALE), int))  # more points than samples: no holes
    v, u = np.nonzero(own >= 0)
    points = (u + 0.5) / SCALE + garment["x"] + 1j * ((v + 0.5) / SCALE + garment["y"])
    down = np.clip(2 * v / len(own), 0, 1)
    leg = down * down * (3 - 2 * down)
    hips = [joints[f"{side}_hip"].real for side in SIDES]
    z = np.clip((points.real - sum(hips) / 2) / (1.3 * (hips[1] - hips[0])) + 0.5, 0, 1)
    right = {"left": 0, "right": 1, "both": z * z * (3 - 2 * z)}[garment["follow"]]
    torso, *thighs = (_placed(n, turns, joints) for n in ("torso", "left_upper_leg", "right_upper_leg"))
    at = [turn * points + shift for turn, shift in (torso, *thighs)]
    moved = at[0] * (1 - leg) + leg * (at[1] * (1 - right) + at[2] * right) - joints["pelvis"]
    half = len(drawn) / 2
    rows, cols = np.floor(moved.imag + half).astype(int), np.floor(moved.real + half).astype(int)
    there = (rows >= 0) & (cols >= 0) & (rows < len(drawn)) & (cols < len(drawn))
    drawn[rows[there], cols[there]] = own[v, u][there]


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
