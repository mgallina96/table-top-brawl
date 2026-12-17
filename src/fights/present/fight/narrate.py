"""The fight screen's narrator key, free of Textual (llm-narration): `l` asks for a passage about the recent turns.

`Narrate.press()` snapshots the window (narrator.window()) and builds the request on the screen's thread, then runs the
provider in the worker `narrate`; play goes on meanwhile, one request at a time. `arrived()` records a line that passed
the checks as a `tell` entry, with the numbers of its turns, its autopsies and what was asked for, writes it to
narration.txt under the round and shows it in the narration panel (narrationpane.py; the log has none of it). A reply
whose turns were taken back meanwhile (the entry its window ended at is no longer in the log) is dropped. Pressed when
nothing was played since the last line, `l` is a retry: the same turns asked again, and the new line replaces the last
one in the log of commands and narration.txt, with what was picked for it (the old one is shelved: X shows it in the
panel). `L` opens the panel (narratepanel.py), which offers the turns `l` would tell, no turn at all, the last passage
again or any one turn (`offers()`), and gives back the one picked with its narrator.Choices. The model is the
provider's (llm.model_name()) until another is picked in that panel: `use_model()` keeps it for the rest of the fight.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fights.engine import narrator as NR
from fights.engine import settings as SET
from fights.engine.session import TELL_OP, ReplayError

if TYPE_CHECKING:
    from fights.present.fight.owner import Fight

WORKER = "narrate"
STILL_WRITING = "The narrator is still writing"
NOTHING_NEW = "Nothing new to narrate"
ASKED = "The narrator is writing"
DROPPED = "The narrator's line didn't fit and was dropped"
UNDONE = "The narrator's line was dropped: its turns were taken back"
RETRYING = "The narrator is rewriting its passage"
RETRY_GONE = "The narrator's line was dropped: the passage it rewrites was taken back"
RECENT, STILL, SAME = "recent", "still", "same"  # the panel's offers that aren't one turn
SINCE = "Everything since the last passage (turns: {})"
NO_TURN = "No turn: an aftermath or an autopsy alone"
AGAIN = "The last passage again"
HAS_PASSAGE = " (told: writes its passage again)"
NOTE_STYLE = "dim"
FAILED = "The narrator couldn't write: {}"
WARNING = "warning"

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Offer:
    """What a passage can be about, as the panel lists it: the window, the line it rewrites, what was picked for it."""

    id: str
    label: str
    win: NR.Window
    retry: int | None = None  # the index of the `tell` entry rewritten (None: a new passage)
    turn: int | None = None  # the number of the one turn it is about
    choices: NR.Choices = field(default_factory=NR.Choices)


class Narrate:
    """The narrator key's flow for a fight: the window, the request in a worker, the line recorded and shown."""

    def __init__(self, fight: Fight) -> None:
        """The narrator of `fight` (its provider: `fight.narrator`, else narrator.default_provider() at first use)."""
        self.fight = fight
        self.busy = False  # a request is out
        self.custom = ""  # the last finisher the player wrote, offered again (never saved on a sheet)
        self.after = ""  # the last aftermath they wrote, likewise

    def provider(self) -> NR.Provider:
        """The fight's provider: the one it was given (`narrator`), else Claude, made once."""
        f = self.fight
        if getattr(f, "narrator", None) is None:
            f.narrator = NR.default_provider()
        return f.narrator

    def use_model(self, model: str) -> None:
        """Ask `model` from now on (picked in the panel); the one in use changes nothing: the settings still say it."""
        provider = self.provider()
        if model != provider.model:
            provider.model = model

    def press(self, *, choose: bool = False) -> None:
        """`l`: a request for the turns since the last line, unless one is out or nothing was played since.

        `choose` (`L`): the panel picks what is told and what goes with it; Esc there asks nothing.
        """
        f = self.fight
        if self.busy:
            f.notify(STILL_WRITING)
            return
        if choose:
            if offers := self.offers():
                f.open_narrate(offers, self.picked)
            else:
                f.notify(NOTHING_NEW)
            return
        entries = f.session.entries
        win = NR.window(entries)
        if win.picks:
            self.ask(Offer(RECENT, "", win))
        elif (again := self.again()) is not None:
            self.ask(again)
        else:
            f.notify(NOTHING_NEW)

    def again(self) -> Offer | None:
        """The last passage written again, as it was asked; None with none told (or nothing left of its turns)."""
        entries = self.fight.session.entries
        if (k := NR.last_tell(entries)) is None or not (win := NR.retold_window(entries, k)).through:
            return None
        return Offer(SAME, AGAIN, win, k, choices=NR.choices_of(entries[k]))

    def offers(self) -> list[Offer]:
        """What the panel offers: what `l` would tell, no turn, then each turn, newest first; nothing before a turn is
        played or a fighter edited.
        """  # noqa: D205  the summary is one sentence over two lines
        session = self.fight.session
        entries = session.entries
        still = NR.still_window(entries)
        if not still.through:
            return []
        win = NR.window(entries)
        out = [Offer(RECENT, SINCE.format(len(win.picks)), win)] if win.picks else []
        out.append(Offer(STILL, NO_TURN, still))
        if not win.picks and (again := self.again()) is not None:
            out.append(again)
        # a turn's own passage is written again: the last one about it and nothing else
        tells = [(k, NR.retold_window(entries, k).picks) for k, e in enumerate(entries) if e["op"] == TELL_OP]
        own = {picks[0]: k for k, picks in tells if len(picks) == 1}
        for t in reversed(NR.played_turns(session)):
            k = own.get(t.entry)
            label = f"Turn {t.no}{HAS_PASSAGE if k is not None else ''}: {t.text}"
            choices = NR.Choices() if k is None else NR.choices_of(entries[k])
            out.append(Offer(str(t.entry), label, NR.turn_window(entries, t.entry), k, t.no, choices))
        return out

    def picked(self, offer: Offer | None) -> None:
        """The panel closed: what was picked is asked for (None: Esc)."""
        if offer is not None:
            self.ask(offer)

    def ask(self, offer: Offer) -> None:
        """The request for `offer` sent to the provider in the worker (with no finishers picked, the setting's chance
        rolls them).
        """  # noqa: D205  the summary is one sentence over two lines
        f = self.fight
        entries = f.session.entries
        win, retry = offer.win, offer.retry
        try:
            req = NR.request(
                f.session,
                win,
                SET.narrator_style(),
                f.grid.get("name"),
                finisher_chance=SET.finisher_chance(),
                upto=retry,
                choices=offer.choices,
            )
        except (ReplayError, SystemExit) as e:  # SystemExit: a malformed finishers file
            f.notify(FAILED.format(e), severity=WARNING)
            return
        after = () if req.aftermath is None else (NR.aftermath_note(req.aftermath),)
        notes = (*map(NR.finisher_note, req.finishers), *after, *map(NR.autopsy_note, req.autopsies))
        provider = self.provider()
        entry = entries[(win.through or 0) - 1]  # the entry the window ends at: still there when the line comes?
        told = entries[retry] if retry is not None else None  # the line a retry rewrites: still there then?
        model = provider.model
        self.busy = True
        f.notify(RETRYING if retry is not None else ASKED)
        f.in_worker(
            WORKER,
            lambda: NR.narrate(provider, req),
            lambda result: self.arrived(result, offer, entry, model, notes=notes, told=told, autopsies=req.autopsies),
        )

    def arrived(
        self,
        result: object,
        offer: Offer,
        entry: dict,
        model: str,
        *,
        notes: tuple[str, ...] = (),
        told: dict | None = None,
        autopsies: tuple[NR.Autopsy, ...] = (),
    ) -> None:
        """The worker's result: a line recorded (or the one `offer` rewrites, whose entry was `told`) and shown, with
        the `notes` of what was asked for and the `autopsies` found in it, or a notice why not (nothing recorded).
        """  # noqa: D205  the summary is one sentence over two lines
        self.busy = False
        f = self.fight
        if isinstance(result, BaseException):
            log.warning("narrator: %s", result)
            f.notify(FAILED.format(f"{type(result).__name__}: {result}"), severity=WARNING)
            return
        if not isinstance(result, NR.Reply) or result.text is None:
            reason = getattr(result, "reason", None) or "no reply"
            if getattr(result, "unfit", False):
                log.warning("narrator: the line was dropped: %s", reason)
                f.notify(DROPPED, severity=WARNING)
            else:
                f.notify(FAILED.format(reason), severity=WARNING)
            return
        win = offer.win
        entries, through = f.session.entries, win.through or 0
        if through > len(entries) or entries[through - 1] is not entry:
            log.warning("narrator: the line came after its turns were taken back")
            f.notify(UNDONE, severity=WARNING)
            return
        k = offer.retry
        if k is not None and (k >= len(entries) or entries[k] is not told):
            log.warning("narrator: the line a retry rewrites was taken back")
            f.notify(RETRY_GONE, severity=WARNING)
            return
        alone = win.still and offer.choices.aftermath is None
        text, bodies = NR.split_autopsies(result.text, autopsies, alone=alone)
        if not text:  # nothing but an autopsy's mark
            f.notify(DROPPED, severity=WARNING)
            return
        for note in notes:
            log.info("narrator: %s", note)
        about = {
            **({"still": True} if win.still else {}),
            **offer.choices.record(),
            "turns": NR.turn_span(f.session, win),
            **({"autopsies": bodies} if autopsies else {}),
            **({"notes": list(notes)} if notes else {}),
        }
        if k is None or told is None:
            f.session.tell(text, through, model, through if win.alone else None, about)
            f.log_strip.narration.add(f.round_no, text)
            k = len(entries) - 1
        else:
            old = str(told["text"])
            f.session.retell(k, text, model, about)
            if not f.log_strip.narration.replace(old, text):
                f.log_line(f"# narration.txt: could not replace: {old}", NOTE_STYLE)
        f.show_passage(k)
