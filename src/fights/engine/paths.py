"""Where the data lives: every default location, in one place (the modules set their own constants from these)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the project folder: src/fights/engine/paths.py -> pyproject.toml, data/
DATA = ROOT / "data"
if not DATA.is_dir():
    raise SystemExit(
        f"fights: no data folder at {DATA}. The package runs from its checkout: run `uv sync` in the project folder."
    )
COMMON = DATA / "common"  # the shared library every sheet builds on
COMMON_ACTIONS = COMMON / "actions"
COMMON_OBJECTS = COMMON / "objects"
COMMON_CREATURES = COMMON / "creatures"
FIGHTERS = DATA / "fighters"
MAPS = DATA / "maps"
SCENARIOS = DATA / "scenarios"
TILES = DATA / "tiles"
LOGS = DATA / "logs"  # fight logs and fight folders (gitignored); the CLI's scratch fight is LOGS / "cli"
SKILL = ROOT / ".claude" / "skills" / "brawl-character"
