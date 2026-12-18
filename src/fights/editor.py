#!/usr/bin/env python3
"""Brawl editor, in the browser: actions, creatures, fighters, objects, maps, scenarios and tilesets.

It holds the actions of the common pool, the creature templates and the fighter sheets, the
creatures and fighters themselves, the common objects, the maps, the scenarios and the tilesets: each made, edited,
copied and deleted here.

    uv run editor [--common DIR] [--creatures DIR] [--objects DIR] [--fighters DIR] [--maps DIR]
                            [--scenarios DIR] [--tilesets DIR] [--mirror DIR | --no-mirror] [--tiles NAME|PATH]
                            [--open world:NAME[/ID]] [--port N] [--lan] [--no-browser]

The editor runs on the web host (fights.web.server): the address is printed and the browser opened (unless
--no-browser); --port sets the port (a free one by default), --lan serves on every interface with a token in the
address. The process ends when the editor does (ctrl+q in the tab, asking first when something is unsaved), or on
ctrl+c in the terminal.

Left (all in the active setting, <setting> = data/settings/<id>/, its parent's records marked): every action, by
file (<setting>/common/actions/, common/creatures/, fighters/), grouped by category, the common objects
(<setting>/common/objects/), the maps (<setting>/maps/, subfolders included), the scenarios (<setting>/scenarios/)
and the tilesets (<setting>/tiles/). A map opens a painter (glyph palette, legend with its effects and lights, name,
tags and size); a scenario opens a placer (its map with the presets, slots, objects, zones and the selected wave, keys
to add, move and remove them) and its entry list (objectives and waves included); a tileset opens its tiles, rules and
colours. New, Copy and Delete act on the highlighted kind of record; nothing is written before ctrl+s. Middle: a form
for what is highlighted: an action, or a creature or fighter (its name in the tree); every field with its help
(hover for the tooltip; the focused field's help is shown under the form), and the raw JSON for anything the
form can't express. Right: engine errors (they block a save), the character builder's guidelines (warnings),
and for an action balance figures from balance.py (hit and crit chance, damage per use and per stamina point,
what it inflicts, a hit-chance grid by stats, the common actions of the same category in the same matchup); for
a creature or fighter its strength from rating.py (duels against opponents with every stat at N: the level it
fights at, how it wins, what it uses).

Edits stay in memory until ctrl+s, which saves every changed file (a common file is also copied into the
brawl-character skill's references/common_actions/). Only the fields you touch change: a field emptied or set
back to its default is removed, everything else keeps its form.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import tilesets as T

if TYPE_CHECKING:
    from fights.present.editor.model import EditorModel

MIRROR_PATH = paths.SKILL / "references" / "common_actions"
FIGHTERS_PATH = R.FIGHTERS_PATH  # settings.activate() points it at a setting
TILESETS_PATH = T.TILES_PATH


FOLDER_OPTIONS = {  # the per-folder options and the constant each defaults to (settings.activate() sets them)
    "common": ("fights.engine.resolve", "COMMON_PATH"),
    "creatures": ("fights.engine.resolve", "COMMON_CREATURES_PATH"),
    "objects": ("fights.engine.resolve", "COMMON_OBJECTS_PATH"),
    "fighters": ("fights.editor", "FIGHTERS_PATH"),
    "maps": ("fights.engine.resolve", "MAPS_PATH"),
    "scenarios": ("fights.engine.resolve", "SCENARIOS_PATH"),
    "tilesets": ("fights.editor", "TILESETS_PATH"),
    "tournaments": ("fights.engine.resolve", "TOURNAMENTS_PATH"),
    "campaigns": ("fights.engine.resolve", "CAMPAIGNS_PATH"),
    "worlds": ("fights.engine.resolve", "WORLDS_PATH"),
}


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--common", default=R.COMMON_PATH, help="common actions folder (or one file)")
    p.add_argument("--creatures", default=R.COMMON_CREATURES_PATH, help="common creatures folder (or one file)")
    p.add_argument("--fighters", default=FIGHTERS_PATH, help="folder of fighter sheets")
    p.add_argument("--objects", default=R.COMMON_OBJECTS_PATH, help="common objects folder (or one file)")
    p.add_argument(
        "--mirror",
        default=str(MIRROR_PATH),
        help="where common action files are also copied on save "
        "(common object files go to its sibling common_objects/)",
    )
    p.add_argument("--no-mirror", action="store_true", help="don't copy common action or object files anywhere")
    p.add_argument("--maps", default=R.MAPS_PATH, help="folder of map files (subfolders included)")
    p.add_argument("--scenarios", default=R.SCENARIOS_PATH, help="folder of scenario files (subfolders included)")
    p.add_argument("--tilesets", default=TILESETS_PATH, help="folder of tileset files the editor edits")
    p.add_argument("--tournaments", default=R.TOURNAMENTS_PATH, help="folder of tournament files (subfolders included)")
    p.add_argument("--campaigns", default=R.CAMPAIGNS_PATH, help="folder of campaign files (subfolders included)")
    p.add_argument("--worlds", default=R.WORLDS_PATH, help="folder of world files (subfolders included)")
    p.add_argument(
        "--open",
        metavar="world:NAME[/ID]",
        help="open a world's form at once, scrolled to its place, entry or NPC with that id (the DM's E during play)",
    )
    p.add_argument(
        "--tiles",
        metavar="NAME|PATH",
        help=f"how the painter draws maps: a tileset's name ({', '.join(T.TILESETS)}) or a file (default: dark)",
    )
    p.add_argument("--port", type=int, default=0, help="the port to serve on (default: a free one)")
    p.add_argument("--lan", action="store_true", help="serve on every interface, with a token in the address")
    p.add_argument("--no-browser", action="store_true", help="don't open the browser: only print the address")
    SET.add_argument(p)
    return p


def main(argv: list[str] | None = None) -> int:
    """Run the editor (`editor --help`)."""
    p = parser()
    args = p.parse_args(argv)
    given = {k for k in FOLDER_OPTIONS if getattr(args, k) is not p.get_default(k)}
    SET.activate_from(p, args)
    for k, (module, attr) in FOLDER_OPTIONS.items():  # a folder not given: the setting's layers of that kind
        setattr(args, k, getattr(importlib.import_module(module), attr) if k not in given else Path(getattr(args, k)))
    if args.tiles:
        try:
            T.load_tileset(args.tiles)
        except SystemExit as e:
            p.error(f"--tiles: {e}")
    R.use_library(R.library(args.common, args.objects, args.creatures))
    return run_web(args)


def web_model(args: argparse.Namespace) -> EditorModel:
    """The editor's model on the command line's folders (a tab's own)."""
    from fights.present.editor.model import EditorModel  # noqa: PLC0415  the presenters only once the setting is set

    model = EditorModel(
        args.common,
        args.creatures,
        args.fighters,
        None if args.no_mirror else Path(args.mirror),
        args.maps,
        scenarios=args.scenarios,
        objects=args.objects,
        tilesets=args.tilesets,
        logs=paths.LOGS,
        tournaments=args.tournaments,
        campaigns=args.campaigns,
        worlds=args.worlds,
    )
    model.open_at = args.open
    return model


def run_web(args: argparse.Namespace) -> int:
    """The editor presenter served to the browser, a model of its own for each tab."""
    from fights.present.editor.presenter import EditorProgram  # noqa: PLC0415  the web host only when asked for
    from fights.web import server as WEB  # noqa: PLC0415

    return WEB.serve(lambda: EditorProgram(web_model(args)), port=args.port, lan=args.lan, browser=not args.no_browser)


if __name__ == "__main__":
    sys.exit(main())
