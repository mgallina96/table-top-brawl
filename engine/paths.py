"""Where the data lives: every default location, in one place (the modules set their own constants from these)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the repository: the apps, engine/, ui/, data/
DATA = ROOT / "data"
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
