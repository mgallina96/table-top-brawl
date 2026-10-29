"""The narrator's words: the summary, the beat and the narration line of a turn, the map in words.

Moved out of resolve.py (v2-typed-events): the rules produce the outcome, this module says it. Imports the rules
(`from fights.engine import resolve as R`); the rules never import it, except the command line's printing.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine.vocab import severity

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence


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
        pin = s.get("pinned_by") if R.has(c, "pinned") else None
        locked = [o["name"] for o in listed if o is not c and R.fid(o) != pin and R.get_range(c, o) == "clinch"]
        if locked:
            out.append("locked up with " + names_list(locked))
        if pin and pin in names:
            out.append(f"pinned under {names[pin]}")
        if close:
            near_ = [
                o["name"]
                for o in listed
                if o is not c and R.dist(c, o, grid) == 1 and R.get_range(c, o) != "clinch" and R.fid(o) != pin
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
}
REMOVED_TEXT = {"prone": "{n} is back on their feet", "pinned": "{n} is free of the pin"}


def summary_flag(f: str, e: dict) -> str | None:
    """A flag in words for the narrator, without numbers; None = nothing worth saying."""
    if f == "knockdown":
        return None  # "is on the ground" already says it
    name, _, tag = f.rpartition(":")
    if _flag_said_elsewhere(e, name, tag):
        return None
    if (words := _tagged_flag_words(e, name, tag)) is not None:
        return words
    return _plain_flag_words(f, e)


def _flag_said_elsewhere(e: dict, name: str, tag: str) -> bool:
    """summary_flag(): a flag another sentence already says."""
    if tag == "unconscious" and "unconscious" in e.get(
        "target_conditions" if name == e.get("target") else "actor_conditions", []
    ):
        return True  # "is out cold" already says it
    # the push sentence already says it ("A drives B back against the bar")
    return bool(name and tag == "driven_back" and e.get("against"))


def _tagged_flag_words(e: dict, name: str, tag: str) -> str | None:
    """summary_flag(): a "<name>:<tag>" flag in words (FLAG_TEXT, or the compulsion)."""
    if name and tag in FLAG_TEXT:
        return FLAG_TEXT[tag].format(n=name)
    if name and tag == "compelled":
        cp = e.get("compelled") or {}
        what = (cp.get("what") or "something").replace("_", " ")
        return f"{name} is compelled to use {what}" + (f" against {cp['target']}" if cp.get("target") else "")
    return None


def _plain_flag_words(f: str, e: dict) -> str | None:
    """summary_flag(): any other flag, its numbers taken out (None when it is engine detail)."""
    m = re.fullmatch(r"(.+) loses \d+ HP to bleeding", f)
    if m:
        return f"{m.group(1)} keeps bleeding"
    m = re.fullmatch(r"(.+) takes \d+ damage from the hold", f)
    if m:
        return f"{m.group(1)} is hurt by the hold"
    if re.search(r"\d", f.replace(e.get("actor") or "", "").replace(e.get("target") or "", "")):
        return None  # anything else with numbers in it is engine detail
    return f


DOWN_KEEPS = {"pinned", "bleeding"}  # what still matters about someone who just went down (still held, can bleed out)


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
        avoided = bool(r["check"] and r["check"]["ok"])
        if r.get("sprung"):
            off = f"{r['name']} sets off {say(r['feature'])}"
            out.append(f"{off} but {r.get('avoid_text') or 'gets clear'}" if avoided else off)
        if avoided:
            continue
        if r.get("text"):
            out.append(f"{r['name']} {r['text']}")
            continue
        out += [f"{r['name']} {R.BEAT_COND[c]}" for c in r["conditions"]]
        if r["damage"]:
            out.append(f"{r['name']} is hurt by {say(r['feature'])}: {r.get('severity', 'a glancing blow')}")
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
    )
    prep = {"movement": "facing", "recovery": "on"}.get(e.get("category"), "against")
    head = f"{a}: {what}" + (_aimed_at(e, t, prep) if t else "")
    if t and e.get("flanked_by"):
        head += f", with {e['flanked_by']} at {t}'s back"
    if res == "miss":
        head += f", but it {miss_word(e)}"
    elif e.get("damage") and e.get("target_state"):
        head += f": {severity(e['damage'], e['target_state']['max_hp'])}" + (
            ", perfectly placed" if res == "crit" else ""
        )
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
    effects += [f"{a} {R.BEAT_COND[c]}" for c in e.get("actor_conditions", []) if still_matters(c, a_band)]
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
    if e.get("stamina_gained"):
        effects.append(f"{a} catches their breath")
    return effects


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
    if f := e.get("fell"):  # over the edge: who, from what, down to where (no number)
        out.append(
            f"{f['name']} goes over {say(f['edge'])} and crashes down"
            + (f" onto {say(f['onto'])}" if f.get("onto") else "")
            + f" to {f['level']}"
            + (", landing in a heap" if f["prone"] else ", landing on their feet")
        )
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
    """The record `e` as summary() and beat() read it: its fighter fields and tag flags by name (`e["names"]`).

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
            out[key] = {**mv, **{k: n(mv[k]) for k in R.MOVED_FIGHTERS if mv.get(k)}}
    if cp := e.get("compelled"):
        out["compelled"] = {**cp, "target": n(cp.get("target"))}
    for key in ("actor_state", "target_state"):
        if s := e.get(key):
            out[key] = {**s, "range": {n(k): v for k, v in (s.get("range") or {}).items()}}
            if s.get("pinned_by"):
                out[key]["pinned_by"] = n(s["pinned_by"])
    out["flags"] = [_said_flag(f, names) for f in e.get("flags", [])]
    return out


def _said_flag(f: str, names: dict) -> str:
    """A `<id>:<tag>` flag as `<name>:<tag>` (any other flag as it is)."""
    who, sep, tag = f.rpartition(":")
    return f"{names[who]}{sep}{tag}" if sep and who in names else f


def summary(e: dict) -> str:
    """The whole turn in a few plain sentences for the narrator.

    The whole turn in a few plain sentences for the narrator: who did what to whom, whether it worked, how hard
    it landed, what changed. No rolls, stats or HP numbers.
    """
    return _sentences_text(_summary_sentences(e, acted=True))


WAIT = "wait"  # the common "do nothing" action: narration_line() leaves it out


def narration_line(e: dict) -> str | None:
    """The turn's narrator line for the narration log, without the part that does nothing; None when nothing is left.

    A `wait` ("do nothing") or a skipped turn that just "does nothing" loses that sentence (and the closing ones about
    the action): a move made before it, terrain, bleeding, a hold's effects stay. Any other turn is its summary().
    """
    idle = e.get("action") == WAIT or (e.get("skipped") and e.get("why", "does nothing") == "does nothing")
    out = _summary_sentences(e, acted=not idle)
    return _sentences_text(out) if out else None


def _sentences_text(out: list[str]) -> str:
    """summary(): the sentences joined, each with a capital letter, the last one with its full stop."""
    return ". ".join(x[0].upper() + x[1:] for x in out) + "."


def _summary_sentences(e: dict, *, acted: bool) -> list[str]:
    """summary()'s sentences; without `acted`, the action's own sentences and the closing ones are left out."""
    e = said(e)
    a, t = e["actor"], e.get("target")
    out = []
    say = Namer()  # feature names: "a pillar", then "the pillar"
    if mv := e.get("moved"):  # the move before the action comes first, in words: no cells
        out.append(move_sentence(mv, a, t, say))
    out += terrain_sentences(e, say, "move")  # what the way did to them, as it happened
    if acted:
        out += _turn_sentences(e, a, t, say)
    out += terrain_sentences(e, say, "action")  # a slip-away's, a disengage's or a drag's cells
    if mv := e.get("moved_after"):  # the move after the action, told like the one before
        out.append("Then " + move_sentence(mv, a, t, say))
    out += terrain_sentences(e, say, "then")
    out += terrain_sentences(e, say)  # the end of the turn: shoved, stay
    for f in e["flags"]:
        if (text := summary_flag(f, e)) and text not in out:
            out.append(text)
    if acted:
        out += _closing_sentences(e, a, t)
    return out


def _turn_sentences(e: dict, a: str, t: str | None, say: Callable[..., str]) -> list[str]:
    """summary(): the skip, the interrupted action, or the action taken and what it did."""
    if e.get("skipped"):
        return [f"{a} {e.get('why', 'does nothing')}"]  # no "turn": the narrator doesn't know the game has them
    if e.get("result") == "interrupted":
        return [f"The {e['action_name']} never comes"]  # stopped on the way: the action was never taken
    return _action_sentences(e, a, t, say)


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
    return bit


# _beat_flag()'s plain flags: (suffix, what follows the name), checked in this order
_HP_FLAGS = (
    (":down", "goes down"),
    (":dead", "is dead"),
    (":back_up", "is back in the fight, weakened"),
    (":wants_to_yield", "wants to give up"),
)
_HOLD_FLAGS = (
    (":unconscious", "passes out"),
    (":woke_up", "comes to, groggy"),
    (":released", "is pulled free of the hold"),
    (":submission_locked", "is caught in a hold they can't escape"),
)


def _suffix_flag(f: str, table: tuple[tuple[str, str], ...]) -> str | None:
    """The beat of flag `f` from the first suffix of `table` it ends with (the name, then the words), or None."""
    for suffix, words in table:
        if f.endswith(suffix):
            return f"{f.split(':', maxsplit=1)[0]} {words}"
    return None


def _beat_flag_hp(f: str) -> str | None:
    """_beat_flag(): down, dead, back up, wanting to yield."""
    return _suffix_flag(f, _HP_FLAGS)


def _beat_flag_hold(f: str) -> str | None:
    """_beat_flag(): out cold, awake again, free of a hold, locked in one."""
    return _suffix_flag(f, _HOLD_FLAGS)


def _beat_flag_will(f: str, e: dict) -> str | None:
    """_beat_flag(): compelled, fled, steadied, shaking off a compulsion."""
    if f.endswith(":compelled") and e.get("compelled"):
        cp = e["compelled"]
        return (
            f"{f.split(':', maxsplit=1)[0]} is compelled to use {cp['what']}"
            + (f" against {cp['target']}" if cp.get("target") else "")
            + f" ({cp['turns']} turn{'s' if cp['turns'] != 1 else ''})"
        )
    if f.endswith(":fled"):
        return f"{f.split(':', maxsplit=1)[0]} gets away and leaves the fight"
    if f.endswith(":steadied"):
        return f"{f.split(':', maxsplit=1)[0]} steadies themselves and stays in the fight"
    if f.endswith(":shook_off"):
        return f"{f.split(':', maxsplit=1)[0]} shakes off the compulsion"
    return None


def _beat_flag(f: str, e: dict) -> str | None:
    """beat(): a flag in words (None for the knockdown, said by the conditions); any other flag as it is."""
    if (text := _beat_flag_hp(f)) is not None:
        return text
    if (text := _beat_flag_hold(f)) is not None:
        return text
    if (text := _beat_flag_will(f, e)) is not None:
        return text
    if f.endswith(":driven_back"):
        return f"{f.split(':', maxsplit=1)[0]} is driven back against {e.get('against', 'the wall')}"
    return f if f != "knockdown" else None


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


def beat(e: dict) -> str:
    """The turn in one technical line (rolls, cells, damage) for the log."""
    e = said(e)
    a, t = e["actor"], e.get("target")
    parts = []
    if mv := e.get("moved"):
        parts.append(f"{a} moves {R.fmt_cell(mv['from'])} -> {R.fmt_cell(mv['to'])}")
    stop = e.get("interrupted")
    parts += _beat_action(e, a, t, stop)
    parts += _beat_effects(e, a, t)
    if mv := e.get("moved_after"):
        parts.append(f"then {a} moves {R.fmt_cell(mv['from'])} -> {R.fmt_cell(mv['to'])}")
    if stop and e["result"] != "interrupted":
        parts.append(f"stopped on {R.fmt_cell(stop['at'])} by {stop['feature']}")
    parts += [_beat_terrain(r) for r in e.get("terrain", [])]
    for f in e["flags"]:
        if (text := _beat_flag(f, e)) is not None:
            parts.append(text)
    parts += _beat_state(e, a, t)
    if e.get("then_blocked"):
        return "; ".join(parts) + f" (no move after: {e['then_blocked']})."
    return "; ".join(parts) + "."
