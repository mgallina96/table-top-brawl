"""`NarrationLog.take_back()`: the narrator lines of a turn taken back come off the held round or the end of
narration.txt, and nothing else in the file changes (fight-screen, "Undo and the logs")."""

from __future__ import annotations

from fights.present.fight import log as PF_LOG


def make(tmp_path, text: str | None = None) -> tuple[PF_LOG.NarrationLog, object]:
    path = tmp_path / PF_LOG.NARRATION_FILE
    if text is not None:
        path.write_bytes(text.encode("utf-8"))
    return PF_LOG.NarrationLog(path), path


def test_from_the_held_lines(tmp_path):
    log, path = make(tmp_path, "Round 1\nOne.\n\n")
    log.add(2, "Two.")
    log.add(2, "Three.")
    assert log.take_back(["Three."]) == []
    assert log.lines == ["Two."] and path.read_bytes() == b"Round 1\nOne.\n\n"


def test_from_the_files_last_paragraph(tmp_path):
    log, path = make(tmp_path, "Round 1\nOne. Two.\n\nRound 2\nThree. Four.\n\n")
    assert log.take_back(["Four."]) == []
    assert path.read_bytes() == b"Round 1\nOne. Two.\n\nRound 2\nThree.\n\n"


def test_across_the_held_lines_and_the_file(tmp_path):
    log, path = make(tmp_path, "Round 1\nOne. Two.\n\n")
    log.add(2, "Three.")
    assert log.take_back(["Two.", "Three."]) == []  # oldest first
    assert log.lines == [] and path.read_bytes() == b"Round 1\nOne.\n\n"


def test_an_emptied_paragraph_takes_its_heading(tmp_path):
    log, path = make(tmp_path, "Round 1\nOne.\n\nRound 2\nTwo.\n\n")
    assert log.take_back(["Two."]) == []
    assert path.read_bytes() == b"Round 1\nOne.\n\n"
    assert log.take_back(["One."]) == []
    assert path.read_bytes() == b""


def test_a_line_that_is_not_there(tmp_path):
    log, path = make(tmp_path, "Round 1\nOne.\n\n")
    assert log.take_back(["Nope."]) == ["Nope."]
    assert path.read_bytes() == b"Round 1\nOne.\n\n"


def test_the_other_paragraphs_stay_byte_identical(tmp_path):
    before = "Round 1\nÉ one. Two.\n\nRound 3\nThree.\n\nRound 4\nFour. Five.\n\n"
    log, path = make(tmp_path, before)
    assert log.take_back(["Five."]) == []
    assert path.read_bytes() == before.replace("Four. Five.", "Four.").encode("utf-8")


def test_crlf_files_keep_their_newlines(tmp_path):
    log, path = make(tmp_path, "Round 1\r\nOne.\r\n\r\nRound 2\r\nTwo. Three.\r\n\r\n")
    assert log.take_back(["Three."]) == []
    assert log.take_back(["Two."]) == []
    assert path.read_bytes() == b"Round 1\r\nOne.\r\n\r\n"


def test_lines_played_afterwards_get_a_new_heading(tmp_path):
    log, path = make(tmp_path, "Round 1\nOne. Two.\n\n")
    log.round = 1
    assert log.take_back(["Two."]) == []
    log.add(1, "Two again.")
    log.write()
    assert path.read_text(encoding="utf-8") == "Round 1\nOne.\n\nRound 1\nTwo again.\n\n"


def test_no_log_file(tmp_path):
    log = PF_LOG.NarrationLog(None)
    log.add(1, "One.")
    assert log.take_back(["One."]) == [] and log.lines == []
    assert log.take_back(["Two."]) == []  # nothing was written anywhere: nothing to report
