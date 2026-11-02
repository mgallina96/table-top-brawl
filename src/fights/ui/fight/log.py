"""The fight screen's log (fight.py): the log pane, the log file, and the expanded map's log strip.

The app writes every line through its log_line() (the pane, the file, the strip); LogStrip opens the fight's log
file (LOG_FILE in the fight's folder) and keeps the strip under the big map: its buffers (the last STRIP_KEEP lines
of each kind), its mode (the narrator's lines or all of them, B), its size (b) and the "N new" note while it is
scrolled up. NarrationLog writes the narration-only log (NARRATION_FILE beside it), one paragraph per round.
StripLog and SelectableLog are the two RichLogs the screen shows.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import tempfile
from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING

from rich.segment import Segment
from rich.style import Style
from textual.strip import Strip
from textual.widgets import RichLog, Static

from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.ui.fight.keys import LOG
from fights.ui.fight.text import SUMMARY_STYLE, fmt_roll
from fights.ui.fight.undo import Undo
from fights.ui.panels import title_with_key

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rich.text import Text
    from textual import events
    from textual.selection import Selection

    from fights.engine.events import Outcome
    from fights.fight import FightApp


CHECK_ORDER = ("pass_out", "yield", "nerve", "resist", "steady", "lock_check")  # the order the log tells the checks in
CHECK_WORDS = {  # a check's label in the log, and the word for passing it
    "pass_out": ("pass-out check (END)", "resisted"),
    "yield": ("yield check (NRV)", "resisted"),
    "nerve": ("nerve check", "passed"),
    "resist": ("compulsion resist check", "shaken off"),
    "steady": ("steadying check (wants to yield)", "steadied"),
    "lock_check": ("lock check", "opened"),
}
STRIP_ROWS = 4  # the expanded map's log strip: its rows at first (b cycles STRIP_SIZES; 0 = hidden)

STRIP_SIZES = (STRIP_ROWS, 8, 0)

STRIP_BORDER = 1  # the strip's top border, which carries its title: a row on top of the lines of STRIP_SIZES
STRIP_KEEP = 200  # lines of each kind (summary, detail) the strip can show again when it switches (B)

LOG_FILE = "log.txt"  # the fight's log, in its folder (not *.json: the roster never takes it for a sheet)

NARRATION_FILE = "narration.txt"  # the narrator lines only, by round, beside it

HEADING_END = re.compile(r"(?:\A|(?<=\n\n))Round \d+\n\Z")  # a paragraph that is only its heading, at a text's end


def old_log(log_path: Path) -> Path:
    """Where a fight's log was kept before it moved into the fight's folder: `<folder>.txt` beside the folder."""
    return log_path.parent.parent / f"{log_path.parent.name}.txt"


class NarrationLog:
    """narration.txt: the narrator lines kept (N.narration_line()), one paragraph per round under `Round N`.

    The round's lines are held until write(): at the round change, when the fight finishes and when the app quits.
    It appends, so a resumed fight goes on in the same file; a round resumed partway gets its heading again. A round
    with nothing kept writes nothing.
    """

    def __init__(self, path: Path | None = None) -> None:
        """The log written to `path` (None: kept nowhere, as with --no-log)."""
        self.path = path
        self.round: int | None = None
        self.lines: list[str] = []

    def add(self, round_no: int, line: str | None) -> None:
        """A narrator line of round `round_no` (None: nothing to keep); a new round writes the one before first."""
        if line is None:
            return
        if self.round != round_no:
            self.write()
        self.round = round_no
        self.lines.append(line)

    def write(self) -> None:
        """The round's lines written as one paragraph under its heading, then a blank line (nothing kept: nothing)."""
        if self.lines and self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(f"Round {self.round}\n{' '.join(self.lines)}\n\n")
        self.lines = []

    def take_back(self, says: Sequence[str]) -> list[str]:
        """Take the narrator lines `says` (oldest first) off the end: the held lines first, then the file's tail.

        Only the lines themselves go: a paragraph left empty goes with its heading and nothing else in the file
        changes. Returns the lines it could not find at the end (the file was edited, or never held them); those are
        left alone.
        """
        missing: list[str] = []
        for text in reversed(says):
            if self.lines and self.lines[-1] == text:
                self.lines.pop()
                continue
            if self.path is None:  # --no-log: nothing was written, nothing to take back
                continue
            self.write()  # the lines still held are the file's tail now
            if not self.cut_from_file(text):
                missing.append(text)
        return missing

    def cut_from_file(self, text: str) -> bool:
        """`text`, the last narrator line of the file, cut off its end (rewritten atomically); False when it isn't."""
        if self.path is None or not self.path.is_file():
            return False
        raw = self.path.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw  # the file was written in text mode: its newlines are the platform's
        data = raw.replace("\r\n", "\n")
        if not data.endswith(text + "\n\n"):
            return False
        head = data[: -len(text) - 2]
        if head.endswith(" "):
            head = head[:-1] + "\n\n"
        elif (m := HEADING_END.search(head)) is not None:
            head = head[: m.start()]  # the paragraph held only this line
        else:
            return False
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write((head.replace("\n", "\r\n") if crlf else head).encode("utf-8"))
            Path(tmp).replace(self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return True


class StripLog(RichLog):
    """The expanded map's log strip.

    The expanded map's log strip (FightApp.strip_*): tells the app when it is scrolled (it follows the newest line
    only while at the bottom) and gives the focus back to the map on Esc.
    """

    def on_mount(self) -> None:
        """The strip's top border carries its title and its key."""
        self.border_title = title_with_key(LOG)

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        """The strip was scrolled: the app is told (it follows the newest line only at the bottom)."""
        super().watch_scroll_y(old_value, new_value)
        if self.is_mounted and hasattr(self.app, "log_strip"):
            self.app.log_strip.strip_scrolled()

    def at_bottom(self) -> bool:
        """The strip is scrolled to its last line."""
        return self.scroll_y >= self.max_scroll_y

    def on_key(self, event: events.Key) -> None:
        """`escape` in the strip: the focus goes back to the map."""
        if event.key != "escape":
            return
        event.stop()
        event.prevent_default()
        if hasattr(self.app, "board") and (view := self.app.board.map_view()) is not None and view.display:
            self.call_after_refresh(view.focus)  # after this key: the map's own Esc would leave the big map


class SelectableLog(RichLog):
    """A RichLog whose text can be selected with the mouse and copied (ctrl+c).

    A RichLog whose text can be selected with the mouse and copied (ctrl+c), like Textual's plain Log, which
    can't color lines. A message wrapped over several rows copies as several lines.
    """

    ALLOW_SELECT = True

    def focus_on_click(self) -> bool:
        """A click selects text and leaves the focus where it was; only N or Tab focuses the log."""
        return False

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        """The selected text of the log, and the line separator for the copy."""
        return selection.extract("\n".join(line.text for line in self.lines)), "\n"

    def selection_updated(self, _selection: Selection | None) -> None:
        """The selection changed: the lines are drawn again with the new highlight."""
        self._line_cache.clear()
        self.refresh()

    def _render_line(self, y: int, scroll_x: int, width: int) -> Strip:
        if y >= len(self.lines):
            return Strip.blank(width, self.rich_style)
        line = self.lines[y]
        selection = self.text_selection
        if selection is None:
            line = super()._render_line(y, scroll_x, width)
        else:
            if (span := selection.get_span(y)) is not None:
                start, end = span
                end = line.cell_length if end == -1 else min(end, line.cell_length)
                start = min(start, end)  # a selection may start past the end of a short line
                if start < end:
                    # only the highlight: the theme's selection color for text is "transparent", which comes out
                    # as the background color and hides the text, so the text keeps its own color
                    style = Style(bgcolor=self.screen.get_component_rich_style("screen--selection").bgcolor)
                    picked = line.crop(start, end)
                    picked = Strip(Segment.apply_style(picked, post_style=style), picked.cell_length)
                    line = Strip.join([line.crop(0, start), picked, line.crop(end)])
            line = line.crop_extend(scroll_x, scroll_x + width, self.rich_style)
        return line.apply_offsets(scroll_x, y)  # lets the mouse map screen cells back to log text


def log_pane() -> SelectableLog:
    """The log at the bottom of the fight screen (#log): focused by N or Tab, not by a click (select its text)."""
    log = SelectableLog(id="log", wrap=True, markup=False)
    log.border_title = title_with_key(LOG)
    return log


class LogStrip:
    """The log's logic: the log file opened, the strip's buffers, mode, size and note, and the checks logged."""

    def __init__(self, fight: FightApp) -> None:
        """Set up the log for `fight` (the app writes the lines: log_line())."""
        self.fight = fight
        self.strip_buf = {"summary": deque(maxlen=STRIP_KEEP), "detail": deque(maxlen=STRIP_KEEP)}
        self.narration = NarrationLog()
        self.undo = Undo(fight)  # taking a turn back (fight/undo.py)

    def open_log(self) -> None:
        """The fight's log file opened (appended to), with a line for the start, when the fight has one.

        The narration log goes beside it. An older log still beside the fight's folder (`<folder>.txt`, both kept on
        resume) is noted first.
        """
        if self.fight.log_path:
            self.fight.log_path.parent.mkdir(parents=True, exist_ok=True)
            self.narration = NarrationLog(self.fight.log_path.parent / NARRATION_FILE)
            self.fight.log_file = self.fight.log_path.open(  # the log stays open for the whole fight
                "a", encoding="utf-8", buffering=1
            )
            if (old := old_log(self.fight.log_path)).exists():
                self.fight.log_file.write(f"# An older log of this fight is at {old}\n")
            self.fight.log_file.write(
                f"# Fight started {dt.datetime.now().astimezone():%Y-%m-%d %H:%M:%S}: "
                + ", ".join(c["name"] for c in self.fight.chars)
                + (f" (scene: {self.fight.env_text})" if self.fight.env_text else "")
                + "\n"
            )

    def strip_shows(self, kind: str) -> bool:
        """The strip shows lines of `kind` (summary or detail) in its mode."""
        return self.fight.strip_mode == "all" or kind == "summary"

    def strip_add(self, kind: str, line: Text) -> None:
        """A log line into the strip's buffers and, when it shows its kind, into the strip.

        A log line into the strip's buffers (the last STRIP_KEEP of each kind) and, when the strip is shown and
        shows its kind, into the strip: kept at the bottom while following, else counted for the "↓ N new" note.
        """
        self.fight.strip_seq += 1
        self.strip_buf[kind].append((self.fight.strip_seq, line, self.fight.session.seq))
        if not self.strip_shows(kind):
            return
        strip = self.strip_widget()
        if strip is None or not strip.display:  # hidden: redraw_strip() fills it from the buffers when it shows
            return
        strip.write(line, scroll_end=self.fight.strip_following)
        self.fight.strip_texts.append(line.plain)
        del self.fight.strip_texts[: -2 * STRIP_KEEP]
        if not self.fight.strip_following:
            self.fight.strip_new += 1
            self.strip_note()

    def strip_widget(self) -> StripLog | None:
        """The log strip of the fight screen, or None before it is composed."""
        found = self.fight.screen_stack[0].query("#strip") if self.fight.screen_stack else None
        return found.first() if found else None

    def strip_lines(self) -> list:
        """The lines the strip shows in its mode, oldest first (from the buffers)."""
        kinds = ("summary", "detail") if self.fight.strip_mode == "all" else ("summary",)
        return [e[1] for e in sorted((e for k in kinds for e in self.strip_buf[k]), key=lambda e: e[0])]

    def drop_summaries_after(self, seq: int) -> None:
        """The narrator lines the strip kept after log entry `seq` dropped (a turn taken back), the strip redrawn.

        Each line is stamped with the session's entry count when it was added; the detail lines stay, like the log's.
        """
        kept = [e for e in self.strip_buf["summary"] if e[2] <= seq]
        self.strip_buf["summary"].clear()
        self.strip_buf["summary"].extend(kept)
        self.redraw_strip()

    def redraw_strip(self) -> None:
        """The strip written again from the buffers (a switch of mode or size), at the bottom, following."""
        strip = self.strip_widget()
        if strip is None:
            return
        strip.clear()
        lines = self.strip_lines()
        for line in lines:
            strip.write(line, scroll_end=False)
        self.fight.strip_texts = [t.plain for t in lines]
        self.fight.strip_following, self.fight.strip_new = True, 0
        strip.scroll_end(animate=False, immediate=False)
        self.strip_note()

    def strip_scrolled(self) -> None:
        """The strip moved: at the bottom it follows again (the note goes), above it holds."""
        strip = self.strip_widget()
        if strip is None:
            return
        following = strip.at_bottom()
        if following != self.fight.strip_following:
            self.fight.strip_following = following
            if following:
                self.fight.strip_new = 0
            self.strip_note()

    def strip_rows(self) -> int:
        """Rows the strip takes under the expanded map (0: not shown)."""
        rows = STRIP_SIZES[self.fight.strip_size] if self.fight.expanded else 0
        return rows + STRIP_BORDER if rows else 0

    def strip_note(self) -> None:
        """The "↓ N new" line under the strip while it holds with new lines below.

        The "↓ N new" line under the strip while it holds with new lines below; its row comes out of the
        strip's own, so the map keeps its size.
        """
        if not self.fight.panes_up():
            return
        note = self.fight.query_one("#stripnote", Static)
        rows = self.strip_rows()
        on = bool(rows and self.fight.strip_new and not self.fight.strip_following)
        note.update(f"↓ {self.fight.strip_new} new" if on else "")
        note.display = on
        strip = self.strip_widget()
        strip.display = bool(rows)
        if rows:
            strip.styles.height = max(STRIP_BORDER + 1, rows - on)

    def fit_strip(self) -> None:
        """The strip shown under the expanded map at its size (b), hidden otherwise."""
        if self.fight.panes_up():
            self.strip_note()

    def log_summary(self, ev: Outcome) -> None:
        """The turn in plain words, without rolls or numbers: the line meant for the narrator.

        Into the narration log too, without the part that does nothing (N.narration_line()).
        """
        self.fight.summaries.append(f"[{N.summary(ev)}]")
        self.fight.log_line(self.fight.summaries[-1], SUMMARY_STYLE)
        self.keep_narration(N.narration_line(ev))

    def log_news(self, text: str) -> None:
        """A narrator line that isn't a turn's (a wave arriving): logged, copied with `s`, into the narration log."""
        self.fight.summaries.append(f"[{text}]")
        self.fight.log_line(self.fight.summaries[-1], SUMMARY_STYLE)
        self.keep_narration(text)

    def keep_narration(self, line: str | None) -> None:
        """A narrator line into the narration log and, when it was kept, the fight's log (what an undo takes back)."""
        self.narration.add(self.fight.round_no, line)
        if line is not None:
            self.fight.session.say(line)

    def log_checks(self, ev: Outcome) -> None:
        """Log the checks of an outcome (pass-out, yield, nerve, compulsion resist): roll, needed, result."""
        told = [c for c in ev.of(EV.Checked) if c.check in CHECK_ORDER]  # the others are said by their own lines
        for c in sorted(told, key=lambda c: CHECK_ORDER.index(c.check)):
            what, good = CHECK_WORDS[c.check]
            self.fight.log_line(
                f"   {what}: {fmt_roll(c.roll.total, c.roll.parts)} vs {c.needed} -> {good if c.passed else 'FAILED'}"
            )
