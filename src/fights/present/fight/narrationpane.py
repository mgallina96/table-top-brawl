"""The narration panel (`V`): the narrator's passages beside the fight, apart from the log (llm-narration).

`pane()` draws what `narrator.passages()` reads from the fight's log, in the story's order: each passage under the
turns it is about and the model that wrote it, its autopsies boxed (a colour of their own). The ones rewritten or
taken back are left out until `X` shows them, dimmed. `narration_width()` is the room the panel takes: beside the fight
when the fight keeps BESIDE_MIN columns, else none, and the panel takes the whole screen while it has the focus.
Nothing is kept here: the fight holds whether the panel is open (`narration_on`) and whether it shows them all
(`narration_all`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import narrator as NR
from fights.engine.session import REWRITTEN, TAKEN_BACK
from fights.present import kit as K
from fights.present.keys import Panel
from fights.present.map.draw import NARROW

if TYPE_CHECKING:
    from fights.present.fight.logic import FightLogic

NARRATION = Panel("narration", "Narration", "V")
SHARE, WIDTH_MIN, WIDTH_MAX = 0.38, 46, 88  # the panel's width (columns): a line no longer than reads well
BESIDE_MIN = NARROW  # columns the fight keeps beside it (its map hides under that)
EMPTY = "Nothing told yet: l tells the turns so far, L lets you choose what is told"
ALL_HIDDEN = "Every passage was taken back: X shows them"
WRITING = "The narrator is writing..."
WHY = {REWRITTEN: "rewritten", TAKEN_BACK: "turns taken back"}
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


def shown(fight: FightLogic) -> tuple[list[NR.Passage], int]:
    """The passages the panel shows, in the story's order, and how many are told no more (shown or not)."""
    every = NR.passages(fight.session)
    told = [p for p in every if p.why is None]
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
    """One passage: its turns and model, what was asked for, its prose and its autopsies."""
    dim = "dim" if p.why else ""
    head = Text(p.title(), style="dim bold" if p.why else HEAD_STYLE)
    if p.model:
        head.append(f"  {p.model.removeprefix('claude-')}", "dim not bold")
    if p.why:
        head.append(f"  ({WHY.get(p.why, p.why)})", "dim not bold italic")
    cid = passage_id(p.entry)
    items: list[K.Component] = [K.Static(head, id=f"{cid}head")]
    if p.notes:
        items.append(K.Static(Text("\n".join(p.notes), style="dim italic"), id=f"{cid}notes"))
    sheets = fight.session.state.defs.sheets
    for n, (who, text) in enumerate(pieces(p)):
        line = K.Static(Text(text, style=dim), id=f"{cid}text{n}", style={"height": "auto"})
        if who is None:
            items.append(line)
            continue
        items.append(
            K.Pane(
                title=f"Autopsy: {(sheets.get(who) or {}).get('name', who)}",
                body=(line,),
                id=f"{cid}autopsy{n}",
                classes="",
                style={"height": "auto", "padding": "0 1", **(SHELVED_LOOK if p.why else AUTOPSY_LOOK)},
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
    said = ("X hides {}" if fight.narration_all else "{} hidden (X)").format(hidden) if hidden else ""
    return K.Pane(
        title=NARRATION.title,
        key=NARRATION.key,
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
