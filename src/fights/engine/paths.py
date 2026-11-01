"""Where the data lives: every default location, in one place (the modules set their own constants from these)."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the project folder: src/fights/engine/paths.py -> pyproject.toml, data/
SHIPPED = ROOT / "data"  # the real, shipped data, whatever FIGHTS_DATA says (only the shipped-data checks read it)
_override = os.environ.get("FIGHTS_DATA", "")
DATA = Path(_override).resolve() if _override else SHIPPED  # the tests point it at tests/fixtures/data
if not DATA.is_dir():
    hint = "(FIGHTS_DATA names it)" if _override else "The package runs from its checkout: run `uv sync` there."
    msg = f"fights: no data folder at {DATA}. {hint}"
    raise SystemExit(msg)
COMMON = DATA / "common"  # the shared library every sheet builds on
COMMON_ACTIONS = COMMON / "actions"
COMMON_OBJECTS = COMMON / "objects"
COMMON_CREATURES = COMMON / "creatures"
FIGHTERS = DATA / "fighters"
MAPS = DATA / "maps"
SCENARIOS = DATA / "scenarios"
TILES = DATA / "tiles"
TOURNAMENTS = DATA / "tournaments"  # knockout tournaments (schema.Tournament): participants and one scenario per round
CAMPAIGNS = DATA / "campaigns"  # campaigns (schema.Campaign): a party through a branching line of scenarios
EXPORTS = DATA / "exports"  # the editor's Export writes readable copies here by default (gitignored)
LOGS = DATA / "logs"  # fight logs and fight folders (gitignored); the CLI's scratch fight is LOGS / "cli"
SKILL = ROOT / ".claude" / "skills" / "brawl-character"
