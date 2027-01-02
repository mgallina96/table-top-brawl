"""A fighter's face from a picture: the picture work of `fights-portrait NAME --face` (fighter-faces).

`make(rgb, close_up)` cuts a square round the face, framed by the five points of the hints' `close_up`, and gives the
portrait's `face`: FACE_SIDE pixels a side in at most FACE_COLOURS flat tones, what each pixel is (FACE_PARTS) and the
pixels that change when the eyes shut. Everything is worked out on the square enlarged FINE times (so the lids have a
shape and the parts clean edges), then reduced: each pixel the median of its area, never the mean, and a vote with its
neighbours, so that the tones lie in flat patches as a mosaic's do. The steps:

1. aligned(): the lens brings red and blue off green, by up to three pixels on a face; they are shifted back, by
   what the features show (the blue hairlines, the orange lids);
2. square_of(): the crop from the points, the figure cut out of the backdrop a little in from its edge;
3. parts_of(): the face is what the outline holds and nearer the skin's tones than the hair's; under the jaw, the neck;
4. shut_by_hand(): a lid modelled over each eye, with that eye's slant and width;
5. _reduced(): the tones, a palette's share to each group of parts, so that skin and hair never have one in common.

The lengths are shares of the distance between the eyes (`apart`) or of the square's side. The numbers were tuned by eye
on twelve renders (docs/dev/web.md). Only `fights.portraiter` imports this module, when it runs: Pillow, NumPy and SciPy
are the extra `portraits`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from fights import portraitmaker as PM
from fights.engine.portraits import DIGITS, EMPTY, FACE_PARTS, FACE_POINTS, FACE_SIDE, PATCH_GRIDS

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

FINE = 8  # the square is worked on at so many times FACE_SIDE
WORK = FACE_SIDE * FINE  # ... so many pixels a side
SPAN = 2.15  # its side, in distances from the eyes to the chin
EYES_AT = 0.47  # how far down it the eyes are
ROUND = 1.3  # how far round its middle the picture is worked on, in sides
FEATURES = 0.35  # the channels are compared on the features: so far round a place under the eyes, in sides
FEATURES_AT = 0.15  # ... and how far under them that is
BRIGHT = 0.82  # the picture's gamma: a face is small on a dark bar
BRIGHT_TONED = 0.7  # ... of one that `tones` bring to its lightness: its shadows opened first
BACKDROP = 10  # a channel this far from the backdrop's is not backdrop
LEAST = 6  # a side under so many pixels is no face
TELL = np.array([1, 1.5, 1.5])  # how much a difference in each channel counts
SHIFTS = ((1, 4), (0.25, 0.75))  # the channels' shifts tried: the step and how far, first roughly
RIM = 6  # the border left out of it, wider than any shift
TRIES = 12  # of k-means, from as many starts
ROUNDS = 25  # ... each so many steps

TINTED = 0.9  # how much of the way to the `tones` the skin's hue goes: the picture's own light stays
LOCKS = 0.8  # how much of the hair's light and shade stays when it is brought to its tone
STRANDS = 0.105  # ... but its lighter strands are at least this much lighter: on black hair they would be lost

THIN = "thin"  # the hints' `glasses`, when their frames are thinner than a pixel
RIM_SHARE = 0.3  # how much of a pixel they take to be drawn there
RIM_TONE = (0.33, 0.0, -0.012)  # ... and their colour, OKLab: dark metal, for a lighter one fades into the skin

SKIN, NECK, HAIR, EYE, LIP, GLASS, CLOTH, MOUTH = range(1, 9)
LETTER = EMPTY + FACE_PARTS  # the file's, by part
Y, X = np.mgrid[0:WORK, 0:WORK] + 0.5  # every pixel's middle
GROUPS = (  # the palette's share of each group: its parts with the eyes open, with the eyes closed, its colours
    ((SKIN, NECK), (SKIN, NECK, EYE), 8),
    ((LIP,), (LIP,), 3),  # shared with the skin, their red gets under the nose, as if it bled
    ((EYE,), (), 5),  # open eyes have tones of their own; closed, they are skin
    ((HAIR, GLASS), (HAIR, GLASS), 6),
    ((CLOTH,), (CLOTH,), 2),
)
WEIGHT = np.array([1, 1, 1, 1, 1.25, 1.2, 1.6, 1])  # a part's weight when a pixel holds several: thin ones stay

PARTS_LOOK = (  # the preview's flat colours, by part
    (232, 180, 150),
    (190, 120, 100),
    (70, 60, 90),
    (80, 200, 255),
    (220, 40, 60),
    (250, 230, 60),
    (90, 150, 90),
    (20, 20, 20),
)
POINT = (255, 255, 255)  # ... and the points' on them


class Crop(NamedTuple):
    """How the square was cut from a picture, to cut it alike from another of the same size."""

    where: tuple[slice, slice]  # the part of the picture worked on
    shrunk: int  # how many of its pixels a side went into one
    shifts: dict[int, tuple[float, float]]  # how far red and blue are off green
    grid: list[np.ndarray]  # the rows and the columns, there, of the square's pixels
    bright: float  # the gamma


class Square(NamedTuple):
    """The square round the face, FINE times FACE_SIDE a side."""

    lab: np.ndarray  # its colours
    on: np.ndarray  # where the figure is
    line: np.ndarray  # the face's outline, filled
    at: dict[str, np.ndarray]  # the points, [x, y]
    crop: Crop


class Eyes(NamedTuple):
    """Where the eyes are, and half their width and height."""

    left: np.ndarray
    right: np.ndarray
    wide: float
    high: float


def _moved(field: np.ndarray, dy: float, dx: float) -> np.ndarray:
    """Every other value of `field` moved by (dy, dx), between its pixels, inside a border of RIM."""
    (y, v), (x, u) = (divmod(-d, 1) for d in (dy, dx))

    def at(j: float, i: float) -> np.ndarray:
        top, left = RIM + int(j), RIM + int(i)
        return field[top : top + field.shape[0] - 2 * RIM : 2, left : left + field.shape[1] - 2 * RIM : 2]

    return (1 - v) * ((1 - u) * at(y, x) + u * at(y, x + 1)) + v * ((1 - u) * at(y + 1, x) + u * at(y + 1, x + 1))


def aligned(rgb: np.ndarray, where: tuple[slice, slice] = (slice(None), slice(None))) -> np.ndarray:
    """The picture with red and blue shifted onto green, by what makes their edges match its best in `where`.

    The lens's fringe goes. It isn't as wide everywhere in a render: on a face it can be twice that of the head's edge.
    """
    return _shifted(rgb, _shifts(rgb, where))


def _shifted(rgb: np.ndarray, shifts: Mapping[int, tuple[float, float]]) -> np.ndarray:
    """The picture with each of those channels moved so far down and across."""
    out = rgb.astype(float)
    for c, by in shifts.items():
        out[..., c] = ndi.shift(out[..., c], by, order=1, mode="nearest")
    return np.clip(out, 0, 255)


def _shifts(rgb: np.ndarray, where: tuple[slice, slice]) -> dict[int, tuple[float, float]]:
    """How far down and across red and blue go for their edges to match green's best in `where`."""
    seen = rgb[where].astype(float)
    slopes = [[ndi.gaussian_filter1d(seen[..., c], 1, axis=a, order=1) for a in (0, 1)] for c in range(3)]
    slopes = [[ndi.gaussian_filter1d(slope, 1, axis=1 - a) for a, slope in enumerate(two)] for two in slopes]

    def edges(c: int, dy: float, dx: float) -> np.ndarray:
        got = np.hypot(*(_moved(slope, dy, dx) for slope in slopes[c]))
        got -= got.mean()
        return got / (got.std() or 1)

    green, out = edges(1, 0, 0), {}
    for c in (0, 2):
        best = (-2.0, 0.0, 0.0)
        for step, far in SHIFTS:
            _, y0, x0 = best
            for dy in np.arange(y0 - far, y0 + far + 1e-6, step):
                for dx in np.arange(x0 - far, x0 + far + 1e-6, step):
                    best = max(best, (float((edges(c, dy, dx) * green).mean()), float(dy), float(dx)))
        out[c] = best[1:]
    return out


def kmeans(values: np.ndarray, k: int) -> np.ndarray:
    """`k` centres of the `values` (fewer when there are fewer), the best of TRIES; the same values, the same ones."""
    values = np.asarray(values, float)
    k = min(k, len(np.unique(values, axis=0)))
    return min((_centres(values, k, np.random.default_rng(seed)) for seed in range(TRIES)), key=lambda t: t[0])[1]


def _centres(values: np.ndarray, k: int, r: np.random.Generator) -> tuple[float, np.ndarray]:
    """One try of k-means from centres `r` picks far apart: how far the values are from theirs, and the centres."""
    centres = values[r.choice(len(values), 1)]
    for _ in range(k - 1):
        far = ((values[:, None] - centres) ** 2).sum(2).min(1)
        centres = np.vstack([centres, values[r.choice(len(values), p=far / far.sum())]])
    for _ in range(ROUNDS):
        own = ((values[:, None] - centres) ** 2).sum(2).argmin(1)
        centres = np.array([values[own == j].mean(0) if (own == j).any() else c for j, c in enumerate(centres)])
    return float(((values[:, None] - centres) ** 2).sum(2).min(1).sum()), centres


def _smooth(outline: Sequence[Sequence[float]], steps: int = 12) -> list[tuple[float, float]]:
    """A closed curve through the outline's points (Catmull-Rom)."""
    p = np.array(outline, float)
    out = []
    for i in range(len(p)):
        a, b, c, d = p[i - 1], p[i], p[(i + 1) % len(p)], p[(i + 2) % len(p)]
        for t in np.arange(steps) / steps:
            bend = (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3
            out.append(tuple(0.5 * (2 * b + (c - a) * t + bend)))
    return out


def area(shape: tuple[int, int], outline: Sequence[tuple[float, float]]) -> np.ndarray:
    """What an outline in pixels holds."""
    image = Image.new("L", (shape[1], shape[0]))
    ImageDraw.Draw(image).polygon([(float(x), float(y)) for x, y in outline], fill=1)
    return np.asarray(image) > 0


def square_of(rgb: np.ndarray, close_up: Mapping) -> Square:
    """The square round the face, its figure cut out. PictureError: no figure, or the points aren't a face's on it."""
    box = PM.box_of(PM.cut_out(rgb))
    size = np.array([box.x1 - box.x0, box.y1 - box.y0], float)
    there = {name: np.array(at, float) * size + (box.x0, box.y0) for name, at in close_up["points"].items()}
    left, right, chin = there["left_eye"], there["right_eye"], there["chin"]
    eyes = (left + right) / 2
    side = SPAN * (chin[1] - eyes[1])
    if side < LEAST or right[0] - left[0] < 1:
        msg = "hints: close_up: its points are too close together in this picture for a face"
        raise PM.PictureError(msg)
    border = np.concatenate([b.reshape(-1, 3) for b in (rgb[:8], rgb[-8:], rgb[:, :8], rgb[:, -8:])])
    backdrop = np.median(border, 0)
    x0, y0 = eyes[0] - side / 2, eyes[1] - side * EYES_AT
    mid = (eyes[0], y0 + side / 2)
    lo = [max(0, int(c - ROUND * side)) for c in mid]
    hi = [min(n, int(c + ROUND * side) + 1) for c, n in zip(mid, (rgb.shape[1], rgb.shape[0]), strict=True)]
    where, less = (slice(lo[1], hi[1]), slice(lo[0], hi[0])), max(1, int(side // WORK))
    near = _shrunk(rgb[where], less)
    shifts = _shifts(near, _features((eyes - lo) / less, side / less))
    mask = _figure(_shifted(near, shifts), backdrop, side / less)
    fine = (np.arange(WORK) + 0.5) / WORK * side
    grid = np.meshgrid(*((v + fine) / less - (less - 1) / (2 * less) for v in (y0 - lo[1], x0 - lo[0])), indexing="ij")
    crop = Crop(where, less, shifts, grid, BRIGHT_TONED if "tones" in close_up else BRIGHT)
    on = ndi.map_coordinates(mask.astype(float), grid, order=0, mode="constant") > 0.5  # noqa: PLR2004  a pixel's half
    scale = WORK / side
    at = {name: (p - (x0, y0)) * scale for name, p in there.items()}
    if off := [name for name, p in at.items() if not ((p >= 0) & (p < WORK)).all()]:
        msg = f"hints: close_up: its {off[0]} is too far from the eyes for a face"
        raise PM.PictureError(msg)
    outline = [(np.array(p) * size + (box.x0 - x0, box.y0 - y0)) * scale for p in close_up["outline"]]
    return Square(cropped(rgb, crop), on, area(on.shape, _smooth(outline)), at, crop)


def cropped(rgb: np.ndarray, crop: Crop) -> np.ndarray:
    """The colours of the square that `crop` says, from that picture."""
    near = _shifted(_shrunk(rgb[crop.where], crop.shrunk), crop.shifts)
    calm = [
        ndi.map_coordinates(ndi.median_filter(near[..., c], 3), crop.grid, order=1, mode="nearest").clip(0, 255)
        for c in range(3)
    ]
    return PM.to_lab(255 * (np.dstack(calm) / 255) ** crop.bright)


def _shrunk(rgb: np.ndarray, less: int) -> np.ndarray:
    """The picture with `less` pixels a side in one, their mean (1: as it is): a close-up has more than are needed."""
    if less == 1:
        return rgb
    h, w = (n // less for n in rgb.shape[:2])
    return rgb[: h * less, : w * less].reshape(h, less, w, less, 3).mean((1, 3))


def _features(eyes: np.ndarray, side: float) -> tuple[slice, slice]:
    """The rows and the columns of the eyes, the nose and the mouth, by the middle of the eyes and the square's side."""
    half = FEATURES * side
    x, y = eyes[0], eyes[1] + FEATURES_AT * side
    return slice(max(0, int(y - half)), int(y + half) + 1), slice(max(0, int(x - half)), int(x + half) + 1)


def _figure(rgb: np.ndarray, backdrop: np.ndarray, side: float) -> np.ndarray:
    """Where the figure is, a little in from its edge, where the lens leaves its colours."""
    mask = np.abs(rgb - backdrop).max(2) > BACKDROP
    labels, n = ndi.label(~mask)
    if n:
        sizes = np.bincount(labels.ravel())
        mask |= (sizes < (0.06 * side) ** 2)[labels] & ~mask  # the backdrop's colour in the figure
    mask = ndi.binary_opening(mask, iterations=2)
    return ndi.binary_erosion(mask, iterations=max(2, round(side / 100)), border_value=1)


def ellipse(middle: np.ndarray, rx: float, ry: float) -> np.ndarray:
    """How far each pixel is from `middle`, squared, 1 on the ellipse of those radii."""
    return ((X - middle[0]) / rx) ** 2 + ((Y - middle[1]) / ry) ** 2


def sizeable(mask: np.ndarray, least: float) -> np.ndarray:
    """The connected areas of `mask` of `least` pixels or more."""
    labels, _ = ndi.label(mask)
    return mask & (np.bincount(labels.ravel()) >= least)[labels]


def _likeness(sq: Square, seed: np.ndarray, skin: np.ndarray, mouth: float) -> tuple[np.ndarray, np.ndarray]:
    """How far each pixel's colour is from the nearest of the skin's tones, and from the nearest of the hair's.

    The skin's are those of `seed`, the hair's those outside the outline above the mouth that aren't near `skin`.
    """
    lab = sq.lab * TELL
    outside = sq.on & ~ndi.binary_dilation(sq.line, iterations=WORK // 28) & (mouth > Y)
    tones = [kmeans(lab[seed][::11], 4)]
    if outside.any():
        hair = kmeans(lab[outside][::17], 5)
        apart = ((hair - skin * TELL) ** 2).sum(1) > 0.004  # noqa: PLR2004  tuned
        # ... nor the skin in the hair's shade: its colour, but darker
        apart &= (np.hypot(*(hair / TELL - skin)[:, 1:].T) > 0.015) | (hair[:, 0] < skin[0] - 0.25)  # noqa: PLR2004  tuned
        tones.append(hair[apart] if apart.any() else hair)
    far = [ndi.gaussian_filter(np.sqrt(((lab[:, :, None] - c) ** 2).sum(3).min(2)), 2) for c in tones]
    return far[0], far[1] if len(far) > 1 else np.full(far[0].shape, 9.0)


def _locks(sq: Square, hairy: np.ndarray, eyes: Eyes, near: np.ndarray) -> np.ndarray:
    """A fringe or a lock that comes down over the face: hair in the outline that goes on outside it."""
    apart = eyes.right[0] - eyes.left[0]
    dark = near | (ellipse(sq.at["mouth"], 0.36 * apart, 0.17 * apart) < 1)
    dark |= ellipse(sq.at["nose"], 0.2 * apart, 0.12 * apart) < 1
    labels, n = ndi.label(sq.line & hairy & ~ndi.binary_dilation(dark, iterations=3) & (sq.at["nose"][1] > Y))
    out = np.zeros_like(near)
    for i in range(1, n + 1):
        lock = labels == i
        if lock.sum() > WORK**2 / 900 and (ndi.binary_dilation(lock, iterations=4) & sq.on & ~sq.line).any():
            out |= lock
    return out


def parts_of(sq: Square, eyes: Eyes, *, glasses: bool) -> tuple[np.ndarray, np.ndarray]:
    """What each pixel is, and a sure piece of the face's skin. PictureError: the outline holds none."""
    lab, on, line, at, _ = sq
    apart = eyes.right[0] - eyes.left[0]
    mouth, chin, light = at["mouth"], at["chin"], lab[..., 0]
    eye = _round(eyes, 1, 1)
    near = _round(eyes, 1.3, 2.3)
    lips = ellipse(mouth, 0.36 * apart, 0.17 * apart)
    seed = ndi.binary_erosion(line, iterations=WORK // 40) & on & ~near & (lips > 1) & (eyes.left[1] - 0.1 * apart < Y)
    if not seed.any():
        msg = "hints: close_up: its outline holds no skin in this picture"
        raise PM.PictureError(msg)
    skin = np.median(lab[seed], 0)
    to_skin, to_hair = _likeness(sq, seed, skin, mouth[1])
    jaw = np.where(line.any(0), WORK - 1 - line[::-1].argmax(0), 0)
    jaw = np.where(jaw > mouth[1] - 0.2 * apart, jaw, mouth[1])
    under = jaw[None, :] + WORK / 110 < Y
    like_skin = (to_skin < to_hair) & on
    edge = line & ~ndi.binary_erosion(line, iterations=WORK // 45)
    if np.median(to_hair[seed]) < 0.062:  # noqa: PLR2004  hair so like the skin only the outline tells apart
        edge[:] = False
    face = line & ~(edge & (to_hair < to_skin * 0.8))
    face = (face | (ndi.binary_dilation(line, iterations=WORK // 16) & like_skin)) & ~under & on
    face &= ~_locks(sq, to_hair * 1.9 < to_skin, eyes, near)
    out = np.where(on, HAIR, 0)
    out[face] = SKIN
    below = under & on & (mouth[1] < Y)
    neck = sizeable(below & like_skin & (np.abs(X - chin[0]) < 0.95 * apart) & ~face, WORK**2 / 700)
    near_both = ndi.binary_dilation(face, iterations=12) & ndi.binary_dilation(neck, iterations=12)
    neck |= below & ~face & near_both & (np.abs(X - chin[0]) < 0.95 * apart)  # the jaw's shadow, dark as hair
    out[neck] = NECK
    out[below & ~neck & (to_hair > 0.085) & (to_skin > 0.05) & (chin[1] + 0.1 * apart < Y)] = CLOTH  # noqa: PLR2004  tuned
    red = lab[..., 1]
    collar = (light > 0.55) & (red < 0.6 * skin[1]) & (to_hair > 0.085) & (np.abs(X - chin[0]) < 0.9 * apart)  # noqa: PLR2004  tuned
    dyed = (red > skin[1] + 0.05) | (lab[..., 2] < -0.04) & (to_hair > 0.085)  # noqa: PLR2004  redder than skin, or blue
    out[below & (collar & (chin[1] + 1 < Y) | dyed & (chin[1] - 4 < Y))] = CLOTH
    lip = (ellipse(mouth, 0.33 * apart, 0.125 * apart) < 1) & (out == SKIN)
    lip &= (lab[..., 1] > skin[1] + 0.018) | (light < skin[0] - 0.07)
    out[ndi.binary_closing(lip, iterations=3) & (out == SKIN)] = LIP
    out[eye & (out == SKIN)] = EYE
    if glasses:
        out[_frames(sq, out, eyes, skin[0]) & ~eye] = GLASS
    for part in (SKIN, NECK):  # no crumbs
        here = out == part
        out[here & ~sizeable(here, WORK**2 / 1500)] = HAIR
    return out, seed


def _round(eyes: Eyes, across: float, down: float) -> np.ndarray:
    """What is within so many of its half widths and heights of either eye."""
    far = [ellipse(c, eyes.wide * across, eyes.high * down) for c in (eyes.left, eyes.right)]
    return np.minimum(*far) < 1


def _frames(sq: Square, parts: np.ndarray, eyes: Eyes, tone: float) -> np.ndarray:
    """The dark frames of glasses, round the eyes."""
    apart = eyes.right[0] - eyes.left[0]
    dark = sq.lab[..., 0] < 0.68 * tone
    at = (eyes.left[1] - 0.36 * apart < Y) & (eyes.left[1] + 0.45 * apart > Y)
    at &= np.abs(X - (eyes.left[0] + eyes.right[0]) / 2) < 1.02 * apart
    return dark & at & sq.on & ((parts == SKIN) | sq.line)


def thin_frames(sq: Square, eyes: Eyes) -> np.ndarray:
    """Frames thinner than a pixel of the face: lines greyer and bluer than the skin on both sides of them.

    Told by their hue: the metal shines, so they are as often lighter than the skin as darker.
    """
    off = [ndi.median_filter(sq.lab[..., i], FINE * 3 // 2) - sq.lab[..., i] for i in (1, 2)]
    apart = eyes.right[0] - eyes.left[0]
    at = (np.abs(Y - eyes.left[1]) < 0.55 * apart) & (np.abs(X - (eyes.left[0] + eyes.right[0]) / 2) < 1.02 * apart)
    line = (off[0] + off[1] > 0.03) & at & sq.line & ~_round(eyes, 1, 1)  # noqa: PLR2004  tuned
    return sizeable(ndi.binary_dilation(line), FINE**2 * 2)


def framed(lab: np.ndarray, parts: np.ndarray, rims: np.ndarray) -> None:
    """Draw those thin frames on the small face, in place: a pixel wide and dark, or none of them would show."""
    share = rims.reshape(FACE_SIDE, FINE, FACE_SIDE, FINE).mean((1, 3))
    up, down = np.roll(share, 1, 0), np.roll(share, -1, 0)
    level = np.minimum(np.roll(share, 1, 1), np.roll(share, -1, 1)) > RIM_SHARE / 3
    between = (share > RIM_SHARE / 2) & (share >= up) & (share > down) & level  # the bridge, half in each of two rows
    between &= np.maximum(up, down) < RIM_SHARE
    here = ((share > RIM_SHARE) | between) & np.isin(parts, (SKIN, EYE, GLASS))
    parts[here] = GLASS
    lab[here] = RIM_TONE


def seamless(lab: np.ndarray, parts: np.ndarray, seed: np.ndarray) -> np.ndarray:
    """The colours with the blue that the lens left where hair meets skin in the part's own: the darker, the less."""
    band = WORK * 4 // FACE_SIDE
    hair, skin = parts == HAIR, np.isin(parts, (SKIN, NECK))
    at_skin, at_hair = (ndi.binary_dilation(z, iterations=band) for z in (skin, hair))
    lab = lab.copy()
    for seam, sure in ((hair & at_skin, hair & ~at_skin), (skin & at_hair, seed)):
        own = np.median(lab[sure if sure.any() else seed], 0)
        much = np.clip((own[2] - 0.012 - lab[..., 2]) / 0.012, 0, 1)[..., None] * seam[..., None]
        share = np.clip((lab[..., 0] - 0.2) / max(0.05, own[0] - 0.2), 0, 1)[..., None]
        lab[..., 1:] = lab[..., 1:] * (1 - much) + own[1:] * share * much
    if hair.any():  # its dark locks, off by less than the face, came out blue
        own = np.median(lab[hair], 0)
        dark = hair & (lab[..., 0] <= own[0])
        lab[dark, 2] = np.maximum(lab[dark, 2], min(own[2], 0))
    return lab


def toned(
    lab: np.ndarray, parts: np.ndarray, tones: Mapping[str, str], skin: np.ndarray, hair: np.ndarray
) -> np.ndarray:
    """The colours with the skin's and the hair's middle ones, `skin` and `hair`, brought to the `tones` given.

    Apart, each keeping its light and its shade: one gamma for both would wash the hair out. The mouth and the eyes are
    only lit as the skin is.
    """
    lab = lab.copy()
    if "skin" in tones:
        to = lab_of(tones["skin"])
        lab[np.isin(parts, (SKIN, NECK, EYE, LIP, MOUTH)), 0] *= to[0] / skin[0]
        lab[np.isin(parts, (SKIN, NECK, LIP)), 1:] += TINTED * (to - skin)[1:]
    here = parts == HAIR
    if "hair" in tones and here.any():
        to = lab_of(tones["hair"])
        off = lab[here, 0] - hair[0]
        by = np.clip(STRANDS / max(float(np.percentile(off, 85)), 1e-3), LOCKS, 1.5 * LOCKS)
        lab[here, 0] = np.maximum(to[0] + np.where(off > 0, by, LOCKS) * off, 0)
        by, left = (to - hair)[1:], to[1:] - lab[here, 1:]
        lab[here, 1:] += np.where(by * left > 0, np.sign(by) * np.minimum(np.abs(by), np.abs(left)), 0)  # never past it
    return lab


def lab_of(colour: str) -> np.ndarray:
    """A `#rrggbb` colour in OKLab."""
    return PM.to_lab(np.array([int(colour[i : i + 2], 16) for i in (1, 3, 5)], float))


def middles(lab: np.ndarray, parts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The skin's middle colour, and the hair's (the skin's when there is none)."""
    skin = np.median(lab[parts == SKIN], 0)
    return skin, np.median(lab[parts == HAIR], 0) if (parts == HAIR).any() else skin


def _shapes(lab: np.ndarray, parts: np.ndarray, eyes: Eyes, tone: float) -> dict[int, tuple[float, ...]]:
    """Each open eye's shape, off its dark pixels, by its side (-1 left, 1 right).

    Where its middle is from its point, half its width, and its slant, below 0 with the outer corner up. One that the
    hair hides is the other's mirror.
    """
    out: dict[int, tuple[float, ...]] = {}
    skin = np.isin(parts, (SKIN, EYE))
    for c, side in ((eyes.left, -1), (eyes.right, 1)):
        dark = (ellipse(c, eyes.wide * 1.15, eyes.high * 1.25) < 1) & skin & (lab[..., 0] < tone - 0.13)
        eye = ellipse(c, eyes.wide, eyes.high) < 1
        if dark.sum() < 40 or (parts == HAIR)[eye].mean() > 0.22:  # noqa: PLR2004  tuned
            continue
        weight = (tone - lab[..., 0])[dark]
        x, y = X[dark], Y[dark]
        mx, my = np.average(x, weights=weight), np.average(y, weights=weight)
        spread = np.cov(np.vstack([x, y]), aweights=weight)
        angle = 0.5 * np.arctan2(2 * spread[0, 1], spread[0, 0] - spread[1, 1])
        half = np.clip(2.05 * np.sqrt(spread[0, 0]), 0.82 * eyes.wide, 1.12 * eyes.wide)
        out[side] = (mx - c[0], my - c[1], half, float(np.clip(side * angle, -0.24, 0.12)))
    for side in (-1, 1):
        if side not in out:
            x, *rest = out.get(-side, (0.0, 0.0, eyes.wide, -0.05))
            out[side] = (-x, *rest)
    return out


def shut_by_hand(lab: np.ndarray, parts: np.ndarray, eyes: Eyes, seed: np.ndarray) -> np.ndarray:
    """The colours with the eyes closed, each lid modelled with the shape of its open eye.

    A ball under the skin, lit in the middle and darker to the edge; the crease over it; a lash line that hangs, soft
    inside and firm at the outer corner; a shade under it.
    """
    apart = eyes.right[0] - eyes.left[0]
    out, skin = lab.copy(), np.isin(parts, (SKIN, EYE))
    tone = np.median(lab[seed][:, 0])
    shapes = _shapes(lab, parts, eyes, tone)
    slant = (shapes[-1][3] + shapes[1][3]) / 2
    good = ((lab[..., 0] >= tone - 0.16) & (parts == SKIN)).astype(float)
    for c, side in ((eyes.left, -1), (eyes.right, 1)):
        dx, dy, half, own = shapes[side]
        angle = side * (0.6 * own + 0.4 * slant)
        x, y = X - c[0] - 0.6 * dx, Y - c[1] - 0.5 * dy
        u = (x * np.cos(angle) + y * np.sin(angle)) / (half * 1.1)
        v = (-x * np.sin(angle) + y * np.cos(angle)) / (eyes.high * 1.5)
        far = u * u + v * v
        about = good * (far < 4.5)  # noqa: PLR2004  the skin round it, whose own light goes on over the lid
        reach = half * 0.42
        spread = ndi.gaussian_filter(about, reach) + 1e-4
        new = np.dstack([ndi.gaussian_filter(lab[..., i] * about, reach) / spread for i in range(3)])
        un = np.clip(u, -1, 1)
        edge = np.abs(un)
        sag = 0.16 + 0.52 * (1 - edge**2.2) + 0.05 * side * un
        down = np.clip((v + 0.95) / (sag + 0.95), 0, 1.2)
        lid = down < 1
        new[..., 0] += -0.045 + 0.05 * np.exp(-(((down - 0.48) / 0.2) ** 2)) * (1 - 0.6 * un**2)
        new[..., 0] -= 0.085 * np.clip((down - 0.7) / 0.3, 0, 1) * lid + 0.05 * edge**3
        new[..., 0] -= 0.085 * np.exp(-(((down - 0.1) / 0.085) ** 2)) * (1 - 0.55 * np.abs(u)) * (np.abs(u) < 0.95)  # noqa: PLR2004  the crease
        new[..., 0] -= 0.06 * np.exp(-(((v - sag - 0.24) / 0.17) ** 2)) * (v > sag) * (1 - 0.5 * np.abs(u))
        new[..., 1] += 0.010 * lid
        much = (np.clip((1.12 - far) / 0.4, 0, 1) * skin)[..., None]
        out = out * (1 - much) + new * much
        outer = np.clip((side * un + 1) / 2, 0, 1)
        thick = (0.07 + 0.085 * outer) * (0.125 * apart / eyes.high)
        lash = np.clip(1.6 - np.abs(v - sag) / thick, 0, 1) * (np.abs(u) < 0.98) * (0.64 + 0.34 * outer)  # noqa: PLR2004  tuned
        for at in (0.62, 0.88):  # two lashes longer than the line
            along = np.abs(side * u - at - 0.2 * np.clip((v - sag) / 0.3, 0, 1)) < 0.05  # noqa: PLR2004  tuned
            lash = np.maximum(lash, 0.62 * along * (v > sag) * (v < sag + 0.28))
        lash = (lash * skin)[..., None]
        out = out * (1 - lash) + new[far < 1].mean(0) * (0.38, 0.55, 0.55) * lash
    return out


def small_of(lab: np.ndarray) -> np.ndarray:
    """The colours at FACE_SIDE, each the median of its area, their light and shade raised against those about them."""
    blocks = lab.reshape(FACE_SIDE, FINE, FACE_SIDE, FINE, 3).transpose(0, 2, 1, 3, 4)
    out = np.median(blocks.reshape(FACE_SIDE, FACE_SIDE, FINE**2, 3), 2)
    out[..., 0] += 0.5 * (out[..., 0] - ndi.gaussian_filter(out[..., 0], FACE_SIDE / 22))
    out[..., 0] = np.maximum(out[..., 0], 0.2)
    return out


def small_parts(parts: np.ndarray, on: np.ndarray) -> np.ndarray:
    """The parts at FACE_SIDE: each pixel's the one with most of it, by WEIGHT."""
    blocks = parts.reshape(FACE_SIDE, FINE, FACE_SIDE, FINE).transpose(0, 2, 1, 3).reshape(FACE_SIDE, FACE_SIDE, -1)
    out = np.stack([(blocks == i).sum(2) * w for i, w in enumerate(WEIGHT)], 2).argmax(2)
    there = on.reshape(FACE_SIDE, FINE, FACE_SIDE, FINE).mean((1, 3)) > 0.5  # noqa: PLR2004  mostly the figure
    return np.where(there, np.where(out == 0, HAIR, out), 0)


def _reduced(opened: np.ndarray, shut: np.ndarray, parts: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The tones, and each pixel's with the eyes open and with them closed: a palette's share to each of GROUPS."""
    lids = np.isin(parts, (SKIN, EYE))  # what may change; no hair, no frame
    changed = (np.abs(opened - shut).max(2) > 0.012) & lids  # noqa: PLR2004  seen
    out, out_shut, tones = np.zeros(parts.shape, int), np.zeros(parts.shape, int), []
    for with_open, with_shut, share in GROUPS:
        here, here_shut = np.isin(parts, with_open), np.isin(parts, with_shut)
        if not (here | (here_shut & changed)).any():
            continue
        centres = kmeans(np.vstack([opened[here], shut[here_shut & changed]]) * TELL, share)
        vote = 0.0003 if with_open == (EYE,) else 0.0016
        for lab, to, where in ((opened, out, here), (shut, out_shut, here_shut)):
            to[where] = voted(lab, where, centres, vote)[where] + len(tones)
        tones.extend(centres / TELL)
    _unspeckled(out, parts)
    return np.array(tones), out, np.where(changed | (parts == EYE), out_shut, out)


def voted(lab: np.ndarray, where: np.ndarray, centres: np.ndarray, vote: float) -> np.ndarray:
    """Each pixel's nearest of the `centres`, after a vote with its neighbours in `where`: whole patches of one tone."""
    far = ((lab[:, :, None] * TELL - centres) ** 2).sum(3)
    own = far.argmin(2)
    for _ in range(2):
        votes = [ndi.uniform_filter(((own == j) & where).astype(float), 3) for j in range(len(centres))]
        own = (far - vote * np.dstack(votes)).argmin(2)
    return own


def _unspeckled(tones: np.ndarray, parts: np.ndarray) -> None:
    """Give each pixel in the middle of the skin that is like none of those round it the tone most of them have."""
    for y, x in np.argwhere(ndi.binary_erosion(parts == SKIN, np.ones((3, 3)))):
        about = np.bincount(tones[y - 1 : y + 2, x - 1 : x + 2].ravel())
        if about[tones[y, x]] == 1:
            tones[y, x] = about.argmax()


def hexes_of(tones: np.ndarray, skin: set[int], hair: set[int]) -> list[str]:
    """The tones as `#rrggbb`; one of the `hair`'s that is the same as one of the `skin`'s is a shade darker."""
    rgb = [tuple(int(v) for v in c) for c in PM.to_rgb(tones)]
    taken = {rgb[i] for i in skin}
    for i in hair:
        while rgb[i] in taken:
            rgb[i] = tuple(max(0, v - 1) for v in rgb[i]) if any(rgb[i]) else (1, 1, 1)
    return ["#{:02x}{:02x}{:02x}".format(*c) for c in rgb]


def rows_of(digits: np.ndarray) -> list[str]:
    """A grid of characters as the file's rows."""
    return ["".join(row) for row in digits]


def make(rgb: np.ndarray, close_up: Mapping) -> dict:
    """The portrait's `face` from a picture of them facing the camera, by the hints' `close_up` (check_hints()'s).

    PictureError: no figure in it, or the points and the outline aren't a face's there.
    """
    sq = square_of(rgb, close_up)
    left, right = sq.at["left_eye"], sq.at["right_eye"]
    apart = right[0] - left[0]
    eyes = Eyes(left, right, 0.27 * apart, 0.125 * apart)
    parts, seed = parts_of(sq, eyes, glasses=close_up.get("glasses") is True)
    lab = seamless(sq.lab, parts, seed)
    if "tones" in close_up:
        lab = toned(lab, parts, close_up["tones"], *middles(lab, parts))
    small = small_parts(parts, sq.on)
    looks = small_of(lab), small_of(shut_by_hand(lab, parts, eyes, seed))
    if close_up.get("glasses") == THIN:
        for look in looks:
            framed(look, small, thin_frames(sq, eyes))
    tones, opened, shut = _reduced(*looks, small)
    on = small > 0
    used = sorted(set(opened[on]) | set(shut[on]), key=lambda i: (tones[i][0], i))
    flesh = np.isin(small, (SKIN, NECK, EYE))
    hexes = hexes_of(tones, set(opened[flesh]) | set(shut[flesh]), set(opened[small == HAIR]))
    digit = np.full(len(tones), EMPTY)
    digit[used] = list(DIGITS[: len(used)])
    return {
        "palette": [hexes[i] for i in used],
        "rows": rows_of(np.where(on, digit[opened], EMPTY)),
        "parts": rows_of(np.array(list(LETTER))[small]),
        "closed": rows_of(np.where(on & (shut != opened), digit[shut], EMPTY)),
        "points": {name: [round(float(v) / FINE, 1) for v in sq.at[name]] for name in FACE_POINTS},
    }


def preview(face: Mapping) -> Image.Image:
    """The face enlarged, its parts in flat colours with the points marked, and the face with its eyes closed.

    Under it a row for each of its looks, the same three.
    """
    shown = {"": face} | {name: looking(face, name) for name in face.get("looks", {})}
    rows = [beside(_previewed(face, grids)) for grids in shown.values()]
    out = Image.new("RGB", (rows[0].width, sum(row.height for row in rows)), PM.FLOOR)
    for n, row in enumerate(rows):
        out.paste(row, (0, n * row.height))
    return out


def looking(face: Mapping, name: str) -> dict[str, list[str]]:
    """The `rows`, the `parts` and the `closed` of a face's look: its patch laid on the face's."""
    patch = face["looks"][name]
    out = {}
    for key in PATCH_GRIDS:
        grid = [EMPTY * FACE_SIDE] * FACE_SIDE if key == "closed" else list(face[key])
        for y, row in enumerate(patch[key], patch["y"]):
            under = grid[y]
            x, end = patch["x"], patch["x"] + len(row)
            laid = "".join(u if c == EMPTY else c for c, u in zip(row, under[x:end], strict=True))
            grid[y] = under[:x] + laid + under[end:]
        out[key] = grid
    return out


def _previewed(face: Mapping, grids: Mapping) -> list[Image.Image]:
    """One look for the preview, by its `grids`: itself, its parts, its eyes closed."""
    shut = [
        "".join(c if c != EMPTY else r for r, c in zip(row, closed, strict=True))
        for row, closed in zip(grids["rows"], grids["closed"], strict=True)
    ]
    numbered = [row.translate(str.maketrans(LETTER[1:], DIGITS[: len(LETTER) - 1])) for row in grids["parts"]]
    flat = ["#{:02x}{:02x}{:02x}".format(*c) for c in PARTS_LOOK]
    parts = PM.enlarged(numbered, flat)
    pen = ImageDraw.Draw(parts)
    for at in face["points"].values():
        x, y = ((v + 1) * PM.SCALE for v in at)  # the preview's margin is a pixel
        pen.line([(x - PM.SCALE, y), (x + PM.SCALE, y)], fill=POINT, width=3)
        pen.line([(x, y - PM.SCALE), (x, y + PM.SCALE)], fill=POINT, width=3)
    return [PM.enlarged(grids["rows"], face["palette"]), parts, PM.enlarged(shut, face["palette"])]


def beside(images: Sequence[Image.Image]) -> Image.Image:
    """Pictures in a row, from the top."""
    out = Image.new("RGB", (sum(i.width for i in images), max(i.height for i in images)), PM.FLOOR)
    x = 0
    for image in images:
        out.paste(image, (x, 0))
        x += image.width
    return out
