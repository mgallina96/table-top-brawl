"""The layout arithmetic of the fight screen, and of the replay viewer that draws it: their panes' sizes for a window.

fight_layout(): the fighters in a bar at the top, the turn panel over the details on the left, the map in the rest,
the log at the bottom (or hidden). The fight applies it (fit_map(); Board.fit_window()). A plain function.
"""

from __future__ import annotations

# the layout's shares (of the space between header and footer) and their bounds
SIDE_SHARE, SIDE_MIN, SIDE_MAX = 0.32, 36, 56  # the turn panel and the details, left of the map (columns)

LOG_SHARE, LOG_MIN, LOG_MAX = 0.20, 6, 14  # the log, full width at the bottom (rows)

MAP_MIN = (8, 6)  # the smallest map window (cells) the pane shows

BAR_ROWS = 5  # the fighters' bar at the top of the fight screen, its border included (rows)


def fight_layout(width: int, height: int, *, pane: bool, tall: bool = False, log: bool = True) -> dict:
    """The fight screen's sizes for a `width` x `height` window (columns and rows).

    The fighters' bar (`bar` rows) and the log (`log` rows, 0 when it is hidden) take the whole width; between them
    (`main` rows) are the turn panel over the details (`side` columns) and the map, whose `window` is in cells.
    `pane`: the map pane shows (without it the turn panel and the details share the width, side by side); `tall`: the
    map takes the turn panel's and the details' columns too (m's step between the map focused and hidden).
    """
    body = max(1, height - 2)
    log_rows = max(LOG_MIN, min(LOG_MAX, int(LOG_SHARE * body + 0.5))) if log else 0
    main = max(1, body - BAR_ROWS - log_rows)
    side = max(SIDE_MIN, min(SIDE_MAX, int(SIDE_SHARE * width + 0.5)))
    if not pane:
        side = width
    elif tall:
        side = 0
    cols = max(MAP_MIN[0], (width - side - 4) // 2)  # the padding and the border
    rows = max(MAP_MIN[1], main - 2 - 1)  # the border, the off-screen line
    return {
        "bar": BAR_ROWS,
        "log": log_rows,
        "main": main,
        "side": side,
        "map": main if pane else 0,
        "window": (cols, rows),
        "stacked": pane,
    }
