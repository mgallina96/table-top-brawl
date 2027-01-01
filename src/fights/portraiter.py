"""fights-portrait: a fighter's portrait made from a picture and named in their sheet (fighter-portraits).

    uv run fights-portrait "Hatsumi Masane" render.png [--t-pose tpose.png [--t-pose-back back.png]]
        [--layer render2.png tpose2.png back2.png]... [--face tpose.png] [--hints hints.json] [--preview look.png]
    uv run fights-portrait "Hatsumi Masane" --face close_up.png [--look scream scream.png]... [--hints hints.json]
        [--preview look.png]

The portrait goes to the `portraits/` folder of the setting whose sheet it is, under the name the sheet's `portrait`
already has, else the fighter's. A second picture of them in a T-pose adds the body's parts, for the 3D view's falls
(map-3d-ragdoll), and a third, the T-pose from behind, their back (map-3d-drag). The same three with one garment less,
once for each further layer from the outside in, add what the clothes show where they are torn (torn-clothes).
`--face` adds a close-up of their face for the fighters' bar (fighter-faces), with the body's picture or alone, and
`--look`, once for each, the looks it takes as the fight goes. The picture work is `fights.portraitmaker`,
`fights.portraitparts`, `fights.portraitlayers`, `fights.portraitface` and `fights.portraitlooks`, imported only here
and only when it runs: their packages are the extra `portraits`, not the game's.
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from fights.engine import filenames as FN
from fights.engine import portraits as PT
from fights.engine import resolve as R
from fights.engine import settings as SET

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import ModuleType

EXTRA = "uv sync --extra portraits"


def parser() -> argparse.ArgumentParser:
    """The command line's options."""
    p = argparse.ArgumentParser(
        prog="fights-portrait", description="Make a fighter's portrait (their card in the 3D view) from a picture."
    )
    p.add_argument("name", metavar="NAME", help="the fighter: a display name or a sheet file")
    p.add_argument(
        "picture",
        metavar="PICTURE",
        nargs="?",
        help="a full-body picture on a plain backdrop, the taller the better (with --face it may be left out: the rest "
        "of the portrait stays as it is)",
    )
    p.add_argument(
        "--t-pose",
        metavar="PICTURE",
        help="a second full-body picture of them, the arms held out level: adds the parts a body falls in "
        "(without it: those the portrait has, if its colours and its height stay the same)",
    )
    p.add_argument(
        "--t-pose-back",
        metavar="PICTURE",
        help="the same T-pose seen from behind, with --t-pose: adds the back of the parts, for the bodies turned over",
    )
    p.add_argument(
        "--layer",
        nargs=3,
        action="append",
        metavar=("PORTRAIT", "T_POSE", "T_POSE_BACK"),
        help="the same three pictures with one garment less, in the same pose, size and light; once for each further "
        "layer, from the outside in, with --t-pose and --t-pose-back and the hints' `layers`: what shows where the "
        "clothes are torn",
    )
    p.add_argument(
        "--face",
        metavar="PICTURE",
        help="a picture of them facing the camera on a plain backdrop (the T-pose will do): adds the face shown on "
        "their card of the fighters' bar, placed by the hints' `close_up` (without it: the face the portrait has)",
    )
    p.add_argument(
        "--look",
        nargs=2,
        action="append",
        metavar=("LOOK", "PICTURE"),
        help="with --face, a look of theirs from a picture like the face's in which only the face moves (the same "
        f"size, head and light); once for each: {', '.join(PT.LOOKS)}",
    )
    p.add_argument(
        "--hints",
        metavar="FILE",
        help="a JSON file with the face's box or outline and the outlines of the pale cloth, or of the skin, as "
        "fractions of the figure's box, and the T-pose's own, with its garments, under `t_pose`, and the `layers`, "
        "`shoes` and `pose` that --layer needs, and the `close_up` that --face does (default: those the "
        "fighter's portrait was last made with)",
    )
    p.add_argument("--preview", metavar="FILE", help="only write an enlarged PNG of the result; no portrait, no sheet")
    SET.add_argument(p)
    return p


def home_of(sheet: Path) -> Path:
    """The `portraits/` folder of the setting `sheet` belongs to (a sheet outside any: the active setting's own)."""
    for folder in SET.layers_of(R.FIGHTERS_PATH).folders:
        if sheet.is_relative_to(folder.resolve()):
            return folder.parent / SET.KINDS["portraits"]
    return SET.layers_of(PT.PORTRAITS_PATH).own


def file_text(portrait: PT.Portrait) -> str:
    """A portrait's file: a line a row, so the picture shows in it and a change reads as one."""
    d = portrait.wire()
    rows = ",\n".join(f"    {json.dumps(r)}" for r in d["rows"])
    fields = [
        f'  "width": {d["width"]},\n  "height": {d["height"]}',
        *([f'  "raised": {portrait.raised}'] if portrait.raised else []),
        f'  "palette": {json.dumps(d["palette"])}',
        f'  "rows": [\n{rows}\n  ]',
        *([f'  "parts": {_parts_text(portrait.parts)}'] if portrait.parts else []),
        *([f'  "face": {_face_text(portrait.face)}'] if portrait.face else []),
        f'  "source": {json.dumps(portrait.source)}',
    ]
    return "{\n" + ",\n".join(fields) + "\n}\n"


def _face_text(face: dict) -> str:
    """A portrait's face in its file: a line a row."""
    grids = {k: ",\n".join(f"      {json.dumps(r)}" for r in face[k]) for k in ("rows", "parts", "closed")}
    fields = [
        f'    "{k}": [\n{grids[k]}\n    ]' if k in grids else f'    "{k}": {json.dumps(face[k])}'
        for k in face
        if k != "looks"
    ]
    if looks := face.get("looks"):
        patches = ",\n".join(f'      "{name}": {_look_text(patch)}' for name, patch in looks.items())
        fields.append(f'    "looks": {{\n{patches}\n    }}')
    return "{\n" + ",\n".join(fields) + "\n  }"


def _look_text(patch: dict) -> str:
    """A look of the face in the file: its place on one line, then a line a row."""
    grids = [
        f'"{k}": [\n' + ",\n".join(f"        {json.dumps(r)}" for r in patch[k]) + "\n      ]" for k in PT.PATCH_GRIDS
    ]
    return f'{{"x": {patch["x"]}, "y": {patch["y"]}, {", ".join(grids)}}}'


def _parts_text(parts: dict) -> str:
    """A portrait's parts in its file: a line a joint's list, a line a row."""
    pictured = {"pieces", "garments", "back", "layers"}
    fields = [f'    "{k}": {json.dumps(v)}' for k, v in parts.items() if k not in pictured]
    fields += _pictures_text(parts)
    if back := parts.get("back"):
        hair = [f'    "hair": {_picture_text(back["hair"])}'] if "hair" in back else []
        fields.append('    "back": {\n' + ",\n".join([*_pictures_text(back), *hair]) + "\n    }")
    if layers := parts.get("layers"):
        fields.append('    "layers": [\n' + ",\n".join(f"      {_layer_text(layer)}" for layer in layers) + "\n    ]")
    return "{\n" + ",\n".join(fields) + "\n  }"


def _layer_text(value: object) -> str:
    """A layer in the file, or what is in it: a line a row, the rest on the lines of what holds it."""
    if isinstance(value, dict):
        return "{" + ", ".join(f"{json.dumps(k)}: {_layer_text(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[\n" + ",\n".join(f"        {json.dumps(row)}" for row in value) + "\n      ]"
    return json.dumps(value)


def _pictures_text(parts: dict) -> list[str]:
    """The pieces and the garments of the parts, or of their back, in the file."""
    pieces = [f'      "{name}": {_picture_text(piece)}' for name, piece in parts["pieces"].items()]
    worn = [f"      {_picture_text(garment)}" for garment in parts.get("garments", ())]
    fields = ['    "pieces": {\n' + ",\n".join(pieces) + "\n    }"]
    return fields + (['    "garments": [\n' + ",\n".join(worn) + "\n    ]"] if worn else [])


def _picture_text(picture: dict) -> str:
    """A piece or a garment in the file: what it is on one line, then its rows."""
    rows = ",\n".join(f"        {json.dumps(r)}" for r in picture["rows"])
    head = ", ".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in picture.items() if k != "rows")
    return f'{{{head}, "rows": [\n{rows}\n      ]}}'


def name_in(sheet: Path, name: str) -> None:
    """Write `portrait` into the sheet file, its indent, newlines and other keys as they are."""
    text = sheet.read_bytes().decode("utf-8")
    data = json.loads(text)
    if data.get("portrait") == name:
        return
    data["portrait"] = name
    indent = re.match(r"\{\r?\n( +)", text)
    out = json.dumps(data, indent=len(indent.group(1)) if indent else 2, ensure_ascii=False)
    out += "\n" if text.endswith("\n") else ""
    sheet.write_bytes(out.replace("\n", "\r\n" if "\r\n" in text else "\n").encode("utf-8"))


def _json(path: str | Path) -> object:
    """A JSON file's content (SystemExit: it can't be read)."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        msg = f"{path}: {e}"
        raise SystemExit(msg) from e


def say(text: str) -> None:
    """A line for the user."""
    print(text)  # noqa: T201  a command line talks to the user with print()


def failed(why: str) -> int:
    """Why the command did nothing, on stderr; its exit code."""
    print(why, file=sys.stderr)  # noqa: T201  a command line talks to the user with print()
    return 1


def _missing(args: argparse.Namespace) -> str | None:
    """What the pictures given need that isn't given (None: nothing)."""
    if not args.picture and not args.face:
        return "give a PICTURE of their whole body, or --face PICTURE"
    if not args.picture and (args.t_pose or args.t_pose_back or args.layer):
        return "--t-pose, --t-pose-back and --layer need PICTURE, the portrait's own"
    if args.t_pose_back and not args.t_pose:
        return "--t-pose-back needs --t-pose, the same pose from the front"
    if args.layer and not args.t_pose_back:
        return "--layer needs --t-pose and --t-pose-back, the first layer's from both sides"
    return _bad_look([name for name, _ in args.look or ()], with_face=bool(args.face))


def _bad_look(names: list[str], *, with_face: bool) -> str | None:
    """What is wrong with the looks asked for (None: nothing)."""
    if unknown := [name for name in names if name not in PT.LOOKS]:
        return f"--look {unknown[0]}: a look is one of {', '.join(PT.LOOKS)}"
    if twice := [name for name in PT.LOOKS if names.count(name) > 1]:
        return f"--look {twice[0]} is given twice"
    return "--look needs --face, the same fighter with a calm face" if names and not with_face else None


def _gone(had: Mapping, now: Mapping | None) -> str | None:
    """What an import again took off the parts it `had`, in words (None: nothing)."""
    if not now:
        return "its colours or its height changed, so the parts it had are gone: import it again with --t-pose"
    if "back" in had and "back" not in now:
        return "its parts have no back any more: import it again with --t-pose-back too"
    if "layers" in had and "layers" not in now:
        return "its parts have no layers any more: import it again with --layer for each of them too"
    return None


class Tools(NamedTuple):
    """The picture work's modules, whose packages are optional."""

    maker: ModuleType
    parts: ModuleType
    layers: ModuleType
    face: ModuleType
    looks: ModuleType


def _tools() -> Tools:
    """The picture work's modules. ImportError: their packages aren't installed."""
    names = ("portraitmaker", "portraitparts", "portraitlayers", "portraitface", "portraitlooks")
    return Tools(*(importlib.import_module(f"fights.{name}") for name in names))


def _body(args: argparse.Namespace, last: PT.Portrait | None, hints: dict, tools: Tools) -> PT.Portrait:
    """The portrait made from the full-body pictures, with the parts and the face of the `last` where they still fit."""
    maker, cutter, layers = tools.maker, tools.parts, tools.layers
    shape = hints.get("t_pose", {})
    pose = cutter.mosaic_of(maker.open_picture(args.t_pose), shape) if args.t_pose else None
    behind = args.t_pose_back
    back = cutter.behind(maker.open_picture(behind), shape.get("back", {}), pose) if behind else None
    made = maker.make(maker.open_picture(args.picture), hints, [pose.mosaic, back] if back else [])
    portrait = made.portrait
    if pose:
        portrait = replace(portrait, parts=cutter.cut(pose, shape, portrait.palette, made.face, back))
        if args.layer:
            own = (args.picture, args.t_pose, args.t_pose_back)
            portrait = layers.of_files(own, args.layer, (made._replace(portrait=portrait), pose, back), hints)
    elif (
        last
        and last.parts
        and (last.palette, last.height - last.raised) == (portrait.palette, portrait.height - portrait.raised)
    ):
        portrait = replace(portrait, parts=last.parts)
    if last and last.face:  # a face is its own picture's: the body's leaves it, and the hints it was made with
        close_up = {k: v for k, v in last.source.items() if k == "close_up"}
        portrait = replace(portrait, face=last.face, source=close_up | portrait.source)
    return portrait


def _faced(picture: str, looks: dict[str, str], portrait: PT.Portrait, tools: Tools) -> PT.Portrait:
    """The portrait with the face of that picture and its `looks`, by the `close_up` in its `source`.

    PictureError: there is none.
    """
    if "close_up" not in portrait.source:
        msg = (
            "--face needs the hints' `close_up`: where the eyes, the nose, the mouth and the chin are, and the outline"
        )
        raise tools.maker.PictureError(msg)
    rgb, close_up = tools.maker.open_picture(picture), portrait.source["close_up"]
    if not looks:
        return replace(portrait, face=tools.face.make(rgb, close_up))
    pictures = {name: tools.maker.open_picture(looks[name]) for name in PT.LOOKS if name in looks}
    return replace(portrait, face=tools.looks.make(rgb, pictures, close_up))


def _made(args: argparse.Namespace, name: str, tools: Tools) -> tuple[PT.Portrait, PT.Portrait | None]:
    """The portrait the pictures make, and the one `name` had (None: none, or a broken one made anew with hints)."""
    last = PT.load(name) if PT.find(name) and not (args.picture and args.hints and PT.error(name)) else None
    given = _json(args.hints) if args.hints else last.source if last else {}
    hints = tools.maker.check_hints(given)
    if args.picture:
        portrait = _body(args, last, hints, tools)
    elif last is None:
        msg = f"--face alone adds to a portrait, and there is no {name!r}: give the PICTURE of their whole body too"
        raise tools.maker.PictureError(msg)
    else:
        portrait = replace(last, source=last.source | {k: v for k, v in hints.items() if k == "close_up"})
    return (_faced(args.face, dict(args.look or ()), portrait, tools) if args.face else portrait), last


def _preview(args: argparse.Namespace, portrait: PT.Portrait, tools: Tools) -> None:
    """Write the preview of what was made, enlarged, to args.preview."""
    body = tools.layers if args.layer else tools.parts if args.t_pose else tools.maker
    images = [body.preview(portrait)] if args.picture else []
    images += [tools.face.preview(portrait.face)] if args.face else []
    tools.face.beside(images).save(args.preview, "PNG")


def main(argv: list[str] | None = None) -> int:
    """The command line: make the portrait, or its preview; the exit code."""
    p = parser()
    args = p.parse_args(argv)
    if missing := _missing(args):
        return failed(f"fights-portrait: {missing}")
    SET.activate_from(p, args)
    try:
        tools = _tools()
    except ImportError as e:
        return failed(f"fights-portrait needs its picture packages ({e.name} is missing): run `{EXTRA}`")
    sheet = Path(FN.lookup(args.name, R.FIGHTERS_PATH)).resolve()
    data = _json(sheet)
    if not isinstance(data, dict) or not isinstance(data.get("name"), str):
        return failed(f"{sheet}: not a fighter's sheet")
    name = data.get("portrait") or R.file_slug(data["name"])
    try:
        portrait, last = _made(args, name, tools)
    except (tools.maker.PictureError, PT.PortraitError) as e:
        return failed(f"fights-portrait: {e}")
    size = f"{portrait.width} x {portrait.height}, {len(portrait.palette)} colours"
    size += f"; the face {len(portrait.face['palette'])}" if args.face and portrait.face else ""
    size += f", {len(args.look)} looks" if args.look else ""
    if args.preview:
        _preview(args, portrait, tools)
        say(f"preview: {args.preview} ({size})")
        return 0
    path = home_of(sheet) / f"{name}{PT.SUFFIX}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(file_text(portrait), encoding="utf-8", newline="\n")
    name_in(sheet, name)
    if last and last.parts and (gone := _gone(last.parts, portrait.parts)):
        say(gone)
    say(f"{path} ({size}), named in {sheet.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
