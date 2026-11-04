"""Saved runs for the start menu's tests on the web host (no test here): fight folders, a chronicle with a save."""

from __future__ import annotations

LOAD = ("r", "down", "up", "l")  # Resume, the chronicle (the newest run), its Load box


def runs(logs, count: int = 30) -> None:
    """`count` saved fights in `logs`, more than a Resume list shows at 160x45."""
    from test_start_menu import fight_folder  # the start menu's tests make fight folders

    for i in range(count):
        fight_folder(logs, f"2026-10-{1 + i:02d}_101500", "aida_grassi", "zoie_ross")


def chronicle_with_a_save(tmp_path) -> None:
    """A chronicle with a quick-save (the newest run) and an older fight below it, in tmp_path/logs."""
    from fights.engine import saves as SV
    from test_start_menu import fight_folder
    from test_world_screens import new_chronicle

    chron = new_chronicle(tmp_path)
    SV.save(chron.folder, SV.QUICK)
    fight_folder(tmp_path / "logs", "2026-11-01_090000", "aida_grassi", "zoie_ross")
