"""A portrait's layers from more sets of pictures: `fights-portrait --layer` (torn-clothes).

Each further layer is the same three pictures (the portrait, the T-pose, the T-pose from behind) with one garment less.
Every picture of a layer is brought to the first one's height by its head (level()), for shoes lift who wears them, and
cut to its box, so a pixel is the same place on all of them: `Set` holds a layer's three mosaics and `opened()` makes
one. `layered()` then puts them in the portrait's palette, which grows by the colours they need (widened()), cuts them
along the first's outlines and moves, and adds to the parts `layers`, `shoes` and `pose`.

The first layer is the portrait as it is made without the others, in its own colours. Two things in it are the next
layer's: what a skirt hides of the body, which is made up when there is no such picture, and where a shoe's outline is
narrower than the foot. The head is the first's in all of them.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from fights import portraitmaker as PM
from fights import portraitparts as PP
from fights.engine.portraits import COVERED, EMPTY, MAX_COLOURS, PIECES, POSE_JOINTS, SCALE, SIDES, Portrait

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

LEAST_COVER = 0.9  # a layer covers so much of the first one's body, or it is of another pose,
LOOSE = 3  # ... to so many of the T-pose's pixels: a sleeve stands off the arm in it
SERVED = 0.035  # a pixel this near one of the palette's colours needs no other
SAMPLE = 20000  # so many of the pixels that need one choose the others
HEAD_TALL, HEAD_WIDE = 0.13, 0.14  # the head's part of the figure's height that layers are lined up by, and how wide,
RISES = 0.06  # ... which stands at most this share of it higher or lower,
EDGE = 4  # a figure's edge that isn't of its colour, in the picture's pixels
SKIP = 3  # ... every so many pixels of it compared
BELT = 4  # a skirt's first rows stay the body's own too, in the parts' pixels: they bend with the waist
BELOW = ("torso", *(f"{side}_{leg}" for side in SIDES for leg in ("upper_leg", "lower_leg")))  # what a skirt hides
WRIST, ANKLE = 0.95, 0.93  # with no hint, how far along the T-pose's half width and height they are


class Set(NamedTuple):
    """One layer's three pictures on the first one's grids."""

    card: PM.Mosaic
    front: PM.Mosaic
    back: PM.Mosaic


class Head(NamedTuple):
    """What a picture of the first layer shows of the head, and where: the layers are lined up by it."""

    seen: np.ndarray
    y: int
    x: int


class Under(NamedTuple):
    """The next layer's three pictures, levelled, and where its figure is in each."""

    pictures: list[np.ndarray]
    masks: list[np.ndarray]


class First(NamedTuple):
    """What of the first layer's pictures the others are cut by."""

    boxes: tuple[PM.Box, PM.Box, PM.Box]  # its figure's box in each
    sizes: tuple[tuple[int, int], ...]  # the pictures' own
    made: PM.Made
    pose: PP.Pose  # its T-pose's
    back: PM.Mosaic
    heads: tuple[Head, ...]  # its head in each


def first_of(pictures: Sequence[np.ndarray], made: PM.Made, pose: PP.Pose, back: PM.Mosaic) -> First:
    """The first layer, from its three pictures and what was made of them; `made`: its portrait with the parts cut."""
    masks = [PM.cut_out(p) for p in pictures]
    boxes = tuple(PM.box_of(m) for m in masks)
    heads = tuple(_head(*z) for z in zip(pictures, masks, boxes, strict=True))
    return First(boxes, tuple(p.shape[:2] for p in pictures), made, pose, back, heads)


def _head(picture: np.ndarray, mask: np.ndarray, box: PM.Box) -> Head:
    """The head of the figure (`mask`) in its `box`: the top of it, about its highest place."""
    tall = box.y1 - box.y0
    top = np.flatnonzero(mask[box.y0 + tall // 100])
    middle = round(top.mean()) if len(top) else (box.x0 + box.x1) // 2
    x = max(0, middle - round(tall * HEAD_WIDE / 2))
    here = picture[box.y0 : box.y0 + round(tall * HEAD_TALL), x : middle + round(tall * HEAD_WIDE / 2)]
    return Head(here[::SKIP, ::SKIP].astype(float), box.y0, x)


def level(picture: np.ndarray, head: Head, box: PM.Box) -> np.ndarray:
    """A layer's picture moved up or down so that its head is where the first's is: heels and thick soles lift it."""
    tall, wide = (SKIP * n for n in head.seen.shape[:2])
    reach = round((box.y1 - box.y0) * RISES)
    rows = np.arange(len(picture))

    def apart(down: int) -> float:
        at = np.clip(np.arange(head.y + down, head.y + down + tall, SKIP), 0, len(picture) - 1)
        return float(np.abs(picture[at, head.x : head.x + wide : SKIP] - head.seen).mean())

    down = min(sorted(range(-reach, reach + 1), key=abs), key=apart)
    return picture[np.clip(rows + down, 0, len(picture) - 1)]  # the backdrop's last row again where it ends


def of_files(
    paths: Sequence[str], further: Sequence[Sequence[str]], cut: tuple[PM.Made, PP.Pose, PM.Mosaic], hints: Mapping
) -> Portrait:
    """The portrait with its layers, from the files of the first one's three pictures and of each `further` one's.

    `cut`: what was made of the first (first_of()). PictureError as opened() and layered(), or when the hints don't
    have as many `layers`.
    """
    if (said := len(hints.get("layers", ()))) != len(further) + 1:
        msg = (
            f"with --layer {len(further)} times the hints need as many `layers` and the first: {len(further) + 1}, "
            f"not {said}"
        )
        raise PM.PictureError(msg)
    first = first_of([PM.open_picture(p) for p in paths], *cut)
    sets: list[Set] = []
    under: Under | None = None
    for n, own in reversed(list(enumerate(further, 2))):  # from the innermost: its body is in all of those over it
        made, under = opened([PM.open_picture(p) for p in own], n, first, hints, under)
        sets.insert(0, made)
    return layered(first, sets, hints)


def opened(
    pictures: Sequence[np.ndarray], n: int, first: First, hints: Mapping, under: Under | None = None
) -> tuple[Set, Under]:
    """Layer `n` (from 1) from its three pictures, with the hints, and the pictures levelled, for the one over it.

    `under`: the next layer's. Its figure is this one's too: cloth of the backdrop's colour would leave holes. Where the
    hints say that this layer still wears its `shoes`, its feet are the next one's: shoes come off the first layer.
    PictureError naming it: of another size.
    """
    if [p.shape[:2] for p in pictures] != list(first.sizes):
        msg = f"layer {n}: its pictures must be of the first layer's size, taken in the same place"
        raise PM.PictureError(msg)
    given = hints["layers"][n - 1]
    shape = hints.get("t_pose", {})
    portrait = first.made.portrait
    card, front, back = levelled = [level(p, *z) for p, *z in zip(pictures, first.heads, first.boxes, strict=True)]
    masks = [PM.cut_out(p) for p in levelled]
    if under is not None:
        if "shoes" in given:
            shod = [_shod(m.shape, *z) for m, *z in zip(masks, first.boxes, _worn_shoes(given), strict=True)]
            masks = [np.where(*z) for z in zip(shod, under.masks, masks, strict=True)]
            levelled = [np.where(s[..., None], *z) for s, *z in zip(shod, under.pictures, levelled, strict=True)]
            card, front, back = levelled
        whole = [_filled(*z) for z in zip(masks, under.masks, strict=True)]
        levelled = [_painted(*z) for z in zip(levelled, masks, whole, strict=True)]
        masks, (card, front, back) = whole, levelled
    looks = (hints, shape, shape.get("back", {}))
    own = (given, given["t_pose"], given["t_pose"].get("back", {}))
    tall = round(PM.WORK_H * portrait.height / PM.ROWS)
    figures = [
        PM.figure_of(card, tall, box=first.boxes[0], mask=masks[0]),
        PM.figure_of(front, box=first.boxes[1], mask=masks[1]),
        PM.figure_of(back, wide=first.pose.wide, box=first.boxes[2], mask=masks[2]),
    ]
    figures[2] = PM.Figure(figures[2].lab[:, ::-1], figures[2].cover[:, ::-1])
    toned = [_toned(f, look, o) for f, look, o in zip(figures[:2], looks, own, strict=False)]
    toned.append(_toned(figures[2], looks[2], own[2], behind=True, hue=first.pose.hue))
    skins = [
        PM.within(f, (o if "skin" in o else {} if "cloth" in o else look).get("skin", ()))
        for f, look, o in zip(figures, looks, own, strict=True)
    ]
    none = None
    made = Set(
        PM.reduced(toned[0], none, none, skins[0], portrait.height, first.made.offset)[0],
        PP.on_grid(PM.reduce(toned[1], none, none, skins[1], PP.TALL), first.pose),
        PP.on_grid(PM.reduce(toned[2], none, none, skins[2], PP.TALL), first.pose),
    )
    return made, Under(levelled, masks)


def _worn_shoes(given: Mapping) -> tuple[Sequence, Sequence, Sequence]:
    """The outlines of a layer's shoes in its three pictures: from behind its own or the T-pose's, both mirrored."""
    shape = given["t_pose"]
    behind = shape.get("back", {}).get("shoes", shape["shoes"])
    return given["shoes"], shape["shoes"], [[(1 - x, y) for x, y in o] for o in behind]


def _shod(shape: tuple[int, int], box: PM.Box, outlines: Sequence) -> np.ndarray:
    """What the outlines (fractions of the figure's `box`) hold of a picture of this `shape`."""
    tall, wide = box.y1 - box.y0, box.x1 - box.x0
    out = np.zeros(shape, bool)
    scale = np.array([wide, tall])
    out[box.y0 : box.y1, box.x0 : box.x1] = np.any([PP.filling(o, scale, (tall, wide)) for o in outlines], 0)
    return out


def _filled(mask: np.ndarray, under: np.ndarray) -> np.ndarray:
    """A layer's figure with what it lacks of the one `under` it, unless that is too much: it is in another pose."""
    same = np.count_nonzero(mask & under) >= LEAST_COVER * np.count_nonzero(under)
    return mask | under if same else mask


def _painted(picture: np.ndarray, mask: np.ndarray, whole: np.ndarray) -> np.ndarray:
    """The picture with what the figure (`mask`) lacked of the `whole` in the nearest of its colours."""
    added = whole & ~mask
    if not added.any():
        return picture
    box = PM.box_of(whole)
    here = np.s_[box.y0 : box.y1, box.x0 : box.x1]
    known = ndi.binary_erosion(mask[here], iterations=EDGE)  # its edge is half the backdrop's
    ys, xs = ndi.distance_transform_edt(~known, return_distances=False, return_indices=True)
    out, part = picture.copy(), picture[here]
    out[here] = np.where(added[here][..., None], part[ys, xs], part)
    return out


def _toned(fig: PM.Figure, look: Mapping, own: Mapping, *, behind: bool = False, hue: float | None = None) -> PM.Figure:
    """A layer's figure in its tones: with its `own` cloth or skin, else with the first layer's `look`.

    From `behind` no face is looked for, and `hue` is the skin's.
    """
    faced = {
        k: look[k] for k in ("face", "face_outline", "face_light", "dark_hair", "sheen", "plain_hair") if k in look
    }
    own_skin, lit = look.get("own_skin", False), look.get("lit_skin", False)
    face = None if behind else PM.face_box(fig, faced.get("face"))
    if "cloth" in own:
        _, area = PM.look(fig, faced | {"skin": []}, face)
        return PM.Figure(
            PM.look_beside(PM.combed(fig, faced), own["cloth"], area, hue, own=own_skin, white=lit), fig.cover
        )
    colours, _ = PM.look(
        fig, (faced | own | {"own_skin": own_skin, "lit_skin": lit}) if "skin" in own else look, face, hue
    )
    return PM.Figure(colours, fig.cover)


# --------------------------------------------------------------------------- the file's


def layered(first: First, sets: Sequence[Set], hints: Mapping) -> Portrait:
    """The first layer's portrait, its parts cut, with these further `sets` as its layers.

    PictureError: a layer in another pose, or hints without the outlines a garment covers, naming the layer.
    """
    portrait, shape, front = first.made.portrait, hints.get("t_pose", {}), first.pose.mosaic
    parts = portrait.parts
    grid = front.on.shape
    scale = np.array([first.pose.wide, PM.WORK_H]) / (PM.WORK_H / PP.TALL)
    shapes = PP.shapes_of(shape, scale, grid)
    garments = parts.get("garments", ())
    skirts = [_drawn(g, grid) for g in garments if g.get("closed")]
    _same_pose(first, sets, hints, shapes, skirts)
    palette, faces = widened(first.made, sets)
    lab = _lab(palette)
    moves = PP.back_moves(shapes, first.back.on, front.on, skirted=bool(garments))
    hair = _drawn(parts["back"]["hair"], grid) >= 0 if "hair" in parts["back"] else None
    bare = PP.neck_of(shape, scale, grid)
    fronts = [{n: _drawn(parts["pieces"][n], grid) for n in PIECES}]
    backs = [{n: _drawn(parts["back"]["pieces"][n], grid) for n in PIECES}]
    for s in sets:
        fronts.append(
            _front(s.front, shapes, front.face, lab, faces, bare, fronts[0]["head"] >= 0) | {"head": fronts[0]["head"]}
        )
        backs.append(_behind(s.back, shapes, moves, hair, fronts[-1], lab, faces) | {"head": backs[0]["head"]})
    under = np.zeros(grid, bool)
    for skirt in skirts:
        under |= _under(skirt)
    for n in BELOW:
        for side in (fronts, backs):
            side[0][n] = np.where(under, side[1][n], side[0][n])
    shoes = hints.get("shoes")
    starts = round(shoes["from"] * PP.TALL) if shoes else grid[0]
    covers = [_covers(h, scale, grid) for h in hints["layers"][:-1]]
    covers[0] &= ~under
    covers[0][starts:] = False
    parts = dict(parts)
    back = dict(parts["back"])
    boxes = {n: _box(n, [s[n] for s in (*fronts, *backs)]) for n in PIECES}
    parts["pieces"] = {n: _piece(fronts[0][n], boxes[n]) for n in PIECES}
    parts["back"] = back | {"pieces": {n: _piece(backs[0][n], boxes[n]) for n in PIECES}}
    worn = [_on_card(first.made, h) for h in hints["layers"][:-1]]
    gone = [np.any(worn[: n + 1], 0) for n in range(len(sets))]
    cards = [_card(first.made, s, lab, faces, hints, g) for s, g in zip(sets, gone, strict=True)]
    parts["layers"] = [
        _layer(h, *rest)
        for h, *rest in zip(
            hints["layers"],
            (None, *cards),
            fronts,
            backs,
            (*worn, None),
            (*covers, None),
            [shapes] * len(fronts),
            [boxes] * len(fronts),
            strict=True,
        )
    ]
    if shoes:
        parts["shoes"] = {"from": starts, "fit": shoes.get("fit", 1)}
    parts["pose"] = _pose(portrait, hints)
    return replace(portrait, palette=palette, parts=parts)


def _lab(palette: Sequence[str]) -> np.ndarray:
    """A palette in OKLab."""
    return PM.to_lab(np.array([list(bytes.fromhex(c[1:])) for c in palette], float))


def widened(made: PM.Made, sets: Sequence[Set]) -> tuple[tuple[str, ...], np.ndarray]:
    """The portrait's palette with the colours the other layers need after its own, and which are the face's."""
    palette, faces = made.portrait.palette, made.face
    lab = _lab(palette)[~faces]
    seen = np.concatenate([m.v[m.on] for s in sets for m in s])
    seen = np.random.default_rng(PM.SEED).permutation(seen)
    far = np.concatenate([_far(part, lab) for part in np.array_split(seen, max(1, len(seen) // SAMPLE))])
    more = PM.palette_for(seen[far > SERVED][:SAMPLE], MAX_COLOURS - len(palette))
    new = [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in PM.to_rgb(more)] if len(more) else []
    new = [c for c in dict.fromkeys(new) if c not in palette]
    return (*palette, *new), np.concatenate([faces, np.zeros(len(new), bool)])


def _far(v: np.ndarray, lab: np.ndarray) -> np.ndarray:
    """How far each colour is from the nearest of `lab`."""
    return np.sqrt((((v[:, None] - lab) * PM.APART) ** 2).sum(-1).min(1))


def _same_pose(
    first: First, sets: Sequence[Set], hints: Mapping, shapes: Mapping[str, np.ndarray], skirts: Sequence[np.ndarray]
) -> None:
    """PictureError: a layer covers less than LEAST_COVER of the first one's body in one of its pictures, named."""
    body = np.any(list(shapes.values()), 0)
    for skirt in skirts:
        body &= skirt < 0
    whole = _on_mosaic(first.made, hints["layers"][0]["covers"], sets[0].card.on.shape)
    for n, layer in enumerate(sets, 2):
        pairs = {
            "portrait": (_first_card(first.made, layer.card.on.shape) & ~whole, layer.card.on),
            "T-pose": (first.pose.mosaic.on & body, layer.front.on),
            "T-pose from behind": (first.back.on & body, layer.back.on),
        }
        for what, (there, on) in pairs.items():
            near = ndi.binary_dilation(on, np.ones((3, 3)), iterations=LOOSE // (SCALE if what == "portrait" else 1))
            if np.count_nonzero(there & near) < LEAST_COVER * np.count_nonzero(there):
                msg = f"layer {n}: its {what} isn't in the pose of the first layer's"
                raise PM.PictureError(msg)


def _first_card(made: PM.Made, shape: tuple[int, int]) -> np.ndarray:
    """Where the portrait is, on its mosaic's grid."""
    on = np.zeros(shape, bool)
    rows = PP.numbers_of(made.portrait.rows) >= 0
    y, x = made.corner
    skip = max(0, -y)
    part = rows[skip:]
    on[y + skip : y + len(rows), x : x + rows.shape[1]] = part[: shape[0] - y - skip]
    return on


def _on_mosaic(made: PM.Made, outlines: Sequence, shape: tuple[int, int]) -> np.ndarray:
    """What outlines (fractions of the figure's box) hold, on the portrait's mosaic's grid, of this `shape`."""
    y, x = made.corner
    wide, tall = made.portrait.width, made.portrait.height
    scale = np.array([wide, tall])
    held = [PP.filling([(px + x / wide, py + y / tall) for px, py in o], scale, shape) for o in outlines]
    return np.any(held, 0)


def _drawn(picture: Mapping, grid: tuple[int, int]) -> np.ndarray:
    """A piece's palette numbers on the whole T-pose's grid (-1: nothing)."""
    out = np.full(grid, -1)
    own = PP.numbers_of(picture["rows"])
    y, x = picture["y"], picture["x"]
    out[y : y + own.shape[0], x : x + own.shape[1]] = own
    return out


def _front(  # noqa: PLR0917  the picture, where its pieces and its skin are and the palette
    m: PM.Mosaic,
    shapes: Mapping[str, np.ndarray],
    face: np.ndarray,
    lab: np.ndarray,
    faces: np.ndarray,
    bare: np.ndarray | None,
    head: np.ndarray,
) -> dict[str, np.ndarray]:
    """A layer's pieces from the front: their palette numbers (-1: nothing).

    The `head` is the first layer's: hair beside the neck that a collar hid there goes with the torso.
    """
    own = PM.coloured(m, lab, faces)
    masks = {n: shapes[n] & m.on for n in PIECES}
    torso = PP.cleaned_outlined(masks, own, face, bare)
    hid = masks["head"] & ~head & ~masks["torso"] & shapes["torso"]
    hid[PP.shoulders(masks) :] = False
    masks["torso"] |= hid
    torso = np.where(hid, own, torso)
    return {n: np.where(PP.largest(masks[n]), torso if n == "torso" else own, -1) for n in PIECES}


def _behind(  # noqa: PLR0917  the picture, where its pieces go and the palette
    m: PM.Mosaic,
    shapes: Mapping[str, np.ndarray],
    moves: Mapping[str, tuple[int, int]],
    hair: np.ndarray | None,
    front: Mapping[str, np.ndarray],
    lab: np.ndarray,
    faces: np.ndarray,
) -> dict[str, np.ndarray]:
    """A layer's pieces from behind, moved as the first's were; what the hair hid of the torso filled in."""
    own = PM.coloured(m, lab, faces)
    there = {n: ink >= 0 for n, ink in front.items()}
    out = {}
    for n in PIECES:
        mask, ink = PP.shifted(m.on, moves[n]) & shapes[n], PP.shifted(own, moves[n])
        if n == "torso" and hair is not None:
            ink = PP.bared(ink, PP.naped(mask, there), hair)
            mask |= hair & shapes["torso"]
        if n == "torso":
            mask = PP.naped(mask, there)
        out[n] = np.where(PP.largest(mask), ink, -1)
    return out


def _under(skirt: np.ndarray) -> np.ndarray:
    """What of the T-pose's grid a closed garment hides: its rows, from its belt to its hem."""
    rows = np.flatnonzero((skirt >= 0).any(1))
    out = np.zeros(skirt.shape, bool)
    out[rows[0] + BELT : rows[-1]] = True
    return out


def _covers(hint: Mapping, scale: np.ndarray, grid: tuple[int, int]) -> np.ndarray:
    """What a layer's garment covers of the T-pose."""
    return np.any([PP.filling(o, scale, grid) for o in hint["t_pose"]["covers"]], 0)


def _box(name: str, inks: Sequence[np.ndarray]) -> tuple[slice, slice]:
    """The box round a piece in every layer, from both sides."""
    there = np.any([ink >= 0 for ink in inks], 0)
    if not there.any():
        msg = f"the layers have no {name.replace('_', ' ')}"
        raise PM.PictureError(msg)
    box = PM.box_of(there)
    return slice(box.y0, box.y1), slice(box.x0, box.x1)


def _rows(ink: np.ndarray, box: tuple[slice, slice]) -> list[str]:
    """A piece's rows, in its box."""
    return PM.digits(ink[box], ink[box] >= 0)


def _piece(ink: np.ndarray, box: tuple[slice, slice]) -> dict:
    """A piece as the file has it."""
    return {"x": box[1].start, "y": box[0].start, "rows": _rows(ink, box)}


def _marked(on: np.ndarray) -> list[str]:
    """A mask's rows as `covers` has them."""
    return ["".join(COVERED if v else EMPTY for v in row) for row in on]


def _layer(  # noqa: PLR0917  the hint, the pictures and the covers of one layer
    hint: Mapping,
    card: list[str] | None,
    fronts: Mapping[str, np.ndarray],
    backs: Mapping[str, np.ndarray],
    on_card: np.ndarray | None,
    covers: np.ndarray | None,
    shapes: Mapping[str, np.ndarray],
    boxes: Mapping[str, tuple[slice, slice]],
) -> dict:
    """A layer as the file has it; `card` None: the first's, whose rows are the portrait's own."""
    out: dict = {"name": hint["name"]} if "name" in hint else {}
    if card is not None:
        out |= {"rows": card, "pieces": {n: _rows(fronts[n], boxes[n]) for n in PIECES}}
        out["back"] = {n: _rows(backs[n], boxes[n]) for n in PIECES}
    if covers is not None and on_card is not None:
        there = {n: covers & shapes[n] & (n != "head") for n in PIECES}
        out["covers"] = {"rows": _marked(on_card), "pieces": {n: _marked(there[n][boxes[n]]) for n in PIECES}}
    return out


def _on_card(made: PM.Made, hint: Mapping) -> np.ndarray:
    """What a layer's garment covers of the portrait, in its rows."""
    p = made.portrait
    scale = np.array([p.width, p.height])
    return np.any([PP.filling(o, scale, (p.height, p.width)) for o in hint["covers"]], 0)


def _card(  # noqa: PLR0917  the first layer, the picture, the palette and the covers
    made: PM.Made, layer: Set, lab: np.ndarray, faces: np.ndarray, hints: Mapping, gone: np.ndarray
) -> list[str]:
    """A layer's portrait: the rows of its picture where the first's are, the first's own over the neck.

    `gone`: what the garments over this layer covered, which is its own there too: the sleeve of a raised arm.
    """
    p = made.portrait
    m, (y, x) = layer.card, made.corner
    more = (max(0, -y), max(0, y + p.height - m.on.shape[0])), (0, max(0, x + p.width - m.on.shape[1]))
    own, on = (np.pad(a, more) for a in (PM.coloured(m, lab, faces), m.on))
    here = np.s_[y + more[0][0] : y + more[0][0] + p.height, x : x + p.width]
    neck = round(_pose(p, hints)["neck"][1])
    keep = ~gone
    keep[neck:] = False
    ink = np.where(keep, PP.numbers_of(p.rows), np.where(on[here], own[here], -1))
    return PM.digits(ink, ink >= 0)


# --------------------------------------------------------------------------- the portrait's joints


def _pose(portrait: Portrait, hints: Mapping) -> dict[str, list[float]]:
    """The portrait's own joints in its pixels: the hints' `pose`, the others the T-pose's turned as it stands."""
    parts = portrait.parts
    joints = {n: complex(*at) for n, at in parts["joints"].items()}
    middle, end = joints["pelvis"].real, PP.TALL * ANKLE
    for side, way in zip(SIDES, (-1, 1), strict=True):
        arm = joints[f"{side}_elbow"]
        reach = max(abs(p["x"] + k * len(p["rows"][0]) - middle) for p in parts["pieces"].values() for k in (0, 1))
        joints[f"{side}_wrist"] = complex(middle + way * reach * WRIST, arm.imag)
        joints[f"{side}_ankle"] = complex(joints[f"{side}_knee"].real, end)
    holders = {"wrist": "lower_arm", "elbow": "upper_arm", "ankle": "lower_leg", "knee": "upper_leg"}
    spots = {}
    for n in POSE_JOINTS:
        side, _, joint = n.partition("_")
        turn, shift = PP.placed(f"{side}_{holders[joint]}" if joint in holders else "torso", parts["stand"], joints)
        spots[n] = turn * joints[n] + shift
    neck = spots["neck"]
    raised = portrait.raised + joints["neck"].imag / SCALE
    across = _neck_column(portrait, round(raised))
    out = {}
    for n in POSE_JOINTS:
        at = (spots[n] - neck) / SCALE
        given = hints.get("pose", {}).get(n)
        x, y = (
            (given[0] * portrait.width, given[1] * portrait.height)
            if given
            else (min(max(at.real + across, 0), portrait.width), min(max(at.imag + raised, 0), portrait.height))
        )
        out[n] = [round(float(x), 1), round(float(y), 1)]
    return out


def _neck_column(portrait: Portrait, row: int) -> float:
    """The middle of the portrait's figure at its neck's row."""
    there = np.flatnonzero(PP.numbers_of(portrait.rows)[min(max(row, 0), portrait.height - 1)] >= 0)
    return float(there.mean()) + 0.5 if len(there) else portrait.width / 2


# --------------------------------------------------------------------------- the preview


def preview(portrait: Portrait) -> Image.Image:
    """The parts' own preview, then a row a layer: its portrait and its parts, standing and level, both sides."""
    sheets = [PP.preview(replace(portrait, parts={k: v for k, v in portrait.parts.items() if k != "layers"}))]
    for n in range(len(portrait.parts["layers"])):
        layer = alone(portrait, n)
        poses = [(layer.parts["stand"], False), (layer.parts["stand"], True), ({}, False), ({}, True)]
        figures = [PP.posed(layer, turns, back=back) for turns, back in poses]
        sheets.append(PP.side_by_side([PM.enlarged(rows, layer.palette) for rows in (layer.rows, *figures)]))
    sheet = Image.new("RGB", (max(s.width for s in sheets), sum(s.height for s in sheets)), PM.FLOOR)
    y = 0
    for s in sheets:
        sheet.paste(s, (0, y))
        y += s.height
    return sheet


def alone(portrait: Portrait, n: int) -> Portrait:
    """The portrait as if layer `n` (from 0) were its outermost."""
    parts, layer = portrait.parts, portrait.parts["layers"][n]
    if n == 0:
        return portrait
    pieces, backs = (
        {name: p | {"rows": layer[side][name]} for name, p in whole.items()}
        for side, whole in (("pieces", parts["pieces"]), ("back", parts["back"]["pieces"]))
    )
    bare = {k: v for k, v in parts.items() if k not in {"garments", "layers"}}
    back = {k: v for k, v in parts["back"].items() if k != "garments"} | {"pieces": backs}
    return replace(portrait, rows=tuple(layer["rows"]), parts=bare | {"pieces": pieces, "back": back})
