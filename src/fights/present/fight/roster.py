"""The fight's roster: who is in it, their HP and stamina, their side and conditions.

roster_cards() makes the fighters' bar as a pure function of the fight (the fight screen's and the replay viewer's): a
card per fighter, with an icon for each thing that affects them and the words for the card's tooltip. RosterPanel is
the bar's logic (`app.roster`): it makes the cards from what the fight holds and makes a clicked opponent the target.
How a face looks (fighter-faces) is look_of(), from the state alone; what hurt it for a moment, flinches(), from the
turn played; and while that turn is animated held() keeps the look it had until the blow lands.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import TYPE_CHECKING, NamedTuple

from rich.color import Color
from rich.text import Text

from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import falls as FL
from fights.engine import portraits as PT
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import soil as SOIL
from fights.engine.steps import query as Q
from fights.engine.vocab import RESIST_PREFIX
from fights.engine.wounds import wounds_of
from fights.present import kit as K
from fights.present.fight.keys import SIDE
from fights.present.map.draw import fighter_flash, label_of, palette_of, side_color, standing
from fights.present.map.layers import share_of, stain_look
from fights.present.keys import title_with_key

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping, Sequence

    from fights.present.fight.owner import Fight
    from fights.present.map.draw import Frame


BIG_FIGHT = 12  # more fighters than this: the status table sorts (actor first, v picks the order)

STATUS_ORDERS = ("initiative", "distance", "side")  # v cycles through these (initiative first: the default)

HP_COLORS = ("#d05050", "#e0b040", "#5cbf5c")  # the HP bar's colour: low, middle, high (by thirds)

ROSTER_BG = ("#1f3a5c", "#4a3a14")  # the cards' backgrounds: the actor's, the target's

ROSTER_BASE = "#121212"  # what a fading flash blends over on a card with no background (the theme's background)

SPENT_HP, SPENT_STAMINA = 1 / 5, 1 / 4  # a face looks spent at these shares of its fighter's HP and stamina, or under
SCREAM_FROM = 1 / 4  # ... and screams when a turn took this share of the max HP; less is a wince
SLOW_HARM = frozenset({"bleeding", "poisoned"})  # what hurts with no blow: nobody flinches every turn they bleed
FIRE = "burning"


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


def condition_items(c: dict, chars: Sequence[dict]) -> list[tuple[str, int, str]]:
    """Everything that affects a fighter, as (icon, count, words).

    The conditions (timers in brackets, the instances of bleeding, burning and poison counted), the wounds, a
    submission hold's progress (`hold`), a compulsion's order, what they hold (`holding`); then what they carry, wear
    and their traits, with no icon (""). A condition's icon is its own name, every resistance's is `resist`.
    """
    b = R.band(c)
    out: list[tuple[str, int, str]] = []
    for k, v in {**R.st(c)["conditions"], **({"pinned": None} if R.has(c, "pinned") else {})}.items():
        if k == "wounded":
            continue
        icon = "resist" if k.startswith(RESIST_PREFIX) else k
        if k in R.STACKING:
            n = len(R.instances(c, k))
            out.append((icon, n, k + (f" ×{n}" if n > 1 else "") + f" ({', '.join(map(str, R.instances(c, k)))})"))
        else:
            out.append((icon, 1, f"{k} ({v})" if v else k))
    if n := b["knockdowns"]:
        out.append(("wounded", n, "wounded" + (f" ×{n}" if n > 1 else "")))
    if sub := submission_note(c, chars):
        out.append(("hold", 1, sub))
    if comp := R.compulsion(c):
        words = f"→ {R.compel_what(comp)}" + (f" vs {R.name_in(comp['target'], chars)}" if comp.get("target") else "")
        out.append(("compelled", 1, words))
    if hold := R.held_label(R.st(c).get("holding")):
        out.append(("holding", 1, f"holding {hold}"))
    if pack := R.pack_label(c):
        out.append(("", 1, pack))
    if worn := R.worn_label(c):
        out.append(("", 1, worn))
    if c.get("traits"):
        out.append(("", 1, "traits: " + ", ".join(t["name"] for t in c["traits"])))
    return out


def kind_items(c: dict, sides: dict | None, grid: dict) -> list[str]:
    """What a fighter is, before their conditions: their kind (not a humanoid), side, level, whether they are fixed."""
    kind = [R.creature_type(c)] if R.creature_type(c) != "humanoid" else []
    side = [side_words(c, sides)] if AI.side_of(c, sides) is not None else []
    return kind + side + level_item(c, grid) + (["fixed"] if R.fixed(c) else [])


def face_of(name: str) -> dict | None:
    """The face of portrait `name` (None: it has none, there is no such portrait, or its file is invalid)."""
    try:
        return PT.load(name).face_wire() if name else None
    except PT.PortraitError:
        return None


def faces_of(cards: Sequence[K.FighterCard]) -> dict[str, dict]:
    """The faces those cards name, once each: the bar's `faces`."""
    found = {c.face: face_of(c.face) for c in cards if c.face}
    return {name: face for name, face in found.items() if face}


def look_of(c: dict, *, acting: bool = False, peace: bool = False) -> str:
    """How `c`'s face looks (portraits.LOOKS; "": calm), from their state; `acting`: it is their turn.

    Down for good, it tells who was felled by a blow (`shock`) from who slipped away (`limp`).
    """
    s = R.st(c)
    if R.dead(c) or FL.is_limp(s):
        fell = s.get("fell") or {}
        known = "share" in fell or "force" in fell
        return "shock" if known and share_of(fell) >= FL.HEAVY_FROM else "limp"
    if s.get("asleep"):
        return "limp"
    low = s["hp"] <= SPENT_HP * s["max_hp"] or s["stamina"] <= SPENT_STAMINA * s["max_stamina"]
    if low or "dazed" in s["conditions"]:
        return "spent"
    return "fierce" if acting and not peace else ""


def flinches(out: EV.Outcome, chars: Iterable[dict], turn: int) -> dict[str, str]:
    """{id: look and turn} of who a played turn hurt and left up, `chars` as they are after it: "wince:12"."""
    hurt: dict[str, list] = {}
    for e in out.of(EV.Damaged):
        if e.amount > 0 and e.cause not in SLOW_HARM:
            hurt.setdefault(e.who, []).append(e)
    found = {}
    for c in chars:
        harms = hurt.get(R.fid(c))
        if harms and not R.dead(c) and not FL.is_limp(R.st(c)):
            hard = sum(e.amount for e in harms) >= SCREAM_FROM * R.st(c)["max_hp"]
            found[R.fid(c)] = f"{'scream' if hard or any(e.cause == FIRE for e in harms) else 'wince'}:{turn}"
    return found


def held(
    cards: Sequence[K.FighterCard],
    was: Mapping[str, str],
    anim: Sequence[Frame],
    frame: Frame | None,
    target: str | None,
) -> tuple[K.FighterCard, ...]:
    """The cards at a `frame` of a turn's animation: no face shows a blow before it lands.

    Each has the look it `was` and no flinch until a frame up to this one has flashed it (fighter_flash(): the
    `target`'s alone does); the others until the animation is over.
    """
    upto = next((i for i, f in enumerate(anim) if f is frame), -1)
    lit = {i for f in anim[: upto + 1] for i in fighter_flash(f, target)}
    return tuple(c if c.id in lit or c.id not in was else replace(c, look=was[c.id], flinch="") for c in cards)


def looks(cards: Iterable[K.FighterCard]) -> dict[str, str]:
    """{id: look} of the cards with a face: what held() gives back."""
    return {c.id: c.look for c in cards if c.face}


def face_fields(c: dict, look: str = "", flinch: str = "") -> dict:
    """What `c`'s card says of their face (fighter-faces): `face`, its `look` and its `flinch`.

    With the gore flag on `wounds` and `blood` too.
    """
    name = c.get("portrait") or ""
    if not face_of(name):
        return {}
    s = R.st(c)
    wounds = SOIL.shares(wounds_of(s), s.get("max_hp")) if SET.gore() else {}
    return {"face": name, "look": look, "flinch": flinch} | (
        {"wounds": wounds, "blood": "".join(stain_look(c))} if wounds else {}
    )


def roster_cards(
    chars: Sequence[dict],
    order: Sequence[str],
    actor: dict | None,
    *,
    sides: dict | None,
    colors: dict,
    palette: tuple,
    grid: dict,
    mode: str = "initiative",
    target: str | None = None,
    auto: Collection[str] = (),
    flash: dict | None = None,
    peace: bool = False,
    flinch: Mapping[str, str] | None = None,
) -> tuple[K.FighterCard, ...]:
    """The fighters' bar: a card per fighter of `order` (ids, the turn order), the dead last.

    A pure function of the fight (the replay viewer's too): the side colours are given out into `colors` from
    `palette`, `auto` are the AI-played, a big fight is in the order `mode` picks (status_order()), `flash` lights a
    card as the map lights its fighter's cell, `peace`: nobody fights here, `flinch`: the last turn's flinches().
    """
    by_id = {R.fid(c): c for c in chars}
    rows = [by_id[n] for n in order if n in by_id]
    rows = status_order(rows, actor, mode if len(rows) > BIG_FIGHT else "initiative", sides)
    names = [c["name"] for c in chars]
    mine, aimed = ROSTER_BG
    out = []
    for c in rows:
        fid, b = R.fid(c), R.band(c)
        mark = "actor" if c is actor else "target" if fid == target else ""
        bg = mine if mark == "actor" else aimed if mark == "target" else ""
        if flash and (lit := flash.get(fid)) is not None:
            bg = fade_over(*lit, bg or ROSTER_BASE) if isinstance(lit, tuple) else lit
        items = condition_items(c, chars)
        icons = [(icon, n) for icon, n, _ in items if icon]
        if b["dead"]:
            icons = [("dead", 1)]
        what = kind_items(c, sides, grid)
        share = max(0.0, min(1.0, b["hp"] / b["max_hp"])) if b["max_hp"] else 0.0
        out.append(
            K.FighterCard(
                id=fid,
                label=label_of(c["name"], names),
                name=c["name"],
                color=side_color(c, sides, colors, palette),
                hp=b["hp"],
                max_hp=b["max_hp"],
                hp_color=HP_COLORS[min(len(HP_COLORS) - 1, int(share * len(HP_COLORS)))],
                stamina=b["stamina"],
                max_stamina=b["max_stamina"],
                mark=mark,
                state="dead" if b["dead"] else "" if standing(c) else "down",
                auto=fid in auto,
                icons=tuple(icons),
                details=(
                    *((("", " · ".join(what)),) if what else ()),
                    *((("dead", "dead"),) if b["dead"] else ()),
                    *((icon, words) for icon, _, words in items),
                ),
                background=bg,
                **face_fields(c, look_of(c, acting=c is actor, peace=peace), (flinch or {}).get(fid, "")),
            )
        )
    return tuple(out)


def fade_over(colour: str, share: float, under: str) -> str:
    """`colour` laid at `share` over `under` (a fading flash on a row's background)."""
    top, back = Color.parse(colour).get_truecolor(), Color.parse(under).get_truecolor()
    r, g, b = (round(u + (t - u) * share) for t, u in zip(top, back, strict=True))
    return f"#{r:02x}{g:02x}{b:02x}"


class RosterPanel:
    """The fighters' bar's logic (#side, its cards #status): built by roster_cards() from the fight; a click targets.

    A plain controller (`app.roster`); what it makes goes to the fight's parts `side` (its `border_title`) and
    `status` (its `cards`).
    """

    def __init__(self, fight: Fight) -> None:
        """The roster of `fight` (the fight holds the order, the selection and the roster's mode)."""
        self.fight = fight

    def refresh_roster(self) -> None:
        """The fighters' cards, built by roster_cards() from what the fight holds, and the bar's title.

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
        flash = f.roster_flash
        f.roster_cards = roster_cards(
            f.chars,
            f.order,
            actor,
            sides=f.sides,
            colors=f.side_colors,
            palette=palette_of(f.tileset),
            grid=f.grid,
            mode=f.status_mode,
            target=f.target_id,
            auto=f.auto,
            flash=flash,
            peace=f.sc.peace,
            flinch=f.flinches,
        )
        view = f.board.map_view()
        if f.held_looks and view is not None and view.playing:
            f.roster_cards = held(f.roster_cards, f.held_looks, view.anim, view.frame_now, f.motion_target)
        f.roster_flashed = bool(flash)
        if (status := f.part("status")) is not None:
            status.cards = f.roster_cards
            status.faces = faces_of(f.roster_cards)

    def roster_click(self, fid: str) -> None:
        """A click on fighter `fid`'s card: an opponent becomes the target."""
        if not self.fight.over and fid in [R.fid(c) for c in self.fight.opponents()]:
            self.fight.actions.set_target(fid)

    def next_status_order(self) -> None:
        """The roster's next order for a big fight (STATUS_ORDERS), said when the fight isn't big yet."""
        f = self.fight
        f.status_mode = STATUS_ORDERS[(STATUS_ORDERS.index(f.status_mode) + 1) % len(STATUS_ORDERS)]
        if len(f.order) <= BIG_FIGHT:
            f.notify(f"Fighters ordered by {f.status_mode} once more than {BIG_FIGHT} are in the fight")
        f.refresh_status()
