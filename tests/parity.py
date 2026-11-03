"""Cell parity with Textual: a Textual screen read as cells, the renderer's cells, and a readable comparison.

    cells = textual_cells(app)                      # the app's screen as the compositor renders it (dialogs blended)
    grid, layout = drawn(harness)                   # the harness's top presenter through layout and render
    assert not differences(cells, grid.cells), report(cells, grid.cells)

Written for Textual 8.2 (8.2.8): it reads the compositor's full update (`Screen._compositor.render_update(full=True,
screen_stack=app._background_screens)`), the same strips Textual's SVG export prints, and resolves each segment's
Rich style to (character, foreground, background, flags) as `fights.present.render` writes a cell: `reverse`
swapped, a default colour as the theme's. A blank cell compares by its background and its underline and strike only
(bold on a space draws nothing, its foreground is never seen). A Textual upgrade reruns these tests: the reader is
ours to adapt.
"""

from __future__ import annotations

from rich.terminal_theme import MONOKAI

from fights.present import render as RD
from fights.present.render import BOLD, ITALIC, STRIKE, UNDERLINE, Cell
from present import Harness

VISIBLE_ON_BLANK = UNDERLINE | STRIKE


def _hex(color, default: str, *, foreground: bool) -> str:
    if color is None or color.is_default:
        return default
    r, g, b = color.get_truecolor(MONOKAI, foreground=foreground)
    return f"#{r:02x}{g:02x}{b:02x}"


def textual_cells(app) -> list[list[Cell]]:
    """The app's screen as rows of Cells."""
    update = app.screen._compositor.render_update(full=True, screen_stack=app._background_screens)
    fg0, bg0 = RD.Colour.parse("$foreground").hex, RD.Colour.parse("$background").hex
    rows: list[list[Cell]] = []
    for line in update.strips:
        row: list[Cell] = []
        for strip in line:
            for seg in strip:
                if seg.control:
                    continue
                st = seg.style
                fg = _hex(st.color if st else None, fg0, foreground=True)
                bg = _hex(st.bgcolor if st else None, bg0, foreground=False)
                flags = 0
                if st:
                    for attr, bit in (("bold", BOLD), ("italic", ITALIC), ("underline", UNDERLINE), ("strike", STRIKE)):
                        if getattr(st, attr):
                            flags |= bit
                    if st.reverse:
                        fg, bg = bg, fg
                row.extend(Cell(ch, fg, bg, flags) for ch in seg.text)
        rows.append(row)
    return rows


def same(a: Cell, b: Cell) -> bool:
    """Whether two cells look alike (a blank by its background and its underline and strike)."""
    if a.char != b.char or a.bg != b.bg:
        return False
    if a.char == " ":
        return (a.flags & VISIBLE_ON_BLANK) == (b.flags & VISIBLE_ON_BLANK)
    return a.fg == b.fg and a.flags == b.flags


def differences(want: list[list[Cell]], got: list[list[Cell]]) -> list[tuple[int, int, Cell | None, Cell | None]]:
    """Every cell where `got` doesn't look like `want`: (x, y, want's, got's)."""
    out = []
    for y in range(max(len(want), len(got))):
        a_row = want[y] if y < len(want) else []
        b_row = got[y] if y < len(got) else []
        for x in range(max(len(a_row), len(b_row))):
            a = a_row[x] if x < len(a_row) else None
            b = b_row[x] if x < len(b_row) else None
            if a is None or b is None or not same(a, b):
                out.append((x, y, a, b))
    return out


def report(want: list[list[Cell]], got: list[list[Cell]], limit: int = 12) -> str:
    """The first differing cells with both sides, and the rows they are on as text."""
    diffs = differences(want, got)
    if not diffs:
        return "the same"
    lines = [f"{len(diffs)} cells differ; the first {min(limit, len(diffs))} (x, y: Textual | renderer):"]
    for x, y, a, b in diffs[:limit]:
        lines.append(f"  {x:3},{y:2}: {a} | {b}")
    for y in sorted({y for _, y, _, _ in diffs})[:4]:
        lines.append(f"  row {y} Textual : {''.join(c.char for c in want[y]) if y < len(want) else ''!r}")
        lines.append(f"  row {y} renderer: {''.join(c.char for c in got[y]) if y < len(got) else ''!r}")
    return "\n".join(lines)


def drawn(h: Harness, toasts: list[RD.Toast] | None = None):
    """The harness's screen drawn by the renderer: (grid, layout)."""
    return RD.draw_screen(h.screens, h.program, h.size, h.draw_states, toasts=toasts)


# =========================================================================== the start menu's screens, both ways


def runs(logs, count: int = 30) -> None:
    """`count` saved fights in `logs`, more than a Resume list shows at 160x45."""
    from test_start_menu import fight_folder  # the start menu's tests make fight folders

    for i in range(count):
        fight_folder(logs, f"2026-10-{1 + i:02d}_101500", "aida_grassi", "zoie_ross")


def chronicle_with_a_save(tmp_path) -> None:
    """A chronicle with a quick-save (the newest run) and an older fight below it, in tmp_path/logs."""
    from fights.engine import saves as SV
    from test_start_menu import fight_folder
    from test_world_screens import new_chronicle

    chron = new_chronicle(tmp_path)
    SV.save(chron.folder, SV.QUICK)
    fight_folder(tmp_path / "logs", "2026-11-01_090000", "aida_grassi", "zoie_ross")


LOAD = ("r", "down", "up", "l")  # Resume, the chronicle (the newest run), its Load box
SCREENS = {  # a start-menu screen: the keys that open it from the home, the logs it needs ("runs", "chronicle")
    "home": ((), None),
    "new": (("n",), None),
    "resume": (("r", "down", "down"), "runs"),
    "setting": (("s",), None),
    "fighters": (("n", "enter"), None),
    "tournament": (("n", "down", "down", "enter"), None),
    "campaign": (("n", "down", "down", "down", "enter"), None),
    "world": (("n", "down", "down", "down", "down", "enter"), None),
    "load": (LOAD, "chronicle"),
    "question": ((*LOAD, "enter"), "chronicle"),
    "keys": (("question_mark",), None),
}
SIZES = ((160, 45), (120, 40), (100, 30))


def start_menu_kw(tmp_path) -> dict:
    """The start menu's folders over the fixtures, its logs in tmp_path/logs."""
    from fights import fight as F
    from fights.engine import resolve as R

    return {
        "logs": tmp_path / "logs",
        "fighters": F.FIGHTERS_PATH,
        "scenarios": R.SCENARIOS_PATH,
        "tournaments": R.TOURNAMENTS_PATH,
    }


def prepare(tmp_path, logs: str | None) -> None:
    """The logs a screen needs."""
    if logs == "runs":
        runs(tmp_path / "logs")
    elif logs == "chronicle":
        chronicle_with_a_save(tmp_path)


def widget_name(w) -> str | None:
    """A widget's id, or "header" / "footer" for those (the layout engine's names)."""
    return w.id or {"Header": "header", "Footer": "footer"}.get(type(w).__name__)


def textual_screen(tmp_path, keys, size, *, toast: str | None = None):
    """The Textual start menu after `keys` at `size`: (its cells, each named widget's region)."""
    import asyncio

    from fights.ui.fight import start as FS
    from tui import press, settled, until

    app = FS.StartApp(**start_menu_kw(tmp_path))
    out = {}

    def toast_up() -> bool:
        return any(type(w).__name__ == "Toast" and w.region.width for w in app.screen.walk_children())

    async def go():
        async with app.run_test(size=size, notifications=toast is not None) as pilot:
            await until(pilot, lambda: app.ready)
            await settled(pilot)
            for key in keys:
                await press(pilot, key)
            if toast is not None:
                app.notify(toast, severity="warning")
                await until(pilot, toast_up)
            await settled(pilot)
            out["cells"] = textual_cells(app)
            out["regions"] = {
                widget_name(w): tuple(w.region) for w in app.screen.walk_children() if widget_name(w) is not None
            }

    asyncio.run(go())
    return out["cells"], out["regions"]


def harness_screen(tmp_path, keys, size) -> Harness:
    """The start menu in the harness after `keys` at `size`."""
    from fights.present.start import screens as PS

    h = Harness(PS.StartMenu(**start_menu_kw(tmp_path)), size)
    h.press(*keys)
    return h
