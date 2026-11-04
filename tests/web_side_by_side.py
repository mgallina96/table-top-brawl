"""The side-by-side page (web-dom-client, design D11): each manual screenshot beside the browser's picture of it.

    uv run python tests/web_side_by_side.py [--only NAME ...]    # writes .scratch/web-dom-client/parity.html

A tool, not a test (tests/test_web_client.py checks its recipes are the manual's). For each recipe of
docs/manual/screenshots.py, the recipe runs as the manual's tool runs it (its app in a scratch folder, its size, its
steps); at the shot, the presenters on the app's screens, which no host owns, are handed to a web `Session`, served,
and Chromium takes the page's picture at the recipe's size in cells. The page shows the committed Textual SVG beside
it, for the user's eye: pixels and fractions of a cell are accepted, a missing pane, word, colour, glyph, key or focus
is not.
"""

from __future__ import annotations

import argparse
import asyncio
import html
import importlib.util
import io
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".scratch" / "web-dom-client"
IMAGES = ROOT / "docs" / "manual" / "images"


def screenshots():  # noqa: ANN201  the manual's tool, as a module
    """docs/manual/screenshots.py, imported as a module."""
    spec = importlib.util.spec_from_file_location("manual_screenshots", ROOT / "docs" / "manual" / "screenshots.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules["manual_screenshots"] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def recipe_names() -> list[str]:
    """The recipes this tool shoots: every recipe of the manual's tool, in its order."""
    return [r.name for r in screenshots().RECIPES]


def manual_recipe_names() -> list[str]:
    """The recipes the manual's tool lists (`screenshots.py --list`)."""
    out = io.StringIO()
    with redirect_stdout(out):
        screenshots().main(["--list"])
    return [line.split()[0] for line in out.getvalue().splitlines() if line.strip()]


def page(rows: list[tuple[str, str, str]]) -> str:
    """The page: per recipe (its name, the Textual picture's path, the browser's), the two side by side."""
    parts = []
    for name, svg, png in rows:
        parts.append(
            f'<section id="{html.escape(name)}"><h2>{html.escape(name)}</h2><div class="pair">'
            f'<figure><img src="{html.escape(svg)}" alt="Textual: {html.escape(name)}"><figcaption>Textual</figcaption>'
            f'</figure><figure><img src="{html.escape(png)}" alt="browser: {html.escape(name)}">'
            f"<figcaption>browser (DOM client)</figcaption></figure></div></section>"
        )
    style = (
        "body{background:#121212;color:#e0e0e0;font-family:sans-serif;margin:16px}"
        ".pair{display:flex;gap:12px;flex-wrap:wrap}figure{margin:0;flex:1 1 600px;min-width:0}"
        "img{width:100%;height:auto;border:1px solid #333}h2{font-size:16px;margin:24px 0 8px}"
    )
    body = "".join(parts)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Web DOM client side by side</title>'
        f"<style>{style}</style></head><body><h1>The manual's screenshots, Textual and the browser</h1>{body}</body></html>"
    )


async def presenters_at_the_shot(shots, recipe, work: Path) -> tuple[object, list]:
    """Run `recipe` as the manual's tool does, up to its shot: the app's program and its screens' presenters."""
    app = recipe.app(work)
    async with app.run_test(size=recipe.size) as pilot:
        await shots.start(app, pilot, timeout=60, screen=recipe.ready)
        for step in recipe.steps:
            await step.run(app, pilot)
        app.clear_notifications()
        await shots.settled(pilot, timeout=30)
        stack = [s.presenter for s in app.screen_stack if getattr(s, "presenter", None) is not None]
        return app.program, stack


def session_of(program: object, stack: list, size: tuple[int, int]):  # noqa: ANN201  a host Session
    """A web session holding `stack` (the presenters as the Textual app left them), for `program`'s keys and title."""
    from fights.present.presenter import Presenter  # noqa: PLC0415
    from fights.web import host as H  # noqa: PLC0415

    class Held(type(program)):  # type: ignore[misc]  # the program's title and keys, the stack given
        def __init__(self) -> None:  # noqa: D107  nothing to build: the stack is given
            pass

        def first(self) -> Presenter:
            return stack[0]

        def next(self, value: object) -> None:  # noqa: ARG002  the shot never goes on
            return None

    s = H.Session(Held(), size)
    s.stack.clear()
    for p in stack:
        p.attach(H.WebContext(s, p))
        if callable(getattr(p, "touch", None)):
            p.touch()  # a view kept from before the Textual app's last changes is built again
        s.stack.append(H.Frame(p))
    return s


def browser_shot(session, size: tuple[int, int], path: Path) -> None:
    """Serve `session` and write Chromium's picture of it at `size` in cells to `path`."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    from fights.web import server as SV  # noqa: PLC0415
    from web_browser import launch, serving  # noqa: PLC0415

    class One(SV.Server):
        def new_session(self, _size: tuple[int, int]):  # noqa: ANN202  the session given
            session.hub = self.watch
            return session

    server = One(lambda: None)
    with serving(server.app()) as url, sync_playwright() as p:
        browser, why = launch(p)
        if browser is None:
            raise SystemExit(why)
        probe = browser.new_page()
        probe.goto(url + f"?cols={size[0]}&rows={size[1]}")
        probe.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
        cw, lh = probe.evaluate(
            "['--cell', '--line'].map(v => parseFloat(getComputedStyle(document.documentElement).getPropertyValue(v)))"
        )
        probe.close()
        page = browser.new_page(viewport={"width": round(size[0] * cw), "height": round(size[1] * lh)})
        page.goto(url + f"?cols={size[0]}&rows={size[1]}&contrast=0")
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=30000)
        page.wait_for_timeout(400)  # the sizes the page reports, and the answer to them
        page.screenshot(path=str(path))
        browser.close()


def main(argv: list[str] | None = None) -> int:
    """Shoot the recipes in the browser and write the page; returns the exit code."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", action="append", default=[], metavar="NAME", help="only this recipe (repeatable)")
    args = p.parse_args(argv)
    shots = screenshots()
    from fights.engine import settings as SET  # noqa: PLC0415

    SET.activate(SET.choose(env=False))
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for recipe in shots.RECIPES:
        png = OUT / f"{recipe.name}.png"
        if args.only and recipe.name not in args.only:  # its picture as last shot: the page lists every recipe
            rows.append((recipe.name, f"../../docs/manual/images/{recipe.name}.svg", png.name))
            continue
        with tempfile.TemporaryDirectory(prefix="fights_side_") as tmp:
            try:
                program, stack = asyncio.run(presenters_at_the_shot(shots, recipe, Path(tmp)))
                browser_shot(session_of(program, stack, recipe.size), recipe.size, png)
            except Exception as e:  # noqa: BLE001  a recipe that fails says so on the page, the others go on
                print(f"{recipe.name}: {type(e).__name__}: {e}", file=sys.stderr)  # noqa: T201  a tool
        svg = Path("..") / ".." / "docs" / "manual" / "images" / f"{recipe.name}.svg"
        rows.append((recipe.name, svg.as_posix(), png.name))
        print(recipe.name, flush=True)  # noqa: T201  a tool says what it shot
    (OUT / "parity.html").write_text(page(rows), encoding="utf-8")
    print(OUT / "parity.html")  # noqa: T201  a tool says what it wrote
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "tests"))
    sys.exit(main())
