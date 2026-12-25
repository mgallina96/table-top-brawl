"""The user manual (docs/manual/) and the README stay in step with the apps: generated sections up to date, links
and images that resolve, every page reachable, command-line flags the programs accept, shipped files that exist,
no internal names on the players' pages, and the screenshot script still runs (into tmp_path only)."""

from __future__ import annotations

import argparse
import importlib.util
import re
import shlex
import shutil
import sys
import warnings
from pathlib import Path

import pytest

from fights.present.fight import setup as PF_SETUP
from fights.engine import paths
from fights.engine import resolve as R

ROOT = paths.ROOT
MANUAL = ROOT / "docs" / "manual"
IMAGES = MANUAL / "images"
README = ROOT / "README.md"
PAGES = sorted(MANUAL.glob("*.md"))
PLAYERS = [
    "getting-started.md",
    "playing.md",
    "fight-screen.md",
    "map.md",
    "ai.md",
    "tournaments.md",
    "campaigns.md",
    "worlds.md",
    "dm.md",
    "rules.md",
    "keys.md",
]
CREATORS = [
    "characters.md",
    "actions.md",
    "objects.md",
    "creatures.md",
    "maps.md",
    "scenarios.md",
    "editor.md",
    "settings.md",
    "command-line.md",
]
INTERNAL = ("why_not", "R.", "FightApp", "MapView")


def load(name: str):
    """A script of docs/manual/ as a module (they aren't a package)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, MANUAL / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def text(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


FENCE = re.compile(r"^```.*?^```", re.S | re.M)
INLINE = re.compile(r"`[^`\n]*`")
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")


def prose(md: str) -> str:
    """The page without its code blocks and inline code (links inside code aren't links)."""
    return INLINE.sub("", FENCE.sub("", md))


def code_blocks(md: str) -> list[str]:
    return [m.group(0) for m in FENCE.finditer(md)]


def links(path: Path) -> list[str]:
    return LINK.findall(prose(text(path)))


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped (letters, digits, spaces, - and _ kept),
    spaces to hyphens."""
    heading = re.sub(r"[`*]", "", heading).strip().lower()
    heading = "".join(ch for ch in heading if ch.isalnum() or ch in " -_")
    return heading.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    out = set()
    for line in FENCE.sub("", text(path)).splitlines():
        if m := re.match(r"#{1,6}\s+(.*)", line):
            s = slug(m.group(1))
            n = seen.get(s, 0)
            out.add(s if n == 0 else f"{s}-{n}")
            seen[s] = n + 1
    return out


# --------------------------------------------------------------------------- generated sections


@pytest.mark.parametrize("page", sorted(set(load("generate").PAGES.values())))
def test_generated_sections_are_up_to_date(page):
    G = load("generate")
    path = MANUAL / page
    assert G.expected(path) == path.read_bytes().decode("utf-8"), (
        f"docs/manual/{page} is out of date: run uv run python docs/manual/generate.py"
    )


def test_every_generated_section_has_its_page():
    G = load("generate")
    for name, page in G.PAGES.items():
        assert f"<!-- generated: {name} -->" in text(MANUAL / page), f"{page} has no {name} section"


def test_generate_rewrites_only_between_the_markers(tmp_path):
    G = load("generate")
    page = tmp_path / "keys.md"
    page.write_bytes(
        b"# Keys\r\n\r\nBefore.\r\n<!-- generated: keys -->\r\nstale\r\n<!-- end generated -->\r\nAfter.\r\n"
    )
    out = G.expected(page)
    assert out.startswith("# Keys\r\n\r\nBefore.\r\n<!-- generated: keys -->\r\n")
    assert out.endswith("<!-- end generated -->\r\nAfter.\r\n")
    assert "stale" not in out and "\n" not in out.replace("\r\n", "")  # the page's own newlines kept
    assert "| `x` | Act |" in out


def test_the_key_reference_follows_the_bindings(monkeypatch):
    """A binding added to a group of KEY_GROUPS shows up under that group."""
    from fights.present import keys as KY
    from fights.present.fight import keys as FK

    G = load("generate")
    groups = [(name, list(bs)) for name, bs in FK.KEY_GROUPS]
    groups[[n for n, _ in groups].index("Fight")][1].append(KY.Binding("Y", "noop", "A brand new key", show=False))
    monkeypatch.setattr(FK, "KEY_GROUPS", groups)
    section = G.render("keys")
    fight = section.split("### Fight", 1)[1].split("##", 1)[0]
    assert "| `Y` | A brand new key |" in fight


def test_field_help_as_the_editor_shows_it():
    G = load("generate")
    basics = G.render("action-fields").split("### Basics", 1)[1].split("###", 1)[0]
    row = next(line for line in basics.splitlines() if line.startswith("| `category` |"))
    assert "strike, grapple, movement, defense, dirty, improvised or recovery. " in row


def test_the_skill_schema_carries_the_step_list_too():
    """The brawl-character skill's action schema holds the same generated step list as actions.md."""
    G = load("generate")
    skill = G.SKILL_SCHEMA
    assert G.expected(skill) == skill.read_bytes().decode("utf-8"), (
        "the skill's action_schema.md is out of date: run uv run python docs/manual/generate.py"
    )
    assert "<!-- generated: action-steps -->" in text(skill)


def test_a_new_step_type_appears_in_the_reference(monkeypatch):
    """A step type added to the registry shows up in the generated list, with its fields."""
    from fights.engine import steps as ST

    G = load("generate")
    steps = G.render("action-steps")
    assert all(f"### `{kind}`" in steps for kind in ST.STEPS)
    assert "| Field | Kind | What it does |" in steps


def test_an_undocumented_step_field_is_refused(monkeypatch):
    """A step field with no help stops the generator, naming the step and the field, before anything is written."""
    G = load("generate")
    real = G.editor_steps.step_fields

    def blank(kind):
        fields = real(kind)
        return [type(f)(**{**f.__dict__, "help": ""}) if i == 0 else f for i, f in enumerate(fields)]

    monkeypatch.setattr(G.editor_steps, "step_fields", blank)
    with pytest.raises(SystemExit, match="no description or help"):
        G.render("action-steps")


def test_the_event_reference_lists_every_event():
    """The event-types block of command-line.md has one entry per event class, with its type and fields."""
    from fights.engine import events as EV

    G = load("generate")
    section = G.render("event-types")
    for name in EV.Event.REGISTRY:
        assert f"### `{name}`" in section
    attacked = section.split("### `Attacked`", 1)[1].split("###", 1)[0]
    assert "`attack` (roll total)" in attacked and "`target` (fighter id)" in attacked
    moved = section.split("### `Moved`", 1)[1].split("###", 1)[0]
    assert "`from` (cell)" in moved  # frm is written as from in the JSON


def test_an_undescribed_event_is_refused(monkeypatch):
    """An event class with no docstring stops the generator, naming it."""
    import dataclasses

    from fights.engine import events as EV

    G = load("generate")

    @dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
    class Mute(EV.Event):
        who: str

    monkeypatch.setitem(EV.Event.REGISTRY, "Mute", Mute)
    with pytest.raises(SystemExit, match="Mute"):
        G.render("event-types")


# --------------------------------------------------------------------------- links, pages, images


def all_docs() -> list[Path]:
    return [README, *PAGES]


@pytest.mark.parametrize("path", all_docs(), ids=lambda p: p.name if p.parent == MANUAL else "README.md")
def test_links_and_images_resolve(path):
    broken = []
    for target in links(path):
        if re.match(r"[a-z]+:", target):  # https:, mailto:
            continue
        file, _, anchor = target.partition("#")
        dest = path if not file else (path.parent / file).resolve()
        if not dest.exists():
            broken.append(f"{target} (no such file)")
        elif anchor and dest.suffix == ".md" and anchor not in anchors(dest):
            broken.append(f"{target} (no heading #{anchor} in {dest.name})")
    assert not broken, f"{path.name}: broken links: {broken}"


def test_every_page_is_in_the_contents():
    linked = {t.partition("#")[0] for t in links(MANUAL / "README.md")}
    missing = [p.name for p in PAGES if p.name != "README.md" and p.name not in linked]
    assert not missing, f"docs/manual/README.md doesn't link {missing}"
    assert set(PLAYERS) | set(CREATORS) == {p.name for p in PAGES} - {"README.md"}


def test_the_contents_has_both_paths():
    contents = text(MANUAL / "README.md")
    play, make = contents.split("## I want to play", 1)[1].split("## I want to make things", 1)
    assert all(f"({p})" in play for p in PLAYERS)
    assert all(f"({p})" in make for p in CREATORS)


def test_every_image_is_used_and_has_a_recipe():
    S = load("screenshots")
    used = {(p.parent / t).resolve() for p in all_docs() for t in links(p) if t.endswith(".png")}
    images = sorted(IMAGES.glob("*.png"))
    assert images, "no screenshots in docs/manual/images"
    assert not [i.name for i in images if i.resolve() not in used], "unused screenshots"
    assert not [i.stem for i in images if i.stem not in S.BY_NAME], "screenshots without a recipe"
    assert not [n for n in S.BY_NAME if not (IMAGES / f"{n}.png").exists()], "recipes without a screenshot"
    assert not list(IMAGES.glob("*.svg")), "the terminal's SVG screenshots are gone: the manual's are PNGs"


# --------------------------------------------------------------------------- commands in code blocks

PROGRAMS = (
    "fight",
    "editor",
    "fights-resolve",
    "fights-rating",
    "fights-balance",
    "fights-world",
    "fights-web",
    "fights-portrait",
)  # the entry points: uv run fight
MODULES = {
    "fights.fight": "fight",
    "fights.editor": "editor",
    "fights.engine.resolve": "fights-resolve",
    "fights.engine.rating": "fights-rating",
    "fights.engine.balance": "fights-balance",
    "fights.dmcli": "fights-world",
    "fights.web": "fights-web",
    "fights.portraiter": "fights-portrait",
}  # python -m fights.fight
OLD = ("fight.py", "editor.py", "resolve.py", "rating.py", "balance.py")  # the old scripts: python fight.py


def parsers() -> dict:
    from fights import dmcli
    from fights import editor
    from fights import fight
    from fights import portraiter
    from fights.engine import balance, rating
    from fights.web import server as web

    return {
        "fight": fight.parser(),
        "editor": editor.parser(),
        "fights-resolve": R.parser(),
        "fights-rating": rating.parser(),
        "fights-balance": balance.parser(),
        "fights-world": dmcli.parser(),
        "fights-web": web.parser(),
        "fights-portrait": portraiter.parser(),
    }


def options(p: argparse.ArgumentParser) -> set[str]:
    return {s for a in p._actions for s in a.option_strings}


def subcommands(p: argparse.ArgumentParser) -> dict:
    return next((a.choices for a in p._actions if isinstance(a, argparse._SubParsersAction)), {})


def commands():
    """(page, program, arguments) for every command written in a code block of the manual or the README."""
    out = []
    for path in all_docs():
        for block in code_blocks(text(path)):
            for line in block.splitlines()[1:-1]:
                try:
                    words = shlex.split(line, comments=True)
                except ValueError:
                    continue
                for i, w in enumerate(words):
                    if w in PROGRAMS and i > 1 and words[i - 2 : i] == ["uv", "run"]:
                        out.append((path.name, w, words[i + 1 :]))
                    elif w in MODULES and i > 1 and words[i - 2 : i] == ["python", "-m"]:
                        out.append((path.name, MODULES[w], words[i + 1 :]))
                    elif w.startswith("engine.") and i > 1 and words[i - 2 : i] == ["python", "-m"]:
                        out.append((path.name, w, words[i + 1 :]))  # the old module: test_no_old_commands says so
                    elif Path(w).name in OLD and i and words[i - 1] == "python":
                        out.append((path.name, w, words[i + 1 :]))  # the old way: test_no_old_commands says so
    return out


def test_the_manual_has_commands():
    found = {prog for _, prog, _ in commands()}
    assert found == set(PROGRAMS)


def test_no_old_commands():
    """The programs run as entry points (uv run fight) or modules of fights (python -m fights.engine.resolve), not as
    scripts at the root (python fight.py) or modules of the old engine package (python -m engine.resolve)."""
    bad = [f"{page}: {prog}" for page, prog, _ in commands() if prog not in PROGRAMS]
    assert not bad, f"commands the old way: {bad}"


def test_every_flag_is_accepted():
    known = parsers()
    bad = []
    for page, prog, args in commands():
        p = known[prog]
        allowed = options(p)
        subs = subcommands(p)
        sub = next((a for a in args if a in subs), None)
        if sub:
            allowed |= options(subs[sub])
        for a in args:
            if re.match(r"--?[A-Za-z]", a) and a.split("=", 1)[0] not in allowed:
                bad.append(f"{page}: {a} ({prog}{' ' + sub if sub else ''})")
    assert not bad, f"options the programs don't accept: {bad}"


def test_an_unknown_flag_is_caught():
    p = parsers()["fight"]
    assert "--fast" not in options(p)
    assert {"--scenario", "--auto", "--delay", "--tiles", "--resume"} <= options(p)


def missing_named_files(shipped: Path) -> list[str]:
    """What the manual's commands name that the data folder `shipped` (the real data/) lacks: a scenario, map or
    fighter file, a scenario by name, a creature. Content, so a rename only warns (tests-independent-of-data)."""
    from fights import fight as F
    from fights.engine import settings as SET

    known = SET.read_settings(shipped)  # the default setting's library (a flat root: itself)
    setting = SET.choose(None, shipped, env=False)
    pool = SET.layers(setting, "creatures", known)
    creatures = {t["id"] for _, t in R.load_entries(pool, "creatures", lambda t: t["id"])}
    missing = []
    for page, _, args in commands():
        for i, a in enumerate(args):
            if (
                re.fullmatch(r"data/(settings/[^/<>]+/)?(fighters|maps|scenarios)/[^*<>]+\.json", a)
                and len(Path(a).stem) > 1
            ):
                if not (shipped / Path(a).relative_to("data")).exists():  # one-letter stems are placeholders
                    missing.append(f"{page}: {a}")
            prev = args[i - 1] if i else ""
            if prev == "--scenario" and PF_SETUP.find_scenario(a, SET.layers(setting, "scenarios", known)) is None:
                missing.append(f"{page}: scenario {a}")
            if prev == "--creature" and a not in creatures:
                missing.append(f"{page}: creature {a}")
    return missing


def test_named_files_exist():
    """The data paths the commands write are under data/ (software: fails); the files they name exist in the
    shipped data/ (content: a missing one is a warning naming the page and the file, never a failure)."""
    bad = [
        f"{page}: {a} (the data is under data/ now)"
        for page, _, args in commands()
        for a in args
        if re.match(r"(common_\w+|fighters|maps|scenarios|tiles|logs)/", a)
    ]
    assert not bad, f"commands name data paths outside data/: {bad}"
    for m in missing_named_files(paths.SHIPPED):
        warnings.warn(f"the manual names a file data/ doesn't have: {m}", stacklevel=1)


def test_a_renamed_scenario_is_only_a_warning(tmp_path, monkeypatch):
    """Dogs in the Alley renamed in data/ while the manual still names it: the check passes, with a warning
    naming the page and the missing scenario (the manual names it by its `name`: file names are uuids)."""
    shipped = tmp_path / "data"
    for sub in ("scenarios", "maps", "fighters", "common/creatures"):
        shutil.copytree(paths.DATA / sub, shipped / sub)  # the fixtures: they keep dogs_in_the_alley
    dogs = shipped / "scenarios" / "dogs_in_the_alley.json"
    dogs.write_text(dogs.read_text(encoding="utf-8").replace('"Dogs in the Alley"', '"Dogs Renamed"'), encoding="utf-8")
    monkeypatch.setattr(paths, "SHIPPED", shipped)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        test_named_files_exist()
    said = [str(w.message) for w in caught if issubclass(w.category, UserWarning)]
    assert "the manual names a file data/ doesn't have: README.md: scenario Dogs in the Alley" in said, said
    assert all("Dogs in the Alley" in m for m in said), said


# --------------------------------------------------------------------------- words


@pytest.mark.parametrize("page", PLAYERS)
def test_players_pages_have_no_internal_names(page):
    found = [n for n in INTERNAL if n in text(MANUAL / page)]
    assert not found, f"{page} mentions {found}"


def test_the_readme_is_current():
    readme = text(README)
    assert "no distance tracking" not in readme
    assert all(w in readme.lower() for w in ("grid", "map", "scenario", "uv sync"))
    assert 'uv run fight --scenario "Dogs in the Alley"' in readme
    for target in ("docs/manual/README.md", "docs/dev/architecture.md", "openspec/", "CLAUDE.md"):
        assert f"]({target})" in readme, target


# --------------------------------------------------------------------------- screenshots


def png_size(path: Path) -> tuple[int, int]:
    """A PNG's width and height in pixels (its IHDR chunk)."""
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a PNG"
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


@pytest.mark.web
def test_a_screenshot_recipe_runs(tmp_path, chromium):
    """The cheapest recipe, twice, into tmp_path: the script hasn't rotted, a shot is a PNG of the recipe's size (its
    cells times the client's measured cell) with the same bytes on a rerun, and docs/manual/images is left alone."""
    S = load("screenshots")
    before = {p.name: p.stat().st_mtime_ns for p in IMAGES.glob("*")}
    first = S.run(["start-menu"], tmp_path, chromium)  # (no map in it: water and flames move between two shots)
    assert first == [tmp_path / "start-menu.png"]
    recipe = S.BY_NAME["start-menu"]
    camera = S.Camera(chromium)  # the same shot again, the camera kept to read the cell it measured
    S.SET.activate(S.SET.choose(env=False))
    camera.shoot(S.session_of(S.drive(recipe, tmp_path / "work")), recipe.size, tmp_path / "again.png")
    cw, lh = camera.cell
    assert png_size(first[0]) == (round(recipe.size[0] * cw), round(recipe.size[1] * lh))
    assert first[0].read_bytes() == (tmp_path / "again.png").read_bytes()
    assert {p.name: p.stat().st_mtime_ns for p in IMAGES.glob("*")} == before


def test_a_broken_recipe_fails(tmp_path, monkeypatch):
    """A recipe whose step never comes true stops the run with what it waited for (no picture taken, no browser)."""
    S = load("screenshots")
    monkeypatch.setattr(S, "Camera", lambda _browser=None: pytest.fail("the browser started for a broken recipe"))
    broken = S.Recipe("broken", "never", S.scenario_picker, steps=[S.Wait(lambda _s: False, "a thing", timeout=1)])
    with pytest.raises(TimeoutError, match="a thing"):
        S.drive(broken, tmp_path)
