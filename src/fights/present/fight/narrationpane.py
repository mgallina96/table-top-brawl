"""The narration panel (`s`): the narrator's passages beside the fight, apart from the log (llm-narration).

`pane()` draws what `narrator.passages()` reads from the fight's log, in the story's order: each passage under the
turns it is about and the model that wrote it, its autopsies boxed (a colour of their own). The hidden ones (rewritten,
taken back, or hidden with their button) are left out until `v` shows them, dimmed; each passage has a button that hides
or restores it (`toggle()`), kept in the log, and each autopsy in sight one that asks a question on it
(`ask_target()`), over the answers so far. `narration_width()` is the room the panel takes: beside the fight
when the fight keeps BESIDE_MIN columns, else none, and the panel takes the whole screen while it has the focus.
Nothing is kept here: the fight holds whether the panel is open (`narration_on`) and whether it shows them all
(`narration_all`).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import narrator as NR
from fights.engine.session import REWRITTEN, TAKEN_BACK, is_hidden
from fights.present import kit as K
from fights.present.fight.askpanel import answers
from fights.present.fight.keys import STORY, panel_keys
from fights.present.map.draw import NARROW

if TYPE_CHECKING:
    from fights.present.fight.logic import FightLogic

NARRATION = STORY
SHARE, WIDTH_MIN, WIDTH_MAX = 0.38, 46, 88  # the panel's width (columns): a line no longer than reads well
BESIDE_MIN = NARROW  # columns the fight keeps beside it (its map hides under that)
EMPTY = "Nothing told yet: N tells the turns so far, or what you pick"
ALL_HIDDEN = "Every passage is hidden: v shows them"
WRITING = "The narrator is writing..."
WHY = {REWRITTEN: "rewritten", TAKEN_BACK: "turns taken back"}
BY_HAND = "hidden"  # the note of one hidden with its button
HIDE, RESTORE = "Hide", "Restore"
BUTTON = "hide"  # the end of a passage's button's id
ASK = "Ask about it"  # no tooltip: it would hang over the answer
ASK_ID = re.compile(r"told(\d+)ask(\d+)")  # an autopsy's button: its passage's log index, its place in pieces()
HEAD_STYLE = "bold #ffc27a"
AUTOPSY_LOOK = {"border": "round $error", "background": "$error 12%"}
SHELVED_LOOK = {"border": "round $secondary"}


def narration_width(columns: int) -> int:
    """The panel's width beside the fight on a screen of `columns` (0: no room for both)."""
    room = columns - BESIDE_MIN
    return 0 if room < WIDTH_MIN else min(room, WIDTH_MAX, max(WIDTH_MIN, int(SHARE * columns + 0.5)))


def passage_id(entry: int) -> str:
    """The id of the component of the passage at log index `entry`."""
    return f"told{entry}"


def button_entry(cid: str | None) -> int | None:
    """The log index of the passage whose button is component `cid`; None when it isn't one."""
    number = (cid or "").removeprefix("told").removesuffix(BUTTON)
    return int(number) if number.isdecimal() and cid == f"{passage_id(int(number))}{BUTTON}" else None


def inside(cid: str | None) -> bool:
    """Whether component `cid` is the panel or a button in it."""
    return cid == NARRATION.id or button_entry(cid) is not None or ASK_ID.fullmatch(cid or "") is not None


def ask_target(fight: FightLogic, cid: str | None) -> tuple[int, str] | None:
    """The log index of the passage and the fighter whose autopsy's Ask is component `cid`; None when it isn't one."""
    if (m := ASK_ID.fullmatch(cid or "")) is None:
        return None
    entry, n = int(m[1]), int(m[2])
    told = next((p for p in NR.passages(fight.session) if p.entry == entry), None)
    who = next((who for i, (who, _) in enumerate(pieces(told)) if i == n), None) if told is not None else None
    return None if who is None else (entry, who)


def answer_id(fight: FightLogic, entry: int, who: str) -> str:
    """The id of the component of the last answer on the autopsy of `who` in the passage at log index `entry`."""
    told = next(p for p in NR.passages(fight.session) if p.entry == entry)
    n = next((i for i, (w, _) in enumerate(pieces(told)) if w == who), 0)
    return f"{passage_id(entry)}said{n}x{sum(q.who == who for q in told.questions) - 1}"


def toggle(fight: FightLogic, entry: int) -> None:
    """The passage at log index `entry` hidden, or restored when it was."""
    session = fight.session
    session.hide(entry, on=not is_hidden(session.entries[entry]))


def shown(fight: FightLogic) -> tuple[list[NR.Passage], int]:
    """The passages the panel shows, in the story's order, and how many are hidden (shown or not)."""
    every = NR.passages(fight.session)
    told = [p for p in every if not p.hidden]
    return (every if fight.narration_all else told), len(every) - len(told)


def pieces(p: NR.Passage) -> list[tuple[str | None, str]]:
    """Passage `p`'s text cut up in order: (None, prose) and (a fighter's id, their autopsy)."""
    out: list[tuple[str | None, str]] = []
    rest = p.text
    for who, text in sorted(p.autopsies.items(), key=lambda kv: p.text.rfind(kv[1])):
        before, found, after = rest.rpartition(text)
        if not found:
            continue
        out += [(None, before.strip()), (who, text)]
        rest = after
    return [(who, text) for who, text in (*out, (None, rest.strip())) if text]


def passage(fight: FightLogic, p: NR.Passage) -> K.Column:
    """One passage: its turns, model and button, what was asked for, its prose and its autopsies."""
    dim = "dim" if p.hidden else ""
    head = Text(p.title(), style="dim bold" if p.hidden else HEAD_STYLE)
    if p.model:
        head.append(f"  {p.model.removeprefix('claude-')}", "dim not bold")
    if p.why or p.hidden:
        head.append(f"  ({WHY.get(p.why, p.why) if p.why else BY_HAND})", "dim not bold italic")
    cid = passage_id(p.entry)
    button = K.Button(
        label=RESTORE if p.hidden else HIDE,
        compact=True,
        id=f"{cid}{BUTTON}",
        tooltip="Bring this passage back" if p.hidden else "Hide this passage: the narrator forgets it, v shows it",
        style={"width": "auto", "min-width": "6"},
    )
    title = K.Static(head, id=f"{cid}head", style={"width": "1fr", "height": "auto"})
    items: list[K.Component] = [K.Row(title, button, style={"height": "auto"})]
    if p.notes:
        items.append(K.Static(Text("\n".join(p.notes), style="dim italic"), id=f"{cid}notes"))
    sheets = fight.session.state.defs.sheets
    for n, (who, text) in enumerate(pieces(p)):
        line = K.Static(Text(text, style=dim), id=f"{cid}text{n}", style={"height": "auto"})
        if who is None:
            items.append(line)
            continue
        body: list[K.Component] = [line, *answers([q for q in p.questions if q.who == who], f"{cid}said{n}x", dim)]
        if not p.hidden and p.why != TAKEN_BACK:  # its turns are gone: nothing left to answer from
            body.append(
                K.Button(
                    label=ASK,
                    compact=True,
                    id=f"{cid}ask{n}",
                    style={"width": "auto", "min-width": "14", "margin": "1 0 0 0"},
                )
            )
        items.append(
            K.Pane(
                title=f"Autopsy: {(sheets.get(who) or {}).get('name', who)}",
                body=tuple(body),
                id=f"{cid}autopsy{n}",
                classes="",
                style={"height": "auto", "padding": "0 1", **(SHELVED_LOOK if p.hidden else AUTOPSY_LOOK)},
            )
        )
    return K.Column(*items, id=cid, style={"height": "auto", "margin": "0 0 1 0"})


def pane(fight: FightLogic, width: str, *, on: bool) -> K.Pane:
    """The panel, `width` wide (`on` False: hidden, and nothing is read)."""
    body: list[K.Component] = []
    hidden = 0
    if on:
        told, hidden = shown(fight)
        body = [passage(fight, p) for p in told]
        if fight.teller.busy:
            body.append(K.Static(Text(WRITING, style="dim italic"), id="toldwriting"))
        elif not body:
            body.append(K.Static(Text(ALL_HIDDEN if hidden else EMPTY, style="dim"), id="toldempty"))
    said = ("v hides {}" if fight.narration_all else "{} hidden (v)").format(hidden) if hidden else ""
    return K.Pane(
        title=NARRATION.title,
        key=NARRATION.key,
        keys=panel_keys(NARRATION),
        subtitle=said,
        body=tuple(body),
        id=NARRATION.id,
        scroll=True,
        style={
            "width": width,
            "height": "1fr",
            "padding": "0 1",
            "background": "$surface",
            "scrollbar-size-vertical": "1",
            **({} if on else {"display": "none"}),
        },
    )
