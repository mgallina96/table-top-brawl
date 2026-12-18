"""The narrator's words: the summary, the beat and the narration line of a turn, the map in words.

Moved out of resolve.py (v2-typed-events): the rules produce the outcome, this module says it. Imports the rules
(`from fights.engine import resolve as R`); the rules never import it, except the command line's printing.
"""

from __future__ import annotations

import dataclasses
import re
from typing import TYPE_CHECKING, NamedTuple

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.vocab import DAMAGE_WORDS, severity

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from fights.engine.events import Event, Outcome


class Namer:
    """Says feature names within one text.

    Says feature names within one text: as written, except a name starting with "a "/"an " said again, which
    becomes "the <rest>"; with `instances`, the same name of another instance becomes "another <rest>".
    """

    def __init__(self, *, instances: bool = False) -> None:
        """Set up the namer (`instances`: tell instances of the same name apart)."""
        self.said: dict = {}  # name -> anchors said
        self.instances = instances

    def __call__(self, name: str, at: Sequence[int] | None = None) -> str:
        """The words for the feature `name` (anchored at `at`) in this text."""
        art, _, rest = name.partition(" ")
        seen = self.said.setdefault(name, [])
        key = tuple(at) if at is not None else None
        out = name
        if art.lower() in ("a", "an") and rest and seen:
            out = f"another {rest}" if self.instances and key not in seen else f"the {rest}"
        if key not in seen:
            seen.append(key)
        return out


def where(p: dict, say: Callable[..., str] | None = None) -> str:
    """A place record (place_of()) in words.

    A place record (place_of()) in words: "by X", "near X", "in the middle of the room", "across the room from
    X", "in the open", then " on <level>" when it has one. `say` words the feature's name (a Namer).
    """
    rel = p["rel"]
    on = f" on {p['level']}" if p.get("level") else ""  # a map with levels: which one
    if rel == "middle":
        return "in the middle of the room" + on
    if rel == "open" or not p.get("name"):
        return "in the open" + on
    name = say(p["name"], p.get("at")) if say else p["name"]
    return {"by": "by", "near": "near", "across": "across the room from"}[rel] + " " + name + on


MOVED_FIGHTERS = ("toward", "away", "dragging", "ally")  # the fighter fields of a `moved` record (ids)
PROSE_SMALL = 6  # the positions line lists fighters one by one up to this many, then groups them by place (ai.SMALL)


def move_sentence(mv: dict, a: str, target: str | None, say: Callable[..., str]) -> str:
    """`moved` in words (summary()'s move slot, `target` the action's): one clause, no cells."""
    how = mv.get("how")
    p = mv.get("place") or {}
    if how == "drag" or (how is None and mv.get("dragging")):
        return _drag_sentence(mv, a, p, say)
    if how is None:  # a record from before the words (no `how`)
        return (
            f"{a} closes in on {mv['toward']}"
            if mv.get("toward")
            else f"{a} backs away from {mv['away']}"
            if mv.get("away")
            else f"{a} moves"
        )
    if how == "stairs":  # up or down to another level
        return f"{a} goes {'up' if mv.get('up') else 'down'} {say(mv['feature'])} to {mv['level']}"
    target = target or mv.get("toward") or mv.get("away")
    if (text := _chase_sentence(how, mv, a, target, say)) is not None:
        return text
    if (text := _shift_sentence(how, mv, a, target, say)) is not None:
        return text
    return _place_sentence(a, p, say)


def _drag_sentence(mv: dict, a: str, p: dict, say: Callable[..., str]) -> str:
    """move_sentence() for a drag."""
    if mv.get("feature"):
        return f"{a} hauls {mv['dragging']} toward {say(mv['feature'], p.get('at'))}"
    return f"{a} drags {mv['dragging']} along"


def _chase_sentence(how: str, mv: dict, a: str, target: str | None, say: Callable[..., str]) -> str | None:
    """move_sentence(): an exit, a charge, a flank, a cut-off, a close-in."""
    if how == "exit":
        return f"{a} makes for {say(mv['feature'])}"
    if how == "charge":
        return f"{a} charges at {target}"
    if how == "flank":
        return f"{a} comes at {target} from the other side, opposite {mv['ally']}"
    if how == "cut_off":
        return f"{a} cuts {target} off from {say(mv['feature'])}"
    if how == "close":
        return f"{a} closes in on {target}"
    return None


def _shift_sentence(how: str, mv: dict, a: str, target: str | None, say: Callable[..., str]) -> str | None:
    """move_sentence(): a circle, a go for an object, a climb, a back-off."""
    if how == "circle":
        return f"{a} circles around {target}"
    if how == "object":
        return f"{a} goes for the {mv['object']}"
    if how == "climb":
        return f"{a} climbs over {say(mv['feature'])}"
    if how == "back_off":
        if mv.get("feature"):
            return f"{a} backs off toward {say(mv['feature'])}"
        return f"{a} backs away from {target}"
    return None


def _place_sentence(a: str, p: dict, say: Callable[..., str]) -> str:
    """move_sentence() for any other move: where it ended."""
    on = f" on {p['level']}" if p.get("level") else ""  # a map with levels: which one
    if p.get("rel") in ("by", "near"):
        return f"{a} moves over {p['rel']} {say(p['name'], p.get('at'))}{on}"
    if p.get("rel") == "middle":
        return f"{a} moves into the middle of the room{on}"
    return f"{a} moves{on}"


def names_list(names: Iterable[str]) -> str:
    """Names as "A", "A and B", "A, B and C"."""
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def positions_prose(chars: Iterable[dict], grid: dict | None = None, actor: dict | str | None = None) -> str:
    """Where everyone is, in one line for the narrator.

    Where everyone is, in one line for the narrator: with `actor` (a sheet, a name or an id) the living placed fighters
    within THROW_RANGE of them (the AI's horizon), them included; without one, or when they have no cell, every
    living placed fighter. Up to PROSE_SMALL: one clause each ("Marco is by the loading door, close to Dario");
    beyond: grouped by place ("By the loading door: Marco (locked up with Dario) and Lucia; near a pillar: Ana").
    "" when nobody is on the map.
    """
    grid = grid or R.default_grid()
    chars = list(chars)
    if isinstance(actor, str):
        actor = next((c for c in chars if actor in (c["name"], R.fid(c))), None)
    alive = [c for c in chars if not R.dead(c) and R.position(c) is not None]
    ac = R.position(actor)
    listed = [c for c in alive if R.shot_dist(R.position(c), ac, grid) <= R.THROW_RANGE] if ac is not None else alive
    if not listed:
        return ""
    names = {R.fid(c): c["name"] for c in listed}
    say = Namer(instances=True)

    def rels(c: dict, *, close: bool) -> list:
        s = R.st(c)
        out = []
        if s["hp"] <= 0:
            out.append("down")
        elif R.has(c, "unconscious"):
            out.append("out cold")
        pin = R.pinned_by(c)
        locked = [
            o["name"] for o in listed if o is not c and R.fid(o) != pin and R.band_between(c, o, grid) == "clinch"
        ]
        if locked:
            out.append("locked up with " + names_list(locked))
        if pin and pin in names:
            out.append(f"pinned under {names[pin]}")
        if close:
            near_ = [
                o["name"] for o in listed if o is not c and R.band_between(c, o, grid) == "striking" and R.fid(o) != pin
            ]
            if near_:
                out.append("close to " + names_list(near_))
        return out

    if len(listed) <= PROSE_SMALL:
        text = "; ".join(
            f"{c['name']} is {where(R.place_of(R.position(c), grid), say)}"
            + "".join(f", {r}" for r in rels(c, close=True))
            for c in listed
        )
    else:
        groups: dict = {}
        for c in listed:
            p = R.place_of(R.position(c), grid)
            groups.setdefault((p["rel"], p["name"], tuple(p["at"] or ())), (p, []))[1].append(c)
        parts = []
        for p, members in groups.values():
            who = [c["name"] + (f" ({', '.join(r)})" if (r := rels(c, close=False)) else "") for c in members]
            parts.append(f"{where(p, say)}: {names_list(who)}")
        text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."


FLAG_TEXT = {  # "<name>:<tag>" flags -> plain words ({n} = the name)
    "down": "{n} goes down",
    "dead": "{n} is dead",
    "back_up": "{n} is back on their feet, weakened",
    "wants_to_yield": "{n} loses their nerve and wants out",
    "unconscious": "{n} passes out",
    "woke_up": "{n} comes to, groggy",
    "released": "{n} is pulled free of the hold",
    "submission_locked": "{n} is locked in a hold they can't escape",
    "shook_off": "{n} shakes off the compulsion",
    "steadied": "{n} steadies themselves and stays in the fight",
    "fled": "{n} gets away and leaves the fight",
    "driven_back": "{n} is driven back against the wall",
    "caught_fire": "{n} catches fire",
    "doused": "{n} is doused and the flames go out",
    "dried": "{n} is dried off by the fire",
}
REMOVED_TEXT = {
    "prone": "{n} is back on their feet",
    "pinned": "{n} is free of the pin",
    "burning": "{n} is no longer on fire",
    "wet": "{n} is no longer soaked",
    **{f"{R.RESIST_PREFIX}{kind}": "{n} is no longer warded against the " + w for kind, w in DAMAGE_WORDS.items()},
}
# the end-of-turn damage of a STACKING condition: (the flag, the notice); {n} the name, {a} the HP (flags only)
TICK_WORDS = {
    "bleeding": ("{n} loses {a} HP to bleeding", "{n} keeps bleeding"),
    "burning": ("{n} loses {a} HP to the flames", "{n} keeps burning"),
    "poisoned": ("{n} loses {a} HP to poison", "{n} suffers from the poison"),
    "hold": ("{n} takes {a} damage from the hold", "{n} is hurt by the hold"),
    "use": ("{n} loses {a} HP to it", "{n} is hurt by it"),
}


# what still matters about someone who just went down (still held, can bleed or burn out)
DOWN_KEEPS = {"pinned", "bleeding", "burning", "poisoned"}


def still_matters(cond: str, hp_band: str | None) -> bool:
    """Whether the narrator should hear that someone got `cond`, given how they ended the turn.

    Whether the narrator should hear that someone got `cond`, given how they ended the turn: nothing about the
    dead, and only DOWN_KEEPS about someone down ("goes down" already says they're on the ground).
    """
    if hp_band == "dead":
        return False
    return hp_band != "down" or cond in DOWN_KEEPS


def terrain_sentences(e: dict, say: Callable[..., str], during: str | None = None) -> list:
    """The cell effects that applied this turn whose `during` is `during`, in words.

    The cell effects that applied this turn (ev["terrain"]) whose `during` is `during` (None: the end-of-turn
    ones, and records from before `during`): the effect's text, else its conditions as for a hit and "is hurt by
    <feature>" for damage. An avoided one (check met) says nothing, unless it was a trap going off (`sprung`):
    "<name> sets off <feature>" first, and "... but <avoid_text>" (else "but gets clear") when the check was met.
    """
    out = []
    for r in e.get("terrain", []):
        if r.get("during") != during:
            continue
        if r["feature"] in R.SPILL_KINDS:
            out += [s for s in _spill_sentences(r) if s not in out]  # crossing a puddle: once, not cell by cell
            continue
        avoided = bool(r["check"] and r["check"]["ok"])
        if r.get("sprung"):
            off = f"{r['name']} sets off {say(r['feature'])}"
            out.append(f"{off} but {r.get('avoid_text') or 'gets clear'}" if avoided else off)
        if avoided:
            continue
        if r.get("text"):
            out.append(f"{r['name']} {r['text']}")
        else:
            out += [f"{r['name']} {R.BEAT_COND[c]}" for c in r["conditions"]]
            if r["damage"]:
                out.append(f"{r['name']} is hurt by {say(r['feature'])}: {r.get('severity', 'a glancing blow')}")
        out += _push_sentences(r, say)
    return out


def _spill_sentences(r: dict) -> list:
    """terrain_sentences() of a spill's check (spills): through it, in it, or a way picked through it."""
    n, what = r["name"], f"the {r['feature']}"
    if r["check"] and r["check"]["ok"]:
        return [f"{n} picks a way {'out of' if r['when'] == 'start' else 'through'} {what}"]
    if not r["damage"]:
        return [f"{n} {'stands in' if r['when'] == 'start' else 'splashes through'} {what} unharmed"]
    if r["when"] == "start":
        return [f"{n} burns in {what} under them"]
    if r["when"] == "shoved":
        return [f"{n} lands in {what}, and it eats at them"]
    return [f"{n} splashes through {what}, and it eats at them"]


PUSH_WORDS = {
    "n": "north",
    "ne": "north-east",
    "e": "east",
    "se": "south-east",
    "s": "south",
    "sw": "south-west",
    "w": "west",
    "nw": "north-west",
}  # a cell effect's push direction, as the narrator says it


def _push_sentences(r: dict, say: Callable[..., str]) -> list:
    """terrain_sentences(): a cell effect's push (thrown which way, or nowhere to go) and the fall it ended in."""
    p = r.get("push")
    if not p:
        return []
    if not p["cells"]:
        return [f"{r['name']} is jolted by {say(r['feature'])} but has nowhere to go"]
    out = [f"{r['name']} is thrown {PUSH_WORDS[p['dir']]}" + (" over the edge" if p["fell"] else "")]
    if f := p.get("fall"):
        out.append(_fall_sentence(f, say))
    return out


def miss_word(e: dict) -> str:
    """How a miss is said: "misses" for an action meant to land on the target (it never touches), else "fails"."""
    return "misses" if e.get("aimed") else "fails"


def _aimed_at(e: dict, t: str, prep: str) -> str:
    """_summary_head()'s defender: "against B", across levels "down from the mezzanine at B" / "up at B on it".

    Between the two ends of a stair: "against B on the stairs".
    """
    hg, lvl = e.get("high_ground"), e.get("high_ground_level")
    if hg == "above":
        return f" down from {lvl} at {t}"
    if hg == "below":
        return f" up at {t} on {lvl}"
    if stairs := e.get("on_stairs"):
        return f" {prep} {t} on {stairs}"
    return f" {prep} {t}"


def _summary_head(e: dict, a: str, t: str | None, res: str) -> str:
    """summary(): the action said, with its object, its defender, the flanker and how it went."""
    what = (
        e["action_name"]
        + (f" ({desc})" if (desc := e.get("narration") or e.get("description")) else "")  # the name alone may not say
        + (f" with the {e['object']}" if e.get("object") else "")
        + (f" aimed at {e['spot']}" if e.get("spot") else "")
    )
    prep = {"movement": "facing", "recovery": "on"}.get(e.get("category"), "against")
    head = f"{a}: {what}" + (_aimed_at(e, t, prep) if t else "")
    if t and e.get("flanked_by"):
        head += f", with {e['flanked_by']} at {t}'s back"
    landed = (e.get("narration_crit") if res == "crit" else None) or (
        e.get("narration_hit") if res in ("hit", "crit") else None
    )  # the author's words for the landing
    perfect = res == "crit" and not e.get("narration_crit")  # a crit the author's words don't already say
    if res == "miss":
        head += f", but it {miss_word(e)}"
    elif e.get("damage") and e.get("target_state"):
        head += (
            f": {severity(e['damage'], e['target_state']['max_hp'])}"
            + (", perfectly placed" if perfect else "")
            + (f", {landed}" if landed else "")
        )
    elif landed:
        head += (": it works perfectly, " if perfect else ": ") + landed
    elif res == "crit":
        head += ": it works perfectly"
    elif res == "hit":
        head += ": it works"
    return head


def _condition_effects(e: dict, a: str, t: str | None, t_band: str | None, a_band: str | None) -> list:
    """summary(): the conditions the turn gave and took away, as still matter."""
    effects = [
        f"{t} {R.BEAT_COND[c]}"
        for c in e.get("target_conditions", [])
        if still_matters(c, t_band) and not (c == "cornered" and e.get("against"))
    ]  # the push sentence says where
    heap = bool(((e.get("jump") or {}).get("fall") or {}).get("prone"))  # "landing in a heap" says it
    effects += [
        f"{a} {R.BEAT_COND[c]}"
        for c in e.get("actor_conditions", [])
        if still_matters(c, a_band) and not (heap and c == "prone")
    ]
    for who, key, band_ in ((a, "removed_self_conditions", a_band), (t, "removed_target_conditions", t_band)):
        for c in e.get(key, []):
            if band_ != "dead":
                effects.append(REMOVED_TEXT.get(c, "{n} is no longer " + c.replace("_", " ")).format(n=who))
    return effects


def _scene_effects(e: dict, a: str, t: str | None, say: Callable[..., str], res: str, *, t_band: str | None) -> list:
    """summary(): the push, the cover, the landing, the heal, the breath caught."""
    effects = []
    if t and t_band != "dead" and (e.get("pushed") or e.get("against")):
        effects.append(f"{a} drives {t} back" + (f" against {say(e['against'])}" if e.get("against") else ""))
    if t and (cv := e.get("cover")) and res in ("miss", "hit", "crit"):  # the cover it met, in words
        effects.append(
            f"{t} ducks behind {say(cv['name'], cv.get('cell'))}"
            + (", and it takes the blow" if res == "miss" else ", not quite far enough")
        )
    if t and t_band != "dead" and e.get("landed_place"):
        effects.append(f"{t} lands {where(e['landed_place'], say)}")
    effects += _ground_effects(e, t, say, res, t_band=t_band)
    if e.get("healed"):
        effects.append(f"{t} gets some help and recovers a little")
    if e.get("healed_self"):
        effects.append(f"{a} recovers a little")
    if e.get("stamina_gained"):
        effects.append(f"{a} catches their breath")
    if j := e.get("jump"):
        effects += _jump_sentences(j, a, t, say)
    return effects + _object_effects(e, a)


def _jump_sentences(j: dict, a: str, t: str | None, say: Callable[..., str]) -> list:
    """summary(): the leap (clean, short, off the mark, or a drop) and, for a self action, the fall it ended in."""
    if j.get("drop"):
        out = [f"{a} jumps down off the edge"]
    elif j["short"]:
        out = [f"{a} leaps for the far side and comes up short"]
    elif j["scattered"]:
        out = [f"{a} leaps and lands off balance beside the spot"]
    else:
        out = [f"{a} leaps clear and lands where they meant to"]
    if not t and (f := j.get("fall")):  # _ground_effects() tells a fall only with a defender
        out.append(_fall_sentence(f, say))
    return out


def _fall_sentence(f: dict, say: Callable[..., str]) -> str:
    """A fall in words: who, from what, down to where (no number)."""
    return (
        f"{f['name']} goes over {say(f['edge'])} and crashes down"
        + (f" onto {say(f['onto'])}" if f.get("onto") else "")
        + f" to {f['level']}"
        + (", landing in a heap" if f["prone"] else ", landing on their feet")
    )


def _object_effects(e: dict, a: str) -> list:
    """summary(): money picked up or pocketed, a lock tried, what was taken from a container or put in it."""
    out = []
    if (p := e.get("picked_up")) and p["money"]:
        out.append(f"{a} picks up {stack_words(p)}")
    out += [f"{a} pockets {stack_words(s)}" for s in e.get("stowed", []) if s.get("money") and s["source"] == "ground"]
    if u := e.get("unlocked"):
        out.append(f"{a} gets the {u['container']} open")
    if h := e.get("lock_held"):
        out.append(f"the {h['container']}'s lock holds against {a}")
    if lt := e.get("looted"):
        out.append(f"{a} takes {stack_words(lt)} from the {lt['container']}")
    if p := e.get("put_in"):
        out.append(f"{a} puts {stack_words(p)} in the {p['container']}")
    return out


def stack_words(r: dict) -> str:
    """An object of a record as the summary says it, no digits: money in words ("some dollars"), else "the <item>"."""
    return R.money_words(r.get("count", 1)) if r.get("money") else f"the {r['item']}"


def stack_label(item: str, count: int, *, money: bool) -> str:
    """An object as the beat says it: "40 dollars", "20 bolts", "the bat"."""
    if money:
        return R.money_label(count)
    return f"{count} {item}" if count != 1 else f"the {item}"


def _ground_effects(e: dict, t: str | None, say: Callable[..., str], res: str, *, t_band: str | None) -> list:
    """summary(): the slide, the soft ground and the dark, in words (names only)."""
    if not t:
        return []
    out = []
    if t_band != "dead" and e.get("slid_on"):
        out.append(f"{t} skids across {say(e['slid_on'])}")
    if e.get("cushioned"):
        out.append(f"{say(e['cushioned'])} takes the sting out of it for {t}")
    if e.get("dark") and res == "miss":
        out.append(f"{t} is hard to make out in the dark")
    if (f := e.get("fell")) and not f.get("trap"):  # over the edge: who, from what, down to where (no number)
        out.append(_fall_sentence(f, say))
    return out


def _action_sentences(e: dict, a: str, t: str | None, say: Callable[..., str]) -> list:
    """summary(): the action taken, then what it did (a self action is said by its effects alone)."""
    res = e["result"]
    head = _summary_head(e, a, t, res)
    t_band = (e.get("target_state") or {}).get("hp_band")
    a_band = (e.get("actor_state") or {}).get("hp_band")
    effects = _condition_effects(e, a, t, t_band, a_band)
    effects += _scene_effects(e, a, t, say, res, t_band=t_band)
    out = []
    if t or res != "auto" or not effects:  # a self action is said by its effects ("A covers up")
        out.append(head)
    out += effects
    return out


def _closing_sentences(e: dict, a: str, t: str | None) -> list:
    """summary(): how the defender looks, the actor's exhaustion, and where a grapple or a move left them."""
    out = []
    ts = e.get("target_state")
    if t and ts and ts["hp_band"] not in ("fresh", "down", "dead"):
        out.append(f"{t} looks {ts['hp_band']}")
    as_ = e.get("actor_state")
    if as_ and as_["stamina_band"] == "exhausted" and as_["hp_band"] not in ("down", "dead"):
        out.append(f"{a} is exhausted")
    dead_now = "dead" in (ts or {}).get("hp_band", "") or "dead" in (as_ or {}).get("hp_band", "")
    if t and ts and e.get("category") in ("grapple", "movement") and not dead_now:  # the dead are let go
        out.append(
            {
                "apart": "they are apart",
                "striking": "they are within arm's reach",
                "clinch": "they are locked together",
            }[ts["range"].get(a, "apart")]
        )
    return out


def said(e: dict) -> dict:
    """The record `e` as summary() and beat() read it: its fighter fields by name (`e["names"]`).

    An id `names` doesn't map (a record built by hand, one from before ids) is said as it is.
    """
    names = e.get("names") or {}
    if not names:
        return e

    def n(i: object) -> object:
        return names.get(i, i) if isinstance(i, str) else i

    out = {**e, "actor": n(e.get("actor")), "target": n(e.get("target"))}
    if e.get("flanked_by"):
        out["flanked_by"] = n(e["flanked_by"])
    for key in ("moved", "moved_after"):
        if mv := e.get(key):
            out[key] = {**mv, **{k: n(mv[k]) for k in MOVED_FIGHTERS if mv.get(k)}}
    if cp := e.get("compelled"):
        out["compelled"] = {**cp, "target": n(cp.get("target"))}
    if hits := e.get("hits"):
        out["hits"] = [said({**h, "names": names}) for h in hits]
    if ar := e.get("area"):
        out["area"] = {**ar, "caught": [{**r, "name": n(r["id"])} for r in ar["caught"]]}
    for key in ("actor_state", "target_state"):
        if s := e.get(key):
            out[key] = {**s, "range": {n(k): v for k, v in (s.get("range") or {}).items()}}
            if s.get("pinned_by"):
                out[key]["pinned_by"] = n(s["pinned_by"])
    return out


def summary(out: Outcome) -> str:
    """The whole turn in a few plain sentences for the narrator.

    The whole turn in a few plain sentences for the narrator: who did what to whom, whether it worked, how hard
    it landed, what changed. No rolls, stats or HP numbers.
    """
    return _sentences_text(_summary_sentences(out, acted=True))


WAIT = "wait"  # the common "do nothing" action: narration_line() leaves it out


def narration_line(out: Outcome) -> str | None:
    """The turn's narrator line for the narration log, without the part that does nothing; None when nothing is left.

    A `wait` ("do nothing") or a skipped turn that just "does nothing" loses that sentence (and the closing ones about
    the action): a move made before it, terrain, bleeding, a hold's effects stay. Any other turn is its summary().
    """
    skipped = out.first(EV.Skipped)
    idle = out.action == WAIT or (skipped is not None and skipped.why == "does nothing")
    sentences = _summary_sentences(out, acted=not idle)
    return _sentences_text(sentences) if sentences else None


def _sentences_text(out: list[str]) -> str:
    """summary(): the sentences joined, each with a capital letter, the last one with its full stop."""
    return ". ".join(x[0].upper() + x[1:] for x in out) + "."


def _summary_sentences(out: Outcome, *, acted: bool) -> list[str]:
    """summary()'s sentences; without `acted`, the action's own sentences and the closing ones are left out."""
    e = said(_core(out))
    a, t = e["actor"], e.get("target")
    lines = []
    say = Namer()  # feature names: "a pillar", then "the pillar"
    lines += terrain_sentences(e, say, "start")  # a spill under them as the turn began (spills)
    if mv := e.get("moved"):  # the move before the action comes first, in words: no cells
        lines.append(move_sentence(mv, a, t, say))
    lines += terrain_sentences(e, say, "move")  # what the way did to them, as it happened
    if acted:
        lines += _turn_sentences(e, a, t, say)
    lines += terrain_sentences(e, say, "action")  # a slip-away's, a disengage's or a drag's cells
    if mv := e.get("moved_after"):  # the move after the action, told like the one before
        lines.append("Then " + move_sentence(mv, a, t, say))
    lines += terrain_sentences(e, say, "then")
    lines += terrain_sentences(e, say)  # the end of the turn: shoved, stay
    for event in out.events:  # the notices: what the events that were flags say, in the order they happened
        if isinstance(event, EV.LastAct):  # a death action: its own lines, where it happened (death-actions)
            lines += _last_act_sentences(event, out)
            continue
        notice = TELL[type(event)].notice
        if notice and (text := notice(event, out)) and text not in lines:
            lines.append(text)
    if acted:
        lines += _closing_sentences(e, a, t)
    return lines


def _turn_sentences(e: dict, a: str, t: str | None, say: Callable[..., str]) -> list[str]:
    """summary(): the skip, the interrupted action, or the action taken and what it did."""
    if e.get("skipped"):
        return [f"{a} {e.get('why', 'does nothing')}"]  # no "turn": the narrator doesn't know the game has them
    if e.get("result") == "interrupted":
        return [f"The {e['action_name']} never comes"]  # stopped on the way: the action was never taken
    if e.get("hits"):
        return _hits_sentences(e, a, say)
    if e.get("area"):
        return _area_sentences(e, a)
    return _action_sentences(e, a, t, say)


NUMBER_WORDS = ("none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")  # hits landed, pieces
LOST_WORDS = {
    "dead": "{t} is already gone",
    "fled": "{t} is already gone",
    "out_of_reach": "{t} is out of reach",
}  # why a lost blow found nobody (HitLost.reason), after "the next blow finds nobody"


def _hit_landed(h: dict) -> bool:
    """A hit (or shell) of an action of several hits that landed."""
    return not h.get("lost") and h["result"] != "miss"


def hits_count_words(hits: Sequence[dict]) -> str:
    """How many of the hits landed, in words: "lands both", "lands two of three", "misses every blow"."""
    n, landed = len(hits), sum(1 for h in hits if _hit_landed(h))
    if not landed:
        return "misses every blow"
    if landed == n:
        return "lands both" if n == 2 else f"lands all {NUMBER_WORDS[n]}"  # noqa: PLR2004  two is "both"
    return f"lands {NUMBER_WORDS[landed]} of {NUMBER_WORDS[n]}"


def _lost_sentence(h: dict, what: str) -> str:
    """A lost hit in words: "the next blow finds nobody, B is out of reach"."""
    line = f"the next {what} finds nobody"
    if h.get("target") and (why := LOST_WORDS.get(h["lost"])):
        line += ", " + why.format(t=h["target"])
    return line


def _hits_sentences(e: dict, a: str, say: Callable[..., str]) -> list:
    """summary() of an action of several hits: what it was, a sentence for each hit in order, how many landed."""
    what = e["action_name"] + (f" ({desc})" if (desc := e.get("narration") or e.get("description")) else "")
    out = [f"{a}: {what}"]
    blow = "shell" if e["hits"][0].get("area") or e["hits"][0].get("target") is None else "blow"
    last = None
    for i, h in enumerate(e["hits"]):
        if h.get("lost"):
            out.append(_lost_sentence(h, blow))
            continue
        if h.get("area"):
            out.append(("then " if i else "") + _area_line(h, a))
            for r in _area_split(h)[0]:
                if r["damage"]:
                    out.append(f"{r['name']} takes {severity(r['damage'], r['max_hp'] or 1)}")
                out += [f"{r['name']} {R.BEAT_COND[c]}" for c in r["conditions"] if c in R.BEAT_COND]
            continue
        t, res = h.get("target"), h["result"]
        head = _summary_head({**h, "spot": None} if i else h, a, t, res)  # where they aim is said once, for them all
        tail = head[len(f"{a}: {what}" + (f" with the {h['object']}" if h.get("object") else "")) :]
        if i == 0:
            out[0] = head
        else:
            out.append(("and again" if t == last else "then") + tail)
        last = t
        out += _condition_effects(h, a, t, None, None)
        out += _scene_effects(h, a, t, say, res, t_band=None)
    out.append(f"{a} {hits_count_words(e['hits'])}")
    return out


def _beat_hits(e: dict, a: str) -> list:
    """beat() of an action of several hits: what was tried, then each hit (or shell) with its effects, in order."""
    parts = [f"{a} tries: {e['action_name']}" + (f" ({e['object']})" if e.get("object") else "")]
    for h in e["hits"]:
        tag = f"{'shell' if h.get('target') is None else 'blow'} {h['hit']}/{h['of']}"
        if h.get("lost"):
            parts.append(f"{tag}: " + _lost_sentence(h, "blow" if h.get("target") else "shell")[len("the next ") :])
            continue
        if h.get("area"):
            parts.append(f"{tag}: " + "; ".join(_beat_area(h, a)))
            continue
        t = h.get("target")
        word = {"miss": f"it {miss_word(h)}", "crit": "it lands perfectly", "hit": "it works"}.get(h["result"], "done")
        parts.append(f"{tag} on {t}: {word}")
        parts += _beat_effects(h, a, t)
    return parts


def _area_split(e: dict) -> tuple[list[dict], list[dict]]:
    """An area's caught as (the ones hit, the ones who got clear), in catch order."""
    rows = e["area"]["caught"]
    return [r for r in rows if r["result"] != "miss"], [r for r in rows if r["result"] == "miss"]


def _area_line(e: dict, a: str) -> str:
    """An area in one line: "Aida's sweep catches Bruno and Zoie; Marco gets clear", or "... hits nobody".

    An aimed area that came down off the mark says so: "Aida's mortar lands wide and hits nobody".
    """
    hit, clear = _area_split(e)
    name = e["action_name"]
    area = e["area"]
    wide = " lands wide and" if area.get("landed") is not None and area["landed"] != area.get("aim") else ""
    if not hit:
        return f"{a}'s {name}{wide} hits nobody" + (", and the floor hisses with it" if area.get("spill") else "")
    line = f"{a}'s {name}{wide} catches {names_list(r['name'] for r in hit)}"
    if clear:
        line += f"; {names_list(r['name'] for r in clear)} {'gets' if len(clear) == 1 else 'get'} clear"
    if burst := e["area"].get("burst"):
        line += f", and the {burst} bursts"
    if e["area"].get("spill"):
        line += ", and the floor hisses with it"
    return line


def _area_sentences(e: dict, a: str) -> list:
    """summary() of an area action: what it was, whom it caught and who got clear, then each one hit (no digits)."""
    what = e["action_name"] + (f" ({desc})" if (desc := e.get("narration") or e.get("description")) else "")
    out = [f"{a}: {what}", _area_line(e, a)]
    for r in _area_split(e)[0]:
        if r["damage"]:
            out.append(f"{r['name']} takes {severity(r['damage'], r['max_hp'] or 1)}")
        out += [f"{r['name']} {R.BEAT_COND[c]}" for c in r["conditions"] if c in R.BEAT_COND]
    return out


def _beat_area(e: dict, a: str) -> list:
    """beat() of an area action: the area's line, an aimed one's precision, each one hit's damage and conditions.

    The ones hit in catch order.
    """
    parts = [_area_line(e, a)]
    if p := e["area"].get("precision"):
        area = e["area"]
        where = "on the mark" if area["landed"] == area["aim"] else f"lands {R.fmt_cell(area['landed'])}"
        parts.append(f"aimed {R.fmt_cell(area['aim'])}, precision {p['roll']} vs {p['need']}, {where}")
    for r in _area_split(e)[0]:
        if r["damage"]:
            parts.append(f"{r['name']} {r['damage']} damage")
        parts += [f"{r['name']} {R.BEAT_COND[c]}" for c in r["conditions"] if c in R.BEAT_COND]
    return parts


def _beat_action(e: dict, a: str, t: str | None, stop: dict | None) -> list:
    """beat(): the action tried and how it went, or the stop that kept it from being taken."""
    if e["result"] == "interrupted":
        return [f"{a} stopped on {R.fmt_cell(stop['at'])} by {stop['feature']}; {e['action_name']} not taken"]
    return [
        f"{a} tries: {e['action_name']}" + (f" ({e['object']})" if e.get("object") else "") + (f" on {t}" if t else ""),
        {"miss": f"it {miss_word(e)}", "crit": "it lands perfectly", "hit": "it works"}.get(e["result"], "done"),
    ]


def _beat_effects(e: dict, a: str, t: str | None) -> list:
    """beat(): the flank, the charge, the damage, the landing, the push, the heal, the conditions."""
    parts = []
    if e.get("flanked_by"):
        parts.append(f"{t} is caught between {a} and {e['flanked_by']}")
    if e.get("charged"):
        parts.append(f"{a} charges")
    if e.get("high_ground"):
        parts.append(f"{a} from {e['high_ground']}")
    if e.get("damage"):
        parts.append(f"{e['damage']} damage")
    if e.get("landed") and e.get("target_state"):
        parts.append(f"{t} lands on {R.fmt_cell(e['landed'])}")
    if e.get("pushed"):
        parts.append(f"{t} is pushed {e['pushed']} cell{'s' if e['pushed'] != 1 else ''}")
    if e.get("push_blocked"):
        parts.append(f"{e['push_blocked']} cell{'s' if e['push_blocked'] != 1 else ''} of the push blocked")
    if e.get("slid"):
        parts.append(f"{t} slides {len(e['slid'])} more cell{'s' if len(e['slid']) != 1 else ''}")
    if f := e.get("fell"):
        n = f["levels"]
        parts.append(
            f"{f['name']} falls {n} level{'s' if n != 1 else ''} to {R.fmt_cell(f['to'])} "
            f"({f['damage']} damage, AGI {f['check']['roll']} vs {f['check']['need']}{', prone' if f['prone'] else ''})"
        )
    if e.get("cushioned"):
        parts.append(f"cushioned by {e['cushioned']}")
    if e.get("dark"):
        parts.append(f"{t} in the dark")
    if e.get("healed"):
        parts.append(f"{t} recovers {e['healed']} HP")
    parts += [f"{t} {R.BEAT_COND[c]}" for c in e.get("target_conditions", [])]
    parts += [f"{a} {R.BEAT_COND[c]}" for c in e.get("actor_conditions", [])]
    return parts


def _beat_terrain(r: dict) -> str:
    """beat(): one cell effect, with its check."""
    chk = r["check"]
    bit = f"{r['name']} vs {r['feature']} ({r['when']}{', sprung' if r.get('sprung') else ''})"
    if chk:
        bit += f": {chk['roll']} vs {chk['need']}, " + ("avoided" if chk["ok"] else "fails")
    if not chk or not chk["ok"]:
        bit += "".join(f", {R.BEAT_COND[c]}" for c in r["conditions"])
        bit += f", {r['damage']} damage" if r["damage"] else ""
        if p := r.get("push"):
            bit += f", pushed {p['cells']} {p['dir']}" + (f" ({p['blocked']} blocked)" if p["blocked"] else "")
    return bit


# _beat_flag()'s plain flags: (suffix, what follows the name), checked in this order


def _beat_state(e: dict, a: str, t: str | None) -> list:
    """beat(): how the defender looks, and the range a grapple or a move left them at."""
    parts = []
    ts = e.get("target_state")
    if ts and ts["hp_band"] not in ("fresh", "down", "dead"):
        parts.append(f"{t} looks {ts['hp_band']}")
    if t and e["category"] in ("grapple", "movement") and ts:
        r = ts["range"].get(a, "apart")
        parts.append(
            {
                "apart": "they are apart",
                "striking": "they are within arm's reach",
                "clinch": "they are locked together",
            }[r]
        )
    return parts


def beat(out: Outcome, grid: dict | None = None) -> str:
    """The turn in one technical line (rolls, cells, damage) for the log; `grid` is the map its cells are said on."""
    token = R._SHOWN.set(grid) if grid is not None else None  # noqa: SLF001  the rules' display map
    try:
        e = said(_core(out))
        a, t = e["actor"], e.get("target")
        parts = []
        if mv := e.get("moved"):
            parts.append(f"{a} moves {R.fmt_cell(mv['from'])} -> {R.fmt_cell(mv['to'])}")
        stop = e.get("interrupted")
        if e.get("hits") and e["result"] != "interrupted":
            parts += _beat_hits(e, a)
        elif e.get("area") and e["result"] != "interrupted":
            parts += _beat_area(e, a)
        else:
            parts += _beat_action(e, a, t, stop)
            parts += _beat_effects(e, a, t)
        if mv := e.get("moved_after"):
            parts.append(f"then {a} moves {R.fmt_cell(mv['from'])} -> {R.fmt_cell(mv['to'])}")
        if stop and e["result"] != "interrupted":
            parts.append(f"stopped on {R.fmt_cell(stop['at'])} by {stop['feature']}")
        parts += [_beat_terrain(r) for r in e.get("terrain", [])]
        for event in out.events:
            if (tell := TELL[type(event)].beat) and (text := tell(event, out)) is not None:
                parts.append(text)
        if not e.get("area"):
            parts += _beat_state(e, a, t)
        if e.get("then_blocked"):
            return "; ".join(parts) + f" (no move after: {e['then_blocked']})."
        return "; ".join(parts) + "."
    finally:
        if token is not None:
            R._SHOWN.reset(token)  # noqa: SLF001


# --------------------------------------------------------------------------- what each event says


class Tell(NamedTuple):
    """What one event type says, each part optional.

    `flag`: its legacy flag string (the CLI's `flags`, the fight screen's `   ! ` lines). `notice`: its words in the
    summary (no numbers). `beat`: its words in the beat. `record`: the legacy record keys it fills (`record()`).
    """

    flag: Callable[[Event, Outcome], str | None] | None = None
    notice: Callable[[Event, Outcome], str | None] | None = None
    beat: Callable[[Event, Outcome], str | None] | None = None
    record: Callable[[Event, Outcome, dict], None] | None = None


def _n(out: Outcome, i: str | None) -> str:
    """The name of fighter `i` in this outcome (the id itself when it has none)."""
    return out.names.get(i, i) if i else ""


def _plain(text: str | None, out: Outcome) -> str | None:
    """A prose flag as a notice: itself, unless a number is left in it once the actor's and defender's names are out."""
    if text is None or re.search(r"\d", text.replace(_n(out, out.actor), "").replace(_n(out, out.target), "")):
        return None  # anything with numbers in it is engine detail
    return text


def _tagged(tag: str, beat_words: str | None = None, *, record: Callable | None = None) -> Tell:
    """A `<id>:<tag>` flag: its FLAG_TEXT notice and, with `beat_words`, its beat ("<name> <beat_words>")."""
    notice_text = FLAG_TEXT.get(tag)
    return Tell(
        flag=lambda e, _out: f"{e.who}:{tag}",
        notice=(lambda e, out: notice_text.format(n=_n(out, e.who))) if notice_text else None,
        beat=(lambda e, out: f"{_n(out, e.who)} {beat_words}") if beat_words else None,
        record=record,
    )


def _prose(flag: Callable[[Event, Outcome], str | None], *, record: Callable | None = None) -> Tell:
    """A prose flag: its words are the flag itself (in the beat as they are, in the summary if no number is in them)."""
    return Tell(flag=flag, notice=lambda e, out: _plain(flag(e, out), out), beat=flag, record=record)


def _rolled(roll: EV.RollTotal) -> list:
    """A roll's parts as the record has them: `[label, value]` lists."""
    return [list(p) for p in roll.parts]


def _cells(cells: Iterable[Iterable[int]]) -> list:
    """Cells as the record has them: lists."""
    return [list(c) for c in cells]


# the record hooks: the legacy keys an event fills


def _r_skipped(e: EV.Skipped, _out: Outcome, ev: dict) -> None:
    ev["skipped"] = True
    ev["why"] = e.why


def _r_moved(e: EV.Moved, _out: Outcome, ev: dict) -> None:
    mv: dict = {"from": list(e.frm), "to": list(e.to)}
    if e.how == "drag" or (e.how is None and e.dragging):
        mv |= {"dragging": e.dragging, "place": e.place}
        if e.how:
            mv["how"] = "drag"
        if e.feature:
            mv["feature"] = e.feature
    else:
        if e.toward:
            mv["toward"] = e.toward
        elif e.away:
            mv["away"] = e.away
        mv["place"] = e.place
        if e.how is not None:
            mv["how"] = e.how
        for key in ("feature", "ally", "object", "up", "level"):
            if getattr(e, key) is not None:
                mv[key] = getattr(e, key)
    if e.path or e.phase == "after":
        mv["path"] = _cells(e.path)
    ev["moved" if e.phase == "before" else "moved_after"] = mv


def _r_interrupted(e: EV.Interrupted, _out: Outcome, ev: dict) -> None:
    ev["interrupted"] = {"at": list(e.at), "feature": e.feature, "text": e.text, "during": e.during}


def _r_attacked(e: EV.Attacked, _out: Outcome, ev: dict) -> None:
    ev.update(
        attack_roll=e.attack.total,
        defense_roll=e.defense.total,
        attack_parts=_rolled(e.attack),
        defense_parts=_rolled(e.defense),
        margin=e.margin,
    )
    for key in ("range_mod", "high_ground", "high_ground_level", "on_stairs", "flanked_by", "escape_penalty", "cover"):
        if getattr(e, key) is not None:
            ev[key] = getattr(e, key)
    if e.dark:
        ev["dark"] = True


def _r_contested(e: EV.Contested, _out: Outcome, ev: dict) -> None:
    ev.setdefault("contests", []).append(
        {
            "vs": e.vs,
            "attack_roll": e.attack.total,
            "defense_roll": e.defense.total,
            "margin": e.margin,
            "attack_parts": _rolled(e.attack),
            "defense_parts": _rolled(e.defense),
        }
    )


def _r_condition(e: EV.ConditionApplied, out: Outcome, ev: dict) -> None:
    if e.cause == "action":
        ev["actor_conditions" if e.who == out.actor else "target_conditions"].append(e.condition)


def _r_removed(e: EV.ConditionRemoved, out: Outcome, ev: dict) -> None:
    if e.cause == "action":  # a cancel is told by its own notice
        ev.setdefault("removed_self_conditions" if e.who == out.actor else "removed_target_conditions", []).append(
            e.condition
        )


def _r_damaged(e: EV.Damaged, out: Outcome, ev: dict) -> None:
    if e.cause == "hit" and e.who == out.target:
        ev["damage"] = e.amount


def _r_checked(e: EV.Checked, _out: Outcome, ev: dict) -> None:
    key = {
        "nerve": "nerve_check",
        "pass_out": "pass_out_check",
        "yield": "yield_check",
        "resist": "resist_check",
        "steady": "resist_check",
        "spread": "spread_check",
        "use_check": "use_check",
        "mend_check": "mend_check",
        "gear_check": "gear_check",
        "lock_check": "lock_check",
    }[e.check]
    ev[key] = {"roll": e.roll.total, "needed": e.needed, "passed": e.passed, "parts": _rolled(e.roll)}
    if e.check == "steady":
        ev[key]["yield"] = True  # steadying their nerve, not resisting someone


def _r_healed(e: EV.Healed, out: Outcome, ev: dict) -> None:
    """The HP the defender got back (`healed`, every heal of the turn added up), or the actor's own (`healed_self`)."""
    key = "healed_self" if e.who == out.actor and e.who != out.target else "healed"
    ev[key] = ev.get(key, 0) + e.amount


def _r_mended(e: EV.Mended, _out: Outcome, ev: dict) -> None:
    ev.setdefault("mended", []).append({"by": e.by, "who": e.who, "wounds": e.wounds, "left": e.left})


def _mended_beat(e: EV.Mended, out: Outcome) -> str:
    """The beat of a mend: "Zoie patches Aida up", and whether the wounds are all tended."""
    who = "themselves" if e.who == e.by else _n(out, e.who)
    return f"{_n(out, e.by)} patches {who} up" + (", the worst of it tended" if e.left == 0 else "")


def _r_item_used(e: EV.ItemUsed, _out: Outcome, ev: dict) -> None:
    ev.setdefault("used", []).append({"by": e.by, "on": e.on, "item": e.item, "left": e.left, "stamina": e.stamina})


def _item_used_beat(e: EV.ItemUsed, out: Outcome) -> str:
    """The beat of a use: "Aida uses the bandage on Bruno, the last of it", then what it ended on someone else."""
    words = f"{_n(out, e.by)} uses the {e.item}" + (f" on {_n(out, e.on)}" if e.on != e.by else "")
    words += ", the last of it" if e.left == 0 else ""
    ended = [
        REMOVED_TEXT.get(r.condition, "{n} is no longer " + r.condition.replace("_", " ")).format(n=_n(out, e.on))
        for r in out.of(EV.ConditionRemoved)
        if r.who == e.on and r.cause == "action" and e.on != out.actor
    ]  # the actor's own are told by the summary; the beat says what it did to someone else
    return "; ".join([words, *ended])


def _shrugged(e: EV.Checked, out: Outcome) -> str | None:
    """A passed check against a consumable's downside: "<person> shrugs off the <item>"."""
    if e.check != "use_check" or not e.passed:
        return None
    item = next((u.item for u in out.of(EV.ItemUsed) if u.on == e.who), "drink")
    return f"{_n(out, e.who)} shrugs off the {item}"


def _drawn_beat(e: EV.ItemDrawn, out: Outcome) -> str:
    """The beat of a draw: "Aida draws the kitchen knife, putting the baseball bat away"."""
    return f"{_n(out, e.who)} draws the {e.item}" + (f", putting the {e.stowed} away" if e.stowed else "")


def _stowed_beat(e: EV.ItemStowed, out: Outcome) -> str:
    """The beat of a stow ("Aida puts the bandage away") or a stash ("Aida grabs the brick and stashes it").

    Money stashed is pocketed ("Aida pockets 40 dollars"), a stack says how many.
    """
    if e.money:
        return f"{_n(out, e.who)} pockets {stack_label(e.item, e.count, money=True)}"
    what = f"the {e.item}" if e.count == 1 else stack_label(e.item, e.count, money=False)
    if e.source == "ground":
        return f"{_n(out, e.who)} grabs {what} and stashes {'it' if e.count == 1 else 'them'}"
    return f"{_n(out, e.who)} puts {what} away"


def _picked_beat(e: EV.PickedUp, out: Outcome) -> str | None:
    """The beat of picking up money or a stack ("Aida picks up 40 dollars"); the action's own words say the rest."""
    if not e.money and e.count == 1:
        return None
    return f"{_n(out, e.who)} picks up {stack_label(e.item, e.count, money=e.money)}"


def _stack_record(e: EV.Event) -> dict:
    """The record of an event about an object: who, the item, how many and whether it is money."""
    return {"who": e.who, "item": e.item, "count": e.count, "money": e.money}


GEAR_NOUN = {"dazed": "daze", "poisoned": "poison", "blinded": "blindness", "slowed": "limp", "burning": "flames"}


def _resisted_beat(e: EV.Resisted, out: Outcome) -> str:
    """A condition kept off: "the gas mask keeps Bruno from being poisoned", "Bruno cannot be dazed"."""
    if e.check:
        return f"{_n(out, e.who)} shrugs off the {GEAR_NOUN.get(e.condition, e.condition.replace('_', ' '))}"
    if e.item is None:
        return f"{_n(out, e.who)} cannot be {e.condition.replace('_', ' ')}"
    return f"the {e.item} keeps {_n(out, e.who)} from being {e.condition.replace('_', ' ')}"


def _damage_resisted_beat(e: EV.DamageResisted, out: Outcome) -> str:
    """Damage stopped: "the fire does nothing to Bruno", "Bruno takes only part of the puncture"."""
    word = DAMAGE_WORDS[e.damage_type]
    return (
        f"the {word} does nothing to {_n(out, e.who)}"
        if e.immune
        else f"{_n(out, e.who)} takes only part of the {word}"
    )


def _r_damage_resisted(e: EV.DamageResisted, _out: Outcome, ev: dict) -> None:
    ev.setdefault("damage_resisted", []).append(
        {"who": e.who, "type": e.damage_type, "prevented": e.prevented, "immune": e.immune, "item": e.item}
    )


def _r_resisted(e: EV.Resisted, _out: Outcome, ev: dict) -> None:
    ev.setdefault("resisted", []).append(
        {"who": e.who, "condition": e.condition, "item": e.item, **({"check": e.check} if e.check else {})}
    )


def _r_worn(e: EV.ItemWorn, _out: Outcome, ev: dict) -> None:
    ev["put_on"] = {"who": e.who, "item": e.item}


def _r_taken_off(e: EV.ItemTakenOff, _out: Outcome, ev: dict) -> None:
    ev["taken_off"] = {"who": e.who, "item": e.item}


def _r_drawn(e: EV.ItemDrawn, _out: Outcome, ev: dict) -> None:
    ev["drawn"] = {"who": e.who, "item": e.item, "stowed": e.stowed}


def _r_stowed(e: EV.ItemStowed, _out: Outcome, ev: dict) -> None:
    row = {"who": e.who, "item": e.item, "source": e.source}
    if e.count != 1 or e.money:
        row.update(count=e.count, money=e.money)
    ev.setdefault("stowed", []).append(row)


def _r_pack_dropped(e: EV.PackDropped, _out: Outcome, ev: dict) -> None:
    ev.setdefault("pack_dropped", {})[e.who] = list(e.items)


def _r_compelled(e: EV.Compelled, _out: Outcome, ev: dict) -> None:
    ev["compelled"] = {"what": e.what, "target": e.target, "turns": e.turns}


def _r_fled(e: EV.Fled, _out: Outcome, ev: dict) -> None:
    ev["fled"] = True
    if e.path:
        ev["fled_path"] = _cells(e.path)


def _r_pushed(e: EV.Pushed, _out: Outcome, ev: dict) -> None:
    ev["pushed"] = e.cells
    if e.frm is not None and e.to is not None:
        ev["pushed_from"], ev["pushed_to"] = list(e.frm), list(e.to)
    if e.blocked:
        ev["push_blocked"] = e.blocked
    if e.against:
        ev["against"] = e.against


def _r_slid(e: EV.Slid, _out: Outcome, ev: dict) -> None:
    ev["slid"] = _cells(e.cells)
    ev["slid_on"] = e.on


def _r_landed(e: EV.Landed, _out: Outcome, ev: dict) -> None:
    ev["landed_from"], ev["landed"], ev["landed_place"] = list(e.frm), list(e.to), e.place


def _r_jump(e: EV.Jump, _out: Outcome, ev: dict) -> None:
    ev["jump"] = {
        "from": list(e.origin),
        "aim": list(e.aim),
        "to": list(e.landed),
        "length": e.length,
        "short": e.short,
        "scattered": e.scattered,
        "fell": e.fell,
        "distance": e.distance,
        "precision": e.precision,
    }
    if e.drop:
        ev["jump"]["drop"] = True


def _jump_beat(e: EV.Jump, out: Outcome) -> str:
    """beat(): the jump, its two checks and where it came down (a drop: no checks)."""
    if e.drop:
        return f"{_n(out, e.actor)} drops {R.fmt_cell(e.origin)} -> {R.fmt_cell(e.landed)} (jumps down)"
    d, p = e.distance, e.precision
    how = f", {e.short} short" if e.short else ""
    how += ", off the mark" if e.scattered else ""
    return (
        f"{_n(out, e.actor)} jumps {R.fmt_cell(e.origin)} -> {R.fmt_cell(e.landed)} "
        f"(aimed {R.fmt_cell(e.aim)}, distance {d['roll']} vs {d['need']}, precision {p['roll']} vs {p['need']}{how})"
    )


def _r_fell(e: EV.Fell, out: Outcome, ev: dict) -> None:
    fell = {
        "name": _n(out, e.who),
        "id": e.who,
        "from": list(e.frm),
        "to": list(e.to),
        "levels": e.levels,
        "damage": e.damage,
        "prone": e.prone,
        "check": e.check,
        "edge": e.edge,
        "level": e.level,
        "place": e.place,
    }
    if e.onto:
        fell["onto"] = e.onto
    if e.cushioned:
        fell["cushioned"] = e.cushioned
    ev["fell"] = fell
    push = next((r.get("push") for r in reversed(ev.get("terrain", [])) if r.get("id") == e.who), None)
    if push and push["fell"] and "fall" not in push:
        fell["trap"] = True  # thrown over the edge by a cell: told with the cell's effect
        push["fall"] = fell
    elif "jump" in ev and ev["jump"]["fell"] and e.who == out.actor:
        ev["jump"]["fall"] = fell  # the jumper's own fall, told with the jump


def _r_terrain(e: EV.TerrainEffect, out: Outcome, ev: dict) -> None:
    rec = {
        "name": _n(out, e.who),
        "feature": e.feature,
        "when": e.when,
        "check": e.check,
        "conditions": list(e.conditions),
        "damage": e.damage,
        "text": e.text,
    }
    if e.at is not None:
        rec["at"] = list(e.at)
    if e.sprung:
        rec["sprung"] = True
        if e.avoid_text:
            rec["avoid_text"] = e.avoid_text
    if e.severity:
        rec["severity"] = e.severity
    if e.cushioned:
        rec["cushioned"] = True
    if e.during:
        rec["during"] = e.during
    if e.push:
        rec["id"] = e.who
        rec["push"] = {"dir": e.push, "cells": e.pushed, "blocked": e.push_blocked, "fell": e.fell}
    ev.setdefault("terrain", []).append(rec)


def _set(key: str, value: Callable[[Event], object]) -> Callable[[Event, Outcome, dict], None]:
    """A record hook that sets one key from the event."""

    def hook(e: Event, _out: Outcome, ev: dict) -> None:
        ev[key] = value(e)

    return hook


def _driven(e: EV.Pushed, _out: Outcome) -> str | None:
    """Pushed: the `driven_back` flag, when a wall stopped them."""
    return f"{e.who}:driven_back" if e.against else None


def _compelled_notice(e: EV.Compelled, out: Outcome) -> str:
    what = (e.what or "something").replace("_", " ")
    return f"{_n(out, e.who)} is compelled to use {what}" + (f" against {_n(out, e.target)}" if e.target else "")


def _compelled_beat(e: EV.Compelled, out: Outcome) -> str:
    return (
        f"{_n(out, e.who)} is compelled to use {e.what}"
        + (f" against {_n(out, e.target)}" if e.target else "")
        + f" ({e.turns} turn{'s' if e.turns != 1 else ''})"
    )


def _passed_out_notice(e: EV.PassedOut, out: Outcome) -> str | None:
    """The notice of a pass-out, unless "is out cold" already says it (the action knocked them out)."""
    holder = out.target if e.who == out.target else out.actor
    if out.has(EV.ConditionApplied, who=holder, condition="unconscious", cause="action"):
        return None
    return FLAG_TEXT["unconscious"].format(n=_n(out, e.who))


def _damaged_flag(e: EV.Damaged, out: Outcome) -> str | None:
    words = TICK_WORDS.get(e.cause)
    return words[0].format(n=_n(out, e.who), a=e.amount) if words else None


def _damaged_notice(e: EV.Damaged, out: Outcome) -> str | None:
    words = TICK_WORDS.get(e.cause)
    return words[1].format(n=_n(out, e.who)) if words else None


def _trait_words(e: EV.TraitFired, out: Outcome) -> str:
    """A trait that fired, in words: "Ghoul 2 loses heart as Ghoul Alpha 1 falls" (its `text`, else the condition's)."""
    words = e.text or R.BEAT_COND.get(e.condition, f"is {e.condition.replace('_', ' ')}")
    happened = "falls" if e.on == "died" else "goes down"
    return f"{_n(out, e.who)} {words} as {_n(out, e.subject)} {happened}"


def third_person(name: str) -> str:
    """An action's name said of one fighter: its first word as a verb's ("burst into acid" -> "bursts into acid")."""
    word, _, rest = name.partition(" ")
    if word.endswith(("s", "sh", "ch", "x", "z", "o")):
        word += "es"
    elif len(word) > 1 and word.endswith("y") and word[-2] not in "aeiou":
        word = word[:-1] + "ies"
    else:
        word += "s"
    return f"{word} {rest}" if rest else word


def _last_act_record(e: EV.LastAct, out: Outcome) -> dict:
    """The record of a death action alone (death-actions): _core() of its own events, the dead fighter its actor."""
    span = next((s for s in EV.last_act_spans(out.events) if out.events[s[0]] is e), None)
    seg = out.events[span[0] + 1 : span[1]] if span else ()
    results = [x.result for x in seg if isinstance(x, EV.Attacked)]
    result = next((r for r in ("crit", "hit", "miss") if r in results), "auto")
    one = dataclasses.replace(
        out,
        actor=e.who,
        action=e.action,
        action_name=e.name or e.action.replace("_", " "),
        description=None,
        narration=None,
        category=None,
        aimed=False,
        target=None,
        object=None,
        result=result,
        events=tuple(seg),
        actor_state=None,
        target_state=None,
        cleanup=(),
    )
    return said(_core(one))


def _last_act_words(e: EV.LastAct, out: Outcome) -> str:
    """The line of a death action: "As it dies, Blobling 1 bursts into acid"."""
    return f"As it dies, {_n(out, e.who)} {third_person(e.name or e.action.replace('_', ' '))}"


def _last_act_sentences(e: EV.LastAct, out: Outcome) -> list[str]:
    """summary() of a death action: its line, then its area's and each one hit's (no digits)."""
    r = _last_act_record(e, out)
    lines = [_last_act_words(e, out)]
    if r.get("area"):
        a = r["actor"]
        lines.append(_area_line(r, a))
        for row in _area_split(r)[0]:
            if row["damage"]:
                lines.append(f"{row['name']} takes {severity(row['damage'], row['max_hp'] or 1)}")
            lines += [f"{row['name']} {R.BEAT_COND[c]}" for c in row["conditions"] if c in R.BEAT_COND]
    return lines


def _last_act_beat(e: EV.LastAct, out: Outcome) -> str:
    """beat() of a death action: its line and its area's parts (rolls, cells, damage)."""
    r = _last_act_record(e, out)
    parts = ["a" + _last_act_words(e, out)[1:]]  # "as it dies, ...": mid-line
    if r.get("area"):
        parts += _beat_area(r, r["actor"])
    return ", ".join(parts)


def _split_words(e: EV.Split, out: Outcome) -> str:
    """A split in words (creature-split): "Blob 1 tears apart into a Lump and two Droplets", or its own `text`."""
    if e.text:
        return f"{_n(out, e.who)} {e.text}"
    names = e.names or tuple(i.replace("_", " ") for i in e.pieces)
    counts: dict[str, int] = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1
    parts = [_counted(n, name) for name, n in counts.items()]
    said = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
    return f"{_n(out, e.who)} tears apart into {said}"


def _counted(n: int, name: str) -> str:
    """`n` of `name` in words: "a Lump", "an Ooze", "two Droplets" (no digits)."""
    if n == 1:
        return f"{'an' if name[:1].lower() in 'aeiou' else 'a'} {name}"
    many = NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else "many"
    return f"{many} {name if name.endswith('s') else name + 's'}"


def _caught_flag(e: EV.ConditionApplied, _out: Outcome) -> str | None:
    """A condition a clinch partner caught from a burning fighter: `<id>:caught_fire` (the others say nothing)."""
    return f"{e.who}:caught_fire" if e.cause == "spread" else None


def _caught_words(e: EV.ConditionApplied, out: Outcome) -> str | None:
    return f"{_n(out, e.who)} catches fire from {_n(out, e.by)}" if e.cause == "spread" else None


def _cancel_flag(e: EV.ConditionRemoved, _out: Outcome) -> str | None:
    """A condition the cancel rule took off: `<id>:doused` (the fire) or `<id>:dried` (the water)."""
    return f"{e.who}:{'doused' if e.condition == 'burning' else 'dried'}" if e.cause == "cancel" else None


def _cancel_words(e: EV.ConditionRemoved, out: Outcome) -> str | None:
    if e.cause != "cancel":
        return None
    if e.condition == "burning":
        return FLAG_TEXT["doused"].format(n=_n(out, e.who))
    return f"the fire dries {_n(out, e.who)} off instead of catching"


def _kept_down(e: EV.KeptDown, out: Outcome) -> str:
    return f"{_n(out, e.who)} is kept down by {', '.join(_n(out, i) for i in e.by)}"


def _held_in(e: EV.HoldSqueezed, out: Outcome) -> str:
    return f"{_n(out, e.who)} is held in a {e.hold}"


TELL: dict[type[Event], Tell] = {
    EV.Skipped: Tell(record=_r_skipped),
    EV.Moved: Tell(record=_r_moved),
    EV.Interrupted: Tell(record=_r_interrupted),
    EV.ThenBlocked: Tell(record=_set("then_blocked", lambda e: e.reason)),
    EV.Charged: Tell(record=_set("charged", lambda _e: True)),
    EV.NowhereToGo: _prose(lambda e, out: f"{_n(out, e.who)} has nowhere to go"),
    EV.Attacked: Tell(record=_r_attacked),
    EV.AreaStruck: Tell(),  # said by the area's own line (_area_line()), from the record _area_record() fills
    EV.HitBegins: Tell(),  # said by each hit's sentence (_hits_sentences()), from the rows _hits_record() fills
    EV.HitLost: Tell(),  # ... "the next blow finds nobody"
    EV.StanceAbsorbed: _prose(lambda e, out: f"{_n(out, e.who)}'s {e.stance} absorbs part of it"),
    EV.Contested: Tell(record=_r_contested),
    EV.KeptDown: _prose(_kept_down, record=_set("kept_down_by", lambda e: list(e.by))),
    EV.Flew: Tell(record=_set("line", lambda e: _cells(e.cells))),
    EV.ObjectThrown: _prose(lambda e, _out: f"{e.item} is thrown"),
    EV.ObjectBroke: _prose(lambda e, _out: f"{e.item} breaks"),
    EV.Disarmed: _prose(lambda e, out: f"{_n(out, e.who)} is disarmed of {e.item}"),
    EV.Dropped: _prose(lambda e, out: f"{_n(out, e.who)} drops {e.item}"),
    EV.Damaged: Tell(flag=_damaged_flag, notice=_damaged_notice, beat=_damaged_flag, record=_r_damaged),
    EV.Cushioned: Tell(record=_set("cushioned", lambda e: e.feature)),
    EV.Healed: Tell(record=_r_healed),
    EV.Mended: Tell(beat=_mended_beat, record=_r_mended),
    EV.ItemUsed: Tell(beat=_item_used_beat, record=_r_item_used),
    EV.ItemDrawn: Tell(beat=_drawn_beat, record=_r_drawn),
    EV.ItemStowed: Tell(beat=_stowed_beat, record=_r_stowed),
    EV.PickedUp: Tell(beat=_picked_beat, record=_set("picked_up", _stack_record)),
    EV.Unlocked: Tell(
        beat=lambda e, out: f"{_n(out, e.who)} gets the {e.container} open",
        record=_set("unlocked", lambda e: {"who": e.who, "container": e.container}),
    ),
    EV.LockHeld: Tell(
        beat=lambda e, out: f"the {e.container}'s lock holds against {_n(out, e.who)}",
        record=_set("lock_held", lambda e: {"who": e.who, "container": e.container}),
    ),
    EV.Looted: Tell(
        beat=lambda e, out: (
            f"{_n(out, e.who)} takes {stack_label(e.item, e.count, money=e.money)} from the {e.container}"
        ),
        record=_set("looted", lambda e: {**_stack_record(e), "container": e.container}),
    ),
    EV.PutIn: Tell(
        beat=lambda e, out: f"{_n(out, e.who)} puts {stack_label(e.item, e.count, money=e.money)} in the {e.container}",
        record=_set("put_in", lambda e: {**_stack_record(e), "container": e.container}),
    ),
    EV.PackDropped: Tell(beat=lambda e, out: f"{_n(out, e.who)}'s things spill on the floor", record=_r_pack_dropped),
    EV.ItemWorn: Tell(beat=lambda e, out: f"{_n(out, e.who)} puts on the {e.item}", record=_r_worn),
    EV.ItemTakenOff: Tell(beat=lambda e, out: f"{_n(out, e.who)} takes off the {e.item}", record=_r_taken_off),
    EV.DamageResisted: Tell(beat=_damage_resisted_beat, record=_r_damage_resisted),
    EV.Resisted: Tell(beat=_resisted_beat, record=_r_resisted),
    EV.BackUp: _tagged("back_up", "is back in the fight, weakened"),
    EV.CaughtBreath: Tell(
        flag=lambda e, out: f"{_n(out, e.who)} drops their guard to breathe" if e.exposed else None,
        notice=lambda e, out: _plain(f"{_n(out, e.who)} drops their guard to breathe", out) if e.exposed else None,
        beat=lambda e, out: f"{_n(out, e.who)} drops their guard to breathe" if e.exposed else None,
        record=_set("stamina_gained", lambda e: e.stamina),
    ),
    EV.ConditionApplied: Tell(flag=_caught_flag, notice=_caught_words, beat=_caught_words, record=_r_condition),
    EV.ConditionRemoved: Tell(flag=_cancel_flag, notice=_cancel_words, beat=_cancel_words, record=_r_removed),
    EV.Knockdown: Tell(flag=lambda _e, _out: "knockdown"),
    EV.Down: _tagged("down", "goes down"),
    EV.Died: _tagged("dead", "is dead"),
    EV.PassedOut: Tell(
        flag=lambda e, _out: f"{e.who}:unconscious",
        notice=_passed_out_notice,
        beat=lambda e, out: f"{_n(out, e.who)} passes out",
    ),
    EV.TraitFired: Tell(
        flag=lambda e, _out: f"{e.who}:trait:{e.trait}",
        notice=lambda e, out: _plain(_trait_words(e, out), out),
        beat=_trait_words,
    ),
    EV.Split: Tell(flag=lambda e, _out: f"{e.who}:split", notice=_split_words, beat=_split_words),
    EV.LastAct: Tell(flag=lambda e, _out: f"{e.who}:last_act:{e.action}", beat=_last_act_beat),  # summary: inline
    EV.WokeUp: _tagged("woke_up", "comes to, groggy"),
    EV.Checked: Tell(notice=lambda e, out: _plain(_shrugged(e, out), out), beat=_shrugged, record=_r_checked),
    EV.WantsToYield: _tagged("wants_to_yield", "wants to give up"),
    EV.SubmissionProgress: Tell(record=_set("submission_progress", lambda e: e.progress)),
    EV.Locked: _tagged("submission_locked", "is caught in a hold they can't escape"),
    EV.HoldSqueezed: _prose(_held_in),
    EV.Released: _tagged(
        "released", "is pulled free of the hold", record=lambda e, _out, ev: ev.setdefault("released", []).append(e.who)
    ),
    EV.Compelled: Tell(
        flag=lambda e, _out: f"{e.who}:compelled", notice=_compelled_notice, beat=_compelled_beat, record=_r_compelled
    ),
    EV.ShookOff: _tagged("shook_off", "shakes off the compulsion"),
    EV.Steadied: _tagged("steadied", "steadies themselves and stays in the fight"),
    EV.CompulsionEnded: _prose(lambda e, out: f"{_n(out, e.who)} is no longer compelled"),
    EV.Fled: Tell(
        flag=lambda e, _out: f"{e.who}:fled",
        notice=lambda e, out: FLAG_TEXT["fled"].format(n=_n(out, e.who)),
        beat=lambda e, out: f"{_n(out, e.who)} gets away and leaves the fight",
        record=_r_fled,
    ),
    EV.Pushed: Tell(
        flag=_driven,
        beat=lambda e, out: f"{_n(out, e.who)} is driven back against {e.against}" if e.against else None,
        record=_r_pushed,
    ),
    EV.Slid: Tell(record=_r_slid),
    EV.Landed: Tell(record=_r_landed),
    EV.Dragged: Tell(record=_set("dragged", lambda e: {"to": list(e.to), "place": e.place})),
    EV.Fell: Tell(record=_r_fell),
    EV.Jump: Tell(beat=_jump_beat, record=_r_jump),
    EV.TerrainEffect: Tell(record=_r_terrain),
    EV.SpillLaid: Tell(),  # said by the area's line (_area_line()), from the record _area_record() fills
    EV.SpillDried: Tell(
        notice=lambda e, _out: f"the {e.kind} fizzles away", beat=lambda e, _out: f"the {e.kind} fizzles away"
    ),
    EV.Note: Tell(flag=lambda e, _out: e.text),
}


def flags(out: Outcome) -> list[str]:
    """The legacy flags of a turn, in the order they happened: `<id>:<tag>` and prose with names, as the CLI prints."""
    found = ((e, TELL[type(e)].flag) for e in out.events)
    return [text for e, flag in found if flag and (text := flag(e, out)) is not None]


TAG_OF: dict[type[Event], str] = {  # the events that were `<id>:<tag>` flags, and their tag
    EV.BackUp: "back_up",
    EV.Down: "down",
    EV.Died: "dead",
    EV.PassedOut: "unconscious",
    EV.WokeUp: "woke_up",
    EV.WantsToYield: "wants_to_yield",
    EV.Locked: "submission_locked",
    EV.Released: "released",
    EV.Compelled: "compelled",
    EV.ShookOff: "shook_off",
    EV.Steadied: "steadied",
    EV.Fled: "fled",
}


def tags(out: Outcome) -> list[tuple[str, str]]:
    """The `<id>:<tag>` flags of a turn as (id, tag) pairs, in order (a driven-back push is `driven_back`)."""
    pairs = []
    for e in out.events:
        if isinstance(e, EV.Pushed):
            if e.against:
                pairs.append((e.who, "driven_back"))
        elif (tag := TAG_OF.get(type(e))) is not None:
            pairs.append((e.who, tag))
    return pairs


def _core(out: Outcome) -> dict:
    """The legacy record of a turn without its prose: the header, the states and every key the events fill.

    The events of a death action (EV.last_act_spans()) are not the actor's: they are left out (_last_act_record()).
    """
    if any(isinstance(e, EV.LastAct) for e in out.events):
        out = dataclasses.replace(out, events=EV.without_last_acts(out.events))
    ev: dict = {"actor": out.actor, "names": dict(out.names), "action": out.action}
    if out.action is not None:
        ev |= {
            "action_name": out.action_name,
            "description": out.description,
            "narration": out.narration,
            **{k: v for k in ("narration_hit", "narration_crit", "spot") if (v := getattr(out, k))},  # only when set
            "source": out.source,
            "category": out.category,
            "aimed": out.aimed,
            "target": out.target,
            "object": out.object,
            "result": out.result,
            "attack_roll": None,
            "defense_roll": None,
            "attack_parts": None,
            "defense_parts": None,
            "margin": None,
            "damage": 0,
            "target_conditions": [],
            "actor_conditions": [],
            "nerve_check": None,
        }
    for event in out.events:
        if hook := TELL[type(event)].record:
            hook(event, out, ev)
    if out.result in ("hit", "miss") and not out.has(EV.Attacked):  # a self action's contests: none to beat
        ev.setdefault("contests", [])
    _area_record(out, ev)
    _hits_record(out, ev)
    for key, state in (("actor_state", out.actor_state), ("target_state", out.target_state)):
        if state is not None:
            ev[key] = state
    return ev


def _area_record(out: Outcome, ev: dict) -> None:
    """An area action's record: `area` with its shape, origin, cells and each one caught's result, in catch order.

    Each caught is `{id, result, margin, damage, max_hp, conditions}`; the conditions they got are theirs, not the
    one defender's (`target_conditions` is left empty).
    """
    struck = out.first(EV.AreaStruck)
    if struck is None:
        return
    rows = []
    for i in struck.caught:
        att = out.first(EV.Attacked, target=i)
        hurt = out.of(EV.Damaged, who=i, cause="hit")
        rows.append(
            {
                "id": i,
                "result": att.result if att else "miss",
                "margin": att.margin if att else None,
                "damage": sum(d.amount for d in hurt),
                "max_hp": hurt[0].max_hp if hurt else None,
                "conditions": [c.condition for c in out.of(EV.ConditionApplied, who=i, cause="action")],
            }
        )
    broke = out.first(EV.ObjectBroke)
    ev["area"] = {
        "shape": struck.shape,
        "origin": list(struck.origin),
        "cells": _cells(struck.cells),
        "caught": rows,
        "burst": broke.item if broke and out.has(EV.ObjectThrown) else None,
    }
    if laid := out.first(EV.SpillLaid):
        ev["area"]["spill"] = laid.kind  # the floor it coated (spills): told with the area's line
    if struck.precision is not None:
        ev["area"] |= {"aim": list(struck.aim), "landed": list(struck.landed), "precision": struck.precision}
    ev["target_conditions"] = []


def _hits_record(out: Outcome, ev: dict) -> None:
    """An action of several hits' record: `hits`, a row per hit (or shell) in order, each the record of that hit alone.

    A row is _core() of the outcome cut to the events between its `HitBegins` and the next, with its own target and
    result, and `hit` and `of`; a lost hit's row is `{hit, of, target, lost}` (the HitLost's reason).
    """
    begins = [i for i, e in enumerate(out.events) if isinstance(e, EV.HitBegins)]
    if not begins:
        return
    rows = []
    for k, i in enumerate(begins):
        hb = out.events[i]
        seg = out.events[i + 1 : begins[k + 1] if k + 1 < len(begins) else len(out.events)]
        if lost := next((e for e in seg if isinstance(e, EV.HitLost)), None):
            rows.append({"hit": hb.hit, "of": hb.of, "target": hb.target, "lost": lost.reason})
            continue
        results = [e.result for e in seg if isinstance(e, EV.Attacked)]
        res = next((r for r in ("crit", "hit") if r in results), "miss") if results else out.result
        hurt = next((e for e in seg if isinstance(e, EV.Damaged) and e.who == hb.target and e.cause == "hit"), None)
        state = {"max_hp": hurt.max_hp, "hp_band": None, "range": {}} if hurt else None
        one = dataclasses.replace(
            out, events=tuple(seg), target=hb.target, result=res, target_state=state, actor_state=None, cleanup=()
        )
        rows.append({**_core(one), "hit": hb.hit, "of": hb.of, "lost": None})
    ev["hits"] = rows


def record(out: Outcome, grid: dict | None = None) -> dict:
    """The outcome as the command line prints it: every key it always did, plus `events` and `names`.

    The header, the states and each event's keys (`_core()`), then `flags`, the `summary` and, for a turn with an
    action, the `beat` (its cells said on `grid`), `events` (each `to_json()`) and `names`.
    """
    ev = _core(out)
    ev["flags"] = flags(out)
    if out.action is not None:
        ev["beat"] = beat(out, grid)
    ev["summary"] = summary(out)
    ev["events"] = [e.to_json() for e in out.events]
    ev["names"] = dict(out.names)
    return ev
