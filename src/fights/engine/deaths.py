"""How the narrator tells each death (llm-narration): a treatment dealt by dice, not left to the model's habits.

A `Treatment` has four parts, all of them about the one who dies: the way in (what of them the telling follows), how
they meet it, the pace and what it ends on. `deal()` picks one among those that fit who dies and how (`Dying`), away
from the ones dealt lately and further still from the ones dealt to the same fighter. The passage's `tell` entry keeps
what was dealt (`deaths`), and `recent()` reads it back from the logs of the last fights: the parts' keys alone, never
old prose, which the model would copy. The parts are dealt; the wound and the facts always win over them (the
narrator's fixed prompt says so).
"""

from __future__ import annotations

import json
import logging
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import paths
from fights.engine import session as S

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

log = logging.getLogger(__name__)

# each part's choices: its key in the log, what the request says of it
WAYS = {
    "body": "one part of their body, the one that fails, from the first of it to the last",
    "senses": "what they see, hear and feel, as it narrows or goes wrong",
    "intent": "the thing they were trying to do, which they are still trying to finish",
    "understanding": "what they understand of it: the moment they know, or that they never do",
    "voice": "their voice: what they say, try to say or refuse to say",
    "theirs": "something of their own, a habit, a skill or a trait from their profile, that comes out at the end",
}
RESPONSES = {
    "fights": "they fight it to the last",
    "bargains": "they bargain or plead, in their own manner",
    "disbelieves": "they refuse to believe it",
    "rages": "they rage at what is killing them",
    "stubborn": "they go quiet and stubborn",
    "caught": "it is on them before they can answer it",
}
PACES = {
    "sudden": "sudden, over almost before it is told",
    "drawn": "drawn out, no moment of it skipped",
    "cut": "running on, then over in the middle of what they were doing",
}
ENDINGS = {
    "act": "the last thing they do on purpose",
    "perception": "the last thing they perceive",
    "settling": "their body as it comes to rest",
    "mid_gesture": (
        "a gesture of theirs that doesn't get where it was going, told in a whole sentence, no stillness after it"
    ),
}
PARTS = {"way": WAYS, "response": RESPONSES, "pace": PACES, "ending": ENDINGS}

PERSON, BEAST, MACHINE = "person", "beast", "machine"  # what kind of mind dies: which choices are theirs
MACHINE_TAGS = frozenset({"machine", "trap"})
PERSON_TAGS = frozenset({"male", "female"})
KINDS = {  # what each kind can have (a person: everything)
    BEAST: {"way": {"body", "senses", "intent"}, "response": {"fights", "rages", "stubborn", "caught"}},
    MACHINE: {
        "way": {"body", "intent"},
        "response": {"stubborn", "caught"},
        "ending": {"act", "settling", "mid_gesture"},
    },
}
INSTANT = {  # a blow that is itself the end leaves no time for the rest
    "way": {"body", "senses", "understanding", "theirs", "intent"},
    "response": {"caught", "disbelieves", "stubborn"},
    "pace": {"sudden", "cut"},
}
NO_VOICE = re.compile(r"\b(throat|neck|jaw|mouth|face|head|skull|teeth|tongue)\b", re.IGNORECASE)
CLASHES = (  # pairs of choices that contradict each other
    {"voice", "caught"},
    {"caught", "drawn"},
    {"bargains", "sudden"},
    {"settling", "cut"},
    {"drawn", "mid_gesture"},
)
OWN_WEIGHT = 3  # a choice dealt before to the same fighter counts this many times one dealt to another
FRESH = 4  # one of the freshest quarter of the treatments that fit is dealt
FIGHTS_READ = 40  # the last fights whose logs are read
DEATHS_READ = 24  # the last deaths that count


@dataclass(frozen=True, slots=True)
class Dying:
    """Who dies (`who` an id, `name`), what kind of mind they have, and what their death allows."""

    who: str
    name: str
    kind: str = PERSON
    instant: bool = False  # the blow itself is the end
    voiceless: bool = False  # the wound is where the voice comes from

    def fits(self, part: str, key: str) -> bool:
        """Whether the choice `key` of `part` can be theirs."""
        if self.voiceless and key == "voice":
            return False
        limits = [KINDS.get(self.kind, {})] + ([INSTANT] if self.instant else [])
        return all(key in one[part] for one in limits if part in one)


@dataclass(frozen=True, slots=True)
class Treatment:
    """How one death is told: a choice of each of PARTS, by key."""

    who: str
    name: str
    way: str
    response: str
    pace: str
    ending: str

    def record(self) -> dict:
        """What the `tell` entry keeps of it."""
        return {"who": self.who, **{part: getattr(self, part) for part in PARTS}}

    def line(self) -> str:
        """What the request's message says of it."""
        return (
            f"- {self.name}: follow {WAYS[self.way]}; {RESPONSES[self.response]}; the pace: {PACES[self.pace]}; "
            f"end on {ENDINGS[self.ending]}."
        )


def kind_of(sheet: Mapping) -> str:
    """What kind of mind the fighter of `sheet` has, by its tags: a machine, a person, else a beast.

    A sheet that is no creature's is a person's, whatever its tags don't say.
    """
    tags = set(sheet.get("tags") or ())
    if tags & MACHINE_TAGS:
        return MACHINE
    return PERSON if tags & PERSON_TAGS or not sheet.get("creature") else BEAST


def fitting(d: Dying) -> list[Treatment]:
    """Every treatment that fits the death `d`."""
    keys = {part: [k for k in choices if d.fits(part, k)] for part, choices in PARTS.items()}
    return [
        Treatment(d.who, d.name, w, r, p, e)
        for w in keys["way"]
        for r in keys["response"]
        for p in keys["pace"]
        for e in keys["ending"]
        if not any(clash <= {w, r, p, e} for clash in CLASHES)
    ]


def staleness(t: Treatment, before: Sequence[Mapping]) -> float:
    """How worn `t` is after the deaths `before` (records, newest first): each part already dealt adds the more, the
    more recent it is, and OWN_WEIGHT times as much when it was the same fighter's.
    """  # noqa: D205  the summary is one sentence over two lines
    worn = 0.0
    for part in PARTS:
        for i, d in enumerate(before):
            if d.get(part) == getattr(t, part):
                worn += (OWN_WEIGHT if d.get("who") == t.who else 1) / (i + 1)
    return worn


def deal(
    dying: Iterable[Dying],
    before: Sequence[Mapping] = (),
    pick: Callable[[Sequence[Treatment]], Treatment] = random.choice,
) -> tuple[Treatment, ...]:
    """A treatment for each death of `dying`, one of the freshest that fit it after the deaths `before` (newest first)
    and those dealt here before it. `pick` chooses among them.
    """  # noqa: D205  the summary is one sentence over two lines
    past = list(before)
    out = []
    for d in dying:
        worn = {t: staleness(t, past) for t in fitting(d)}
        most = sorted(worn.values())[(len(worn) - 1) // FRESH]
        t = pick([x for x, w in worn.items() if w <= most])
        out.append(t)
        past.insert(0, t.record())
    return tuple(out)


def dealt(entries: Iterable[Mapping]) -> list[dict]:
    """The treatments the narrated lines of `entries` were told with, newest first.

    A line rewritten or taken back counts: the player has read it.
    """
    out = [
        d
        for e in entries
        if e.get("op") in {S.TELL_OP, S.SHELVED_OP}
        for d in e.get("deaths") or ()
        if isinstance(d, dict)
    ]
    return out[::-1]


def recent(entries: Iterable[Mapping], folder: Path | None = None, root: Path | None = None) -> list[dict]:
    """The last DEATHS_READ treatments dealt, newest first: those of `entries` (the fight at hand, whose folder is
    `folder`), then those of the last FIGHTS_READ other fights under `root` (None: the saves). A log that can't be
    read counts for nothing.
    """  # noqa: D205  the summary is one sentence over two lines
    out = dealt(entries)
    here = None if folder is None else (folder / S.COMMANDS).resolve()
    try:
        logs = [p for p in Path(root or paths.SAVES).glob(f"**/{S.COMMANDS}") if p.resolve() != here]
        logs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError as e:
        log.warning("narrator: the last fights can't be listed: %s", e)
        return out[:DEATHS_READ]
    for path in logs[:FIGHTS_READ]:
        if len(out) >= DEATHS_READ:
            break
        try:
            with path.open(encoding="utf-8") as lines:
                out += dealt([e for x in lines if '"deaths"' in x and isinstance(e := json.loads(x), dict)])
        except (OSError, ValueError) as e:
            log.warning("narrator: %s can't be read: %s", path, e)
    return out[:DEATHS_READ]
