"""The fight screen's log widgets: the log pane (#log) and the expanded map's log strip (#strip).

The log's logic (LogStrip, NarrationLog, the checks' words) is `fights.present.fight.log`, re-exported here, as are
SelectableLog (moved to ui/widgets.py) and the log file's helpers.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.widgets import RichLog

from fights.present.fight import log as _moved
from fights.present.fight.keys import LOG
from fights.present.keys import title_with_key
from fights.ui.widgets import SelectableLog  # re-exported: the log's widget (moved to ui/widgets.py)

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})  # the old names, privates too

if TYPE_CHECKING:
    from textual import events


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
        fight = getattr(self.app, "fight", None)
        if self.is_mounted and hasattr(fight, "log_strip"):
            fight.log_strip.strip_scrolled()  # type: ignore[union-attr]

    def set_rows(self, rows: int) -> None:
        """The strip's height, in rows (its border's included)."""
        self.styles.height = rows

    def at_bottom(self) -> bool:
        """The strip is scrolled to its last line."""
        return self.scroll_y >= self.max_scroll_y

    def on_key(self, event: events.Key) -> None:
        """`escape` in the strip: the focus goes back to the map."""
        if event.key != "escape":
            return
        event.stop()
        event.prevent_default()
        fight = getattr(self.app, "fight", None)
        if hasattr(fight, "board") and (view := fight.board.map_view()) is not None and view.display:  # type: ignore[union-attr]
            self.call_after_refresh(view.focus)  # after this key: the map's own Esc would leave the big map


def log_pane() -> SelectableLog:
    """The log at the bottom of the fight screen (#log): focused by N or Tab, not by a click (select its text)."""
    log = SelectableLog(id="log", wrap=True, markup=False)
    log.border_title = title_with_key(LOG)
    return log


def log_pane() -> SelectableLog:
    """The log at the bottom of the fight screen (#log): focused by N or Tab, not by a click (select its text)."""
    log = SelectableLog(id="log", wrap=True, markup=False)
    log.border_title = title_with_key(LOG)
    return log
