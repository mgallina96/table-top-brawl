"""The fight screen's narrator key (llm-narration): `N` asks for a passage about the recent turns.

`Narrate.press()` snapshots the window (narrator.window()) and builds the request on the screen's thread, then runs the
provider in the worker `narrate`; play goes on meanwhile, one request at a time. `arrived()` records a line that passed
the checks as a `tell` entry, with the numbers of its turns, its autopsies and what was asked for, writes it to
narration.txt under the round and shows it in the narration panel (narrationpane.py; the log has none of it). A reply
whose turns were taken back meanwhile (the entry its window ended at is no longer in the log) is dropped. Pressed when
nothing was played since the last line, the first offer is a retry: the same turns asked again, and the new line
replaces the last one in the log of commands and narration.txt, with what was picked for it (the old one is shelved: v
shows it in the panel). It opens the panel (narratepanel.py), which offers the turns since the last passage (or that
passage again), no turn at all or any one turn (`offers()`), and gives back the one picked with its narrator.Choices.
The model is the provider's (llm.model_name()) until another is picked in that panel: `use_model()` keeps it for the
rest of the fight.
An autopsy's Ask button (narrationpane.py) opens askpanel.py: `question()` sends what was asked the same way, and
`answered()` keeps the answer in the entry of the passage, under the autopsy.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fights.engine import deaths as D
from fights.engine import llm as LLM
from fights.engine import narrator as NR
from fights.engine import paths as P
from fights.engine import settings as SET
from fights.engine.session import SHELVED_OP, TELL_OP, ReplayError

if TYPE_CHECKING:
    from collections.abc import Callable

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
ASKING = "The narrator is answering"
ANSWER_GONE = "The narrator's answer was dropped: the passage it is about is gone"
KEY_SAVED = "The API key was saved to {}"
KEY_NOT_SAVED = "The API key couldn't be saved: {}"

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
        self.question = ""  # the last question on an autopsy, until it is answered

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

    def press(self) -> None:
        """`N`: the panel that picks what is told and what goes with it, unless a request is out or nothing was played.

        It opens on the turns since the last passage (none: that passage again), its Narrate button focused, so
        Enter alone tells them; Esc there asks nothing.
        """
        f = self.fight
        if self.busy:
            f.notify(STILL_WRITING)
            return
        if offers := self.offers():
            f.open_narrate(offers, self.picked)
        else:
            f.notify(NOTHING_NEW)

    def again(self) -> Offer | None:
        """The last passage written again, as it was asked; None with none told (or nothing left of its turns)."""
        entries = self.fight.session.entries
        if (k := NR.last_tell(entries)) is None or not (win := NR.retold_window(entries, k)).through:
            return None
        return Offer(SAME, AGAIN, win, k, choices=NR.choices_of(entries[k]))

    def offers(self) -> list[Offer]:
        """What the panel offers: the turns since the last passage (none: that passage again), no turn, then each turn,
        newest first; nothing before a turn is played or a fighter edited.
        """  # noqa: D205  the summary is one sentence over two lines
        session = self.fight.session
        entries = session.entries
        still = NR.still_window(entries)
        if not still.through:
            return []
        win = NR.window(entries)
        out = []
        if win.picks:
            out.append(Offer(RECENT, SINCE.format(len(win.picks)), win))
        elif (again := self.again()) is not None:  # first, so `N` and Enter with nothing new is a retry
            out.append(again)
        out.append(Offer(STILL, NO_TURN, still))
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
                recent=D.recent(entries, f.session.folder),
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
            lambda result: self.arrived(
                result,
                offer,
                entry,
                model,
                notes=notes,
                told=told,
                autopsies=req.autopsies,
                deaths=req.deaths,
                again=lambda: self.ask(offer),
            ),
        )

    def written(self, result: object, again: Callable[[], None] | None = None) -> str | None:
        """The worker is done: the text it gives, or None with a notice why there is none; with no key (or one
        refused), the key prompt first, and `again()` (the same request) once a key is saved.
        """  # noqa: D205  the summary is one sentence over two lines
        self.busy = False
        f = self.fight
        if getattr(result, "no_key", False) and again is not None:
            reason = getattr(result, "reason", None) or LLM.no_key()
            f.open_key(reason, P.api_key_file(os.environ), lambda key: self.keyed(key, reason, again))
            return None
        if isinstance(result, BaseException):
            log.warning("narrator: %s", result)
            f.notify(FAILED.format(f"{type(result).__name__}: {result}"), severity=WARNING)
            return None
        if isinstance(result, NR.Reply) and result.text is not None:
            return result.text
        reason = getattr(result, "reason", None) or "no reply"
        if getattr(result, "unfit", False):
            log.warning("narrator: the line was dropped: %s", reason)
            f.notify(DROPPED, severity=WARNING)
        else:
            f.notify(FAILED.format(reason), severity=WARNING)
        return None

    def keyed(self, key: str | None, reason: str, again: Callable[[], None]) -> None:
        """The key prompt closed: `key` saved and the request sent again; None: the notice why there was no line."""
        f = self.fight
        if key is None:
            f.notify(FAILED.format(reason), severity=WARNING)
            return
        try:
            path = LLM.store_key(key)
        except OSError as e:
            f.notify(KEY_NOT_SAVED.format(e), severity=WARNING)
            return
        f.notify(KEY_SAVED.format(path))
        again()

    def press_ask(self, entry: int, who: str) -> None:
        """Ask pressed on the autopsy of fighter `who` in the passage at log index `entry`: the panel for a question,
        unless a request is out.
        """  # noqa: D205  the summary is one sentence over two lines
        f = self.fight
        if self.busy:
            f.notify(STILL_WRITING)
            return
        told = next(p for p in NR.passages(f.session) if p.entry == entry)
        name = (f.session.state.defs.sheets.get(who) or {}).get("name", who)
        asked = [q for q in told.questions if q.who == who]
        f.open_ask(name, told.autopsies[who], asked, lambda text: self.ask_about(entry, who, text))

    def ask_about(self, k: int, who: str, text: str | None) -> None:
        """The question `text` on the autopsy of `who` in the passage `entries[k]` sent to the provider in the worker
        (None: the panel was closed).
        """  # noqa: D205  the summary is one sentence over two lines
        if text is None:
            return
        f = self.fight
        self.question = text
        try:
            req = NR.question_request(f.session, k, who, text, style=SET.narrator_style(), map_name=f.grid.get("name"))
        except (ReplayError, ValueError) as e:
            f.notify(FAILED.format(e), severity=WARNING)
            return
        provider = self.provider()
        told, model = f.session.entries[k], provider.model
        self.busy = True
        f.notify(ASKING)
        f.in_worker(
            WORKER,
            lambda: NR.narrate(provider, req),
            lambda result: self.answered(result, told, who, text, model, again=lambda: self.ask_about(k, who, text)),
        )

    def answered(
        self,
        result: object,
        told: dict,
        who: str,
        question: str,
        model: str,
        *,
        again: Callable[[], None] | None = None,
    ) -> None:
        """The worker's answer to `question`, kept in the passage `told`: it may have been shelved or logged again by an
        undo meanwhile, so it is found by what it says.
        """  # noqa: D205  the summary is one sentence over two lines
        f = self.fight
        if (answer := self.written(result, again)) is None:
            return
        same = [
            i
            for i, e in enumerate(f.session.entries)
            if e["op"] in {TELL_OP, SHELVED_OP} and (e["text"], e.get("through")) == (told["text"], told.get("through"))
        ]
        if not same:
            log.warning("narrator: an answer came after its passage was gone")
            f.notify(ANSWER_GONE, severity=WARNING)
            return
        k = next((i for i in same if f.session.entries[i] is told), same[-1])
        f.session.add_answer(k, {"who": who, "question": question, "answer": answer, "model": model})
        self.question = ""
        f.show_answer(k, who)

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
        deaths: tuple[D.Treatment, ...] = (),
        again: Callable[[], None] | None = None,
    ) -> None:
        """The worker's result: a line recorded (or the one `offer` rewrites, whose entry was `told`) and shown, with
        the `notes` of what was asked for, the `autopsies` found in it and how its `deaths` were told, or a notice why
        not (nothing recorded).
        """  # noqa: D205  the summary is one sentence over two lines
        f = self.fight
        if (written := self.written(result, again)) is None:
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
        text, bodies = NR.split_autopsies(written, autopsies, alone=alone)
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
            **({"deaths": [t.record() for t in deaths]} if deaths else {}),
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
