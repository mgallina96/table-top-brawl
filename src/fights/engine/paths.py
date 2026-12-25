"""Where the data lives: every default location, in one place (the modules set their own constants from these)."""

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import platformdirs

if TYPE_CHECKING:
    from collections.abc import Mapping

ROOT = Path(__file__).resolve().parents[3]  # the project folder: src/fights/engine/paths.py -> pyproject.toml, data/
SHIPPED = ROOT / "data"  # the real, shipped data, whatever FIGHTS_DATA says (only the shipped-data checks read it)
_override = os.environ.get("FIGHTS_DATA", "")
DATA = Path(_override).resolve() if _override else SHIPPED  # the tests point it at tests/fixtures/data
if not DATA.is_dir():
    hint = "(FIGHTS_DATA names it)" if _override else "The package runs from its checkout: run `uv sync` there."
    msg = f"fights: no data folder at {DATA}. {hint}"
    raise SystemExit(msg)
SETTINGS = DATA / "settings"  # one folder per setting (settings.py); a data root without it is one setting
SETTINGS_FILE = DATA / "settings.json"  # {"default": "<setting id>"}: the setting a program opens by default
SETTING_FILE = "setting.json"  # in a setting's folder: its name, the setting it extends, what it hides
LIGHTING_FILE = "lighting.json"  # beside it, optional: the web light's look (settings.lighting())
NARRATOR_FILE = "narrator.md"  # beside it, optional: the narrator's style, free text (settings.narrator_style())


def _default_home() -> Path:
    """The default setting's folder, read without validation (settings.py checks it): DATA when there is none."""
    if not SETTINGS.is_dir():
        return DATA
    try:
        wanted = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("default")
    except OSError, ValueError, AttributeError:
        wanted = None
    folders = sorted(f for f in SETTINGS.iterdir() if (f / SETTING_FILE).is_file())
    if isinstance(wanted, str) and (SETTINGS / wanted / SETTING_FILE).is_file():
        return SETTINGS / wanted
    return folders[0] if len(folders) == 1 else DATA


def _in_chain(home: Path, kind: str) -> Path:
    """The first folder of `kind` (a path under a setting) along the setting's `extends` chain, else its own."""
    seen, folder = set(), home
    while folder not in seen:
        seen.add(folder)
        if (folder / kind).exists():
            return folder / kind
        try:
            parent = json.loads((folder / SETTING_FILE).read_text(encoding="utf-8")).get("extends")
        except OSError, ValueError, AttributeError:
            parent = None
        if not isinstance(parent, str):
            break
        folder = SETTINGS / parent
    return home / kind


HOME = _default_home()  # the default setting's own folder (DATA itself for a flat data root)
# each kind's default folder: the first one along the default setting's chain (settings.activate() gives the layers)
COMMON = _in_chain(HOME, "common")  # the shared library every sheet builds on
COMMON_ACTIONS = _in_chain(HOME, "common/actions")
COMMON_OBJECTS = _in_chain(HOME, "common/objects")
COMMON_CREATURES = _in_chain(HOME, "common/creatures")
COMMON_FINISHERS = _in_chain(HOME, "common/finishers")  # the narrator's finisher ideas anyone with the tags may take
FIGHTERS = _in_chain(HOME, "fighters")
MAPS = _in_chain(HOME, "maps")
SCENARIOS = _in_chain(HOME, "scenarios")
TILES = _in_chain(HOME, "tiles")
ICONS = _in_chain(HOME, "icons")  # the fighters' icons (icons.py, creature-icons): restricted SVG files
PORTRAITS = _in_chain(HOME, "portraits")  # the 3D cards' pictures (portraits.py, fighter-portraits)
TOURNAMENTS = _in_chain(
    HOME, "tournaments"
)  # knockout tournaments (schema.Tournament): participants and one scenario per round
CAMPAIGNS = _in_chain(HOME, "campaigns")  # campaigns (schema.Campaign): a party through a branching line of scenarios
WORLDS = _in_chain(HOME, "worlds")  # worlds (schema.World): overworld maps and places a chronicle walks
EXPORTS = DATA / "exports"  # the editor's Export writes readable copies here by default (gitignored)


def saves_root(env: Mapping[str, str]) -> Path:
    """The saves root `env` names: FIGHTS_SAVES, else <FIGHTS_DATA>/logs, else the per-user data folder's `saves`.

    Outside the checkout by default (the save-repo change): playing never changes the repo's status, and the folder
    may be a git repo of its own. A data root given by hand (the tests' fixtures) keeps its logs beside it.
    """
    if saves := env.get("FIGHTS_SAVES", ""):
        return Path(saves).resolve()
    if data := env.get("FIGHTS_DATA", ""):
        return Path(data).resolve() / "logs"
    return Path(platformdirs.user_data_dir("fights", appauthor=False, roaming=True)) / "saves"


def api_key_file(env: Mapping[str, str]) -> Path:
    """The file holding the game's own Anthropic API key: FIGHTS_ANTHROPIC_KEY_FILE, else `anthropic-api-key` in the
    per-user data folder, beside the saves' default (outside the checkout: no commit can carry it).
    """  # noqa: D205  the summary is one sentence over two lines
    if named := env.get("FIGHTS_ANTHROPIC_KEY_FILE", ""):
        return Path(named).resolve()
    return Path(platformdirs.user_data_dir("fights", appauthor=False, roaming=True)) / "anthropic-api-key"


SAVES = saves_root(os.environ)  # every play session's folders (saverepo.py may make the folder a git repo)
LOGS = SAVES  # fight logs and fight folders, every --logs default; the CLI's scratch fight is LOGS / "cli"
OLD_LOGS = SHIPPED / "logs"  # where the saves lived before the saves root: `fights-saves migrate` moves them out
SKILL = ROOT / ".claude" / "skills" / "brawl-character"
