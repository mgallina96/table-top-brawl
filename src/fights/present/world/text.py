"""What the world screen shows, as text: the map, the info, the party, the ways in, the log, the journal, the tend list.

Moved out of `fights.ui.fight.world` (which re-exports every name) so both front ends draw the same text: the world
screen (`fights.present.world.screen`), its dialogs and the manual's pictures. Built on the fight map's drawing
(`fights.present.map.draw`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import arcs as AR
from fights.engine import dm as DM
from fights.engine import npcs as NP
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import trade as TR
from fights.engine import world as W
from fights.present.campaign import fighter_line
from fights.present.map.draw import CURSOR_BG, heat_overlay, map_text

if TYPE_CHECKING:
    from collections.abc import Callable

TITLE = "Brawl"
DM_TITLE = "Brawl · DM view"
DM_APP_TITLE = "Brawl · DM"
PRESENT_TITLE = "Brawl · DM present"
OVERLAYS = ("none", "risk", "danger")  # what `R` cycles in the DM view (it opens on the risk heat)
DANGER_TINT = {"trivial": None, "easy": "on #1d3a5c", "hard": "on #7a4810", "deadly": "on #a01818"}
TOKEN = ("@@", "bold reverse")  # the party on the map
GROUP_STYLE = "bold red"  # a roaming group's token on the map
GROUP_STYLE_OUT = "dim red"  # one the player doesn't see (the DM view: beaten, asleep)
STORY_MARK = ("!!", "bold magenta")  # an entry into a place where an arc's step is pending


def party_line(chron: W.Chronicle, fid: str) -> Text:
    """A party fighter on the world screen (as on the campaign screen)."""
    return fighter_line(chron, fid)


def world_map_text(
    chron: W.Chronicle,
    *,
    dm: bool = False,
    cursor: tuple[int, int] | None = None,
    shade: frozenset | set = frozenset(),
    tileset: str | dict | None = None,
    overlay: str = "risk",
    tint: Callable[[tuple[int, int]], str | None] | None = None,
) -> Text:
    """The party's map, the party a token on its cell; in the player view the cells not seen yet blank.

    The DM view draws `overlay`: "risk" (the risk heat), "danger" (`tint`: the danger overlay's), or "none".
    """
    mid = chron.state["at"]["map"]
    grid = W.grid_of(chron.world, mid)
    party = W.cell_of(chron.state["at"]["cell"])
    overlay_fn = {"risk": heat_overlay(grid), "danger": tint}.get(overlay) if dm else None
    marks = {**story_marks(chron, dm=dm), **group_marks(chron, dm=dm), party: TOKEN}
    homes = {c for g in W.groups_of(chron.world, mid) for c in W.zone_cells(g["home"])} if dm else ()
    drawn = map_text(grid, [], shade=shade, cursor=cursor, marks=marks, tileset=tileset, overlay=overlay_fn, zone=homes)
    if dm:
        return drawn
    seen = W.seen_of(chron.state, mid) | set(marks)  # a group in sight is drawn even where the fog was
    out = Text(no_wrap=True, end="")
    for y, line in enumerate(drawn.split("\n", include_separator=False)):
        if y:
            out.append("\n")
        for x in range(grid["w"]):
            out.append_text(line[2 * x : 2 * x + 2] if (x, y) in seen else Text("  "))
    return out


def with_cursor(chron: W.Chronicle, drawn: Text, cursor: tuple[int, int] | None, *, dm: bool = False) -> Text:
    """world_map_text() drawn with no cursor, the `cursor` put on it: what world_map_text(cursor=) draws, cheaper.

    The world map has no fighters and no ghost, so the cursor only changes its cell's background (map_text()'s
    selection wins over the shade and the overlay); a cell the fog hides stays blank in the player view, as there.
    `drawn` is not changed (the world screen keeps it for the next move).
    """
    grid = W.grid_of(chron.world, chron.state["at"]["map"])
    if cursor is None or tuple(cursor) not in grid["cells"]:
        return drawn
    marks = {**story_marks(chron, dm=dm), **group_marks(chron, dm=dm), W.cell_of(chron.state["at"]["cell"]): TOKEN}
    if not dm and tuple(cursor) not in W.seen_of(chron.state, chron.state["at"]["map"]) | set(marks):
        return drawn
    x, y = cursor
    at = y * (2 * grid["w"] + 1) + 2 * x  # two characters a cell, a newline a row
    out = drawn.copy()
    out.stylize(CURSOR_BG, at, at + 2)
    return out


def story_marks(chron: W.Chronicle, *, dm: bool = False) -> dict[tuple[int, int], tuple[str, str]]:
    """The entries of the party's map into a place with an arc step pending: their first cell (when seen) marked."""
    s = chron.state
    m = chron.world["maps"].get(s["at"]["map"])
    places = AR.pending_places(s, chron.world)
    seen = W.seen_of(s, s["at"]["map"])
    out = {}
    for e in m["entries"] if m else []:
        if e["to"].get("place") in places:
            cell = W.zone_cells(e["zone"])[0]
            if dm or cell in seen:
                out[cell] = STORY_MARK
    return out


def group_glyph(group: dict | None) -> str:
    """A group's token on the map: the first letter of its name's last word, twice ("the wolves": WW)."""
    words = (group or {}).get("name", "").split() or ["?"]
    return words[-1][:1].upper() * 2


def group_marks(chron: W.Chronicle, *, dm: bool = False) -> dict[tuple[int, int], tuple[str, str]]:
    """The group tokens drawn on the party's map: those the player sees, or every one in the DM view (dim when out)."""
    s = chron.state
    mid = s["at"]["map"]
    seen = W.visible_tokens(s, chron.world)
    out = {}
    for tid, t in W.tokens_of(s, mid).items():
        if tid in seen or dm:
            style = GROUP_STYLE if tid in seen or t.get("state") == "active" else GROUP_STYLE_OUT
            out[W.cell_of(t["cell"])] = (group_glyph(W.group_of(chron.world, mid, t)), style)
    return out


def cursor_group(chron: W.Chronicle, cursor: tuple[int, int], *, dm: bool = False) -> str | None:
    """The group whose token is under the cursor, as the info pane says it (the DM: its id and state), or None."""
    s = chron.state
    mid = s["at"]["map"]
    shown = W.tokens_of(s, mid) if dm else W.visible_tokens(s, chron.world)
    for tid, t in shown.items():
        if W.cell_of(t["cell"]) == cursor:
            group = W.group_of(chron.world, mid, t)
            name = group["name"] if group else t["group"]
            return f"{name} ({tid}, {W.token_state(t, group, s['clock'])})" if dm else name
    return None


def groups_text(chron: W.Chronicle) -> Text:
    """The DM view's roaming groups of the party's map: each token's id, cell and state."""
    s = chron.state
    mid = s["at"]["map"]
    out = Text()
    for tid, t in W.tokens_of(s, mid).items():
        group = W.group_of(chron.world, mid, t)
        x, y = t["cell"]
        out.append(f"  {tid}", "bold red")
        out.append(f"  {x},{y}  {W.token_state(t, group, s['clock'])}\n", "magenta")
    return out


def cursor_risk(chron: W.Chronicle, cursor: tuple[int, int]) -> str:
    """The DM's look at the cursor's cell: its area's name (if any) and its chance ("the docks, 50%")."""
    grid = W.grid_of(chron.world, chron.state["at"]["map"])
    area = RS.area_at(grid, cursor)
    chance = f"{RS.cell_risk(grid, cursor)}%"
    return f"{area['name']}, {chance}" if area else chance


def info_text(
    chron: W.Chronicle, *, dm: bool = False, cursor: tuple[int, int] | None = None, look: str | None = None
) -> Text:
    """The map's name, the clock, the pace, the short rest, the place in progress or the end; the DM's cursor line.

    `look`: what the DM's overlay says of the cursor's cell (None: the risk there; "": nothing).
    """
    s = chron.state
    out = Text(W.map_name(chron.world, s["at"]["map"]), style="bold")
    x, y = s["at"]["cell"]
    out.append(f"  at {x},{y}\n", "dim")
    out.append(W.clock_text(s["clock"]), "bold cyan")
    out.append(f"   pace {chron.pace()}", "dim")
    if s.get("short_rest", True):
        out.append("   short rest ready", "green")
    out.append(f"\n{purse_text(chron)}", "yellow")
    if dm and cursor is not None and look is None:
        out.append(f"\nrisk at {cursor[0]},{cursor[1]}: {cursor_risk(chron, cursor)}", "magenta")
    elif dm and look:
        out.append(f"\n{look}", "magenta")
    if cursor is not None and (group := cursor_group(chron, cursor, dm=dm)) is not None:
        out.append(f"\n{group}", "bold red")
    if dm and (people := dm_people_text(chron)):
        out.append(f"\n{people}", "magenta")
    if s["over"]:
        out.append(f"\n\n{W.OVER_TEXT}", "bold red")
    elif s["current"] is not None:
        out.append(f"\nIn {s['current']['name']}", "yellow")
    return out


def dm_people_text(chron: W.Chronicle) -> str:
    """The DM's view of the world's people (npcs-and-shops): the flags set, each NPC's fate ("" when neither)."""
    s, out = chron.state, []
    if s.get("flags"):
        out.append("flags: " + ", ".join(s["flags"]))
    for nid, npc in NP.by_id(chron.world).items():
        out.append(f"{npc['name']}: {NP.fate(s, nid) or 'at home'}")
    return "\n".join(out)


def purse_text(chron: W.Chronicle) -> str:
    """The purse line: the money the living party carries, in the setting's currency ("Purse: 42 dollars")."""
    total = 0
    for fid in chron.living():
        try:
            total += R.money_carried(chron.fresh(fid))
        except OSError, ValueError, KeyError:  # a sheet gone: the load check says so
            continue
    return f"Purse: {R.money_label(total)}"


def zone_words(zone: list[int]) -> str:
    """A zone as the ways-in pane says it: "3,2" for one cell, "19,4-19,6" for more."""
    x1, y1, x2, y2 = zone
    return f"{x1},{y1}" + (f"-{x2},{y2}" if (x1, y1) != (x2, y2) else "")


def roads_text(chron: W.Chronicle, *, dm: bool = False) -> Text:
    """The road ends on the party's map: those with a seen cell (DM view: all, labelled `<road id> → <other map>`)."""
    s = chron.state
    mid = s["at"]["map"]
    seen = W.seen_of(s, mid)
    here = W.road_at(s, chron.world)
    out = Text()
    for r in chron.world.get("roads", {}).values():
        for k, end in enumerate(r["ends"]):
            if end["map"] != mid or (not dm and not any(c in seen for c in W.zone_cells(end["zone"]))):
                continue
            out.append("> " if here == (r, k) else "  ", "bold yellow")
            out.append(r["name"], "bold")
            out.append(f"  {zone_words(end['zone'])}", "dim")
            if dm:
                out.append(f"\n    {r['id']} → {r['ends'][1 - k]['map']}", "magenta")
            out.append("\n")
    return out


def entries_text(chron: W.Chronicle, *, dm: bool = False) -> Text:
    """The entries and road ends of the party's map: those with a seen cell (DM view: all, with their ids)."""
    s = chron.state
    m = chron.world["maps"].get(s["at"]["map"])
    seen = W.seen_of(s, s["at"]["map"])
    out = Text()
    here = W.entry_at(s, chron.world)
    stories = AR.pending_places(s, chron.world)
    for e in m["entries"] if m else []:
        if not dm and not any(c in seen for c in W.zone_cells(e["zone"])):
            continue
        out.append("> " if e is here else "  ", "bold yellow")
        out.append(e["name"], "bold")
        out.append(f"  {zone_words(e['zone'])}", "dim")
        pid = e["to"].get("place")
        if pid in stories:
            out.append(f"  {STORY_MARK[0]} {AR.arc_of(chron.world, stories[pid][0])['name']}", STORY_MARK[1])
        if dm:
            target = f"place {pid}" if pid else f"map {e['to']['map']}"
            done = "  done" if pid in s["done"] else ""
            out.append(f"\n    {e['id']} → {target}{done}", "magenta")
        elif pid in s["done"]:
            out.append("  done", "dim")
        out.append("\n")
    out.append_text(roads_text(chron, dm=dm))
    if dm and W.tokens_of(s, s["at"]["map"]):
        out.append("Groups\n", "bold")
        out.append_text(groups_text(chron))
    return out or Text("No way in seen on this map.", style="dim")


def entry_line(chron: W.Chronicle, row: dict, *, dm: bool = False) -> Text | None:  # noqa: PLR0911  one line per kind
    """One log entry as the world screen's log says it (None: nothing to say).

    A DM command is said by its words only, but in the DM view: there its command and note (greyed when hidden).
    """
    op = row["op"]
    if op in DM.OPS:
        if not dm:
            return None
        return Text(
            f"DM{' (hidden)' if DM.hidden(row) else ''}: {DM.entry_text(row)}", "dim" if DM.hidden(row) else "magenta"
        )
    who = "DM: " if row.get("by") == W.DM and op != W.RECONCILE else ""
    plain = {W.LEAVE: "left by the exit", W.WAIT: "waited", W.SLEEP: "slept", W.ROAD: f"took {row.get('name')}"}
    if op in plain:
        return Text(who + plain[op])
    if op == W.MOVE:
        return Text(f"{who}moved to {row['to'][0]},{row['to'][1]}")
    if op == W.ENTER:
        found = chron.world["entries"].get(row["entry"])
        return Text(f"{who}entered {found[1]['name'] if found else row['entry']}")
    if op in (W.USE, W.TRADE):
        return party_entry_line(chron, row, who)
    if op == W.RECONCILE:
        notes = row.get("notes") or []
        return Text("\n".join(f"load check: {n}" for n in notes), "yellow") if notes else None
    return None


def party_entry_line(chron: W.Chronicle, row: dict, who: str) -> Text | None:
    """A tending (`use`) or a trade on the map as the log says it (a peaceful place's trade is told with its visit)."""
    if row["op"] == W.USE:
        what = row["action"].replace("_", " ")
        return Text(f"{who}{chron.name_of(row['actor'])}: {what} on {chron.name_of(row['target'])}")
    return None if row.get("place") else Text(who + " ".join(TR.told(row)))


def log_text(chron: W.Chronicle, *, dm: bool = False) -> Text:
    """The log: the briefing, each entry, each place's result, then the load check's warnings.

    A hidden DM entry is in the DM view's log only (`dm`).
    """
    out = Text()
    if chron.world.get("briefing"):
        out.append(chron.world["briefing"] + "\n\n", "italic")
    results = iter(chron.state["history"])
    owed = None
    for row in chron.entries:
        told, owed = W.told(row, owed)
        if DM.hidden(row) and not dm:
            continue
        if row["op"] == W.PLACE_RESULT:
            h = next(results, None)
            if h is not None:
                won = h["result"] == "win"
                out.append(f"{h['name']}: {'won' if won else 'lost'}", "bold green" if won else "bold red")
                out.append(f"  ({W.clock_text(h['clock'])})\n", "dim")
                if h.get("text") and not h.get("arc"):  # an arc step's text is in its words below
                    out.append(f"   {h['text']}\n")
        else:
            line = entry_line(chron, row, dm=dm)
            if line is not None:
                out.append_text(line)
                out.append("\n")
        for words in told:
            out.append(f"   {words}\n", "italic")
    for w in chron.warnings:
        out.append(f"{w}\n", "bold yellow")
    return out or Text("Nothing has happened yet.", style="dim")


def journal_text(chron: W.Chronicle, *, dm: bool = False) -> Text:
    """The journal: per arc started (the world's order), its name, its story so far, then what is next or its end.

    What is next: the pending step's briefing, its place's name and, with a deadline, the night it is due; a stalled
    arc says so. The DM view adds the arc's and the steps' ids.
    """
    s, world = chron.state, chron.world
    have = AR.states(s)
    order = [a["id"] for a in AR.arcs_of(world) if a["id"] in have] + [a for a in have if AR.arc_of(world, a) is None]
    out = Text()
    for aid in order:
        st, arc = have[aid], AR.arc_of(world, aid)
        out.append((arc or {}).get("name", aid), "bold underline")
        out.append(f"  [{aid}]\n" if dm else "\n", "magenta")
        for h in st.get("history") or []:
            out.append_text(journal_row(world, h, dm=dm))
        out.append_text(journal_next(chron, arc, st, dm=dm))
        out.append("\n")
    return out or Text("No story has started yet.", style="dim")


def journal_row(world: dict, h: dict, *, dm: bool = False) -> Text:
    """One step of an arc's story in the journal: its place, how it went, its text (a skipped join's note)."""
    place = world["places"].get(h.get("place") or "", {}).get("name") or h.get("place") or "?"
    how = {"win": ("won", "green"), "lose": ("lost", "red")}.get(h.get("result"), ("too late", "yellow"))
    out = Text("  ")
    out.append(place, "bold").append(f": {how[0]}", how[1])
    out.append(f"  ({W.clock_text(h['clock'])})" if h.get("clock") is not None else "", "dim")
    out.append(f"  [{h['step']}]" if dm else "", "magenta")
    out.append("\n")
    if h.get("text"):
        out.append(f"    {h['text']}\n", "italic")
    if h.get("note"):
        out.append(f"    {h['note']}\n", "yellow")
    return out


def journal_next(chron: W.Chronicle, arc: dict | None, st: dict, *, dm: bool = False) -> Text:
    """What an arc's journal says after its story: its end, stalled, or the next step, its place and its deadline."""
    out = Text()
    if st.get("ending") is not None:
        won = st.get("result") == "win"
        out.append("  Over: " + ("won" if won else "lost"), "bold green" if won else "bold red")
        out.append(f"  [{st['ending']}]\n" if dm else "\n", "magenta")
        if st.get("text"):
            out.append(f"    {st['text']}\n", "italic")
        return out
    if st.get("stalled") or arc is None:
        out.append("  Stalled: the story can't go on until the world has it again", "bold yellow")
        out.append(f"  [step {st.get('step')}]\n" if dm else "\n", "magenta")
        return out
    step = AR.step_of(arc, st["step"]) or {}
    pid = arc["places"].get(st["step"])
    out.append("  Next: ", "bold").append(step.get("briefing") or "the story goes on")
    out.append(f"  [{st['step']}]\n" if dm else "\n", "magenta")
    out.append("    At ", "dim").append(chron.world["places"].get(pid, {}).get("name", pid or "?"), "bold")
    due = AR.due(arc, st)
    if due is not None:
        out.append(f", until the night of day {W.day_of(due - 1)}", "yellow")
    out.append("\n")
    return out


def tend_choices(chron: W.Chronicle, fid: str) -> list[tuple[str, dict]]:
    """What `fid` can do for the party on the map: (label, `use` command), each limited action on each living fighter.

    An action from the pack, once per pack item with a `use`; one for oneself, on `fid` only.
    """
    out = []
    pack = chron.fresh(fid).get("pack") or []
    for a in chron.use_options(fid):
        targets = [fid] if a.get("target") == "self" else chron.living()
        from_pack = any(s.get("from") == "pack" for s in a.get("on_hit") or [] if s.get("step") == "use_held")
        items = [(k, o) for k, o in enumerate(pack) if o.get("use")] if from_pack else [(None, None)]
        for k, o in items:
            for t in targets:
                what = a["name"] + (f" ({o['name']})" if o else "")
                command = {"op": W.USE, "actor": fid, "action": a["id"], "target": t}
                if k is not None:
                    command["item"] = k
                out.append((f"{what} on {chron.name_of(t)}", command))
    return out
