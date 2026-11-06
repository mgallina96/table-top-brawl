"""Creature icons (creature-icons): the `icon` key, the icon files and their checks.

The fixture data root has one icon, tests/fixtures/data/icons/dragon.svg (a `body` circle and a `cut` rect); a broken
icon is written to tmp_path and the icons folder pointed at it.
"""

from __future__ import annotations

import pytest

from fights.engine import balance as B
from fights.engine import icons as I
from fights.engine import resolve as R


def plain(make_char, name: str, **extra) -> dict:
    """A sheet as a file holds it (no in-memory keys), with `extra`."""
    c = {k: v for k, v in make_char(name, **extra).items() if not k.startswith("_")}
    c.pop("current_status", None)
    return c


def test_a_creature_passes_its_icon_on():
    """Scenario "A creature passes its icon on": a template with "icon": "dragon" spawns a sheet with it."""
    tpl = dict(R.creature_template("drake"), icon="dragon")
    assert R.creature_sheet(tpl, "Smaug")["icon"] == "dragon"
    assert "icon" not in R.creature_sheet(R.creature_template("drake"), "Puff")


def test_an_unknown_icon(make_char):
    """Scenario "An unknown icon": a sheet with "icon": "unicorn" and no icons/unicorn.svg: lint_sheet() reports it,
    naming `unicorn`; the template's lint too. A known icon is no error."""
    errors, _ = B.lint_sheet(plain(make_char, "Uni", icon="unicorn"))
    assert any("unicorn" in e for e in errors)
    assert B.lint_sheet(plain(make_char, "Dra", icon="dragon"))[0] == []
    errors, _ = B.lint_creature(dict(R.creature_template("drake"), icon="unicorn"))
    assert any("unicorn" in e for e in errors)
    assert B.lint_creature(dict(R.creature_template("drake"), icon="dragon"))[0] == []


def test_a_valid_icon():
    """Scenario "A valid icon": the fixture icon's `body` circle and `cut` rect, in document order, not in dots."""
    assert I.load("dragon") == (
        ("body", "circle", {"cx": 50.0, "cy": 50.0, "r": 40.0}, False),
        ("cut", "rect", {"x": 40.0, "y": 40.0, "width": 20.0, "height": 20.0}, False),
    )
    assert I.names() == ["dragon"]


@pytest.fixture
def icons_in(tmp_path, monkeypatch):
    """Write an icon file of that name and content into a fresh icons folder (the one the chain finds)."""
    folder = tmp_path / "icons"
    folder.mkdir()
    monkeypatch.setattr(I, "ICONS_PATH", folder)

    def write(name: str, body: str) -> str:
        path = folder / f"{name}.svg"
        path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{body}</svg>', encoding="utf-8")
        return str(path)

    return write


def test_a_script_in_an_icon(icons_in):
    """Scenario "A script in an icon": a `<script>` element is an error naming the file and `script`."""
    path = icons_in("evil", '<circle class="body" cx="5" cy="5" r="4"/><script>alert(1)</script>')
    with pytest.raises(I.IconError) as e:
        I.load("evil")
    assert path in str(e.value) and "script" in str(e.value)


def test_a_shape_in_dots(icons_in):
    """Scenario "A shape in dots": a `path` with class="body dots" loads as ("body", "path", {d}, True)."""
    icons_in("winged", '<path class="body dots" d="M0 0 L10 10 Z"/><path class="line  dots" d="M1 1 L2 2"/>')
    assert I.load("winged") == (("body", "path", {"d": "M0 0 L10 10 Z"}, True), ("line", "path", {"d": "M1 1 L2 2"}, True))


@pytest.mark.parametrize("cls", ["body wings", "dots body", "body dots dots", "dots"])
def test_a_bad_class_token(icons_in, cls):
    """Scenario "A bad class token": a `path` with class="body wings" (or `dots` first, twice, alone) is an error
    naming the file and `path`."""
    path = icons_in("odd", f'<path class="{cls}" d="M0 0 L10 10 Z"/>')
    with pytest.raises(I.IconError) as e:
        I.load("odd")
    assert path in str(e.value) and "path" in str(e.value)


def test_an_icons_baseline(icons_in):
    """Scenario "An icon's baseline": a valid `data-baseline` loads (the default 100 without one), and
    data-baseline="120" (or a word) is an error naming the file."""
    folder = I.ICONS_PATH
    (folder / "low.svg").write_text('<svg viewBox="0 0 100 100" data-baseline="90"><circle class="body" cx="5" cy="5" r="4"/></svg>')
    assert I.baseline("low") == 90.0 and I.load("low")
    icons_in("plain", '<circle class="body" cx="5" cy="5" r="4"/>')
    assert I.baseline("plain") == I.DEFAULT_BASELINE == 100.0
    for bad in ("120", "-1", "feet"):
        path = folder / "high.svg"
        path.write_text(f'<svg viewBox="0 0 100 100" data-baseline="{bad}"><circle class="body" cx="5" cy="5" r="4"/></svg>')
        I._CACHE.clear()  # noqa: SLF001  the file rewritten within the mtime's resolution
        with pytest.raises(I.IconError) as e:
            I.load("high")
        assert str(path) in str(e.value) and "data-baseline" in str(e.value)


def test_a_shape_without_a_class(icons_in):
    """Scenario "A shape without a class": a `path` with no class is an error naming the file and `path`."""
    path = icons_in("bare", '<path d="M0 0 L10 10 Z"/>')
    with pytest.raises(I.IconError) as e:
        I.load("bare")
    assert path in str(e.value) and "path" in str(e.value)


@pytest.mark.parametrize(
    "body",
    [
        '<g transform="scale(2)"><circle class="body" cx="5" cy="5" r="4"/></g>',
        '<circle class="body" cx="5" cy="5" r="4" style="fill:red"/>',
        '<circle class="body shade" cx="5" cy="5" r="4"/>',
        '<circle class="glow" cx="5" cy="5" r="4"/>',
        '<rect class="body" x="1" y="1" width="w" height="2"/>',
        '<path class="body" d="M0 0 url(x)"/>',
        '<text class="body">hi</text>',
    ],
)
def test_anything_else_is_refused(icons_in, body):
    """A transform, a style, two classes or an unknown one, a non-number, bad path data, another tag: errors."""
    icons_in("bad", body)
    assert I.error("bad")


def test_a_doctype_is_refused(icons_in, tmp_path):
    """No entity is ever expanded: a DOCTYPE is refused before parsing."""
    path = tmp_path / "icons" / "ent.svg"
    path.write_text('<!DOCTYPE svg [<!ENTITY a "aaaa">]><svg viewBox="0 0 100 100">&a;</svg>', encoding="utf-8")
    assert "DOCTYPE" in (I.error("ent") or "")


def test_the_view_box(icons_in):
    """The root needs viewBox="0 0 100 100"; a `g` without attributes is read through."""
    icons_in("ok", '<g><g><ellipse class="shade" cx="5" cy="5" rx="4" ry="2"/></g></g>')
    assert I.load("ok") == (("shade", "ellipse", {"cx": 5.0, "cy": 5.0, "rx": 4.0, "ry": 2.0}, False),)
    folder = I.ICONS_PATH
    (folder / "wide.svg").write_text('<svg viewBox="0 0 200 100"><circle class="body" cx="5" cy="5" r="4"/></svg>')
    assert "viewBox" in (I.error("wide") or "")
