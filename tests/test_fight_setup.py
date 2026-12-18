"""The fight's setup and helpers (`web-fight`, "The fight's logic free of Textual").

Every `F.<name>` a module of `src/` reads from `fights.fight` is defined there; a fresh interpreter loads the fight's
modules with no textual module; the setup builds what the fight screen takes.
"""

from __future__ import annotations

import re
import subprocess
import sys

from fights.engine import fightfiles as FIGHTFILES
from fights import fight as F
from fights.engine import paths
from fights.engine import resolve as R
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightPresenter

SRC = paths.ROOT / "src" / "fights"


def test_every_name_src_reads_from_fights_fight_is_there():
    """A grep of `F.<name>` in the modules that import fights.fight as F: each name is defined."""
    names = set()
    for f in SRC.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        if re.search(r"from fights import fight as F\b|import fights\.fight as F\b", text):
            names |= set(re.findall(r"\bF\.([A-Za-z_][A-Za-z_0-9]*)", text))
    missing = sorted(n for n in names if not hasattr(F, n))
    assert missing == []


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
    """fight_setup() builds the FightSetup the fight screen (FightPresenter) is built from, from a command line."""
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
    assert dict(**setup)["chars"] is setup.chars  # a mapping
    fight = FightPresenter(setup)
    assert fight.delay == FIGHTFILES.DELAY and fight.chars == setup.chars
