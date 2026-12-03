"""The fight screen's roster, free of Textual: the sidebar's fighters, their bars, distance, side and conditions.

roster_text() draws the roster as a pure function of the fight (a fighter's lines with the actor's mark, the map
label, HP and stamina bars, the distance, then their side and every condition), so the web replay presenter draws
the same lines. RosterPanel is the sidebar's logic (`app.roster`): it draws the roster with roster_text() from what
the fight holds and makes a clicked opponent the target; the widgets (#side, #status) are fights.ui.fight.roster's.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, NamedTuple

from rich.color import Color
from rich.text import Text

from fights.engine import ai as AI
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.present.fight.keys import SIDE
from fights.present.map.draw import label_of, palette_of, side_color, standing
from fights.present.keys import title_with_key

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from fights.present.fight.owner import Fight


BIG_FIGHT = 12  # more fighters than this: the status table sorts (actor first, v picks the order)

STATUS_ORDERS = ("initiative", "distance", "side")  # v cycles through these (initiative first: the default)

HP_COLORS = ("#d05050", "#e0b040", "#5cbf5c")  # the roster's HP bar: low, middle, high (by thirds)

METER_W = 7  # the roster's bars (cells), "27/30" written over them

METER_BG = "#3a3a3a"  # the empty part of a bar

# the roster's backgrounds, by dark theme: the stripe, the actor, the target
ROSTER_BG = {True: ("#1d2128", "#1f3a5c", "#4a3a14"), False: ("#eef0f3", "#d4e3f7", "#f7e7bf")}

ROSTER_BASE = {True: "#121212", False: "#ffffff"}  # what a fading flash blends over on a row with no background

ROSTER_NAME_MIN = 14  # under this many characters for the name the roster puts the bars on their own line


def meter(value: int, top: int, colors: Sequence[str]) -> Text:
    """A bar of METER_W cells with "value/top" written over it.

    A bar of METER_W cells with "value/top" written over it: the filled share on its colour (thirds of `colors`,
    low to high), the rest on a dark ground.
    """
    share = max(0.0, min(1.0, value / top)) if top else 0.0
    filled = round(share * METER_W)
    col = colors[min(len(colors) - 1, int(share * len(colors)))] if len(colors) > 1 else colors[0]
    label = f"{value}/{top}".center(METER_W)[:METER_W]
    out = Text()
    for i, ch in enumerate(label):
        out.append(ch, style=f"bold #101010 on {col}" if i < filled else f"#d0d0d0 on {METER_BG}")
    return out


def pack(items: list[str], width: int, sep: str = " · ") -> list[str]:
    """Items joined by `sep` into lines of at most `width` characters (an item longer than a line gets its own)."""
    lines, cur = [], ""
    split = []
    for it in items:  # an item longer than a line is broken at its spaces
        rest = it
        while len(rest) > width and " " in rest[:width]:
            cut = rest.rfind(" ", 0, width + 1)
            split.append(rest[:cut])
            rest = rest[cut + 1 :]
        split.append(rest)
    for it in split:
        if cur and len(cur) + len(sep) + len(it) > width:
            lines.append(cur)
            cur = it
        else:
            cur = f"{cur}{sep}{it}" if cur else it
    if cur:
        lines.append(cur)
    return lines


def status_order(chars: list[dict], actor: dict | None, mode: str = "initiative", sides: dict | None = None) -> list:
    """The status rows: by initiative as they are, else the actor first, the living by `mode`; the dead always last.

    `initiative` (the default, and always in a fight that isn't big): `chars` as they come, the turn order the fight's
    start rolled, so the living never change places while it is played (the actor marked where they stand), the dead
    after them, in that order too, so a long fight's fallen don't clutter the list. Otherwise the actor first, then
    the living by `mode` (distance to the actor, nearest first, ties by initiative; or side, by name, those on their
    own last, then distance) and the dead last, in initiative order.
    """
    if mode == "initiative":
        return sorted(chars, key=R.dead)  # stable: the turn order, within the living and within the dead
    rank = {id(c): i for i, c in enumerate(chars)}
    here = R.position(actor) if actor is not None else None

    def dist(c: dict) -> float:
        cell = R.position(c)
        return R.cell_dist(here, cell) if here is not None and cell is not None else math.inf

    if mode == "distance":
        key = lambda c: (dist(c), rank[id(c)])  # noqa: E731
    elif mode == "side":
        key = lambda c: (AI.side_of(c, sides) is None, AI.side_of(c, sides) or "", dist(c), rank[id(c)])  # noqa: E731
    else:
        key = lambda c: rank[id(c)]  # noqa: E731
    rest = [c for c in chars if c is not actor]
    first = [actor] if actor is not None and any(c is actor for c in chars) else []
    return first + sorted((c for c in rest if not R.dead(c)), key=key) + [c for c in rest if R.dead(c)]


def side_words(c: dict, sides: dict | None) -> str:
    """A fighter's side in words ("on their own", a pack's name with "pack")."""
    s = AI.side_of(c, sides)
    return "on their own" if s is None else s.removeprefix("pack:") + (" pack" if s.startswith("pack:") else "")


def submission_note(c: dict, chars: Sequence[dict]) -> str:
    """`bear hug by Pete: 2/1, out at 3` — progress/lock_at, plus the pass-out threshold if the move has one.

    Thresholds come from the holder's action (not stored on the sheet); without it, progress only.
    """
    rel = R.hold_on(c)
    hold = (rel or {}).get("lock") or {}
    n = rel["progress"] if rel else 0
    by = rel["holder"] if rel else None
    if not n or not by:
        return ""
    holder = next((x for x in chars if R.fid(x) == by), None)
    aid = hold.get("action")
    a = holder and next((x for x in R.all_actions(holder) if x["id"] == aid), None)
    spec = Q.submission(a) if a else None
    name = hold.get("name") or (a or {}).get("name") or "submission"
    note = f"{name} by {(holder['name'] if holder else by).split()[0]}: {n}"
    if spec:
        note += f"/{spec['lock_at']}"
        if spec.get("pass_out"):
            note += f", out at {spec['pass_out']['at']}"
    return ("locked " if hold else "") + note


def level_item(c: dict, grid: dict) -> list[str]:
    """[the level `c` stands on] on a map with levels ("the mezzanine"); [] otherwise or off the map."""
    if not R.leveled(grid) or not R.on_grid(c):
        return []
    return [R.level_name(R.level_of(R.position(c), grid), grid)]


def full_conditions(c: dict, chars: Sequence[dict]) -> list[str]:
    """Every condition of a fighter for the roster.

    Every condition of a fighter for the roster: timers in brackets, the instances of bleeding, burning and
    poison, the wounds, a submission hold's progress, a compulsion's order.
    """
    b = R.band(c)
    out = []
    for k, v in {**R.st(c)["conditions"], **({"pinned": None} if R.has(c, "pinned") else {})}.items():
        if k == "wounded":
            continue
        if k in R.STACKING:
            n = len(R.instances(c, k))
            out.append(k + (f" ×{n}" if n > 1 else "") + f" ({', '.join(map(str, R.instances(c, k)))})")
        else:
            out.append(f"{k} ({v})" if v else k)
    if b["knockdowns"]:
        out.append("wounded" + (f" ×{b['knockdowns']}" if b["knockdowns"] > 1 else ""))
    if sub := submission_note(c, chars):
        out.append(sub)
    if comp := R.compulsion(c):
        out.append(
            f"→ {R.compel_what(comp)}" + (f" vs {R.name_in(comp['target'], chars)}" if comp.get("target") else "")
        )
    if hold := R.held_label(R.st(c).get("holding")):
        out.append(f"holding {hold}")
    if pack := R.pack_label(c):
        out.append(pack)
    if worn := R.worn_label(c):
        out.append(worn)
    if c.get("traits"):
        out.append("traits: " + ", ".join(t["name"] for t in c["traits"]))
    return out


class _RosterLook(NamedTuple):
    """What every fighter's lines of one roster share (roster_text())."""

    actor: dict | None
    target: str | None
    names: list
    sides: dict | None
    colors: dict
    palette: tuple
    auto: Collection[str]
    grid: dict
    chars: Sequence[dict]
    nw: int
    stacked: bool
    here: tuple | None
    inner: int


def roster_text(
    chars: Sequence[dict],
    order: Sequence[str],
    actor: dict | None,
    *,
    sides: dict | None,
    colors: dict,
    palette: tuple,
    width: int,
    grid: dict,
    mode: str = "initiative",
    target: str | None = None,
    auto: Collection[str] = (),
    dark: bool = True,
    lines: list | None = None,
    flash: dict | None = None,
) -> Text:
    """The roster (the sidebar's text): per fighter their bars, distance, side and conditions.

    A pure function of the fight, called by the fight screen's RosterPane and by the web replay presenter. Per
    fighter of `order` (ids, the turn order) a line with the actor's mark, the map label in the side's colour (given
    out into `colors` from `palette`), the name (`auto`, AI-played: "AI"), HP and stamina bars with "value/max" over
    them and the distance to `actor` in steps, then their side and every condition in full (timers, holds,
    compulsions), wrapped to the sidebar's `width` (its columns, border included). The dead come last; big fights:
    the order `mode` picks (status_order()). `target`: the selected target's id (marked
    and lit). `dark`: the theme's backgrounds. `lines`, when given, gets the fighter id each line is about (None for
    the header). `flash`: {id: colour, or (colour, share) fading} the map's hit or crit flash on that fighter, as
    their lines' background.
    """
    by_id = {R.fid(c): c for c in chars}
    rows = [by_id[n] for n in order if n in by_id]
    rows = status_order(rows, actor, mode if len(rows) > BIG_FIGHT else "initiative", sides)  # big: the order v picks
    inner = max(20, width - 2 - 1 - 1)  # the border, the padding, the scrollbar's gutter
    nw = inner - 4 - 1 - METER_W - 1 - METER_W - 5
    stacked = nw < ROSTER_NAME_MIN  # too narrow: the bars go on a line of their own under the name
    if stacked:
        nw = inner - 4 - 5
    here = R.position(actor) if actor is not None else None
    names = [c["name"] for c in chars]
    look = _RosterLook(actor, target, names, sides, colors, palette, auto, grid, chars, nw, stacked, here, inner)
    head = " " * 4 + "".ljust(nw)
    if not stacked:
        head += " " + "HP".center(METER_W) + " " + "Stamina".center(METER_W)
    out = Text(head + " " + "dist".rjust(4), style="dim")
    ids: list = [None]  # the fighter (id) each line of the roster is about (roster_click())
    stripe, mine, aimed = ROSTER_BG[dark]
    for i, c in enumerate(rows):
        row = _roster_row(c, look)
        # every other fighter on a stripe; the actor and the target each lit in their own colour
        bg = mine if c is actor else aimed if R.fid(c) == target else stripe if i % 2 else None
        if flash and (lit := flash.get(R.fid(c))) is not None:
            bg = fade_over(*lit, bg or ROSTER_BASE[dark]) if isinstance(lit, tuple) else lit
        for line in row.split("\n"):
            ids.append(R.fid(c))
            line.pad_right(inner - line.cell_len)
            if bg:
                line.stylize_before(f"on {bg}")
            out.append("\n")
            out.append_text(line)
    if lines is not None:
        lines[:] = ids
    return out


def fade_over(colour: str, share: float, under: str) -> str:
    """`colour` laid at `share` over `under` (a fading flash on a row's background)."""
    top, back = Color.parse(colour).get_truecolor(), Color.parse(under).get_truecolor()
    r, g, b = (round(u + (t - u) * share) for t, u in zip(top, back, strict=True))
    return f"#{r:02x}{g:02x}{b:02x}"


def _roster_row(c: dict, look: _RosterLook) -> Text:
    """One fighter's lines of the roster (roster_text()).

    roster_text(): one fighter's lines: the mark, the label, the name, the bars, the distance to the actor, then
    their kind, side, level (a map with levels) and conditions.
    """
    name, actor, nw = c["name"], look.actor, look.nw
    b = R.band(c)
    style = "dim strike" if b["dead"] else "dim" if not standing(c) else "bold" if c is actor else ""
    out = Text()
    if c is actor:
        out.append("▶", style="bold")
    elif R.fid(c) == look.target:
        out.append("◎", style="bold yellow")
    else:
        out.append(" ")
    out.append(label_of(name, look.names), style=f"bold {side_color(c, look.sides, look.colors, look.palette)}")
    out.append(" ")
    label = name + (" AI" if R.fid(c) in look.auto else "")
    if len(label) > nw:
        label = label[: nw - 1] + "…"
    out.append(label[: len(name)], style=style)
    out.append(label[len(name) :], style="magenta")
    out.append(" " * (nw - len(label)))
    bars = Text()
    bars.append_text(meter(b["hp"], b["max_hp"], HP_COLORS))
    bars.append(" ")
    bars.append_text(meter(b["stamina"], b["max_stamina"], ("#5aa0e0",)))
    if not look.stacked:
        out.append(" ")
        out.append_text(bars)
    if c is actor or look.here is None:
        dist = "—" if c is actor else ""
    elif R.position(c) is None:
        dist = "off"
    else:
        steps = R.steps_to(look.grid, R.position(c), look.here)
        dist = str(steps) if steps < R.UNREACHABLE else "∞"
    out.append(" " + dist.rjust(4))
    if look.stacked:
        out.append("\n    ")
        out.append_text(bars)
    side = [side_words(c, look.sides)] if AI.side_of(c, look.sides) is not None else []
    kind = [R.creature_type(c)] if R.creature_type(c) != "humanoid" else []
    fixed = ["fixed"] if R.fixed(c) else []
    items = kind + side + level_item(c, look.grid) + fixed + full_conditions(c, look.chars)
    for line in pack(items, look.inner - 4):
        out.append("\n    " + line, style="dim")
    return out


class RosterPanel:
    """The sidebar's logic (#side, its list #status): drawn by roster_text() from the fight; a click targets.

    A plain controller (`app.roster`); what it draws goes to the fight's parts `side` (its `border_title`) and
    `status` (`update()`).
    """

    def __init__(self, fight: Fight) -> None:
        """The roster of `fight` (the fight holds the order, the selection and the roster's mode)."""
        self.fight = fight

    def refresh_roster_text(self) -> None:
        """The roster (the sidebar), drawn by roster_text() from what the fight holds, and its title.

        Big fights: the title says the order v picks.
        """
        f = self.fight
        if not f.panes_up() or not f.order:
            return
        actor = f.actor if not f.over and f.turn_no else None  # nobody's turn before the first one
        big = len(f.order) > BIG_FIGHT
        f.status_title = title_with_key(SIDE, f" · by {f.status_mode} (v)" if big else "")
        if (box := f.part("side")) is not None:
            box.border_title = f.status_title
        lines: list = []
        out = roster_text(
            f.chars,
            f.order,
            actor,
            sides=f.sides,
            colors=f.side_colors,
            palette=palette_of(f.tileset),
            width=f.layout()["side"],
            grid=f.grid,
            mode=f.status_mode,
            target=f.target_id,
            auto=f.auto,
            dark=f.dark_theme(),
            lines=lines,
            flash=(flash := f.roster_flash),
        )
        f.roster_lines, f.roster_text = lines, out
        f.roster_flashed = bool(flash)
        if (status := f.part("status")) is not None:
            status.update(out)
        self.reveal_actor(actor, lines)

    def reveal_actor(self, actor: dict | None, lines: list) -> None:
        """A new turn: the actor's lines scrolled into view in the roster (the least move; none when they show).

        Once per turn, so a roster the user scrolled during it stays where they put it.
        """
        f = self.fight
        turn = (f.turn_no, R.fid(actor)) if actor is not None else None
        if turn is None or turn == f.roster_revealed or R.fid(actor) not in lines:
            return
        f.roster_revealed = turn
        first = lines.index(R.fid(actor))
        f.scroll_to("status", lines=(first, lines.count(R.fid(actor))))

    def roster_click(self, line: int) -> None:
        """A click on a fighter's lines in the roster: an opponent becomes the target."""
        ids = getattr(self.fight, "roster_lines", [])
        if self.fight.over or not 0 <= line < len(ids) or ids[line] is None:
            return
        if ids[line] in [R.fid(c) for c in self.fight.opponents()]:
            self.fight.actions.set_target(ids[line])

    def next_status_order(self) -> None:
        """The roster's next order for a big fight (STATUS_ORDERS), said when the fight isn't big yet."""
        f = self.fight
        f.status_mode = STATUS_ORDERS[(STATUS_ORDERS.index(f.status_mode) + 1) % len(STATUS_ORDERS)]
        if len(f.order) <= BIG_FIGHT:
            f.notify(f"Fighters ordered by {f.status_mode} once more than {BIG_FIGHT} are in the fight")
        f.refresh_status()
