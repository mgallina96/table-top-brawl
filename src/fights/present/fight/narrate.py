"""The fight screen's narrator key, free of Textual (llm-narration): `l` asks for a passage about the recent turns.

`Narrate.press()` snapshots the window (narrator.window()) and builds the request on the screen's thread, then runs
the provider in the worker `narrate`; play goes on meanwhile, one request at a time. `arrived()` records a line that
passed the checks as a `tell` entry, writes it to the log in the narrator's colour (TELL_STYLE: the big map's strip
shows it in either mode) and to narration.txt under the round. A reply whose turns were taken back meanwhile (the
entry its window ended at is no longer in the log) is dropped. Pressed when nothing was played since the last line,
`l` is a retry: the same turns asked again, and the new line replaces the last one in the log of commands,
narration.txt and the strip (the log pane keeps both, with a note). Each finisher asked for is noted in the log pane
and log.txt (narrator.finisher_note()). `show_told()` writes the recorded lines again when a fight is resumed;
nothing is ever asked again.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import narrator as NR
from fights.engine import settings as SET
from fights.engine.session import ReplayError
from fights.present.fight.text import TELL_STYLE

if TYPE_CHECKING:
    from fights.present.fight.owner import Fight

WORKER = "narrate"
STILL_WRITING = "The narrator is still writing"
NOTHING_NEW = "Nothing new to narrate"
ASKED = "The narrator is writing"
DROPPED = "The narrator's line didn't fit and was dropped"
UNDONE = "The narrator's line was dropped: its turns were taken back"
RETRYING = "The narrator is rewriting its last passage"
RETOLD = "# The narrator rewrote its last passage:"
RETRY_GONE = "The narrator's line was dropped: the passage it rewrites was taken back"
NOTE_STYLE = "dim"
FAILED = "The narrator couldn't write: {}"
WARNING = "warning"

log = logging.getLogger(__name__)


class Narrate:
    """The narrator key's flow for a fight: the window, the request in a worker, the line recorded and shown."""

    def __init__(self, fight: Fight) -> None:
        """The narrator of `fight` (its provider: `fight.narrator`, else narrator.default_provider() at first use)."""
        self.fight = fight
        self.busy = False  # a request is out

    def provider(self) -> NR.Provider:
        """The fight's provider: the one it was given (`narrator`), else Claude, made once."""
        f = self.fight
        if getattr(f, "narrator", None) is None:
            f.narrator = NR.default_provider()
        return f.narrator

    def press(self) -> None:
        """`l`: a request for the turns since the last line, unless one is out or nothing was played since."""
        f = self.fight
        if self.busy:
            f.notify(STILL_WRITING)
            return
        entries = f.session.entries
        win, retry = NR.window(entries), None
        if not win.picks:  # nothing new: a retry of the last line, when there is one
            retry = NR.last_tell(entries)
            win = NR.retold_window(entries, retry) if retry is not None else win
        if not win.picks:
            f.notify(NOTHING_NEW)
            return
        try:
            req = NR.request(
                f.session,
                win,
                SET.narrator_style(),
                f.grid.get("name"),
                finisher_chance=SET.finisher_chance(),
                upto=retry,
            )
        except ReplayError as e:
            f.notify(FAILED.format(e), severity=WARNING)
            return
        provider = self.provider()
        entry = entries[win.picks[-1]]  # the entry the window ends at: still there when the line comes?
        told = entries[retry] if retry is not None else None  # the line a retry rewrites: still there then?
        model = provider.model
        self.busy = True
        f.notify(RETRYING if retry is not None else ASKED)
        f.in_worker(
            WORKER,
            lambda: NR.narrate(provider, req),
            lambda result: self.arrived(
                result, win.through, entry, model, finishers=req.finishers, retry=(retry, told)
            ),
        )

    def arrived(
        self,
        result: object,
        through: int,
        entry: dict,
        model: str,
        *,
        finishers: tuple[NR.Finisher, ...] = (),
        retry: tuple[int | None, dict | None] = (None, None),
    ) -> None:
        """The worker's result: a line recorded (or the last one rewritten, `retry`: its index and entry) and shown,
        with a note per finisher asked for, or a notice why not (nothing recorded).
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
        entries = f.session.entries
        if through > len(entries) or entries[through - 1] is not entry:
            log.warning("narrator: the line came after its turns were taken back")
            f.notify(UNDONE, severity=WARNING)
            return
        k, told = retry
        if k is not None and (k >= len(entries) or entries[k] is not told):
            log.warning("narrator: the line a retry rewrites was taken back")
            f.notify(RETRY_GONE, severity=WARNING)
            return
        for fin in finishers:
            note = NR.finisher_note(fin)
            log.info("narrator: %s", note)
            f.log_line(note, NOTE_STYLE)
        if k is None or told is None:
            f.session.tell(result.text, through, model)
            f.log_line(result.text, TELL_STYLE)
            f.log_strip.narration.add(f.round_no, result.text)
            return
        old = str(told["text"])
        f.session.retell(k, result.text, model)
        f.log_line(RETOLD, NOTE_STYLE)
        self.pane_line(result.text)
        f.log_strip.replace_summary(old, Text(result.text, style=TELL_STYLE))
        if not f.log_strip.narration.replace(old, result.text):
            f.log_line(f"# narration.txt: could not replace: {old}", NOTE_STYLE)

    def pane_line(self, text: str) -> None:
        """A narrator line written to the log pane and log.txt only (the strip already has it, replaced)."""
        f = self.fight
        f.part("log").write(Text(text, style=TELL_STYLE))
        if f.log_file:
            f.log_file.write(text + "\n")

    def show_told(self) -> None:
        """The lines recorded in the log, written to the log pane again (a resumed fight); nothing is asked."""
        for text in NR.told(self.fight.session.entries):
            self.fight.log_line(text, TELL_STYLE)
