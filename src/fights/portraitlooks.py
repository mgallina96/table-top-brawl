"""The looks of a fighter's face from more pictures: `fights-portrait NAME --face ... --look LOOK PICTURE`.

`make(rgb, pictures, close_up)` is portraitface.make() for a face and its looks: pictures like the face's in which only
the face moves, cut as it is. Each look becomes a patch on the neutral face, in one palette. What it adds:

1. the jaw that drops over the neck or the collar is skin (_dropped());
2. the mouth (_mouth()): its opening is what its teeth, its dark and its tongue span, for thresholds on the skin's tones
   alone take the lower lip with it; then the lips round it;
3. the eyes: the opening is what the white and the iris span (_openings()), and all round it is skin, or pale lids pass
   for the white; open (_eyes()), the two are pushed apart, or at this size they are one grey; shut, the picture's own
   lash line is kept (_lashes()), or a lid is a flat patch;
4. the lids of `limp` over each look's eyes, for a black eye that swells shut;
5. the tones (_tones()): one palette for them all, a share to each group of parts; what didn't move is the neutral's.

Nothing here goes by who it is: how dark the skin is comes from the picture, the glasses from the hints. The numbers
were tuned by eye on the renders of three fighters, one fair, one in glasses, one dark (docs/dev/web.md).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import ConvexHull, QhullError

from fights import portraitface as PF
from fights import portraitmaker as PM
from fights.engine.portraits import DIGITS, EMPTY, FACE_POINTS, FACE_SIDE
from fights.portraitface import CLOTH, EYE, FINE, GLASS, HAIR, LIP, MOUTH, NECK, SKIN, WORK, X, Y

if TYPE_CHECKING:
    from collections.abc import Mapping

NEUTRAL = ""  # the face itself, among its looks
SHUT = frozenset({"limp", "wince"})  # the looks whose eyes are closed
GROUPS = (  # the palette's share of each group of parts: 30 in all, FACE_COLOURS at most
    ((SKIN, NECK), 9),
    ((LIP,), 4),
    ((EYE,), 6),  # open ones: closed, they are skin
    ((HAIR, GLASS), 6),
    ((CLOTH,), 2),
    ((MOUTH,), 3),
)
VOTE, VOTE_FINE = 0.0016, 0.0003  # how much a pixel's neighbours pull its tone to theirs; less in an eye and a mouth
WEIGHT = np.append(PF.WEIGHT, 1.9)  # a part's weight when a pixel holds several: an open mouth may be a row tall
MOVED = 0.012  # a colour this far from another is seen
CRUMB = 4  # fewer changed pixels than this, by themselves, are the tones' doing, not the face's
GAZE = 0.33  # the share of a pixel that the white and the iris take to show in it
PALE = 0.77  # a skin lighter than this is lighter than the white of its eyes
LOW = 0.17  # no tone is darker
DARK_SKIN = (0.52, 0.59)  # the lightness of a dark skin, and of one that isn't: between them, in part


class Face(NamedTuple):
    """What every look of a face is worked out from."""

    sq: PF.Square
    eyes: PF.Eyes
    parts: np.ndarray  # the neutral's, its lips still skin
    seed: np.ndarray  # a sure piece of its skin
    skin: np.ndarray  # the skin's middle colour
    apart: float  # the eyes' distance
    glasses: bool  # dark frames
    rims: np.ndarray | None  # where thin ones are
    dark: float  # how dark the skin is, 0 to 1


class Drawn(NamedTuple):
    """A look as worked out at FINE times its size."""

    lab: np.ndarray
    parts: np.ndarray
    teeth: np.ndarray
    white: np.ndarray  # of the open eyes
    iris: np.ndarray


class Small(NamedTuple):
    """A look at FACE_SIDE: its colours, with its eyes as they are and closed, and its parts."""

    lab: np.ndarray
    shut: np.ndarray
    parts: np.ndarray
    gaze: np.ndarray  # where the white or the iris shows: the rest of an eye is skin


def make(rgb: np.ndarray, pictures: Mapping[str, np.ndarray], close_up: Mapping) -> dict:
    """The portrait's `face` with its `looks`, by the hints' `close_up`, from its picture and one for each look.

    PictureError: as portraitface.make(), or a picture of another size.
    """
    for name, picture in pictures.items():
        if picture.shape != rgb.shape:
            sizes = [f"{p.shape[1]} x {p.shape[0]}" for p in (picture, rgb)]
            msg = f"--look {name}: its picture is {sizes[0]} and the face's {sizes[1]}: only the face may differ"
            raise PM.PictureError(msg)
    face = _face_of(rgb, close_up)
    labs = {NEUTRAL: face.sq.lab} | {name: PF.cropped(p, face.sq.crop) for name, p in pictures.items()}
    drawn = _toned({name: _drawn(face, lab, name) for name, lab in labs.items()}, face, close_up.get("tones", {}))
    face = face._replace(skin=np.median(drawn[NEUTRAL].lab[face.seed], 0))
    small = {name: _small(face, d, _lids(face, drawn, name), shut=name in SHUT) for name, d in drawn.items()}
    return _file(small, face)


def _face_of(rgb: np.ndarray, close_up: Mapping) -> Face:
    """The neutral face: its square, where its eyes are, its parts."""
    sq, glasses = PF.square_of(rgb, close_up), close_up.get("glasses") is True
    left, right = sq.at["left_eye"], sq.at["right_eye"]
    apart = float(right[0] - left[0])
    eyes = PF.Eyes(left, right, 0.27 * apart, 0.125 * apart)
    parts, seed = PF.parts_of(sq, eyes, glasses=glasses)
    parts[parts == LIP] = SKIN  # _mouth() finds them, in each look
    skin = np.median(sq.lab[seed], 0)
    light, deep = DARK_SKIN[1], DARK_SKIN[1] - DARK_SKIN[0]
    rims = PF.thin_frames(sq, eyes) if close_up.get("glasses") == PF.THIN else None
    return Face(sq, eyes, parts, seed, skin, apart, glasses, rims, float(np.clip((light - skin[0]) / deep, 0, 1)))


# ------------------------------------------------------------------------------------------ what is where in a look


def _drawn(face: Face, lab: np.ndarray, name: str) -> Drawn:
    """A look's colours and its parts."""
    parts = face.parts.copy()
    if name != NEUTRAL:
        parts[_dropped(face, lab)] = SKIN
    lab = PF.seamless(lab, parts, face.seed)
    lips, inside, teeth = _mouth(face, lab, parts == SKIN, still=name == NEUTRAL)
    parts[lips] = LIP
    parts[inside] = MOUTH
    nothing = np.zeros_like(inside)
    white, iris = (nothing, nothing) if name in SHUT else _openings(face, lab, parts, rolled=name == "shock")
    return Drawn(lab, parts, teeth & inside, white, iris)


def _dropped(face: Face, lab: np.ndarray) -> np.ndarray:
    """The chin that comes down over the neck, the collar or the hair: what moved there and is like the skin."""
    now, was = (ndi.gaussian_filter(v, (2, 2, 0)) for v in (lab, face.sq.lab))
    chin, mouth, apart = face.sq.at["chin"], face.sq.at["mouth"], face.apart
    moved = (np.abs(now - was).max(2) > 0.035) & np.isin(face.parts, (NECK, CLOTH, HAIR))  # noqa: PLR2004  tuned
    moved &= (mouth[1] + 0.16 * apart < Y) & (chin[1] + 0.3 * apart > Y) & (np.abs(X - mouth[0]) < 0.6 * apart)
    like = (np.abs(now - face.skin) * (0.6, 1, 1)).max(2) < 0.11  # noqa: PLR2004  tuned
    jaw = ndi.binary_opening(ndi.binary_closing(moved & like, iterations=4), iterations=3)
    return PF.sizeable(jaw, 3 * FINE**2)


def _mouth(face: Face, lab: np.ndarray, skin: np.ndarray, *, still: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The lips, the inside of the mouth (nothing when it is shut) and the teeth, within the `skin`.

    `still`: the neutral's, which is where the hints' point is; in a look it may have gone down with the jaw.
    """
    at, apart, tone = face.sq.at["mouth"], face.apart, face.skin
    middle = at if still else at + np.array([0, 0.06 * apart])
    zone = (PF.ellipse(middle, 0.4 * apart, (0.16 if still else 0.26) * apart) < 1) & skin
    light, red, yellow = (ndi.gaussian_filter(lab[..., i], 0.8) for i in range(3))
    inside, teeth = _opening(face, (light, red, yellow), zone & (np.abs(X - middle[0]) < 0.36 * apart))
    light, red, yellow = (ndi.gaussian_filter(lab[..., i], 1.5) for i in range(3))
    lips = (red > tone[1] + 0.02) | (yellow < tone[2] - 0.03) | (light < tone[0] - 0.14)
    lips = ndi.binary_opening(ndi.binary_closing(lips & zone, iterations=4), iterations=4)
    labels, n = ndi.label(lips | inside)
    if n:
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0
        lips = ndi.binary_fill_holes(labels == sizes.argmax())
    if inside.any():
        lips |= ndi.binary_dilation(inside, iterations=6)
    return lips & zone, inside, teeth


def _opening(face: Face, lab: tuple[np.ndarray, ...], near: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The mouth's opening, `near` its middle, and the teeth: greyer and bluer than the skin, where it isn't dark.

    An open mouth has no dents, so it is all that they, the dark and the tongue span. Between shut lips there is only a
    thin dark line: no opening.
    """
    (light, red, yellow), tone, apart = lab, face.skin, face.apart
    dark = 0.57 * tone[0]
    teeth = near & (red < 0.61 * tone[1]) & (yellow < tone[2] - 0.016) & (light > dark)
    lips = PF.ellipse(face.sq.at["mouth"], 0.2 * apart, 0.07 * apart) < 1
    blue = min(float(np.median(face.sq.lab[lips][:, 2])) - 0.03, -0.035)  # a tongue is a bluer red than the lips
    tongue = near & (yellow < blue) & (red < 0.075)  # noqa: PLR2004  tuned
    sure = ndi.binary_opening(teeth | tongue | (near & (light < 1.03 * dark)))
    sure = PF.sizeable(sure, 75)
    nothing = np.zeros_like(near)
    if (teeth & sure).sum() < FINE**2 and sure.sum(0).max() < 0.045 * apart:
        return nothing, nothing
    return _spanned(sure) & near, teeth


def _openings(face: Face, lab: np.ndarray, parts: np.ndarray, *, rolled: bool) -> tuple[np.ndarray, np.ndarray]:
    """The white and the iris of the eyes, before the `tones`: the white is bluer than the skin under that eye.

    Pale skin that is like it goes on out of the eye, and the white doesn't: the lash line closes it in.
    `rolled`: the iris is up under the lid, and the white goes on below it.
    """
    light, red, yellow = (ndi.gaussian_filter(lab[..., i], 0.7) for i in range(3))
    white, iris = np.zeros(light.shape, bool), np.zeros(light.shape, bool)
    apart, tone = face.apart, face.skin
    for eye in face.eyes[:2]:
        middle = eye + np.array([0, 0.02 * apart])
        oval = PF.ellipse(middle, 0.25 * apart, 0.14 * apart) < 1
        near = oval & np.isin(parts, (EYE, SKIN))
        under = (PF.ellipse(middle, 0.3 * apart, 0.2 * apart) < 1) & ~oval & (parts == SKIN)
        skin = np.median(lab[under], 0) if under.sum() > 3 * FINE**2 else tone
        pale, seen = near & (yellow < skin[2] - 0.012) & (red < skin[1] + 0.02), None
        if tone[0] > PALE:
            seen = _coloured(face, (light, red, yellow), near, eye)
        if seen is None:
            pale &= light > skin[0] - (0.08 if face.glasses else 0.05)
        else:  # a white that is darker than such a skin: what is pale beside the iris
            rows = np.nonzero(seen.any(1))[0]
            pale = near & ~seen & (np.abs(light / tone[0] - 0.74) < 0.17) & (yellow < tone[2] - 0.003)  # noqa: PLR2004  tuned
            pale &= (
                (red < tone[1] + 0.005)
                & (rows[0] - 1 < Y)
                & (rows[-1] + (0.1 if rolled else 0.02) * apart > Y)
                & (np.abs(X - eye[0]) < 0.21 * apart)
            )
        labels, _ = ndi.label(pale)
        sizes = np.bincount(labels.ravel())
        out = np.bincount(labels[near & ~ndi.binary_erosion(oval, iterations=3)], minlength=len(sizes))
        here = PF.sizeable(pale & (out < 0.12 * sizes)[labels], 12)
        if seen is not None:
            iris |= seen
            white |= here | (_spanned(here | seen) & near & ~seen & (light > 0.57 * tone[0]))  # its pink with it
            continue
        if not here.any():
            continue
        rows = np.nonzero(here.any(1))[0]
        dark = near & (light < 0.72 * max(skin[0], tone[0])) & ((yellow > tone[2] + 0.012) | (light < 0.45 * tone[0]))
        dark &= (rows[0] - 0.07 * apart < Y) & (rows[-1] + 0.02 * apart > Y) & (np.abs(X - eye[0]) < 0.13 * apart)
        pupil = _spanned(PF.sizeable(ndi.binary_opening(dark), 25)) & near & ~here
        here |= _spanned(here | pupil) & near & ~pupil & (light > 0.72 * skin[0])  # its pink, where it meets a lid
        iris |= pupil
        white |= here
    return white, iris


def _coloured(face: Face, lab: tuple[np.ndarray, ...], near: np.ndarray, eye: np.ndarray) -> np.ndarray | None:
    """An iris told by its colour alone, off the skin's to the green or the blue. None: no such iris there."""
    (light, red, yellow), tone = lab, face.skin
    hue = near & (red < tone[1] - 0.025) & (np.abs(yellow - tone[2]) > 0.014) & (light < 0.9 * tone[0])  # noqa: PLR2004  tuned
    hue &= np.abs(X - eye[0]) < 0.15 * face.apart
    hue = PF.sizeable(ndi.binary_opening(hue), 30)
    return _spanned(hue) & near if hue.any() else None


def _spanned(mask: np.ndarray) -> np.ndarray:
    """All that lies between the pixels of `mask`; nothing when they are on one line."""
    points = np.argwhere(mask)[:, ::-1]
    try:
        return PF.area(mask.shape, [(float(x), float(y)) for x, y in points[ConvexHull(points).vertices]])
    except QhullError, ValueError:  # all on one line, or none
        return np.zeros_like(mask)


# ------------------------------------------------------------------------------------------ its colours


def _toned(drawn: dict[str, Drawn], face: Face, tones: Mapping[str, str]) -> dict[str, Drawn]:
    """The looks with their skin and hair brought to the `tones`, and a dark skin given light and shade to show."""
    skin, hair = PF.middles(drawn[NEUTRAL].lab, drawn[NEUTRAL].parts)
    deep = _shadow(face, drawn)
    first = drawn[NEUTRAL]
    red = float(np.median(first.lab[first.parts == LIP, 1])) - skin[1] if (first.parts == LIP).any() else 0.0
    out = {}
    for name, look in drawn.items():
        parts = np.where((look.parts == EYE) & ~_gaze(look), SKIN, look.parts)  # the lids are skin, not eye
        lab = PF.toned(look.lab, parts, tones, skin, hair)
        lab = _painted(lab, look.parts == LIP, red)
        lab = _modelled(face, lab, look) if face.dark else _unshadowed(face, lab, look, deep)
        out[name] = look._replace(lab=lab)
    return out


def _painted(lab: np.ndarray, lips: np.ndarray, red: float) -> np.ndarray:
    """Lipstick, lips so much redder than the skin: as deep as it was before the picture's shadows were opened."""
    much = float(np.clip((red - 0.07) / 0.04, 0, 1))
    if not much:
        return lab
    lab = lab.copy()
    lab[lips] *= (1 - 0.14 * much, 1 + 0.25 * much, 1 + 0.25 * much)
    return lab


def _shadow(face: Face, drawn: dict[str, Drawn]) -> float:
    """How deep the shadow on the closed lids is, 0 to 1: none that shows on most, or behind dark frames."""
    if face.glasses or "limp" not in drawn:
        return 0
    lids = (_from_eyes(face, 1, 1) < 1) & np.isin(drawn["limp"].parts, (SKIN, EYE))
    share = float(np.median(drawn["limp"].lab[lids, 0])) / face.skin[0] if lids.any() else 1
    return float(np.clip((0.62 - share) / 0.08, 0, 1))


def _unshadowed(face: Face, lab: np.ndarray, look: Drawn, deep: float) -> np.ndarray:
    """A lid under a deep shadow, lifted: at this size it and its lashes would be one dark patch."""
    if not deep:
        return lab
    tone = np.median(lab[face.seed], 0)
    lids = np.clip((1.5 - _from_eyes(face, 1.5, 2.1, -0.07 * face.apart)) / 0.5, 0, 1)
    lids *= (np.isin(look.parts, (SKIN, EYE)) & ~_gaze(look)) * np.clip((lab[..., 0] / tone[0] - 0.3) / 0.12, 0, 1)
    lab = lab.copy()
    lab[..., 0] += 0.45 * deep * lids * np.maximum(0, tone[0] - lab[..., 0])
    return lab


def _gaze(look: Drawn) -> np.ndarray:
    """What shows of the eyes, and the thin line round it."""
    return ndi.binary_dilation(look.white | look.iris, iterations=1)


def _modelled(face: Face, lab: np.ndarray, look: Drawn) -> np.ndarray:
    """A dark skin with its light and its shade further apart, and the shadow on its lids lifted.

    On a dark skin all of it lies close together, and a closed lid under eye shadow would be a hole.
    """
    tone = np.median(lab[face.seed], 0)
    lab = lab.copy()
    gaze, parts = _gaze(look), look.parts
    flesh = np.isin(parts, (SKIN, NECK, EYE)) & ~gaze
    up = 0.07 * face.apart
    off = np.clip((_from_eyes(face, 1, 1) - 0.8) / 0.6, 0, 1)  # the lids have their own, under here
    apart = (0.75 * (ndi.gaussian_filter(lab[..., 0], 5) - tone[0])).clip(-0.10, 0.12)
    lab[flesh, 0] += (face.dark * off * apart)[flesh]
    lids = np.clip((1.5 - _from_eyes(face, 1.5, 2.1, -up)) / 0.5, 0, 1) * (np.isin(parts, (SKIN, EYE)) & ~gaze)
    lids *= face.dark * np.clip((lab[..., 0] - 0.14) / 0.06, 0, 1) * (lab[..., 0] < tone[0])  # not the lashes
    lab[..., 0] += 0.6 * lids * (tone[0] - lab[..., 0])
    for i in (1, 2):
        lab[..., i] -= 0.8 * lids * np.maximum(0, lab[..., i] - tone[i])
    return lab


def _from_eyes(face: Face, across: float, down: float, lower: float = 0) -> np.ndarray:
    """How far each pixel is from the nearer eye, squared, 1 at so many of its half widths and heights.

    `lower`: so many pixels under the eye's middle.
    """
    eyes = face.eyes
    far = [PF.ellipse(c + np.array([0, lower]), eyes.wide * across, eyes.high * down) for c in (eyes.left, eyes.right)]
    return np.minimum(*far)


def _lids(face: Face, drawn: dict[str, Drawn], name: str) -> np.ndarray:
    """The look's colours with its eyes closed: the lids of `limp` over them, or without it lids modelled there."""
    look = drawn[name]
    if "limp" not in drawn:
        return PF.shut_by_hand(look.lab, look.parts, face.eyes, face.seed)
    much = np.clip((1.25 - _from_eyes(face, 1.5, 1.75, 0.02 * face.apart)) / 0.4, 0, 1)[..., None]
    return look.lab * (1 - much) + drawn["limp"].lab * much


# ------------------------------------------------------------------------------------------ at its size


def _cells(a: np.ndarray) -> np.ndarray:
    """The pixels of each pixel at FACE_SIDE, along the third axis."""
    blocks = a.reshape(FACE_SIDE, FINE, FACE_SIDE, FINE, -1).transpose(0, 2, 1, 3, 4)
    return blocks.reshape(FACE_SIDE, FACE_SIDE, FINE**2, *a.shape[2:])


def _small(face: Face, look: Drawn, lids: np.ndarray, *, shut: bool) -> Small:
    """A look at FACE_SIDE, with its own eyes (closed already: `shut`) and with the `lids` over them."""
    counts = np.stack([_cells(look.parts == i).sum(2) * w for i, w in enumerate(WEIGHT)], 2)
    most = counts.argmax(2)
    parts = np.where(_cells(face.sq.on).mean(2) > 0.5, np.where(most == 0, HAIR, most), 0)  # noqa: PLR2004  a half
    lips = _cells(look.parts == LIP).mean(2)
    for y, x in np.argwhere(parts[:-1] == MOUTH):  # a lower lip under every open mouth
        if parts[y + 1, x] == SKIN and lips[y + 1, x] > 0.15:  # noqa: PLR2004  tuned
            parts[y + 1, x] = LIP
    if (parts == MOUTH).sum() < 3:  # noqa: PLR2004  a crumb of one is no opening
        parts[parts == MOUTH] = LIP
    gaze = (_cells(look.white | look.iris).mean(2) > GAZE) & np.isin(parts, (SKIN, EYE))
    own, closed = _shown(face, look, look.lab, parts, shut=shut), _shown(face, look, lids, parts, shut=True)
    if face.rims is not None:
        PF.framed(own, parts, face.rims)
        PF.framed(closed, parts, face.rims)
        gaze &= parts != GLASS
    return Small(own, closed, parts, gaze)


def _shown(face: Face, look: Drawn, lab: np.ndarray, parts: np.ndarray, *, shut: bool) -> np.ndarray:
    """The colours at FACE_SIDE: the median of each pixel's area, but the brows, eyes and mouth, which it loses."""
    out, blocks = PF.small_of(lab), _cells(lab)
    high = Y - face.eyes.left[1]
    brow = (-0.36 * face.apart < high) & (high < -0.13 * face.apart) & (look.parts == SKIN)
    _medians(out, blocks, _cells(brow & (lab[..., 0] < face.skin[0] - 0.2)), 0.36)
    (_lashes if shut else _eyes)(face, look, lab, out)
    lips, inside, teeth = (_cells(m) for m in (look.parts == LIP, look.parts == MOUTH, look.teeth))
    _medians(out, blocks, lips & (parts == LIP)[..., None], 0.1)
    for y, x in np.argwhere(parts == MOUTH):
        if teeth[y, x].mean() > 0.28:  # noqa: PLR2004  a row of their own, or at this size they are gone
            light, red, yellow = np.median(blocks[y, x][teeth[y, x]], 0)
            out[y, x] = np.clip(light + 0.18, 0.66, 0.88), 0.3 * red, 0.3 * yellow
        elif (rest := inside[y, x] & ~teeth[y, x]).any():
            out[y, x] = np.median(blocks[y, x][rest], 0) * (0.8, 1, 1)
    out[..., 0] = np.maximum(out[..., 0], LOW)
    return out


def _medians(out: np.ndarray, blocks: np.ndarray, cells: np.ndarray, least: float) -> None:
    """Give each pixel with more than that share of its area in `cells` the median of that part alone."""
    for y, x in np.argwhere(cells.mean(2) > least):
        out[y, x] = np.median(blocks[y, x][cells[y, x]], 0)


def _lashes(face: Face, look: Drawn, lab: np.ndarray, out: np.ndarray) -> None:
    """The dark line of a closed eye: what is darker than the lid about it, darker still. Less so behind a frame."""
    light = ndi.gaussian_filter(lab[..., 0], 1)
    under = 0.05 - 0.028 * face.dark
    line = light < ndi.gaussian_filter(lab[..., 0], 14) - under
    line &= np.isin(look.parts, (SKIN, EYE)) & (_from_eyes(face, 1.25, 1.1, 0.05 * face.apart) < 1)
    cells, blocks = _cells(line), _cells(lab)
    least, darker = (0.45, 0.03) if face.glasses else (0.22, 0.10 + 0.04 * face.dark)
    for y, x in np.argwhere(cells.mean(2) > least):
        tone = np.median(blocks[y, x][cells[y, x]], 0)
        out[y, x] = max(LOW, tone[0] - darker), *tone[1:]


def _eyes(face: Face, look: Drawn, lab: np.ndarray, out: np.ndarray) -> None:
    """Open eyes: a pixel that the white or the iris takes is that alone, the white lifted, the iris its own colour.

    The mean of both, or of either and the lids, would be one grey. Where neither shows, the lash line over them.
    """
    blocks, white, iris = _cells(lab), _cells(look.white), _cells(look.iris)
    lash = lab[..., 0] < 0.55 * face.skin[0]
    lash &= ndi.binary_dilation(look.white | look.iris, iterations=FINE) & np.isin(look.parts, (SKIN, EYE))
    _medians(out, blocks, _cells(lash & ~look.white & ~look.iris), 0.4)
    least = np.minimum(lab[look.iris, 1:].mean(0), 0) if look.iris.any() else 0  # green or blue only if all of it is
    for y, x in np.argwhere((white | iris).mean(2) > GAZE):
        if white[y, x].mean() < 0.3 and iris[y, x].any():  # noqa: PLR2004  tuned
            own = blocks[y, x][iris[y, x]]
            light, red, yellow = own[own[:, 0] >= np.median(own[:, 0])].mean(0)  # its colour, not the pupil's black
            out[y, x] = (
                light * (0.85 + 0.35 * face.dark),
                *(1.5 * np.maximum((red, yellow), least)),
            )  # a blue glint isn't its colour
        else:
            light, red, yellow = blocks[y, x][white[y, x]].mean(0)
            out[y, x] = min(0.7 * light + 0.28 + 0.12 * face.dark, 0.9), 0.35 * red, 0.35 * yellow


# ------------------------------------------------------------------------------------------ one palette


def _here(look: Small, parts: tuple[int, ...], *, shut: bool) -> np.ndarray:
    """Where a look has those parts; of an eye, only what shows when it isn't `shut`, the rest being skin."""
    gaze = np.zeros_like(look.gaze) if shut else look.gaze
    if parts == (EYE,):
        return gaze
    return np.isin(look.parts, (*parts, EYE) if SKIN in parts else parts) & ~gaze


def _tones(small: dict[str, Small]) -> tuple[np.ndarray, dict[str, np.ndarray], dict[str, np.ndarray]]:
    """The tones, and each look's pixels' with its own eyes and with them closed: GROUPS' shares of one palette."""
    tones: list[np.ndarray] = []
    own = {name: np.zeros(look.parts.shape, int) for name, look in small.items()}
    lids = {name: np.zeros(look.parts.shape, int) for name, look in small.items()}
    lidded = small.get("limp", small[NEUTRAL])
    for parts, share in GROUPS:
        seen = [look.lab[_here(look, parts, shut=name in SHUT)] for name, look in small.items()]
        if SKIN in parts:  # the lids are few among so much skin
            seen += [lidded.shut[lidded.parts == EYE]] * 3
        values = np.vstack(seen)
        if not len(values):
            continue
        centres = PF.kmeans((values[::3] if len(values) > 4000 else values) * PF.TELL, share)  # noqa: PLR2004  enough
        vote = VOTE_FINE if parts in {(EYE,), (MOUTH,)} else VOTE
        for name, look in small.items():
            for lab, to, shut in ((look.lab, own[name], name in SHUT), (look.shut, lids[name], True)):
                here = _here(look, parts, shut=shut)
                to[here] = PF.voted(lab, here, centres, vote)[here] + len(tones)
        tones.extend(centres / PF.TELL)
    return np.array(tones), own, lids


def _file(small: dict[str, Small], face: Face) -> dict:
    """The looks as the file has them: the neutral's rows, and for each other a patch of what differs."""
    tones, own, lids = _tones(small)
    first = small[NEUTRAL]
    on = first.parts > 0
    for name, look in small.items():
        if name != NEUTRAL:  # what didn't move is the neutral's, to the pixel
            same = (np.abs(look.lab - first.lab).max(2) < MOVED) & (look.parts == first.parts)
            same &= (look.parts != EYE) | (name not in SHUT)
            moved = ~same & ((own[name] != own[NEUTRAL]) | (look.parts != first.parts))
            same |= moved & ~PF.sizeable(~same, CRUMB) & (look.parts == first.parts)
            own[name][same] = own[NEUTRAL][same]
    if "limp" in small:  # the lids over the other looks are limp's, to the pixel
        for name, look in small.items():
            its = np.abs(look.shut - small["limp"].lab).max(2) < MOVED
            its &= np.isin(look.parts, (SKIN, EYE)) & (small["limp"].parts == look.parts)
            lids[name][its] = own["limp"][its]
    closed = {
        name: np.isin(look.parts, (SKIN, EYE))
        & (np.abs(look.shut - look.lab).max(2) > MOVED)
        & (lids[name] != own[name])
        for name, look in small.items()
    }
    used = set().union(*(set(own[n][on]) | set(lids[n][closed[n]]) for n in small))
    order = sorted(used, key=lambda i: (tones[i][0], i))
    flesh, hair = (set(own[NEUTRAL][np.isin(first.parts, parts)]) for parts in ((SKIN, NECK, EYE), (HAIR,)))
    hexes = PF.hexes_of(tones, flesh, hair)
    digit = np.full(len(tones), EMPTY)
    digit[order] = list(DIGITS[: len(order)])
    letter = np.array(list(PF.LETTER))

    def grids(name: str) -> dict[str, np.ndarray]:
        shut = np.where(closed[name], digit[lids[name]], EMPTY)
        return {"rows": np.where(on, digit[own[name]], EMPTY), "parts": letter[small[name].parts], "closed": shut}

    neutral = grids(NEUTRAL)
    return {
        "palette": [hexes[i] for i in order],
        **{key: PF.rows_of(grid) for key, grid in neutral.items()},
        "points": {name: [round(float(v) / FINE, 1) for v in face.sq.at[name]] for name in FACE_POINTS},
        "looks": {name: _patch(grids(name), neutral) for name in small if name != NEUTRAL},
    }


def _patch(grids: dict[str, np.ndarray], neutral: dict[str, np.ndarray]) -> dict:
    """A look as the file has it: the box of all that differs from the neutral face, EMPTY where nothing does."""
    grids = {k: g if k == "closed" else np.where(g == neutral[k], EMPTY, g) for k, g in grids.items()}
    ys, xs = np.nonzero(np.any([g != EMPTY for g in grids.values()], 0))
    if not len(ys):  # the same picture
        ys = xs = np.array([0])
    box = np.s_[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    return {"x": int(xs.min()), "y": int(ys.min())} | {k: PF.rows_of(g[box]) for k, g in grids.items()}
