"""The on-demand narrator (llm-narration): a language model retells the turns since its last line, as prose.

`window(entries)` is what a line covers: the played entries (`act`, `upkeep`) after the last `tell`'s `through`, at
most RECAP_MAX of them, every one with its summary and the last DETAIL_MAX with their events too. `request()`
gathers what the model is given (the setting's style, the fighters, the map's name, the last CONTEXT_LINES lines
told, each turn's summary and events with names for ids), re-deriving every outcome from the recorded entries
(`session.entry_outcome()`), so nothing is stored per turn. A `Provider` writes the passage: `AnthropicProvider`
over `llm.Client`, `ScriptedProvider` for tests. `narrate()` asks it and checks the reply (`check()`); the caller
records a line that passes as a `tell` entry (`Session.tell()`).
"""

from __future__ import annotations

import dataclasses
import json
import logging
import random
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from fights.engine import deaths as D
from fights.engine import events as EV
from fights.engine import llm as LLM
from fights.engine import marks as M
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import session as S

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from fights.engine.events import Event, Outcome
    from fights.engine.session import Session
    from fights.engine.state import FightState

log = logging.getLogger(__name__)

IDEA_CHANCE = 25.0  # percent: a finisher idea's chance when it names none
FREE_MIN = 20.0  # percent: the chance, at least, that no idea is given and the model invents the finisher
NEAR = 4  # cells: the map's features and the objects this close to a fighter are "around them"
RECAP_MAX = 60  # turns a line covers at most; older untold ones are only said to have gone untold
DETAIL_MAX = 12  # the last turns given with their events; the ones before them, by their summary alone
CONTEXT_LINES = 3  # the last lines told, given back so the model doesn't repeat itself
PLAYED = frozenset({"act", "upkeep"})  # the entries a line narrates
EARLIER = "earlier exchanges that went untold"
TOLD_ALONE = "(Already told in a passage of yours, only for the order of things, don't tell it again: {})"
SCRIPTED_MODEL = "scripted"
WHOLE_END = 1.0  # an overkill from which a blow with no finisher is itself what finishes them
# how far past death a killing went, by its overkill (marks.Overkill.share) at least: "the blow that killed them ..."
BANDS = (
    (2.5, "went so far past death that little of the body was left whole"),
    (WHOLE_END, "went so far past death that the body was torn open or broken apart"),
    (0.25, "was far more than it took to kill"),
)
# The line the model writes before an autopsy (split_autopsies() takes it out). The model is never told "autopsy": the
# word made it write as a coroner, hours later, when the body is to be seen as it is now.
AUTOPSY_MARK = "[close look: {}]"
AUTOPSY_LINE = re.compile(
    r"^[\s*_#]*\[\s*(?:close look|autopsy)\s*:\s*(.*?)\s*\][\s*_]*$", re.IGNORECASE | re.MULTILINE
)
PARAGRAPHS = re.compile(r"\n\s*\n")


SYSTEM = """\
You are the narrator of a brawl whose every outcome is decided by dice, by rules you never see. You are given the \
facts of one or more exchanges: a plain summary of each and its events as data. You turn them into prose.

Rules you never break:
- Retell only what the facts say, and a finisher when one is asked for (below). Never add a hit, a miss, a fall, \
an injury, a death, a surrender or an ending that the facts don't have, and never leave out a decisive one they do \
have: a death, someone going down, out cold, pinned or giving up, a perfectly placed blow. Who did what to \
whom stays exactly as given.
- When a blow is said to be aimed at a part of the body, that is where it goes: landing, it lands there and the injury \
is there; missing, it was meant for there. Never move it elsewhere; a finisher may go on from there. When nothing says \
where, choose a place that fits the blow.
- When an attack is described as an attempt, its result is the one the facts give, nothing more.
- The fight's end is never yours to decide: don't conclude it, don't announce a winner, don't foreshadow one.
- No game numbers and no game words: nothing the dice or the rules count (hits, wounds, how hurt someone is, \
turns, rounds, odds). Numbers that belong to the story (a height, a weight, the hour) are fine, though words often \
read better. Never speak of the game's turns or rounds ("this turn", "next turn", \
"on her turn", "the second round"); "turn" as a movement ("she turns away") is fine. Never "HP", "hit points", \
"roll", "dice", "check", "stamina", "initiative", "crit", "critical", "damage" or "condition". "Perfectly \
placed" is a fact about the blow, not a phrase to pass on: let what it does show how good it was, and don't say that \
it landed where it was meant to.
- You tell one continuous story: go on from your last passages and from where things stand, so nobody gets up, \
falls or bleeds twice. Someone already on the ground is struck on the ground.
- Plain prose: no lists, no headings, no quotes around the passage, no title, no notes to the reader.
- The facts fix what happens; how it looks is yours. Describe the wounds, the blood, the bodies and the moment in \
full, as long as the detail fits the action and the facts: what a blow does to the flesh it lands on is not an \
added outcome. Don't hold back when the facts are grim.
- Slow down on the decisive moments the facts give: a death, someone going down or out cold, a perfectly placed \
blow. Never sum one up in a few words.
- The people who get hit are people, never objects that things happen to. Give them their reaction, from their \
side: the breath driven out, the sound they make, the hands going to the wound, the stagger and the struggle to \
stay up, the face (shock, pain, fear, fury), what they try to do. Let the facts about them (dazed, winded, \
bleeding, down, badly hurt, wanting out) show in what they do and feel.
- A death belongs to the one dying, and the telling stays on them from the blow to the end: the killer, the place and \
whoever watches come into it only as they touch the victim. It comes out of this wound, this person (their profile) \
and what they were doing a moment before, so that it could be nobody else's.
- A body that is badly hurt also reacts in ways nobody chooses. Work out what this wound, in this place, does to a \
body, and tell the one or two reactions that say the most. Never go through all that a dying body can do: no \
inventory of sounds, limbs, eyes and breath. A reaction your last passages used is spent: find another.
- The request says how to tell each death: what of the victim to follow, how they meet it, the pace and what to end \
on. Build the death on it. What it follows leads, and the rest stays in the background; the wound and the pain are \
still told in full. How they meet it takes the shape of who they are: two people who plead don't plead alike. The \
death's own telling stops at what it ends on, with no closing look at the killer or the room after it. The facts, \
the wound and a finisher's idea come first: when they leave no room for a part of it (no voice from a ruined throat, \
no struggle in someone who never felt it), bend that part to the nearest thing they allow. Never name or explain it. \
A death cut off, or a gesture left unfinished, is still told in whole sentences: never stop in the middle of one.
- What someone is best known for (a trade, a sport, a habit in their profile) comes into their death only when the \
request says to follow something of their own. Otherwise their temper and the moment make it theirs.
- Stock images are banned: eyes going to the ceiling, the rafters or the lights; looking or waiting for help, \
someone or anyone that isn't coming; a light dying or flickering like a pulse; a basement, cellar or grave nobody has \
opened. Find what only this moment has.
- A finisher, only for a death the request names as one, is how that death comes. The order is always: the action \
lands, the finisher, the death. The action leaves them broken but still alive and aware; then the killer does one \
more thing to them, a distinct and visible act that fits who the killer is and the action they used, and that is what \
kills them. They live through it and die of it at its end: never before it, and nothing more is done to them once \
they are dead, unless the request asks for an aftermath. It is more than the first blow going on: something new and \
brutal. No new exchange, nobody else touched, no outcome changed. When it comes with an idea, that idea is the act: \
keep what it does to the body, fully and without softening it; vary only how it is told (the words, the details), \
never copying it.
- A finisher has room of its own, a full paragraph on top of the lengths below, as long as its pace asks: four or \
five sentences for a sudden one, up to ten for one drawn out. Don't soften it to keep the passage short. The killer's \
act is told by what it does to the victim, and the paragraph is theirs. Find the shape this death asks for instead of \
going blow, reaction, blow, reaction. Every sentence adds something that happens or something seen; none repeats or \
pads.
- The request may say how far past death a killing went, and by what kind of harm: that is the measure of the \
injuries, so fit them to it, by that kind of harm. Far more than it took to kill: a wound far worse than a death \
needs, deep, wide, crushed or burnt through, and the body thrown or folded by the force. Torn open or broken apart: \
the body itself gives way, and what is inside shows, spills or comes off. Little of the body left whole: it is \
destroyed, parts of it gone, scattered or beyond telling apart. A creature or a machine comes apart in its own way. \
Never soften it, never go past it, and never say how far it went as a fact of its own: the injuries show it. When the \
request says nothing of it, the killing was an ordinary one for that blow: don't make more of it.
- A finisher the request asks for always stays, however far past death the killing went, with its idea when it has \
one: the measure sets how devastating it is. When the body is torn open, broken apart or worse, the action already \
ruins it to that degree and leaves them only a short last moment, alive and aware, in which the finisher comes, as \
terrible as the measure says.
- When the request says that a death leaves the body whole, that rules over everything here about wounds and gore: the \
blow does what its description says and nothing more. What it does inside is told as they feel it and as it shows in \
them (the face, the breath, the hands, the knees), never as something seen; the skin isn't broken, no bone shows, \
there is no blood but from wounds they already had, and no force throws or tears them. The horror is in how small it is.
- When the request says that the blow itself is the end, there is no finisher and no second act by the killer: the \
blow that lands is what finishes them. It has the room of a finisher, a full paragraph on top of the lengths below, \
told as closely, and stays with the victim in the instant they have.
- An aftermath, only when the request asks for one, is something done to the dead after their death: the request says \
who does it, to whose body, and what. It comes after the exchanges, the finishers and the deaths, and before the \
close look when there is one. It has a full paragraph of its own, six to ten sentences, on top of everything else, \
which isn't shortened for it. What the request says is what happens: keep it fully and without softening it, vary \
how it is told, never copy it. It fits who does it: how they move, what they want from it, what is left of the body \
and what it does to the place. They go to the body for it, wherever they stood; don't explain it. The dead stay dead \
and feel nothing. Whoever is near may react (a flinch, a shout, looking away), but nobody living is hurt, beaten or \
put out of the fight by it, and the fight isn't ended by it. What was already done to the body is still on it: go on \
from there, never do it over.
- A close look, only at someone the request asks one of, is the very last paragraph of the passage: after the \
action, the finisher, the death and the aftermath, whichever of them there are (with several, one paragraph per body, \
all at the end). It tells nothing that happens, only how the body looks now. Now is the very moment the passage has \
reached, in the middle of the fight's place and noise: moments after the last thing told, and the whole fight is only \
minutes old. Nobody has come to find the body, no time has gone by since, and nothing in it looks back from later. So \
everything is fresh: the blood is wet, bright and warm, still running, dripping or spreading; the opened flesh is \
warm and wet; a bruise is only a redness and a swelling coming up; the sweat is still on the skin, the face has the \
look it had at the last moment. The wounds from earlier in the fight are minutes old at most. Never anything that \
takes hours: no dried or blackened blood, no cold, stiff, grey or waxy skin, no settled stains, old bruises, flies or \
smell of rot, unless the profile says they are like that alive. It is long, \
fourteen to twenty sentences on top of every other length here, and by far the most detailed part of the passage: \
the limits on detail and on sentence length that these rules or the style set for the rest don't hold for it; the \
style's voice does. It is a close, slow look, for someone who has to see it: first the whole of it, how it lies, the \
angles that are wrong, what is missing or where it shouldn't be; then every injury, the earlier ones too: the \
list of what they took through the fight, what was done to the body since, the finisher's and the aftermath's as you \
have just told them. Go over the body in the order of the body, never in the order of the blows: the list is in the \
order things happened only so that nothing is missed. Before writing, sort the injuries by where they are, then move \
along the body once, one way, each part next to the last: the head and the face, the throat, the shoulders, the arms \
down to the hands, the chest and the breasts, the belly, the back, the hips, the groin and the buttocks, the legs \
down to the feet (the other way round, or from \
the worst wound outwards, when how the body lies asks for it; a creature or a machine by the parts it has). Everything \
about a part is said while you are there: all its injuries, earlier and latest, with the blood, the hair and the \
clothes on it, both arms and both hands together. Once you leave a part you don't come back to it, and the first look \
at the whole gives only the pose, not the wounds. Wounds that lie on top of each other are one ruin to look at, not \
two visits. Don't say when in the fight a wound came or which blow made it. For each, show what the eye finds: where \
it is, how big (against a hand, a coin, a fist), its shape and edges, how far it gapes and what shows inside, the \
colours and how they change from the middle outwards, the wet, the shine, the texture, the swelling, what hangs, sags, \
sticks out or has caved in; the blood, where it runs, pools or is smeared, the hair and the clothes stuck in it; the \
face and what is left of its expression, the hands. Plain words anyone would use: bone, rib, skull, throat, gut, fat, \
muscle; no medical or Latin terms, whatever the style says of exact names, and no explaining what a wound did to the \
body's workings before the end. A comparison is welcome when it makes the look of a thing plainer. Work out each wound \
from the blow, the weapon and the kind of harm: a light blow leaves a bruise or a split lip, not a ruin. A creature or \
a machine looks like what its profile says, inside too. Show no injury that nothing given or told accounts for. When \
the request says they are still alive, it is how they look now, hurt and breathing: the same close look, with what the \
pain does to their face, their breath and their hands; they don't die of it. When they are dead, the last one or two \
sentences are the cause of death, and nothing comes after them: which of these injuries killed them and how, said \
plainly in the same voice (the throat crushed shut, so no air; the blood gone out through the thigh). It is the one \
place where what a wound did inside is explained, and the one exception to never going back to a part. It is the \
injury of the killing blow, or of the finisher when there was one, never something done to the body after death. \
Someone still alive has no cause of death. Nobody examines the body: it is the narrator looking closely, there and \
then, in prose. The dead feel nothing, and nothing more is done to them. The line the request gives for it, in square \
brackets, goes alone on the line before the close look, exactly as given: it only marks where it starts, it is the one \
thing in your reply that isn't prose, and you write it nowhere else.
- When the request has no exchange to narrate, the aftermath, the close look or the two of them are the whole passage.
- One to four sentences for one exchange; a paragraph (about eight sentences) for a few. For many exchanges at \
once, up to two or three paragraphs: keep every decisive moment, told in full, and group the rest (misses, waits, \
people closing in or backing off, blows that change little) into a line or two of the fight going on around them. \
Exchanges given by their summary alone, without facts, are that background: tell them briefly.
- Don't repeat the lines you told before; don't open the way they opened.
- Who the fighters are (their profiles) shapes how they move, fight, react and suffer: show it, never recite it, \
and invent nothing about them beyond it (no past, no people they know).
- The summaries and their descriptions of the moves are facts, not wording: say what they say in your own words, \
never with their phrases.
- The place is the one given: its description and what is around the fighters. Keep to it and to what your last \
passages said of it; never move the fight somewhere else.
- Write in the setting's style when one is given. Its sample passages show the voice: never quote or reuse them.
- A question, only when the request is one, comes from your reader, about a close look you have told: something vague, \
unclear or left out. There is then no passage to write, and your whole reply is the answer: one to six sentences of \
prose, straight to what is asked, in the same voice and the same plain words, as close and as exact as the close look \
itself and bound by the same rules, its length and its order apart. It is still that same moment, everything as \
fresh as it was. What you have told and already answered stands: add to it, make it clearer, never go against it, \
unless it goes against the facts given, which win. What was left out you work out from the blows, the weapon, the kind \
of harm and who they are, and it is settled from then on. A part that nothing given or told has hurt is unhurt: say so \
and show how it looks, never invent an injury to have something to say. When nothing given or told can answer, say in \
a sentence what can't be seen. Don't tell the close look again, don't repeat the question, don't speak to the reader, \
write no line in square brackets.

Reply with the passage only, or with the answer only when the request is a question."""


# --------------------------------------------------------------------------- the window


@dataclass(frozen=True, slots=True)
class Window:
    """The entries a line covers: `picks` (indices into the log, oldest first), `earlier` (older ones not given).

    `through` is the number (`n`) of the last entry picked: what the `tell` entry records, and where the next window
    starts. An empty window (nothing played since the last line) has no picks and `through` None. `alone`: one turn
    picked by the player (turn_window()), told as things stood then. `still`: no turn at all (still_window()), an
    aftermath or an autopsy as things are now; `earlier` is then whether turns are still to be told.
    """

    picks: tuple[int, ...]
    earlier: int = 0
    through: int | None = None
    alone: bool = False
    still: bool = False


def number(entries: Sequence[Mapping], i: int) -> int:
    """The number (`n`) of `entries[i]`."""
    return int(entries[i].get("n", i + 1))


def is_alone(e: Mapping) -> bool:
    """Whether `e` is a line told of one turn picked by the player, or of none: it doesn't move the next window."""
    return e["op"] == S.TELL_OP and (e.get("first") is not None or bool(e.get("still")))


def untold(entries: Sequence[Mapping], upto: int, through: int | None = None) -> list[int]:
    """The played entries (up to number `through`) no line of `entries[:upto]` covers: those after the last line that
    isn't of one turn alone and after the last edit by hand (edited_at()), but the turns told alone.
    """  # noqa: D205  the summary is one sentence over two lines
    tells = [e for e in entries[:upto] if e["op"] == S.TELL_OP]
    since = next((int(e.get("through") or 0) for e in reversed(tells) if not is_alone(e)), 0)
    since = max(since, edited_at(entries, through))
    told_alone = [(int(e["first"]), int(e.get("through") or 0)) for e in tells if e.get("first") is not None]
    return [
        i
        for i, e in enumerate(entries)
        if e["op"] in PLAYED
        and since < (n := number(entries, i))
        and (through is None or n <= through)
        and not any(a <= n <= b for a, b in told_alone)
    ]


def edited_at(entries: Sequence[Mapping], through: int | None = None) -> int:
    """The number of the last `edited` entry (a fighter arranged by hand), up to number `through`; 0 for none.

    The story starts afresh there: what was played and told before it no longer led to how things stand.
    """
    return next(
        (
            int(e.get("n", i + 1))
            for i, e in reversed(list(enumerate(entries)))
            if e["op"] == S.EDIT_OP and (through is None or int(e.get("n", i + 1)) <= through)
        ),
        0,
    )


def window(entries: Sequence[Mapping]) -> Window:
    """The window of a log's `entries`: the last RECAP_MAX of the played ones not told yet (untold())."""
    played = untold(entries, len(entries))
    if not played:
        return Window(())
    picks = tuple(played[-RECAP_MAX:])
    return Window(picks, len(played) - len(picks), number(entries, picks[-1]))


def turn_window(entries: Sequence[Mapping], i: int) -> Window:
    """The window of one turn alone, the played entry `entries[i]`."""
    return Window((i,), 0, number(entries, i), alone=True)


def still_window(entries: Sequence[Mapping], upto: int | None = None, through: int | None = None) -> Window:
    """The window of a passage about no turn: how things are after the last played entry or edit by hand.

    For a line already told: what the entry `entries[upto]` covered, up to its `through`.
    """
    if through is None:
        last = next(
            (i for i in reversed(range(len(entries))) if entries[i]["op"] in PLAYED or is_edit(entries[i])), None
        )
        if last is None:
            return Window(())
        through = number(entries, last)
    left = untold(entries, len(entries) if upto is None else upto, through)
    return Window((), len(left), through, still=True)


def is_edit(e: Mapping) -> bool:
    """Whether `e` is a fighter edited by hand."""
    return e["op"] == S.EDIT_OP


@dataclass(frozen=True, slots=True)
class Played:
    """A played turn as the chooser (`N`) lists it: its index in the log, its number on the screen and what happened."""

    entry: int
    no: int
    text: str


def played_turns(session: Session) -> list[Played]:
    """Every played turn of the log, oldest first, read from the entries alone (nothing is replayed): the narrator
    line kept after it, else who did what.
    """  # noqa: D205  the summary is one sentence over two lines
    entries, sheets = session.entries, session.state.defs.sheets
    out: list[Played] = []
    no, begun, said = 0, False, True
    for i, e in enumerate(entries):
        if e["op"] == "turn" and e.get("begin"):
            no, begun = int(e.get("no") or no + 1), True
        elif e["op"] in PLAYED:
            no, begun, said = no if begun else no + 1, False, False  # a skipped turn has a number and no beginning
            command = e.get("command") or {}
            who = command.get("actor") or e.get("id")
            action = command.get("action")
            did = action.get("name") if isinstance(action, dict) else action
            out.append(Played(i, no, f"{(sheets.get(who) or {}).get('name', who)}: {did or 'no move'}"))
        elif e["op"] == "say" and not (begun or said):  # the first one after a turn is its own
            out[-1], said = dataclasses.replace(out[-1], text=str(e["text"])), True
    return out


def last_tell(entries: Sequence[Mapping]) -> int | None:
    """The index of the log's last `tell` entry (None: no line told yet)."""
    return next((i for i in range(len(entries) - 1, -1, -1) if entries[i]["op"] == S.TELL_OP), None)


def retold_window(entries: Sequence[Mapping], k: int) -> Window:
    """The window the `tell` entry `entries[k]` covered: the played entries not told before it, up to its `through`
    (a retry asks for the same turns), or the one turn, or none, it is about.
    """  # noqa: D205  the summary is one sentence over two lines
    through = int(entries[k].get("through") or 0)
    if entries[k].get("still"):
        return still_window(entries, k, through)
    if is_alone(entries[k]):
        at = next((i for i, e in enumerate(entries) if e["op"] in PLAYED and number(entries, i) == through), None)
        return Window(()) if at is None else turn_window(entries, at)
    played = untold(entries, k, through)
    if not played:
        return Window(())
    picks = tuple(played[-RECAP_MAX:])
    return Window(picks, len(played) - len(picks), through)


def state_at(session: Session, win: Window) -> FightState:
    """How things stand for the passage on `win`: now, or just after the one turn it is about."""
    end = win.picks[-1] + 1 if win.alone else len(session.entries)
    return session.state_before(end) if end < len(session.entries) else session.state


# --------------------------------------------------------------------------- what the player asked for


@dataclass(frozen=True, slots=True)
class Finisher:
    """A death the model is asked to make a finisher of: who kills whom, with which action (names)."""

    killer: str
    victim: str
    action: str
    idea: str | None = None  # a finisher idea of the action's or the killer's, else the model invents one


@dataclass(frozen=True, slots=True)
class Aftermath:
    """Something done to a dead fighter's body, for the story alone: `who` does `text` to `target` (ids; a request
    has their names). `earlier`: what was done to it before, oldest first (a request's).
    """  # noqa: D205  the summary is one sentence over two lines

    who: str
    target: str
    text: str
    earlier: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Choices:
    """What the player picked for a passage (`N`): its finishers (None: rolled), an aftermath, whose autopsy (an id).

    It is kept in the passage's `tell` entry, so a retry asks for the same.
    """

    finishers: tuple[Finisher, ...] | None = None
    aftermath: Aftermath | None = None
    autopsy: str | None = None

    def record(self) -> dict:
        """The keys of a `tell` entry that hold them (choices_of() reads them back); none for what wasn't picked."""
        out: dict = {}
        if self.finishers is not None:
            out["finishers"] = [dataclasses.asdict(f) for f in self.finishers]
        if (a := self.aftermath) is not None:
            out["aftermath"] = {"who": a.who, "target": a.target, "text": a.text}
        if self.autopsy is not None:
            out["autopsy"] = self.autopsy
        return out


def choices_of(entry: Mapping) -> Choices:
    """The choices the `tell` entry `entry` was asked with."""
    finishers, after = entry.get("finishers"), entry.get("aftermath")
    return Choices(
        None if finishers is None else tuple(Finisher(**f) for f in finishers),
        None if after is None else Aftermath(**after),
        entry.get("autopsy"),
    )


def deeds(session: Session, body: str, through: int, upto: int | None = None) -> tuple[str, ...]:
    """What the aftermaths told so far did to fighter `body`, oldest first ("Ghoul 1: feeds on the belly").

    Those as of entry number `through`, told before entry `upto` (None: all), and since the last edit by hand.
    """
    cut = edited_at(session.entries, through)
    sheets = session.state.defs.sheets
    return tuple(
        f"{(sheets.get(a.who) or {}).get('name', a.who)}: {a.text}"
        for e in remembered(session.entries, upto)
        if cut <= int(e.get("through") or 0) <= through
        and (a := choices_of(e).aftermath) is not None
        and a.target == body
    )


def killer_of(session: Session, body: str) -> str | None:
    """The id of who killed fighter `body`: the actor of the turn they died in, when the session played that turn
    itself (a resumed fight's earlier turns would need a replay: None), None for a death with no killer.
    """  # noqa: D205  the summary is one sentence over two lines
    entries = session.entries
    for i in range(len(entries) - 1, -1, -1):
        if not session.kept(i):
            return None
        state = session.state_before(i)
        if body not in state.ids():
            return None
        if not R.dead_status(state.status(body)):  # the entry they died in
            who = (entries[i].get("command") or {}).get("actor") if entries[i]["op"] == "act" else None
            return who if who != body else None
    return None


# --------------------------------------------------------------------------- the request


@dataclass(frozen=True, slots=True)
class Turn:
    """One exchange as the model gets it: its summary and its events (fighters by name)."""

    summary: str
    events: tuple[dict, ...] = ()


@dataclass(frozen=True, slots=True)
class Ruin:
    """A death of the passage whose killing went far past it: whose (a name), how far, by what kind of harm.

    Worked out with every request from the log (marks.overkills()), never kept in a `tell` entry.
    """

    victim: str
    share: float
    harm: str | None = None
    finisher: bool = False  # it is asked as a finisher, which the overkill only scales

    def line(self) -> str:
        """What the request's message says of it."""
        said = f"- {self.victim}: {killing_blow(M.Overkill(self.share, self.harm))}."
        if self.finisher:
            return said + " Their finisher stays what it is, and is as devastating as that."
        if self.share >= WHOLE_END:
            said += (
                " The blow itself is the end: tell it in a full paragraph of its own, and nothing more is"
                " done to them by the killer."
            )
        return said


WHOLE_BODY = "it kills without a wound, and the body is left whole outside"


@dataclass(frozen=True, slots=True)
class Whole:
    """A death of the passage by a `kill` step, with no wound: whose (a name), and the action's description."""

    victim: str
    how: str = ""

    def line(self) -> str:
        """What the request's message says of it."""
        said = f"- {self.victim}: {WHOLE_BODY}."
        if self.how:
            said += f' What it does, and all it does: "{self.how}".'
        return said + (
            " The blow itself is the end: tell it in a full paragraph of its own, and nothing more is done to them by"
            " the killer."
        )


def slain(o: Outcome) -> tuple[str, ...]:
    """The ids of those a `kill` step killed in `o`."""
    return tuple(e.who for e in o.of(EV.Damaged, cause=EV.KILL))


def killing_blow(kill: M.Overkill | None) -> str | None:
    """How far past death `kill` went, in words with no number (BANDS); None under the first band, or with no kill."""
    words = None if kill is None else next((w for least, w in BANDS if kill.share >= least), None)
    if words is None:
        return None
    return "the blow that killed them" + (f" ({kill.harm} harm) " if kill.harm else " ") + words


@dataclass(frozen=True, slots=True)
class Request:
    """What the model is given beside the fixed prompt (SYSTEM); `prompt()` is the user message."""

    style: str
    fighters: tuple[dict, ...]
    map_name: str | None
    last_lines: tuple[str, ...]
    turns: tuple[Turn, ...]
    earlier: int = 0
    standing: tuple[str, ...] = ()  # how each fighter stands before the first exchange ("Julia is down, ...")
    finishers: tuple[Finisher, ...] = ()  # the deaths the model makes finishers of
    place: str | None = None  # the map's description
    around: tuple[str, ...] = ()  # the map's features and the objects near the fighters ("the shelf", "a bottle")
    autopsies: tuple[Autopsy, ...] = ()  # the bodies the passage ends on
    aftermath: Aftermath | None = None  # what is done to a body after the rest (names)
    ruins: tuple[Ruin, ...] = ()  # the deaths of these exchanges whose killing went far past it
    wholes: tuple[Whole, ...] = ()  # the deaths of these exchanges that leave no wound (a `kill` step)
    deaths: tuple[D.Treatment, ...] = ()  # how each death of these exchanges is told, as dealt
    question: Question | None = None  # asked about the one autopsy of `autopsies`: the request is that alone

    def prompt(self) -> str:
        """The whole request as one text: the context, then the message."""
        return self.context() + "\n\n" + self.message()

    def context(self) -> str:
        """What stays the same through a fight (cached): the style, who the fighters are, the place."""
        out: list[str] = []
        if self.style:
            out += ["The setting's style:", self.style, ""]
        out.append("The fighters:")
        for names, f in grouped(self.fighters):
            about = ", ".join(
                ([str(f["kind"])] if f.get("kind") else []) + ([f"pronoun {f['pronoun']}"] if f.get("pronoun") else [])
            )
            out.append(f"- {', '.join(names)}" + (f" ({about})" if about else ""))
            out += [f"  {line}" for line in f.get("about", ())]
        if self.map_name or self.place:
            out += ["", "The place: " + ": ".join(x for x in (self.map_name, self.place) if x)]
        return "\n".join(out)

    def message(self) -> str:
        """What changes from one press to the next: a question's (Question.lines()) or a passage's (telling())."""
        return self.telling() if self.question is None else "\n".join(self.question.lines(self.autopsies[0]))

    def bodies(self) -> list[str]:
        """What the killings do to the bodies: the ones far past death, the ones that leave no wound."""
        out: list[str] = []
        if self.ruins:
            out += ["", "How far past death these killings went, the measure of the injuries:"]
            out += [r.line() for r in self.ruins]
        if self.wholes:
            out += ["", "These deaths leave the body whole:"]
            out += [w.line() for w in self.wholes]
        return out

    def telling(self) -> str:
        """What a passage is asked with: what is around, the story so far, the exchanges, what was picked."""
        out: list[str] = []
        if self.around:
            out.append("Around the fighters: " + ", ".join(self.around))
        if self.last_lines:
            out += [
                "",
                (
                    "The story so far, your last passages, oldest first (go on from where they left off; don't "
                    "repeat their words or images):"
                ),
                *(f"- {line}" for line in self.last_lines),
            ]
        alone = " and ".join(
            x for x, asked in (("the aftermath", self.aftermath), ("the close look", self.autopsies)) if asked
        )
        told_still = bool(alone) and not self.turns  # no exchange: what was picked is the passage
        if self.standing:
            when = "now" if told_still else "before the exchanges below"
            out += ["", f"Where things stand {when}:", *(f"- {s}" for s in self.standing)]
        out.append("")
        if self.earlier:
            out.append(f"Before these come {EARLIER}: where things stand already includes them; don't tell them.")
        if told_still:
            out.append(f"There is no exchange to narrate: the passage is {alone} alone, as things are now.")
        else:
            out.append("The exchanges to narrate, oldest first:" if len(self.turns) > 1 else "The exchange to narrate:")
        for k, t in enumerate(self.turns, 1):
            out.append(f"{k}. {t.summary}")
            if t.events:
                out.append(f"   Facts: {json.dumps(list(t.events), ensure_ascii=False)}")
        if self.finishers:
            out += [
                "",
                (
                    "Make these deaths finishers, each with a full paragraph of its own (the action, then the "
                    "finisher while they still live, then the death):"
                ),
            ]
            out += [
                f"- {f.killer} kills {f.victim} with {f.action}"
                + (f'; an idea to start from, to vary and never copy: "{f.idea}"' if f.idea else "")
                for f in self.finishers
            ]
        out += self.bodies()
        if self.deaths:
            out += ["", "How to tell each death, always from the side of the one who dies:"]
            out += [t.line() for t in self.deaths]
        if self.aftermath is not None:
            out += aftermath_lines(self.aftermath)
        for a in self.autopsies:
            out += a.lines()
        return "\n".join(out)


@dataclass(frozen=True, slots=True)
class Autopsy:
    """A body the passage ends on, how it looks in close detail: whose, and what it went through in the whole fight."""

    victim: str
    # the summary of each turn that hurt them, with the kinds of harm and how far past death the killing one went,
    # oldest first
    wounds: tuple[str, ...] = ()
    inside: str | None = None  # their `gore` material when it isn't blood
    state: str | None = None  # how they are now ("B is dead", "B is badly hurt, is bleeding")
    done: tuple[str, ...] = ()  # what earlier aftermaths did to the body (deeds())
    victim_id: str = ""
    dead: bool = False  # it closes on the cause of death

    def lines(self) -> list[str]:
        """What the request's message asks for it."""
        out: list[str] = []
        out += [
            "",
            f"End the passage with a close look at {self.victim}, in a long paragraph of its own, after all the rest.",
            "It is how they look right now, moments after the last thing that happened: all fresh, not dried or cold.",
            f"The line alone before it: {AUTOPSY_MARK.format(self.victim)}",
            *self.facts(),
        ]
        out.append("Tell the injuries part by part along the body, each part once, not in the order of these lists.")
        if self.dead:
            out.append(f"Its last words are the cause of death: what killed {self.victim}.")
        return out

    def facts(self) -> list[str]:
        """What is known of the body: how they are, what is inside, what they took and what was done to them since."""
        out: list[str] = []
        if self.state:
            out.append(f"Now {self.state}.")
        if self.inside:
            out.append(f"Where {self.victim} is opened there is {self.inside}, not blood.")
        if self.wounds:
            out += [f"What {self.victim} took through the fight, oldest first:", *(f"- {w}" for w in self.wounds)]
        if self.done:
            out += ["What was done to the body after death, oldest first:", *(f"- {d}" for d in self.done)]
        return out


@dataclass(frozen=True, slots=True)
class Asked:
    """A question the player asked about an autopsy and its answer, as the passage's log entry keeps it."""

    who: str  # the id of whose autopsy
    question: str
    answer: str
    model: str = ""


@dataclass(frozen=True, slots=True)
class Question:
    """A question on an autopsy already told: the passage it is in, its own text, what was asked about it before."""

    text: str
    passage: str
    body: str
    asked: tuple[Asked, ...] = ()

    def lines(self, a: Autopsy) -> list[str]:
        """The request's message: the facts of the autopsy `a`, what was told and answered, the question."""
        out = [f"There is no passage to write: this is a question about your close look at {a.victim}.", ""]
        out += a.facts()
        if self.passage != self.body:
            out += ["", "The passage you told, which ends on the close look:", self.passage]
        out += ["", f"Your close look at {a.victim}:", self.body]
        if self.asked:
            out += ["", "What you have already answered about it, oldest first:"]
            out += [f'- "{q.question}": {q.answer}' for q in self.asked]
        return [*out, "", f'The question: "{self.text}"', "Reply with the answer alone."]


def asked_of(entry: Mapping) -> tuple[Asked, ...]:
    """The questions asked about the autopsies of the narrated line `entry`, oldest first."""
    return tuple(Asked(**q) for q in entry.get("questions") or ())


def told_text(entry: Mapping, names: Mapping[str, str]) -> str:
    """The narrated line `entry` as the story so far has it: its text, then what was answered about its autopsies."""
    said = [f"(Asked more of {names.get(q.who, q.who)}, you answered: {q.answer})" for q in asked_of(entry)]
    return "\n".join([str(entry["text"]), *said])


def named(event: Event, names: Mapping[str, str]) -> dict:
    """An event's JSON (`Event.to_json()`) with every fighter id replaced by the fighter's name."""
    out = event.to_json()
    for f in dataclasses.fields(event):
        if "FighterId" not in str(f.type):
            continue
        key = "from" if f.name == "frm" else f.name
        value = out.get(key)
        if isinstance(value, str):
            out[key] = names.get(value, value)
        elif isinstance(value, list):
            out[key] = [names.get(v, v) if isinstance(v, str) else v for v in value]
    return out


def outcomes(session: Session, picks: Sequence[int]) -> list[Outcome | None]:
    """The outcomes of the entries `picks`, re-derived from the log."""
    return [o for o, _ in replayed(session, picks)]


def replayed(session: Session, picks: Sequence[int]) -> list[tuple[Outcome | None, dict[str, M.Overkill]]]:
    """The outcome of each of the entries `picks` and the overkill of those a hit killed in it, by id.

    Re-derived from the log: the states in memory, else one replay forward.
    """
    if not picks:
        return []
    entries = session.entries
    state: FightState = session.state_before(picks[0])
    wanted, out = set(picks), []
    for i in range(picks[0], picks[-1] + 1):
        if i > picks[0]:
            state = session.state_before(i) if session.kept(i) else S.apply_entry(state, entries[i - 1])
        if i in wanted:
            o = S.entry_outcome(state, entries[i])
            out.append((o, {} if o is None else M.overkills(state, o)))
    return out


STAT_WORDS = {
    "STR": "strength",
    "AGI": "agility",
    "END": "endurance",
    "TEC": "technique",
    "WIT": "wits",
    "NRV": "nerve",
}


def fighter(sheet: Mapping) -> dict:
    """A fighter as the model gets them: the name, the kind (the creature, else the creature type), the pronoun and
    `about`, who they are in a few lines: a creature's description and notes; a person's tier and style, notes, what
    makes them quick (initiative_reason) and the reasons for their stats, in words.
    """  # noqa: D205  the summary is one sentence over two lines
    creature = sheet.get("creature")
    out: dict = {
        "name": sheet.get("name", "?"),
        "kind": (creature or "").replace("_", " ") or sheet.get("creature_type"),
    }
    if sheet.get("pronoun"):
        out["pronoun"] = sheet["pronoun"]
    about: list[str] = []
    if creature:
        out["creature"] = creature
        about += [str(sheet[k]) for k in ("description", "notes") if sheet.get(k)]
    else:
        build = ", ".join(
            x for x in (sheet.get("tier"), f"fights as a {sheet['style']}" if sheet.get("style") else None) if x
        )
        if build:
            about.append(build[0].upper() + build[1:] + ".")
        if sheet.get("notes"):
            about.append(str(sheet["notes"]))
        if sheet.get("initiative_reason"):
            about.append(f"Quick to react: {sheet['initiative_reason']}")
        reasons = sheet.get("reasons") or {}
        said = [f"{STAT_WORDS.get(k, k)}: {v}" for k, v in reasons.items() if isinstance(v, str) and v.strip()]
        if said:
            about.append("Body and mind: " + "; ".join(said) + ".")
    if about:
        out["about"] = tuple(about)
    return out


def grouped(fighters: Sequence[dict]) -> list[tuple[list[str], dict]]:
    """The fighters with one entry per kind of creature (same creature, same profile: their names together), each
    person their own, in order of first appearance.
    """  # noqa: D205  the summary is one sentence over two lines
    out: list[tuple[list[str], dict]] = []
    seen: dict[tuple, int] = {}
    for f in fighters:
        key = (f["creature"], f.get("kind"), f.get("pronoun"), f.get("about")) if f.get("creature") else None
        if key is not None and key in seen:
            out[seen[key]][0].append(f["name"])
            continue
        if key is not None:
            seen[key] = len(out)
        out.append(([f["name"]], f))
    return out


STANDING_HP = {"hurt": "is hurt", "badly hurt": "is badly hurt", "barely standing": "is barely standing"}


def standing(state: FightState) -> tuple[str, ...]:
    """How everyone present stands in `state`, in words: dead, else how hurt and their conditions ("is on the
    ground", "is bleeding", "is pinned down by B"); "is unhurt" when nothing is said.
    """  # noqa: D205  the summary is one sentence over two lines
    names = {c["_id"]: c["name"] for c in state.scene()}
    out = []
    for c in state.scene():
        b = R.band(c)
        if b["dead"]:
            out.append(f"{c['name']} is dead")
            continue
        words = [STANDING_HP[b["hp_band"]]] if b["hp_band"] in STANDING_HP else []
        for cond in b["conditions"]:
            word = R.BEAT_COND.get(cond)
            if cond == "pinned" and b.get("pinned_by"):
                word = f"is pinned down by {names.get(b['pinned_by'], b['pinned_by'])}"
            if word and word not in words:
                words.append(word)
        if b.get("holding"):
            words.append(f"holds {b['holding']}")
        out.append(f"{c['name']} " + (", ".join(words) if words else "is unhurt"))
    return tuple(out)


def pick_idea(ideas: Sequence[Mapping], roll: Callable[[], float]) -> str | None:
    """One of `ideas` ({text, chance}), by one `roll()` against their chances in percent (absent: IDEA_CHANCE), else
    None: the chances are scaled down to leave at least FREE_MIN percent for no idea at all.
    """  # noqa: D205  the summary is one sentence over two lines
    chances = [float(i.get("chance") or IDEA_CHANCE) for i in ideas]
    total = sum(chances)
    if not total:
        return None
    scale = min(1.0, (100 - FREE_MIN) / total)
    at, r = 0.0, roll() * 100
    for idea, chance in zip(ideas, chances, strict=True):
        at += chance * scale
        if r < at:
            return idea["text"]
    return None


def ideas_of(state: FightState, actor: str, action: str) -> list[Mapping]:
    """The finisher ideas of `action` as `actor` plays it in `state`, of `actor`'s sheet, then the common ones their
    tags fit (R.common_finishers(): SystemExit for a malformed file). An entry naming a common one by `id` is that one,
    whatever its tags, with the entry's `chance` if it has one; each common one comes once, an unknown id is left out.
    """  # noqa: D205  the summary is one sentence over two lines
    a = M.action_of(state, actor, action) or {}
    sheet = state.defs.sheets.get(actor) or {}
    common = {f["id"]: f for f in R.common_finishers()}
    out: list[Mapping] = []
    taken = set()
    for idea in (*(a.get("finishers") or ()), *(sheet.get("finishers") or ())):
        ref = idea.get("id")
        if ref is None:
            out.append(idea)
        elif ref not in common:
            log.warning("narrator: no common finisher %r (%s, %s)", ref, actor, action)
        elif ref not in taken:
            taken.add(ref)
            out.append({**common[ref], **idea})
    return [*out, *(f for i, f in common.items() if i not in taken and R.finisher_fits(f, sheet))]


@dataclass(frozen=True, slots=True)
class Kill:
    """A death of the window that could be a finisher: who kills whom with what, and the ideas it could take."""

    killer: str
    victim: str
    action: str
    ideas: tuple[Mapping, ...] = ()
    victim_id: str = ""
    killer_id: str = ""
    entry: int = 0  # the index of the `act` entry in the log
    whole: bool = False  # by a `kill` step: never a finisher by chance


def kills(session: Session, picks: Sequence[int], outs: Sequence[Outcome | None]) -> tuple[Kill, ...]:
    """The deaths of the window an `act` entry's actor caused (the ones a finisher can be made of), in order."""
    out = []
    for i, o in zip(picks, outs, strict=True):
        if o is None or o.action is None or session.entries[i]["op"] != "act":
            continue
        name = o.names.get
        for e in o.events:
            if isinstance(e, EV.Died) and e.who != o.actor:
                ideas = tuple(ideas_of(session.state, o.actor, o.action))
                who, whom = name(o.actor, o.actor), name(e.who, e.who)
                out.append(Kill(who, whom, o.action_name or o.action, ideas, e.who, o.actor, i, e.who in slain(o)))
    return tuple(out)


def ends_fight(session: Session, kill: Kill) -> bool:
    """Whether `kill` left nobody to fight: no enemy of the killer's can act (a fixture doesn't count).

    As things stand when the next turn begins, so what a death brings in (a creature that splits) counts.
    """
    entries = session.entries
    after = next((i for i in range(kill.entry + 1, len(entries)) if entries[i]["op"] in PLAYED), None)
    state = session.state if after is None else session.state_before(after)
    scene = state.scene()
    killer = next((c for c in scene if c["_id"] == kill.killer_id), None)
    if killer is None:
        return False
    sides = dict(state.sides)
    return not any(R.can_act(c) and not R.fixed(c) and not R.allied(killer, c, sides) for c in scene)


def autopsies(
    session: Session, through: int, victims: Sequence[str], state: FightState | None = None, upto: int | None = None
) -> tuple[Autopsy, ...]:
    """The autopsies of `victims` (ids) as they are in `state` (None: now): every turn up to entry number `through`
    that hurt each, told or not, since the last edit by hand (edited_at()), and what the aftermaths told before entry
    `upto` did to them (deeds()).
    """  # noqa: D205  the summary is one sentence over two lines
    if not victims:
        return ()
    entries = session.entries
    since = edited_at(entries, through)
    picks = [i for i, e in enumerate(entries) if e["op"] in PLAYED and since < int(e.get("n", i + 1)) <= through]
    wounds: dict[str, list[str]] = {v: [] for v in victims}
    for o, over in replayed(session, picks):
        if o is None:
            continue
        for v, lines in wounds.items():
            hurt = [e for e in o.events if isinstance(e, EV.Damaged) and e.who == v and e.amount > 0]
            if hurt:
                kinds = dict.fromkeys(kind for e in hurt for kind, _ in e.parts)
                lines.append(N.summary(o) + (f" (harm: {', '.join(kinds)})" if kinds else ""))
                if (blow := killing_blow(over.get(v))) is not None:
                    lines[-1] += f"; {blow}"
                if v in slain(o):
                    lines[-1] += f"; {WHOLE_BODY}"
    sheets = session.state.defs.sheets
    state = session.state if state is None else state
    now = states_of(state)
    dead = {c["_id"] for c in state.scene() if R.dead(c)}
    return tuple(
        Autopsy(
            sheets[v].get("name", v),
            tuple(lines),
            M.gore_of(session.state, v).get("gore"),
            now.get(v),
            deeds(session, v, through, upto),
            v,
            v in dead,
        )
        for v, lines in wounds.items()
    )


def states_of(state: FightState) -> dict[str, str]:
    """How each fighter present stands in `state` (standing()), by id, the dead first."""
    scene = state.scene()
    said = dict(zip((c["_id"] for c in scene), standing(state), strict=True))
    return {c["_id"]: said[c["_id"]] for c in sorted(scene, key=lambda c: not R.dead(c))}


def finishers(
    session: Session, picks: Sequence[int], outs: Sequence[Outcome | None], chance: float, roll: Callable[[], float]
) -> tuple[tuple[Finisher, ...], tuple[str, ...]]:
    """The deaths of the window made finishers: each one an `act` entry's actor caused, kept when `roll()` (in [0, 1))
    falls under `chance` percent. Deaths with no killer (bleeding out, burning) are never finishers, nor those
    of a `kill` step (the player can still pick one). The last of them
    that ends the fight (ends_fight()) gets an autopsy: its victim's id comes second.
    """  # noqa: D205  the summary is one sentence over two lines
    out: list[Finisher] = []
    made: list[Kill] = []
    for k in kills(session, picks, outs):
        if not k.whole and roll() * 100 < chance:
            out.append(Finisher(k.killer, k.victim, k.action, pick_idea(k.ideas, roll)))
            made.append(k)
    last = next((k for k in reversed(made) if ends_fight(session, k)), None)
    return tuple(out), () if last is None else (last.victim_id,)


def request(
    session: Session,
    win: Window,
    style: str = "",
    map_name: str | None = None,
    *,
    finisher_chance: float = 0,
    roll: Callable[[], float] = random.random,
    upto: int | None = None,
    choices: Choices | None = None,
    recent: Sequence[Mapping] = (),
    pick: Callable[[Sequence[D.Treatment]], D.Treatment] = random.choice,
) -> Request:
    """The request for the window `win` of `session`'s log, in the setting's `style`, on the map `map_name`; each
    death a killer caused is made a finisher with `finisher_chance` percent (`roll()`: a number in [0, 1)). The story
    so far is the lines not hidden told before entry `upto` (a retry leaves out the line it rewrites), else all, but
    none of turns played before a fighter was edited by hand (edited_at()).
    Each death of the window a hit caused far past the death line says so (Ruin), finisher or not; one by a `kill` step
    with no finisher says the body is whole (Whole). Each death is dealt how it is told (deaths.deal(), by `pick`), away
    from the `recent` ones (deaths.recent()).
    A window of no turn (`win.still`) has no exchange, only what `choices` asks for.
    A turn told alone (`win.alone`) gets only the lines that end before it, and the scene as it was just after it.
    `choices` (the player's, `N`): its finishers replace the rolls, its aftermath and autopsy come after them; a rolled
    finisher that ends the fight has an autopsy unasked.
    """  # noqa: D205  the summary is one sentence over two lines
    entries = session.entries
    span = range(win.picks[0], win.picks[-1] + 1) if win.picks else ()
    played = [i for i in span if entries[i]["op"] in PLAYED]
    told = dict(zip(played, replayed(session, played), strict=True))
    by_entry = {i: o for i, (o, _) in told.items()}
    outs = [by_entry[i] for i in win.picks]
    now = state_at(session, win)
    choices = choices or Choices()
    chosen, after = choices.finishers, choices.aftermath
    autopsied = () if choices.autopsy is None else (choices.autopsy,)
    if chosen is None:
        chosen, ended = finishers(session, win.picks, outs, finisher_chance, roll)
        autopsied = (*(v for v in ended if v not in autopsied), *autopsied)
    sheets = session.state.defs.sheets
    ids = list(now.ids())
    for out in outs:
        ids += [i for i in (out.names if out is not None else {}) if i not in ids and i in sheets]
    names = {i: s.get("name", i) for i, s in sheets.items()}
    asked = {f.victim for f in chosen}
    turns: list[Turn] = []
    ruins: list[Ruin] = []
    wholes: list[Whole] = []
    detail_from = len(outs) - DETAIL_MAX  # the turns before it are given by their summary alone
    for k, (i, out) in enumerate(zip(win.picks, outs, strict=True)):
        between = played[played.index(win.picks[k - 1]) + 1 : played.index(i)] if k else ()
        turns += [Turn(TOLD_ALONE.format(N.summary(o))) for j in between if (o := by_entry[j]) is not None]
        if out is None:  # it no longer resolves (an edited sheet): left out
            continue
        given = {**names, **out.names}
        events = tuple(named(e, given) for e in out.events) if k >= detail_from else ()
        turns.append(Turn(N.summary(out), events))
        ruins += [
            Ruin(given.get(v, v), kill.share, kill.harm, out.names.get(v, v) in asked)
            for v, kill in told[i][1].items()
            if killing_blow(kill) is not None
        ]
        wholes += [
            Whole(given.get(v, v), out.description or "") for v in slain(out) if out.names.get(v, v) not in asked
        ]
    cut = edited_at(entries, win.through)  # a line from before an edit by hand isn't this story's
    lines = [e for e in remembered(entries, upto) if int(e.get("through") or 0) >= cut]
    if win.alone:  # nor is what was told of the turns after it
        lines = [e for e in lines if int(e.get("through") or 0) < number(entries, win.picks[0])]
    last = tuple(told_text(e, names) for e in lines[-CONTEXT_LINES:])
    first = session.state_before(win.picks[0]) if win.picks else session.state
    before = standing(first) if win.picks or win.still else ()
    if after is not None:
        done = deeds(session, after.target, win.through or 0, upto)
        after = Aftermath(names.get(after.who, after.who), names.get(after.target, after.target), after.text, done)
    return Request(
        style,
        tuple(fighter(sheets[i]) for i in ids),
        map_name,
        last,
        tuple(turns),
        win.earlier,
        before,
        tuple(chosen),
        session.state.defs.grid.get("description"),
        surroundings(first, now),
        autopsies(session, win.through or 0, autopsied, now, upto),
        after,
        tuple(ruins),
        tuple(wholes),
        D.deal(dying(session, win.picks, outs, finishers=chosen, ruins=ruins, wholes=wholes), recent, pick),
    )


def dying(
    session: Session,
    picks: Sequence[int],
    outs: Sequence[Outcome | None],
    *,
    finishers: Sequence[Finisher],
    ruins: Sequence[Ruin],
    wholes: Sequence[Whole],
) -> list[D.Dying]:
    """Every death of the turns `picks` (whose outcomes are `outs`), in order, with a killer or not: whose, and what it
    leaves them time and voice for.
    """  # noqa: D205  the summary is one sentence over two lines
    sheets = session.state.defs.sheets
    ideas = {f.victim: f.idea or "" for f in finishers}
    ended = {r.victim for r in ruins if r.share >= WHOLE_END and not r.finisher} | {w.victim for w in wholes}
    out = []
    for i, o in zip(picks, outs, strict=True):
        for e in () if o is None else o.of(EV.Died):
            name = o.names.get(e.who, e.who)
            aimed = (session.entries[i].get("command") or {}).get("spot") or o.spot or ""
            voiceless = bool(D.NO_VOICE.search(f"{aimed} {ideas.get(name, '')}"))
            out.append(D.Dying(e.who, name, D.kind_of(sheets.get(e.who) or {}), name in ended, voiceless))
    return out


def question_request(
    session: Session, k: int, who: str, text: str, *, style: str = "", map_name: str | None = None
) -> Request:
    """The request for the question `text` on the autopsy of fighter `who` in the narrated line `entries[k]`, given
    what that autopsy knew: the body as it was then, not as it is now. ValueError when the line has no such autopsy.
    """  # noqa: D205  the summary is one sentence over two lines
    entry = session.entries[k]
    told = next(p for p in passages(session) if p.entry == k)
    if who not in told.autopsies:
        msg = f"entry {entry.get('n')} has no autopsy of {who!r}"
        raise ValueError(msg)
    through = int(entry.get("through") or 0)
    then = session.state_before(through) if through < len(session.entries) else session.state
    sheets = session.state.defs.sheets
    asked = tuple(q for q in told.questions if q.who == who)
    return Request(
        style,
        tuple(fighter(sheets[i]) for i in then.ids()),
        map_name,
        (),
        (),
        place=session.state.defs.grid.get("description"),
        autopsies=autopsies(session, through, (who,), then, k),
        question=Question(text, told.text, told.autopsies[who], asked),
    )


def surroundings(*states: FightState) -> tuple[str, ...]:
    """The names of the map's features (unrevealed traps shown as floor) and of the objects on the ground within NEAR
    cells of a fighter standing in any of `states`, nearest map features first, each name once.
    """  # noqa: D205  the summary is one sentence over two lines
    grid = states[0].defs.grid
    if not grid.get("cells"):
        return ()
    spots = {p for s in states for c in s.scene() if (p := R.position(c)) is not None}
    if not spots:
        return ()
    found: dict[str, int] = {}
    for inst in R.features(grid, ())["instances"]:
        d = min(R.cell_dist(tuple(a[:2]), p) for a in inst["cells"] for p in spots)
        if d <= NEAR and d < found.get(inst["name"], NEAR + 1):
            found[inst["name"]] = d
    out = sorted(found, key=lambda n: found[n])
    for s in states:
        for o in s.ground:
            at, name = o.get("at"), o.get("name")
            if at and name and name not in out and min(R.cell_dist(tuple(at[:2]), p) for p in spots) <= NEAR:
                out.append(str(name))
    return tuple(out)


# --------------------------------------------------------------------------- the reply

Reply = LLM.Answer  # the passage, or the reason there is none (`unfit`: the model's doing, the line is dropped)


def check(text: str) -> str | None:
    """Why a (stripped) reply can't be recorded: empty; None when it can.

    The game's numbers and turns are kept out by the fixed prompt, not here: "she turns around" and a height in
    centimetres are prose; a slip is for a retry to fix, not a drop.

    No length limit: the request's token cap (llm.MAX_TOKENS) bounds a reply, and one cut off there is dropped.
    """
    if not text:
        return "empty"
    return None


class Provider(Protocol):
    """What writes the passage: `model` (recorded in the `tell` entry) and `write()`."""

    model: str

    def write(self, request: Request) -> Reply:
        """The passage for `request`, or why there is none (never raises for a failure of the model)."""
        ...


class AnthropicProvider:
    """The narrator on Claude (llm.Client): the fixed prompt, then the request; the model as llm.model_name()."""

    def __init__(self, client: LLM.Client | None = None) -> None:
        """The provider over `client` (None: a Client of llm.model_name(), its SDK client made at the first call)."""
        self.client = client or LLM.Client()

    @property
    def model(self) -> str:
        """The model asked."""
        return self.client.model

    @model.setter
    def model(self, model: str) -> None:
        """Ask `model` from now on (the one picked in the panel)."""
        self.client.model = model

    def write(self, request: Request) -> Reply:
        """One request to the model."""
        return self.client.ask(SYSTEM, request.message(), request.context())


@dataclass
class ScriptedProvider:
    """A provider for tests: its `answers` in order (a text, or a Reply), the requests it got in `requests`."""

    answers: list[str | Reply] = field(default_factory=list)
    model: str = SCRIPTED_MODEL
    requests: list[Request] = field(default_factory=list)

    def write(self, request: Request) -> Reply:
        """The next answer (a reason when none is left)."""
        self.requests.append(request)
        if not self.answers:
            return Reply(None, "no scripted answer left")
        got = self.answers.pop(0)
        return got if isinstance(got, LLM.Answer) else Reply(got)


def default_provider() -> Provider:
    """The provider a fight uses when nothing gives it another: Claude (tests never reach it: conftest's guard)."""
    return AnthropicProvider()


def narrate(provider: Provider, req: Request) -> Reply:
    """The passage `provider` writes for `req`, stripped and checked; a reply that fails a check is `unfit`."""
    reply = provider.write(req)
    if reply.text is None:
        return reply
    text = reply.text.strip()
    if why := check(text):
        return Reply(None, why, unfit=True)
    return Reply(text)


def split_autopsies(text: str, asked: Sequence[Autopsy], *, alone: bool = False) -> tuple[str, dict[str, str]]:
    """A passage without the marks before its autopsies (AUTOPSY_MARK), and each autopsy `asked` for, by fighter id.

    An autopsy runs from its mark to the next one, or the end. A name nobody was asked of takes the first one left.
    With no mark at all, the last paragraphs, one for each asked (last_paragraphs(); `alone`: nothing else was asked).
    """
    marks = list(AUTOPSY_LINE.finditer(text))
    if not marks:
        return text, last_paragraphs(text, [a.victim_id for a in asked], alone=alone)
    parts = [text[: marks[0].start()].strip()]
    found: dict[str, str] = {}
    left = list(asked)
    for m, end in zip(marks, [*(n.start() for n in marks[1:]), len(text)], strict=True):
        body = text[m.end() : end].strip()
        parts.append(body)
        a = next((a for a in left if a.victim.lower() == m.group(1).lower()), left[0] if left else None)
        if a is not None and body:
            left.remove(a)
            found[a.victim_id] = body
    return "\n\n".join(p for p in parts if p), found


def last_paragraphs(text: str, ids: Sequence[str], *, alone: bool) -> dict[str, str]:
    """The last paragraphs of `text`, one for each of `ids` in order: none when it hasn't as many, nor when they would
    be the whole of a passage that tells something else too (not `alone`).
    """  # noqa: D205  the summary is one sentence over two lines
    paras = [p.strip() for p in PARAGRAPHS.split(text) if p.strip()]
    return dict(zip(ids, paras[-len(ids) :], strict=True)) if ids and len(paras) >= len(ids) + (not alone) else {}


def aftermath_lines(a: Aftermath) -> list[str]:
    """What the request's message asks for an aftermath (its fighters by name)."""
    out = [
        "",
        (
            "After all that, and before any close look, tell this aftermath in a full paragraph of its own. What "
            "happens, to vary in the telling and never copy:"
        ),
        f'- {a.who}, to the body of {a.target}: "{a.text}"',
    ]
    if a.earlier:
        out += [f"Already done to the body of {a.target}, oldest first:", *(f"- {d}" for d in a.earlier)]
    return out


def finisher_note(f: Finisher) -> str:
    """The panel's note of a finisher asked for: who kills whom, the idea given or that the model invents it."""
    idea = f'the idea "{f.idea}"' if f.idea else "no idea: the narrator invents it"
    return f"Finisher asked: {f.killer} kills {f.victim} with {f.action}, {idea}"


def aftermath_note(a: Aftermath) -> str:
    """The panel's note of an aftermath asked for (its fighters by name)."""
    return f'Aftermath asked: {a.who}, to the body of {a.target}: "{a.text}"'


def autopsy_note(a: Autopsy) -> str:
    """The panel's note of an autopsy asked for."""
    return f"Autopsy asked: {a.victim}"


@dataclass(frozen=True, slots=True)
class Passage:
    """A narrated line as the narration panel shows it: the numbers of its first and last turn (None: not known), its
    text, the autopsies in it (fighter id -> text, each a part of the text), what was asked for, the model.
    """  # noqa: D205  the summary is one sentence over two lines

    entry: int  # its index in the log
    text: str
    first: int | None = None
    last: int | None = None
    still: bool = False  # about no turn: how things were after the last one
    autopsies: Mapping[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    model: str = ""
    why: str | None = None  # why it is told no more (session.REWRITTEN, TAKEN_BACK); None: it still is
    hidden: bool = False  # out of sight: told no more and not restored, or hidden by the player
    questions: tuple[Asked, ...] = ()  # what was asked about its autopsies, oldest first

    def title(self) -> str:
        """The turns it is about: "Turn 4", "Turns 2-5", "After turn 5"."""
        if self.last is None:
            return "Earlier turns"
        if self.still:
            return f"After turn {self.last}" if self.last else "Before the first turn"
        return f"Turn {self.last}" if self.first == self.last else f"Turns {self.first}-{self.last}"

    def order(self) -> tuple:
        """Its place in the story: by its last turn; about no turn after the ones that are; told no more first."""
        last = self.last or 0
        return last, self.still, self.first or last, self.why is None, self.entry


def turn_span(session: Session, win: Window) -> list[int] | None:
    """The numbers of the first and last turn `win` covers; about no turn, the last one played before it (0: none)."""
    played = played_turns(session)
    if win.picks:
        nos = [p.no for p in played if p.entry in win.picks]
        return [nos[0], nos[-1]]
    if win.through is None:
        return None
    last = next((p.no for p in reversed(played) if number(session.entries, p.entry) <= win.through), 0)
    return [last, last]


def passages(session: Session) -> list[Passage]:
    """Every narrated line of the log, the ones rewritten or taken back too, in the story's order (Passage.order())."""
    out = []
    for i, e in enumerate(session.entries):
        if e["op"] not in {S.TELL_OP, S.SHELVED_OP}:
            continue
        shelved = e["op"] == S.SHELVED_OP
        span = e.get("turns")
        if span is None and not shelved:  # told before its turns were recorded (a shelved one's may be gone)
            span = turn_span(session, retold_window(session.entries, i))
        text = str(e["text"])
        found = e.get("autopsies")
        if found is None:
            alone = bool(e.get("still")) and not e.get("aftermath")
            found = last_paragraphs(text, [e["autopsy"]] if e.get("autopsy") else [], alone=alone)
        first, last = span or (None, None)
        notes, why = tuple(e.get("notes") or ()), e.get("why") if shelved else None
        still, model = bool(e.get("still")), str(e.get("model") or "")
        out.append(Passage(i, text, first, last, still, found, notes, model, why, S.is_hidden(e), asked_of(e)))
    return sorted(out, key=Passage.order)


def last_autopsy(told: Sequence[Passage], body: str) -> tuple[Passage, str] | None:
    """The latest autopsy of fighter `body` in the passages `told` (passages()) and its text; None without one.

    Neither a hidden one nor one whose turns were taken back.
    """
    seen = (p for p in reversed(told) if not p.hidden and p.why != S.TAKEN_BACK)
    return next(((p, p.autopsies[body]) for p in seen if body in p.autopsies), None)


def remembered(entries: Sequence[Mapping], upto: int | None = None) -> list[Mapping]:
    """The narrated lines the narrator goes on from, oldest first: the ones told before entry `upto` (None: all) and
    not hidden, and each rewritten one the player restored, after the lines that end where it does.
    """  # noqa: D205  the summary is one sentence over two lines

    def through(e: Mapping) -> int:
        return int(e.get("through") or 0)

    out = [e for e in entries[:upto] if e["op"] == S.TELL_OP and not S.is_hidden(e)]
    for e in entries:
        if e["op"] != S.SHELVED_OP or e["why"] != S.REWRITTEN or S.is_hidden(e):
            continue
        if upto is None or through(e) < through(entries[upto]):  # a shelved line is logged late: its turns say when
            out.insert(next((i for i, t in enumerate(out) if through(t) > through(e)), len(out)), e)
    return out
