#!/usr/bin/env python3
"""The fight's command line: the start menu, or a fight, scenario, tournament, campaign or world, in the browser.

    uv run fight <setting>/fighters/a.json <setting>/fighters/b.json [--creature wolf ...] [--env wall,blinding] [--seed N]
    uv run fight --resume <saves>/<date>_<time> [--reset]
    uv run fight --scenario dogs_in_the_alley [<setting>/fighters/a.json ...]
    uv run fight                                  (nothing to play: the start menu)
    uv run fight --no-browser --port 8766 --lan   (where it serves: the address is printed)

The program runs on the web host (fights.web.server): the address is printed and the browser opened (unless
--no-browser); --port sets the port (a free one by default), --lan serves on every interface with a token in the
address. The process ends when the program does (ctrl+q in the tab), or on ctrl+c in the terminal.

Rolls initiative, then cycles through the fighters in order. Each turn: pick a target and an action (details shown
while you browse), then Act (saves, next turn) or Dry run (shows the outcome, changes nothing). Every fight has its
folder, <saves>/<date>_<time>/ in the saves root (--logs DIR sets where): the log is written there as log.txt, and
narration.txt keeps only the narrator lines, one paragraph per round (--no-log writes neither); spawned creatures
(--creature, or the roster) get their own sheets there. That folder also keeps the fight's settings (fight.settings:
who is in it, sides, lethality, scene tags, AI-played fighters, the round) and its state (fight.state: everyone's
status and the ground; sheet files are never written), so `--resume <saves>/<date>_<time>` goes on with the same
fight. Fighters marked auto (--auto NAME, A, or the sides screen) are played by the AI: p pauses, . steps; --delay
SECONDS sets the pause before an AI turn is played (+ faster, - slower); --motion-speed X how fast turns are animated
on the map (} faster, { slower). ? lists every key of a screen in groups. Unplaced fighters (and joiners) are put on
the map on a placement screen (--place NAME=X,Y, --auto-place; --zone SIDE=X1,Y1,X2,Y2 gives a side a deploy zone). A
fresh fight started without --map, --place or --zone first shows a map picker (the maps of --maps DIR, default
<setting>/maps/). A scenario (<setting>/scenarios/*.json) starts with --scenario PATH|NAME, the sheets given filling
its slots (a slot screen asks for the rest). A tournament (--tournament), a campaign (--campaign) or a world
(--world) is played as its run; --dm DIR opens a chronicle as its DM. With nothing to play the start menu opens: go
on with a saved fight, tournament, campaign or chronicle of --logs DIR, or start a new one; the menu comes back when
it ends.
"""  # noqa: E501  --help prints this docstring as written

from __future__ import annotations

import argparse
import importlib
import sys

from fights.engine import filenames as FN
from fights.engine import paths
from fights.engine import pickproc, playpool
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import world as W
from fights.engine.fightfiles import DELAY
from fights.engine.tilesets import TILESETS, load_tileset
from fights.present.fight.setup import delay_arg, has_target, motion_speed_arg, web_setup

LOG_DIR = paths.LOGS
FIGHTERS_PATH = R.FIGHTERS_PATH  # the sheets the slot screen offers (--fighters DIR)


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "files", nargs="*", help="character sheets: files or fighters' names (with the creatures, at least 2)"
    )
    p.add_argument(
        "--creature",
        action="append",
        default=[],
        metavar="ID",
        help="spawn a common creature (from <setting>/common/creatures/) into the fight; repeat for more (two wolves: "
        "--creature wolf --creature wolf)",
    )
    p.add_argument("--common-creatures", help="folder (or one file) of common creatures")
    p.add_argument("--env", default="", help="comma-separated scene tags, e.g. wall,blinding")
    p.add_argument("--seed", type=int)
    p.add_argument(
        "--side",
        action="append",
        default=[],
        metavar="NAME=SIDE",
        help="put a fighter on a side for this fight (same side = allies for the AI); repeatable",
    )
    p.add_argument(
        "--lethality",
        action="append",
        default=[],
        metavar="NAME=LEVEL",
        help="how far the AI takes an enemy for this fighter: unconscious, down (default) or dead",
    )
    p.add_argument(
        "--attitude",
        action="append",
        default=[],
        metavar="NAME=ATTITUDE",
        help="how the AI plays this fighter: aggressive (default), defensive, passive, avoiding or follow",
    )
    p.add_argument(
        "--auto",
        action="append",
        default=[],
        metavar="NAME",
        help="the AI plays this fighter (their turns play themselves; A toggles, p pauses); repeatable",
    )
    p.add_argument(
        "--delay",
        type=delay_arg,
        metavar="SECONDS",
        help=f"seconds before an AI-played turn is played (default {DELAY:g}; 0 = as fast as the screen "
        "can go); + and - change it during the fight",
    )
    p.add_argument(
        "--motion-speed",
        type=motion_speed_arg,
        metavar="X",
        help="how fast turns are animated on the map: every duration divided by X (default 1; 2 = twice as fast); "
        "{ and } change it during the fight",
    )
    p.add_argument(
        "--reset",
        action="store_true",
        help="with --resume: everyone back to their starting status and the ground emptied first (a new fight "
        "always starts fresh)",
    )
    p.add_argument("--common", help="folder (or one file) of common actions")
    p.add_argument(
        "--logs",
        default=str(LOG_DIR),
        help="folder for the fights' folders, each with its log.txt and narration.txt (default: the saves root, "
        "FIGHTS_SAVES or the per-user folder: fights-saves where)",
    )
    p.add_argument("--no-log", action="store_true", help="don't write log.txt and narration.txt")
    p.add_argument(
        "--dm",
        metavar="DIR",
        help="open a chronicle's folder as its DM: the world screen's DM view, locked on, with the DM menu, the "
        "overlays and the editor; no player command. The players' world screen keeps its DM view off meanwhile",
    )
    p.add_argument(
        "--resume",
        metavar="DIR",
        help="go on with a fight: its folder (<saves>/<date>_<time>/). Its sheets, sides, lethality, scene "
        "tags, AI-played fighters, map and deploy zones come back (fight.settings), the log goes on "
        "in the same file; --side, --lethality, --attitude, --env, --delay, --map and --zone given too win, "
        "--auto adds, and sheet files given too join",
    )
    p.add_argument(
        "--map",
        help="the map: a file or a map's name (default: the map picker, else the map named Arena; with --resume, the "
        "fight's own). Cells given with --place / --zone are this map's (without it, the "
        "default arena's)",
    )
    p.add_argument(
        "--maps",
        metavar="DIR",
        default=R.MAPS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder the map picker lists (default: <setting>/maps/). The picker is shown for "
        "a fresh fight without --map, --place or --zone when it holds two or more usable maps; with "
        "one, that map is used",
    )
    p.add_argument(
        "--place",
        action="append",
        default=[],
        metavar="NAME=X,Y",
        help="put a fighter on a cell before the fight starts; repeatable. Whoever is still unplaced is "
        "placed on the placement screen (a auto-places, sides on opposite halves)",
    )
    p.add_argument(
        "--zone",
        action="append",
        default=[],
        metavar="SIDE=X1,Y1,X2,Y2",
        help="a deploy zone: the side's fighters are placed in this rectangle (two opposite corners, cells "
        "included), filled from its centre; repeatable, saved with the fight",
    )
    p.add_argument(
        "--motion",
        choices=("on", "off"),
        default="on",
        help="animate each turn on the map: moves, flights, hits (default on; Z toggles it; any key "
        "finishes an animation)",
    )
    p.add_argument(
        "--callouts",
        choices=("on", "off"),
        default="on",
        help="short labels on the map after each turn: the action next to the actor, what happened over "
        "the target (default on; any key clears them)",
    )
    p.add_argument(
        "--auto-place", action="store_true", help="no placement screen: unplaced fighters are auto-placed (joiners too)"
    )
    p.add_argument(
        "--tiles",
        metavar="NAME|PATH",
        help=f"how the map is drawn: a tileset's name ({', '.join(TILESETS)}) or a tileset file "
        "(default: dark; ascii for fonts without "
        "box-drawing or braille characters)",
    )
    p.add_argument(
        "--scenario",
        metavar="PATH|NAME",
        help="start a scenario: a file, or the file stem or name of one in --scenarios DIR. The sheets "
        "given fill its slots in order (the slot screen asks for the rest); not with --resume, "
        "--map, --place, --zone or --creature",
    )
    p.add_argument(
        "--scenarios",
        metavar="DIR",
        default=R.SCENARIOS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder of scenarios (default: <setting>/scenarios/); the start menu's New scenario lists them",
    )
    p.add_argument(
        "--tournament",
        metavar="PATH|NAME",
        help="play a knockout tournament: a file, or the file stem or name of one in --tournaments DIR. Its "
        "bracket screen comes first; --seed sets the draws, --auto NAME starts a participant on the AI",
    )
    p.add_argument(
        "--tournaments",
        metavar="DIR",
        default=R.TOURNAMENTS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder of tournaments (default: <setting>/tournaments/)",
    )
    p.add_argument(
        "--campaign",
        metavar="PATH|NAME",
        help="play a campaign: a file, or the file stem or name of one in --campaigns DIR. The party screen comes "
        "first, then the campaign screen; --auto NAME starts a party fighter on the AI",
    )
    p.add_argument(
        "--campaigns",
        metavar="DIR",
        default=R.CAMPAIGNS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder of campaigns (default: <setting>/campaigns/); the start menu's New campaign lists them",
    )
    p.add_argument(
        "--world",
        metavar="PATH|NAME",
        help="start a chronicle of a world: a file, or the file stem or name of one in --worlds DIR. The party "
        "screen comes first, then the world screen; --auto NAME starts a party fighter on the AI",
    )
    p.add_argument(
        "--worlds",
        metavar="DIR",
        default=R.WORLDS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder of worlds (default: <setting>/worlds/); the start menu's New world lists them",
    )
    p.add_argument(
        "--fighters",
        metavar="DIR",
        default=FIGHTERS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the sheets the slot screen offers (default: <setting>/fighters/)",
    )
    p.add_argument("--port", type=int, default=0, help="the port to serve on (default: a free one)")
    p.add_argument("--lan", action="store_true", help="serve on every interface, with a token in the address")
    p.add_argument("--no-browser", action="store_true", help="don't open the browser: only print the address")
    SET.add_argument(p)
    return p


FOLDER_OPTIONS = {  # the per-folder options and the constant each defaults to (settings.activate() sets them)
    "maps": ("fights.engine.resolve", "MAPS_PATH"),
    "scenarios": ("fights.engine.resolve", "SCENARIOS_PATH"),
    "tournaments": ("fights.engine.resolve", "TOURNAMENTS_PATH"),
    "campaigns": ("fights.engine.resolve", "CAMPAIGNS_PATH"),
    "worlds": ("fights.engine.resolve", "WORLDS_PATH"),
    "fighters": ("fights.fight", "FIGHTERS_PATH"),
}


def apply_setting(p: argparse.ArgumentParser, args: argparse.Namespace, setting: SET.Setting | None = None) -> None:
    """main(): the setting made active (`setting`, else --setting, the run's own with --resume, or the default).

    Each per-folder option not given (--maps DIR, ...) is then the setting's layers of that kind; a given one keeps
    its folder (args.given_folders remembers which, so another setting picked on the start menu keeps them too).
    """
    if not hasattr(args, "given_folders"):
        args.given_folders = {k for k in FOLDER_OPTIONS if getattr(args, k, None) is not p.get_default(k)}
    if setting is None:
        SET.activate_from(p, args)
    else:
        SET.activate(setting)
    for k, (module, attr) in FOLDER_OPTIONS.items():
        if k not in args.given_folders:
            setattr(args, k, getattr(importlib.import_module(module), attr))


def _apply_paths(p: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """main(): sheets and --map found by name too, --tiles checked, --common and --common-creatures set."""
    try:
        args.files = [FN.lookup(f, args.fighters) for f in args.files]
        if args.map:
            args.map = FN.lookup(args.map, args.maps)
    except SystemExit as e:
        p.error(str(e))
    if args.tiles:
        try:
            load_tileset(args.tiles)
        except SystemExit as e:
            p.error(f"--tiles: {e}")
    if args.common or args.common_creatures:
        R.use_library(R.library(args.common, None, args.common_creatures))


def main() -> int:
    """The fight screen's command line: the start menu, or what the command line says to play (run_target())."""
    p = parser()
    args = p.parse_args()
    if args.dm:  # the chronicle's own setting, as --resume finds it
        args.resume = args.dm
    apply_setting(p, args)
    _apply_paths(p, args)
    playpool.start_tracker()  # the playout workers' tracker, before the server runs
    pickproc.start_tracker()  # the pick process's (and its playout pool's)
    return run_web(p, args)


def run_web(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """The start menu, or the fight, tournament, campaign, world or DM app the command line gives, in the browser.

    A fight's setup (web_setup()) or a run's flow (a tournament's, a campaign's, a world's: run_flow_for()) is built
    once from the command line, its errors `p.error()`'s, before anything is served; each further tab gets a new one
    (a resumed folder is resumed by every tab: the table). `--dm DIR` serves the DM app on a server of its own.
    """
    from fights.present import loop as LP  # noqa: PLC0415  the presenters only when asked for
    from fights.web import server as WEB  # noqa: PLC0415  the web server only when asked for

    if getattr(args, "dm", None):
        try:
            W.Chronicle.load(args.dm)
        except SystemExit as e:
            p.error(f"--dm: {e}")
        return WEB.serve_dm(args)

    if (flow := LP.run_flow_for(p, args)) is not None:
        return WEB.serve_flow(args, flow, lambda: LP.run_flow_for(p, args))
    first = web_setup(p, args) if has_target(args) else None
    if first is None:
        return WEB.serve_start_menu(args, p)
    return WEB.serve_fight(args, first, lambda: web_setup(p, args))


if __name__ == "__main__":
    sys.exit(main())
