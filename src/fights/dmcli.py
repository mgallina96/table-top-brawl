"""fights-world: the DM's command line on a chronicle's folder (dm-tools).

    uv run fights-world data/logs/<date>_<time>_chronicle status
    uv run fights-world data/logs/<date>_<time>_chronicle list --last 10 --hidden
    uv run fights-world data/logs/<date>_<time>_chronicle give "Aida Grassi" painkillers --count 2 --hidden
    uv run fights-world data/logs/<date>_<time>_chronicle undo

The chronicle is loaded as the world screen loads it (the load check first), each command is one entry by the DM
appended through the chronicle's lock (a lost race checks it again), and the narrator's line is printed ("hidden" for
a hidden entry), or the refusal with exit code 1. `--json` prints the entry appended (or the status, or the entries).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import arcs as AR
from fights.engine import dm as DM
from fights.engine import settings as SET
from fights.engine import world as W

if TYPE_CHECKING:
    from collections.abc import Callable

HIDDEN = "hidden"


def say(text: str, *, err: bool = False) -> None:
    """A line on the standard output (the standard error with `err`)."""
    (sys.stderr if err else sys.stdout).write(text + "\n")


def _cell(text: str) -> list[int]:
    """`x,y` as a cell."""
    try:
        x, y = (int(v) for v in text.split(","))
    except ValueError:
        msg = f"{text!r} is not a cell (x,y)"
        raise argparse.ArgumentTypeError(msg) from None
    return [x, y]


def _zone(text: str) -> list[int]:
    """`x1,y1,x2,y2` as a zone."""
    try:
        zone = [int(v) for v in text.split(",")]
    except ValueError:
        zone = []
    if len(zone) != 2 * 2:
        msg = f"{text!r} is not a zone (x1,y1,x2,y2)"
        raise argparse.ArgumentTypeError(msg)
    return zone


def _home(text: str) -> dict:
    """`PLACE/PRESET` as an NPC's home."""
    place, _, preset = text.partition("/")
    if not place or not preset:
        msg = f"{text!r} is not a home (place/preset)"
        raise argparse.ArgumentTypeError(msg)
    return {"place": place, "preset": preset}


def parser() -> argparse.ArgumentParser:  # noqa: PLR0915  one parser, a subcommand per DM command
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(
        prog="fights-world", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("folder", help="the chronicle's folder (data/logs/<date>_<time>_chronicle)")
    SET.add_argument(p)
    out = argparse.ArgumentParser(add_help=False)
    out.add_argument("--json", action="store_true", help="print JSON: the entry appended, the status, the entries")
    dm = argparse.ArgumentParser(add_help=False, parents=[out])
    dm.add_argument("--hidden", action="store_true", help="a hidden note: never told, never in the player's log")
    dm.add_argument("--note", metavar="TEXT", help="the DM's own note on the entry (the DM view shows it)")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")
    sub.add_parser("status", parents=[out], help="the party's map and cell, the clock, the party, flags, places")
    ls = sub.add_parser("list", parents=[out], help="the log's entries told in words")
    ls.add_argument("--hidden", action="store_true", help="the hidden entries too (with their notes)")
    ls.add_argument("--last", type=int, metavar="N", help="only the last N entries")
    sub.add_parser("undo", parents=[out], help="take back the DM's last entry (only when the last entry is the DM's)")
    c = sub.add_parser("flag", parents=[dm], help="set a world flag (or clear it with --clear)")
    c.add_argument("flag")
    c.add_argument("--clear", action="store_true", help="clear the flag (the only way a flag is ever cleared)")
    for name, what in (("give", "give a party fighter an object or money"), ("take", "take it away")):
        c = sub.add_parser(name, parents=[dm], help=what)
        c.add_argument("fighter", help="a party fighter's name")
        c.add_argument("item", help="an object's name (money: money)")
        c.add_argument("--count", type=int, default=1, help="how many (default 1)")
    for name, what in (("hp", "change a fighter's HP (never below 1)"), ("wounds", "change their wounds")):
        c = sub.add_parser(name, parents=[dm], help=what)
        c.add_argument("fighter", help="a party fighter's name")
        c.add_argument("delta", type=int, help="the change: +5, -3")
    c = sub.add_parser("put", parents=[dm], help="put the party on a map's cell")
    c.add_argument("map", help="a map id of the world")
    c.add_argument("cell", type=_cell, help="x,y")
    c = sub.add_parser("npc", parents=[dm], help="change an NPC's attitude, fate or home")
    c.add_argument("npc", help="the NPC's id")
    c.add_argument("--attitude", help="aggressive, defensive, passive, avoiding or follow")
    c.add_argument("--fate", help="dead, gone, hostile, or none (back at home)")
    c.add_argument("--home", type=_home, help="PLACE/PRESET: the place and the preset they stand in for")
    for name, what in (("reveal", "add cells to what the party has seen"), ("hide", "take them off it")):
        c = sub.add_parser(name, parents=[dm], help=what)
        c.add_argument("--entry", help="an entry's id: its zone, on its map")
        c.add_argument("--map", help="a map id (with --zone; default: the party's)")
        c.add_argument("--zone", type=_zone, help="x1,y1,x2,y2")
    c = sub.add_parser("spawn", parents=[dm], help="start a scenario as an encounter where the party stands")
    c.add_argument("scenario", help="a scenario's name or file")
    c = sub.add_parser("result", parents=[dm], help="change a recorded fight's result (status lists the history)")
    c.add_argument("row", type=int, help="the history row, as status numbers it (1 is the first)")
    c.add_argument("result", choices=("win", "lose"))
    c = sub.add_parser("forget", parents=[dm], help="clear what a place remembers (its dead, gone, hostile, ground)")
    c.add_argument("place", help="a place id")
    c = sub.add_parser("say", parents=[dm], help="a line in the log, in the DM's words")
    c.add_argument("text")
    c = sub.add_parser("arc", parents=[dm], help="move an arc to a step or ending, or stall or resume it")
    c.add_argument("arc", help="an arc id")
    how = c.add_mutually_exclusive_group(required=True)
    how.add_argument("--go", metavar="NODE", help="a step or ending of the arc's campaign")
    how.add_argument("--stall", action="store_true", help="the arc waits (no step pending, no deadline)")
    how.add_argument("--resume", action="store_true", help="a stalled arc goes on")
    c = sub.add_parser("roam-spawn", parents=[dm], help="bring a roaming group's token out on a cell of its home")
    c.add_argument("group", help="the group's id")
    c.add_argument("map", help="the map id")
    c.add_argument("cell", type=_cell, help="x,y")
    c = sub.add_parser("roam-move", parents=[dm], help="move a roaming token to a cell of its home")
    c.add_argument("token", help="the token's id")
    c.add_argument("cell", type=_cell, help="x,y")
    c = sub.add_parser("roam-remove", parents=[dm], help="take a roaming token away (until its group's respawn)")
    c.add_argument("token", help="the token's id")
    return p


def command_of(chron: W.Chronicle, args: argparse.Namespace) -> dict | str:
    """The DM command a subcommand gives, or why it can't be made (a name that is no party fighter)."""
    name = args.command
    simple: dict[str, Callable[[], dict]] = {
        "flag": lambda: {"op": DM.DM_FLAG, "flag": args.flag, "set": not args.clear},
        "put": lambda: {"op": DM.DM_PUT, "map": args.map, "cell": args.cell},
        "spawn": lambda: {"op": DM.DM_SPAWN, "scenario": args.scenario},
        "result": lambda: {"op": DM.DM_RESULT, "history": args.row - 1, "result": args.result},
        "forget": lambda: {"op": DM.DM_FORGET, "place": args.place},
        "say": lambda: {"op": DM.DM_SAY, "text": args.text},
        "roam-spawn": lambda: {"op": DM.DM_ROAM_SPAWN, "group": args.group, "map": args.map, "cell": args.cell},
        "roam-move": lambda: {"op": DM.DM_ROAM_MOVE, "token": args.token, "cell": args.cell},
        "roam-remove": lambda: {"op": DM.DM_ROAM_REMOVE, "token": args.token},
        "arc": lambda: (
            {"op": DM.DM_ARC, "arc": args.arc} | ({"go": args.go} if args.go else {"stall": bool(args.stall)})
        ),
    }
    if name in simple:
        out = simple[name]()
    elif name in ("give", "take", "hp", "wounds"):
        fid = chron.find(args.fighter)
        if fid is None:
            return f"no party fighter {args.fighter!r}"
        out = {"op": f"dm_{name}", "fighter": fid}
        out |= {"item": args.item, "count": args.count} if name in ("give", "take") else {"delta": args.delta}
    elif name == "npc":
        out = {"op": DM.DM_NPC, "npc": args.npc}
        out |= {"attitude": args.attitude} if args.attitude else {}
        out |= {"fate": None if args.fate == "none" else args.fate} if args.fate else {}
        out |= {"home": args.home} if args.home else {}
    else:  # reveal, hide
        out = {"op": f"dm_{name}"}
        if args.entry:
            out["entry"] = args.entry
        else:
            out |= {"map": args.map or chron.state["at"]["map"], "zone": args.zone}
    if args.hidden:
        out["hidden"] = True
    if args.note:
        out["note"] = args.note
    return out


def status_text(chron: W.Chronicle) -> str:
    """`status`: where the party is, the clock, the party, the flags, the arcs, the places remembering, the history."""
    s = chron.state
    x, y = s["at"]["cell"]
    lines = [f"{chron.world['name']}: {W.map_name(chron.world, s['at']['map'])} ({s['at']['map']}) at {x},{y}"]
    lines.append(W.clock_text(s["clock"]))
    if s["current"] is not None:
        lines.append(f"the party is in {s['current']['name']}")
    for fid in s["party"]:
        st = s["status"].get(fid) or {}
        dead = "  dead" if fid in s["dead"] else ""
        hp = f"  HP {st['hp']}/{st.get('max_hp', st['hp'])}" if "hp" in st else ""
        wounds = f"  wounds {st['knockdowns']}" if st.get("knockdowns") else ""
        lines.append(f"  {chron.name_of(fid)}{hp}{wounds}{dead}")
    lines.append("flags: " + (", ".join(s.get("flags") or []) or "none"))
    for aid, st in AR.states(s).items():
        where = st.get("ending") or ("held" if st.get(DM.HELD) else st.get("step"))
        lines.append(f"arc {aid}: {where}")
    for pid, facts in (s.get("places") or {}).items():
        kept = ", ".join(f"{k} {', '.join(v)}" for k, v in facts.items() if isinstance(v, list) and v and k != "ground")
        lines.append(f"place {pid}: {kept or 'remembers the party'}")
    for nid, rec in (s.get("npcs") or {}).items():
        said = ", ".join(f"{k} {v}" for k, v in rec.items() if k in DM.NPC_FIELDS)
        if said:
            lines.append(f"npc {nid}: {said}")
    for k, h in enumerate(s["history"], 1):
        lines.append(f"{k}. {h['name']}: {'won' if h['result'] == W.WIN else 'lost'} ({W.clock_text(h['clock'])})")
    return "\n".join(lines)


def list_lines(chron: W.Chronicle, *, hidden: bool, last: int | None) -> list[str]:
    """`list`: each entry's number, author and words (a hidden one with its note when `hidden`)."""
    out = []
    owed = None
    rows = []
    for row in chron.entries:
        words, owed = W.told(row, owed)
        rows.append((row, words))
    for row, words in rows[-last:] if last else rows:
        secret = DM.hidden(row)
        if secret and not hidden:
            continue
        head = f"{row['seq']:>4} {row.get('by', W.PLAYER):<6} {row['op']}"
        if row["op"] in DM.OPS:
            head += f": {DM.entry_text(row)}"
        out.append(head + ("  [hidden]" if secret else ""))
        out += [f"       {w}" for w in words]
    return out


def main(argv: list[str] | None = None) -> int:
    """Run fights-world (`fights-world --help`)."""
    p = parser()
    args = p.parse_args(argv)
    args.resume = args.folder  # the chronicle's own setting (settings.for_run())
    SET.activate_from(p, args)
    if not (Path(args.folder) / W.LOG_FILE).is_file():
        p.error(f"{args.folder}: not a chronicle's folder")
    try:
        chron = W.Chronicle.load(args.folder)
    except SystemExit as e:
        p.error(str(e))
    for w in chron.warnings:
        say(f"load check: {w}", err=True)
    if args.command == "status":
        say(json.dumps(chron.state, indent=2, ensure_ascii=False) if args.json else status_text(chron))
        return 0
    if args.command == "list":
        if args.json:
            rows = [r for r in chron.entries if args.hidden or not DM.hidden(r)]
            say(json.dumps(rows[-args.last :] if args.last else rows, indent=2, ensure_ascii=False))
        else:
            say("\n".join(list_lines(chron, hidden=args.hidden, last=args.last)))
        return 0
    if args.command == "undo":
        why = chron.undo(by=W.DM)
        say(why or "undone")
        return 1 if why else 0
    command = command_of(chron, args)
    why = command if isinstance(command, str) else chron.do(command, by=W.DM)
    if why is not None:
        say(why)
        return 1
    row = chron.entries[-1]
    if args.json:
        say(json.dumps(row, indent=2, ensure_ascii=False))
    elif DM.hidden(row):
        say(HIDDEN)
    else:
        say("\n".join(W.told(row, None)[0]) or DM.entry_text(row))
    return 0


if __name__ == "__main__":
    sys.exit(main())
