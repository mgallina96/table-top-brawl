"""The fight's setup and helpers out of Textual (`web-fight`, "The fight's logic free of Textual"): the old names.

Every `F.<name>` a module of `src/` reads from `fights.fight` is still defined there; the setup functions and the
scenario helpers are the objects of `fights.present` of the same name; the moved modules of `ui/fight/` still give
their names; and a fresh interpreter loads the moved modules without Textual.
"""

from __future__ import annotations

import dataclasses
import inspect
import re
import subprocess
import sys

from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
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
    for name in (
        "misfits",
        "zone_problem",
        "parse_zone",
        "map_preview",
        "new_fight_folder",
        "sheet_files",
        "_main_chars",
        "_main_zones",
        "_open_main_fight",
        "delay_arg",
        "find_scenario",
    ):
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


def test_the_areas_moved_keep_their_names():
    """The fight's areas are Textual-free controllers in fights.present.fight; ui/fight/ re-exports them."""
    from fights.present.fight import auto as PA  # noqa: PLC0415
    from fights.present.fight import board as PB  # noqa: PLC0415
    from fights.present.fight import keys as PK  # noqa: PLC0415
    from fights.present.fight import log as PL  # noqa: PLC0415
    from fights.present.fight import roster as PR  # noqa: PLC0415
    from fights.present.fight import turn as PT  # noqa: PLC0415
    from fights.present.fight import undo as PU  # noqa: PLC0415
    from fights.ui.fight import actions as UA  # noqa: PLC0415
    from fights.ui.fight import auto as UAu  # noqa: PLC0415
    from fights.ui.fight import log as ULo  # noqa: PLC0415
    from fights.ui.fight import map as UM  # noqa: PLC0415
    from fights.ui.fight import undo as UU  # noqa: PLC0415

    assert F.TurnPanel is UA.TurnPanel is PT.TurnPanel and F.Board is UM.Board is PB.Board
    assert F.AutoPlay is UAu.AutoPlay is PA.AutoPlay and F.AUTO_ROUNDS == PA.AUTO_ROUNDS
    assert F.LogStrip is ULo.LogStrip is PL.LogStrip and UU.Undo is PL.Undo is PU.Undo
    assert F.RosterPanel is PR.RosterPanel and F.Selector is UA.Selector and F.StripLog is ULo.StripLog
    assert [(n, [b.key for b in g]) for n, g in F.KEY_GROUPS] == [(n, [b.key for b in g]) for n, g in PK.KEY_GROUPS]
    assert F.FightApp.BINDINGS == [b for _, group in F.KEY_GROUPS for b in group]


def test_the_moved_modules_load_no_textual():
    code = (
        "import sys\n"
        "import fights.present.fight.setup, fights.present.scenario, fights.present.fight.roster\n"
        "import fights.present.fight.layout, fights.present.fight.text, fights.present.fight.keys\n"
        "import fights.present.fight.turn, fights.present.fight.board, fights.present.fight.auto\n"
        "import fights.present.fight.log, fights.present.fight.undo, fights.present.fight.owner\n"
        "import fights.web.replay\n"
        "print(sorted(m for m in sys.modules if m == 'textual' or m.startswith('textual.')))\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_a_setup_is_what_the_fight_screen_takes(make_char, tmp_path):
    """FightSetup's fields are FightApp's parameters, in order; fight_setup() builds one from a command line."""
    params = [
        p
        for p in list(inspect.signature(F.FightApp.__init__).parameters)[1:]
        if p not in ("presenter", "presenter_args")
    ]  # a built presenter, a match's or a step's arguments
    assert [f.name for f in dataclasses.fields(FS.FightSetup)] == params
    a, b = make_char("A"), make_char("B")
    p = F.parser()
    args = p.parse_args(
        [
            a["_path"],
            b["_path"],
            "--auto-place",
            "--map",
            str(R.MAPS_PATH / "alley.json"),
            "--logs",
            str(tmp_path / "logs"),
            "--seed",
            "3",
        ]
    )
    F.apply_setting(p, args)
    setup = FS.fight_setup(p, args)
    assert [c["name"] for c in setup.chars] == ["A", "B"] and setup.seed == 3 and setup.maps is None
    assert setup.delay is None and setup.creature_dir.parent == tmp_path / "logs"
    assert dict(**setup)["chars"] is setup.chars  # a mapping: FightApp(**setup)
    app = F.FightApp(**setup)
    assert app.fight.delay == F.DELAY and app.fight.chars == setup.chars
