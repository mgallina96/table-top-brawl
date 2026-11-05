"""The fight screen's layout arithmetic (fight.py): the sizes of its panes for a terminal of a given size.

screen_layout() is a plain function: the sidebar's width, the log's height, the map pane's and the work row's
heights, the turn panel's width and the map's window, from the terminal's size, whether the map pane shows, the
map's height and the rulers. The app applies them (FightApp.fit_map(), fit_log(); Board.fit_window()).
"""

from __future__ import annotations

LEGEND_LINES = 0  # the legend's lines in the map pane (0: none, hovering a cell says what it is; M shows it all)


# the layout's shares (of the space between header and footer) and their bounds
SIDE_SHARE, SIDE_MIN, SIDE_MAX = 0.32, 36, 56  # the sidebar: roster and turn panel (columns)

LOG_SHARE, LOG_MIN, LOG_MAX = 0.20, 6, 14  # the log, full width at the bottom (rows)

WORK_SHARE, WORK_MIN = 0.42, 12  # the turn panel and the details, side by side under the map (rows)

TURN_SHARE, TURN_MIN, TURN_MAX = 0.5, 36, 60  # the turn panel's width (of the right column)

DETAIL_MIN_W = 34  # narrower than this beside the turn panel, the details go under it instead

DETAIL_STACKED = 0.4  # the details' share of the work row's height when they are under the turn panel

MAP_MIN = (8, 6)  # the smallest map window (cells) the pane shows


def screen_layout(width: int, height: int, *, pane: bool, grid_h: int, rulers: bool, tall: bool = False) -> dict:
    """The screen's sizes for a `width` x `height` terminal (columns and rows).

    The screen's sizes for the terminal (columns and rows): the sidebar's (the roster's) width, the log's
    height, the map pane's and the work row's (turn panel and details) heights, the turn panel's width and the
    map window (cells). Shares are of the space between header and footer. `pane`: the map pane shows; `grid_h`:
    the map's height (cells); `rulers`: the map's rulers are on; `tall`: the map takes the work row's rows too (m's
    step between the map focused and hidden: the turn panel and the details hidden).
    """
    w, h = width, height
    body = max(1, h - 2)
    log = max(LOG_MIN, min(LOG_MAX, int(LOG_SHARE * body + 0.5)))
    main = max(1, body - log)
    side = max(SIDE_MIN, min(SIDE_MAX, int(SIDE_SHARE * w + 0.5)))
    right = max(1, w - side)
    if pane and tall:
        work, map_h = 0, main
    elif pane:
        work = max(WORK_MIN, int(WORK_SHARE * main + 0.5))
        map_h = max(MAP_MIN[1] + 3 + LEGEND_LINES, main - work)  # the map, shown, keeps its smallest window
        work = max(0, main - map_h)
        need = grid_h + 3 + LEGEND_LINES + int(bool(rulers))  # the border, the off-screen line
        if need < map_h:  # a map shorter than the pane: the pane fits it and the work row takes the rows left
            work += map_h - need
            map_h = need
    else:
        work, map_h = main, 0
    turn = max(TURN_MIN, min(TURN_MAX, int(TURN_SHARE * right + 0.5)))
    stacked = right - turn < DETAIL_MIN_W
    cols = max(MAP_MIN[0], (right - 4) // 2)  # the padding and the border
    rows = max(MAP_MIN[1], map_h - 2 - LEGEND_LINES - 1)  # the border, the legend, the off-screen line
    return {
        "side": side,
        "log": log,
        "work": work,
        "map": map_h,
        "turn": turn,
        "window": (cols, rows),
        "main": main,
        "stacked": stacked,
    }
