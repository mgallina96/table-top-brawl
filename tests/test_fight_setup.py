"""The fight's setup and helpers out of Textual (`web-fight`, "The fight's logic free of Textual"): the old names.

Every `F.<name>` a module of `src/` reads from `fights.fight` is still defined there; the setup functions and the
scenario helpers are the objects of `fights.present` of the same name; the moved modules of `ui/fight/` still give
their names; and a fresh interpreter loads the moved modules without Textual.
"""

from __future__ import annotations

import re
import subprocess
import sys

from fights import fight as F
from fights.engine import paths
from fights.present import scenario as SC
from fights.present.fight import layout as FL
from fights.present.fight import roster as FR
from fights.present.fight import setup as FS
from fights.present.fight import text as FT

SRC = paths.ROOT / "src" / "fights"


def test_the_old_names_still_work():
    for name in ("KeysScreen", "binding_rows", "SlotScreen", "SidesScreen", "load_settings", "scenario_setup"):
        assert getattr(F, name, None) is not None, name
    assert F.scenario_setup is FS.scenario_setup
    for name in ("misfits", "zone_problem", "parse_zone", "map_preview", "new_fight_folder", "sheet_files",
                 "_main_chars", "_main_zones", "_open_main_fight", "delay_arg", "find_scenario"):
        assert getattr(F, name) is getattr(FS, name), name
    for name in ("scenario_map", "scenario_briefing", "bottom_rows", "scenario_stubs", "goal_text", "BRIEF_MIN"):
        assert getattr(F, name) is getattr(SC, name), name


def test_every_name_src_reads_from_fights_fight_is_there():
    """A grep of `F.<name>` in the modules that import fights.fight as F: each name is defined."""
    names = set()
    for f in SRC.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        if re.search(r"from fights import fight as F\b|import fights\.fight as F\b", text):
            names |= set(re.findall(r"\bF\.([A-Za-z_][A-Za-z_0-9]*)", text))
    assert names, "no module reads fights.fight as F"
    missing = sorted(n for n in names if not hasattr(F, n))
    assert missing == []


def test_the_moved_modules_keep_their_old_names():
    from fights.ui.fight import keys as UK  # noqa: PLC0415
    from fights.ui.fight import layout as UL  # noqa: PLC0415
    from fights.ui.fight import roster as UR  # noqa: PLC0415
    from fights.ui.fight import text as UT  # noqa: PLC0415

    assert UL.screen_layout is FL.screen_layout and UL.LEGEND_LINES == FL.LEGEND_LINES
    assert UT.fmt_roll is FT.fmt_roll and UT.SUMMARY_STYLE is FT.SUMMARY_STYLE
    assert UR.roster_text is FR.roster_text and UR._RosterLook is FR._RosterLook
    assert UK.FIGHT_PANELS == F.FIGHT_PANELS


def test_the_moved_modules_load_no_textual():
    code = (
        "import sys\n"
        "import fights.present.fight.setup, fights.present.scenario, fights.present.fight.roster\n"
        "import fights.present.fight.layout, fights.present.fight.text, fights.present.fight.keys\n"
        "import fights.web.replay\n"
        "print(sorted(m for m in sys.modules if m == 'textual' or m.startswith('textual.')))\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
