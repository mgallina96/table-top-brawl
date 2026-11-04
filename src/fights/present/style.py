"""The few look constants both hosts share: the panes' border and focus border, the scrollbars, the toasts' time.

The Textual apps' stylesheets (`StartApp.CSS`, `FightApp`'s dialogs) are made from them, and the web client's
`web/client/src/style.ts` holds the same values (`PANE_STYLE`, `PANE_FOCUS_BORDER`, `SCROLLBAR_SIZE`), so the two
can't drift (`tests/test_web_client.py` checks). `as_text()` reads a Static's text as Textual does.
"""

from __future__ import annotations

from rich.text import Text

PANE_STYLE = {"border": "round $secondary", "padding": "0 1"}  # `.pane`: every pane's border and padding
PANE_FOCUS_BORDER = "round $warning"  # `.pane:focus, .pane:focus-within`
SCROLLBAR_SIZE = 1  # `* { scrollbar-size-vertical: 1; }`
TOAST_TIMEOUT = 5.0  # App.notify()'s default timeout, in seconds


def as_text(text: Text | str) -> Text:
    """Rich Text of a Static's text: Text as it is, a str read as markup (plain when it isn't valid markup)."""
    if isinstance(text, Text):
        return text
    try:
        return Text.from_markup(text)
    except Exception:  # noqa: BLE001  a string that isn't markup is shown as it is
        return Text(text)
