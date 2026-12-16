"""The fight screen's narrator key, free of Textual (llm-narration): `l` asks for a passage about the recent turns.

`Narrate.press()` snapshots the window (narrator.window()) and builds the request on the screen's thread, then runs
the provider in the worker `narrate`; play goes on meanwhile, one request at a time. `arrived()` records a line that
passed the checks as a `tell` entry, writes it to the log in the narrator's colour (TELL_STYLE: the big map's strip
shows it in either mode) and to narration.txt under the round. A reply whose turns were taken back meanwhile (the
entry its window ended at is no longer in the log) is dropped. Pressed when nothing was played since the last line,
`l` is a retry: the same turns asked again, and the new line replaces the last one in the log of commands,
narration.txt and the strip (the log pane keeps both, with a note). Each finisher asked for is noted in the log pane
and log.txt (narrator.finisher_note()),
and each autopsy (autopsy_note()). `L` first lists the turns: the ones `l` would tell, or one alone (its line has a
`first`, and is rewritten when that turn is picked again), then asks each kill's finisher. `show_told()` writes the
recorded lines again when a fight is resumed; nothing is ever asked again.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import narrator as NR
from fights.engine import settings as SET
from fights.engine.session import TELL_OP, ReplayError
from fights.present.fight.text import TELL_STYLE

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
RETOLD = "# The narrator rewrote its last passage:"
RETRY_GONE = "The narrator's line was dropped: the passage it rewrites was taken back"
TURN_TOLD = "# The narrator on turn {} alone:"
TURN_RETOLD = "# The narrator rewrote its passage on turn {}:"
TURN_TITLE = "Narrate which turns? Type to filter, Enter picks, Esc cancels"
RECENT = "recent"  # the turn list's first option: what `l` would tell
SINCE = "Everything since the last passage (turns: {})"
AGAIN = "The last passage again"
HAS_PASSAGE = " (told: writes its passage again)"
NOTE_STYLE = "dim"
NO_KILL = "No kill in these turns: narrating as usual"
PICK_TITLE = "Finisher for {killer} killing {victim} with {action} (Enter picks, Esc cancels the narration)"
NO_FINISHER, INVENTED, CUSTOM, IDEA = "none", "invent", "custom", "idea-"  # the finisher list's options
WRITE_TITLE = "Your finisher for {killer} killing {victim}: Enter sends it, Esc goes back to the list"
WRITE_HINT = "tears the throat out with its teeth"
FAILED = "The narrator couldn't write: {}"
WARNING = "warning"

log = logging.getLogger(__name__)


@dataclass
class Choices:
    """What `L`'s lists gave so far: the finishers, and the ids of the dead to end the passage on an autopsy of."""

    finishers: list[NR.Finisher] = field(default_factory=list)
    autopsied: list[str] = field(default_factory=list)


class Narrate:
    """The narrator key's flow for a fight: the window, the request in a worker, the line recorded and shown."""

    def __init__(self, fight: Fight) -> None:
        """The narrator of `fight` (its provider: `fight.narrator`, else narrator.default_provider() at first use)."""
        self.fight = fight
        self.busy = False  # a request is out
        self.custom = ""  # the last finisher the player wrote, offered again for a retry (never saved)
        self.after = ""  # the last aftermath they suggested, likewise

    def provider(self) -> NR.Provider:
        """The fight's provider: the one it was given (`narrator`), else Claude, made once."""
        f = self.fight
        if getattr(f, "narrator", None) is None:
            f.narrator = NR.default_provider()
        return f.narrator

    def press(self, *, choose: bool = False) -> None:
        """`l`: a request for the turns since the last line, unless one is out or nothing was played since.

        `choose` (`L`): the turns are picked from a list first (those, or any one turn), then each kill of theirs gets
        its finisher from a list (none, invented, the player's own words, or one of its ideas) instead of the
        rolls; Esc on a list cancels the narration.
        """
        f = self.fight
        if self.busy:
            f.notify(STILL_WRITING)
            return
        entries = f.session.entries
        win, retry = NR.window(entries), None
        if not win.picks:  # nothing new: a retry of the last line, when there is one
            retry = NR.last_tell(entries)
            win = NR.retold_window(entries, retry) if retry is not None else win
        if choose:
            self.choose_turn(win, retry)
        elif win.picks:
            self.ask(win, retry)
        else:
            f.notify(NOTHING_NEW)

    def choose_turn(self, win: NR.Window, retry: int | None) -> None:
        """The turns to tell picked from a list: what `l` would (`win`, `retry`) first, then each turn, newest first."""
        f = self.fight
        entries = f.session.entries
        turns = {str(t.entry): t for t in NR.played_turns(f.session)}
        if not turns:
            f.notify(NOTHING_NEW)
            return
        # a turn's own passage is written again: the last one about it and nothing else
        tells = [(k, NR.retold_window(entries, k).picks) for k, e in enumerate(entries) if e["op"] == TELL_OP]
        own = {str(picks[0]): k for k, picks in tells if len(picks) == 1}
        items = [(RECENT, Text(AGAIN if retry is not None else SINCE.format(len(win.picks))))] if win.picks else []
        items += [
            (i, Text(f"Turn {t.no}{HAS_PASSAGE if i in own else ''}: {t.text}")) for i, t in reversed(turns.items())
        ]

        def picked(option: str | None) -> None:
            if option is None:
                return
            if option == RECENT:
                self.choose_finishers(win, retry)
                return
            self.choose_finishers(NR.turn_window(entries, int(option)), own.get(option), turns[option].no)

        f.open_turn_pick(items, TURN_TITLE, picked)

    def choose_finishers(self, win: NR.Window, retry: int | None, turn: int | None = None) -> None:
        """Each kill of `win` given its finisher from a list, then the request (`turn`: the one picked)."""
        f = self.fight
        try:
            kills = NR.kills(f.session, win.picks, NR.outcomes(f.session, win.picks))
        except (ReplayError, SystemExit) as e:  # SystemExit: a malformed finishers file
            f.notify(FAILED.format(e), severity=WARNING)
            return
        if not kills:
            f.notify(NO_KILL)
            self.ask(win, retry, turn=turn)
            return
        self.choose(list(kills), Choices(), lambda chosen: self.ask(win, retry, chosen, turn=turn))

    def choose(
        self,
        left: list[NR.Kill],
        chosen: Choices,
        done: Callable[[Choices], None],
        aftermath: str | None = None,
        *,
        autopsy: bool = False,
    ) -> None:
        """The finisher of each kill of `left` picked in turn (added to `chosen`), then `done(chosen)`; Esc: nothing.

        `aftermath` (None: not ticked) and `autopsy`: the first kill's, kept when its list is shown again.
        """
        if not left:
            done(chosen)
            return
        k = left[0]
        items = [
            (NO_FINISHER, Text("No finisher")),
            (INVENTED, Text("A finisher the narrator invents")),
            (CUSTOM, Text("Write your own, for this time only")),
            *(
                (f"{IDEA}{n}", Text(f"The idea: {i.get('text')}"))
                for n, i in enumerate(k.ideas)
                if isinstance(i, Mapping) and i.get("text")
            ),
        ]

        def picked(result: tuple[str, str | None, bool] | None) -> None:
            if result is None:
                return
            choice, after, examined = result

            def go_on() -> None:
                if examined:
                    chosen.autopsied.append(k.victim_id)
                self.choose(left[1:], chosen, done)

            self.after = self.after if after is None else after

            def written(text: str | None) -> None:
                if not text:  # cancelled or left empty: the list again
                    self.choose(left, chosen, done, after, autopsy=examined)
                    return
                self.custom = text
                chosen.finishers.append(NR.Finisher(k.killer, k.victim, k.action, text, after))
                go_on()

            if choice == CUSTOM:
                title = WRITE_TITLE.format(killer=k.killer, victim=k.victim)
                self.fight.open_text(title, self.custom, WRITE_HINT, written)
                return
            if choice != NO_FINISHER:
                idea = k.ideas[int(choice.removeprefix(IDEA))]["text"] if choice.startswith(IDEA) else None
                chosen.finishers.append(NR.Finisher(k.killer, k.victim, k.action, idea, after))
            go_on()

        title = PICK_TITLE.format(killer=k.killer, victim=k.victim, action=k.action)
        self.fight.open_finisher(
            items, title, NO_FINISHER, picked, aftermath=aftermath, text=self.after, autopsy=autopsy
        )

    def ask(self, win: NR.Window, retry: int | None, chosen: Choices | None = None, *, turn: int | None = None) -> None:
        """The request for `win` (a retry of the line at `retry`) sent to the provider in the worker; `chosen`: the
        finishers and autopsies picked (`L`), else the setting's chance rolls them; `turn`: the one turn picked.
        """  # noqa: D205  the summary is one sentence over two lines
        f = self.fight
        entries = f.session.entries
        try:
            req = NR.request(
                f.session,
                win,
                SET.narrator_style(),
                f.grid.get("name"),
                finisher_chance=SET.finisher_chance(),
                upto=retry,
                chosen=chosen.finishers if chosen is not None else None,
                autopsied=chosen.autopsied if chosen is not None else (),
            )
        except (ReplayError, SystemExit) as e:  # SystemExit: a malformed finishers file
            f.notify(FAILED.format(e), severity=WARNING)
            return
        notes = (*map(NR.finisher_note, req.finishers), *map(NR.autopsy_note, req.autopsies))
        provider = self.provider()
        entry = entries[win.picks[-1]]  # the entry the window ends at: still there when the line comes?
        told = entries[retry] if retry is not None else None  # the line a retry rewrites: still there then?
        model = provider.model
        self.busy = True
        f.notify(RETRYING if retry is not None else ASKED)
        f.in_worker(
            WORKER,
            lambda: NR.narrate(provider, req),
            lambda result: self.arrived(result, win, entry, model, notes=notes, retry=(retry, told), turn=turn),
        )

    def arrived(
        self,
        result: object,
        win: NR.Window,
        entry: dict,
        model: str,
        *,
        notes: tuple[str, ...] = (),
        retry: tuple[int | None, dict | None] = (None, None),
        turn: int | None = None,
    ) -> None:
        """The worker's result: a line recorded (or the last one rewritten, `retry`: its index and entry) and shown,
        with the `notes` of what was asked for, or a notice why not (nothing recorded). `turn`: the one it is about.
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
        entries, through = f.session.entries, win.through or 0
        if through > len(entries) or entries[through - 1] is not entry:
            log.warning("narrator: the line came after its turns were taken back")
            f.notify(UNDONE, severity=WARNING)
            return
        k, told = retry
        if k is not None and (k >= len(entries) or entries[k] is not told):
            log.warning("narrator: the line a retry rewrites was taken back")
            f.notify(RETRY_GONE, severity=WARNING)
            return
        for note in notes:
            log.info("narrator: %s", note)
            f.log_line(note, NOTE_STYLE)
        if k is None or told is None:
            f.session.tell(result.text, through, model, through if win.alone else None)
            if turn is not None:
                f.log_line(TURN_TOLD.format(turn), NOTE_STYLE)
            f.log_line(result.text, TELL_STYLE)
            f.log_strip.narration.add(f.round_no, result.text)
            return
        old = str(told["text"])
        f.session.retell(k, result.text, model)
        f.log_line(RETOLD if turn is None else TURN_RETOLD.format(turn), NOTE_STYLE)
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
