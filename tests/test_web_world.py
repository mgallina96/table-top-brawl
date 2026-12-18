"""A world in the browser (web-world): `fight` with a world, a chronicle and `--dm`, the start menu's worlds and
chronicles in the play loop, table play over the server (sessions, the watch, the DM's heartbeat), `E` from a tab,
the world's logic free of Textual, and the kit's and the context's additions on the harness.

The web host's `Session` is driven as the client drives it (its messages); the server isn't started (`serve` is
replaced by a function that keeps the program factory `fight` would serve). The other process at the table is a
second `Chronicle` on the folder (a fake second writer), as in tests/test_dm_screens.py.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

from fights import fight as F
from fights.engine import dm as DM
from fights.engine import npcs as NP
from fights.engine import saves as SV
from fights.engine import world as W
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.campaign import Party
from fights.present.presenter import Presenter
from fights.present.saves import NameSave
from fights.present.start import screens as PS
from fights.present.world import loop as WL
from fights.present.world import text as TX
from fights.present.world.peace import PeaceFight
from fights.present.world.screen import DMProgram, DMWorld, WorldProgram, WorldScreen
from fights.present.world.trade import Count
from fights.web import host as WH
from fights.web import tree as TR
from fights.web.tree import walk
from fights.web import server as WEB
from fights.web.watch import ChronicleWatch
from present import Harness
from tavern import BAR_EXIT, at_the_tavern
from test_start_menu import highlight
from test_web_campaign_tournament import pick_in, play_loop
from test_world_screens import new_chronicle
from test_web_fight import wait_text
from web_browser import poll
from test_worlds import ASHFORD, start, to_town

SIZE = (160, 45)
AIDA_ID = "aida_grassi"


@pytest.fixture
def served(monkeypatch):
    """What `fight` serves: the program factories handed to WEB.serve()."""
    made = []
    monkeypatch.setattr(WEB, "serve", lambda make, **kw: made.append((make, kw)) or 0)
    return made


def web_main(monkeypatch, tmp_path, *argv: str) -> int:
    """`fight <argv>` with its logs in tmp_path."""
    monkeypatch.setattr(sys, "argv", ["fight", "--no-browser", "--logs", str(tmp_path / "logs"), *argv])
    return F.main()


def key(session: WH.Session, *names: str) -> None:
    """Keys as the client sends them."""
    for name in names:
        session.handle({"type": "key", "key": name})


def world_session(chron: W.Chronicle, **kw) -> WH.Session:
    """A web session of the world screen of `chron` (no loop: its timers don't run by themselves)."""
    return WH.Session(WorldProgram(WorldScreen(chron, **kw)), SIZE)


def other_writer(chron: W.Chronicle) -> W.Chronicle:
    """The other terminal (or server): the same chronicle loaded again, appending through the lock."""
    return W.Chronicle.load(chron.folder)


def party_text(presenter: WorldScreen) -> str:
    return "\n".join(o.label.plain for o in K.find(presenter.view(), "party").options)


def log_text(presenter: WorldScreen) -> str:
    return K.find(presenter.view(), "logtext").text.plain


# =========================================================================== a world in the browser


def test_ashford_in_a_tab(monkeypatch, tmp_path, served):
    """ "Ashford in a tab": `fight --resume` of a new chronicle: its world screen first, the map focused."""
    chron = start(tmp_path)
    assert web_main(monkeypatch, tmp_path, "--resume", str(chron.folder)) == 0
    make, _ = served[0]
    session = WH.Session(make(), SIZE)
    screen = session.presenter
    assert isinstance(screen, WorldScreen) and screen.sub_title.endswith("Day 1, day")
    assert screen.chron.state["at"] == {"map": "region", "cell": [4, 6]} and screen.focused == "worldmap"
    rows = TX.world_map_text(chron, cursor=(4, 6)).plain.split("\n")
    assert rows[6][8:10] == "@@" and rows[6][12:14].strip()  # 4,6 and 6,6 drawn
    shown = {n["id"] for n in walk(session.view_message()["screens"][-1]["root"])}
    assert {"worldmapbox", "worldinfo", "worldlog"} <= shown, shown


def test_into_the_bar_and_back_in_one_tab(tmp_path):
    """ "Into the bar and back, in one tab": `e` at the door opens the tavern in peace; on its exit `L` comes back."""
    chron = at_the_tavern(tmp_path, folder=tmp_path / "logs" / "2026-11-02_201500_chronicle")
    args = F.parser().parse_args(["--logs", str(tmp_path / "logs"), "--auto-place", "--delay", "0", "--motion", "off"])
    session = WH.Session(WL.WorldFlow(chron, args), SIZE)
    key(session, "e")
    place = session.presenter
    assert isinstance(place, PeaceFight)
    lines = [line.plain for line in place.part("log").buffer.lines]
    party = ", ".join(place.by_id(n)["name"] for n in place.party)
    assert f"In peace: {party} can walk about." in lines
    place.select_party(AIDA_ID)
    place.walk(BAR_EXIT)
    key(session, "L")
    back = session.presenter
    assert isinstance(back, WorldScreen)
    assert "The Tavern" in log_text(back)


def test_new_world_from_the_menu(monkeypatch, tmp_path):
    """ "New world from the menu": Ashford started, the party picker's first two picked, the world screen in the tab."""
    h = play_loop(monkeypatch, tmp_path)
    pick_in(h, "new_world", "tourlist", "Ashford")
    assert isinstance(h.presenter, Party)
    h.press("space", "down", "space", "enter")
    assert isinstance(h.presenter, WorldScreen)
    assert list((tmp_path / "logs").glob("*_chronicle"))
    assert not any("isn't in the web version" in n for n, _ in h.notifications)


def test_back_to_the_menu(monkeypatch, tmp_path):
    """ "Back to the menu": a chronicle resumed from the Resume list, quit with ctrl+q: the home, the chronicle first."""
    chron = new_chronicle(tmp_path)
    folder = chron.folder
    h = play_loop(monkeypatch, tmp_path)
    highlight(h, "run0")
    h.press("enter")
    assert isinstance(h.presenter, WorldScreen)
    h.press("ctrl+q")
    assert isinstance(h.presenter, PS.Home) and not h.exited
    assert h.presenter.menu.runs[0]["path"] == str(folder)


def test_a_world_is_here(monkeypatch, tmp_path, served):
    """ "A world on the command line": `fight --world Ashford` serves its party picker, status 0."""
    assert web_main(monkeypatch, tmp_path, "--world", "Ashford") == 0
    make, _ = served[0]
    assert isinstance(WH.Session(make(), SIZE).presenter, Party)


def test_nothing_not_here_yet(monkeypatch, tmp_path):
    """ "Nothing not here yet": the loop refuses no choice of the menu."""
    from fights.present.start import runs as RN  # noqa: PLC0415

    h = play_loop(monkeypatch, tmp_path)
    loop = h.program
    for kind in (RN.FIGHT, RN.SCENARIO, RN.TOURNAMENT, RN.CAMPAIGN, RN.WORLD, RN.RESUME):
        assert loop.playable(RN.Choice(kind=kind)) is None, kind


def test_a_chronicles_saves_from_the_menu(monkeypatch, tmp_path):
    """ "A chronicle's saves from the menu": `l` on it, a save loaded, then the chronicle resumed at that save."""
    chron = new_chronicle(tmp_path)
    SV.save(chron.folder, SV.QUICK)
    assert chron.do({"op": W.MOVE, "to": [6, 6]}) is None
    h = play_loop(monkeypatch, tmp_path)
    highlight(h, "run0")
    h.press("l")
    h.press("enter", "y")
    assert isinstance(h.presenter, WorldScreen)
    assert h.presenter.chron.state["at"]["cell"] == [4, 6]


# =========================================================================== the DM app in the browser


def test_the_dms_own_address(monkeypatch, tmp_path, capsys):
    """ "The DM's own address": `--lan --dm` prints an address with a token; its sessions are the DM app."""
    chron = start(tmp_path)
    ran = []
    monkeypatch.setattr(WEB.uvicorn.Server, "run", lambda self: ran.append(self))
    assert web_main(monkeypatch, tmp_path, "--lan", "--dm", str(chron.folder)) == 0
    url = capsys.readouterr().out.strip()
    assert "?token=" in url and len(url.split("token=")[1]) > 10
    app = ran[0].config.app
    server = next(r.endpoint.__self__ for r in app.routes if getattr(r, "path", "") == "/ws")
    session = server.new_session(SIZE)
    assert isinstance(session.program, DMProgram) and session.program.TITLE == "Brawl · DM"
    assert isinstance(session.presenter, DMWorld) and DM.present(chron.folder)
    server.sessions.by_id["dm"] = session
    server.stopped()
    assert not DM.present(chron.folder)  # the server stopped: the heartbeat removed


def test_a_closed_tab_is_a_closed_terminal(tmp_path):
    """ "A closed tab is a closed terminal": no beat once the tab went; 70 s on, a player's `D` is the DM view."""
    chron = start(tmp_path)
    dm = WH.Session(DMProgram(chron.folder), SIZE)
    dm.tab_attached(on=True)
    assert DM.present(chron.folder)
    dm.tab_attached(on=False)
    assert not dm.presenter.attached
    old = time.time() - 70
    os.utime(DM.heartbeat(chron.folder), (old, old))
    dm.presenter.handle(EV.Timer("beat"))  # the beat's timer, had it been due: nothing written while detached
    assert not DM.present(chron.folder)
    players = Harness(WorldProgram(WorldScreen(other_writer(chron))), SIZE)
    players.press("D")
    assert players.presenter.dm


def test_back_at_the_table(tmp_path):
    """ "Back at the table": the tab reconnects: the heartbeat at once, a player's `D` says the DM is here."""
    chron = start(tmp_path)
    dm = WH.Session(DMProgram(chron.folder), SIZE)
    dm.tab_attached(on=True)
    dm.tab_attached(on=False)
    old = time.time() - 70
    os.utime(DM.heartbeat(chron.folder), (old, old))
    dm.tab_attached(on=True)
    assert DM.present(chron.folder)
    players = Harness(WorldProgram(WorldScreen(other_writer(chron))), SIZE)
    players.press("D")
    assert not players.presenter.dm and players.message == DM.AT_TABLE


def test_a_tab_gone_and_back(tmp_path):
    """ui-presenters, "A tab gone and back": Attached(False), then Attached(True), and the tab drawn as it was."""
    chron = start(tmp_path)
    session = world_session(chron)
    heard = []
    real = session.presenter.on_attached
    session.presenter.on_attached = lambda e: heard.append(e.on) or real(e)
    session.tab_attached(on=True)
    before = session.view_message()
    session.tab_attached(on=False)
    session.tab_attached(on=True)
    assert heard == [True, False, True]
    assert session.resend()["screens"] == before["screens"]


# =========================================================================== table play over the server


def two_tabs(chron: W.Chronicle) -> tuple[WH.Session, WH.Session, list]:
    """Two sessions of one server on one chronicle (each its own Chronicle), the second's frames kept."""
    sessions = WH.Sessions(lambda size: None)
    one, two = world_session(chron), world_session(other_writer(chron))
    hub = ChronicleWatch(sessions)
    for sid, s in (("one", one), ("two", two)):
        sessions.by_id[sid] = s
        s.hub = hub
    frames: list = []
    two.view_message()
    two.send = frames.append
    return one, two, frames


def test_two_tabs_on_one_chronicle(tmp_path):
    """ "Two tabs on one chronicle": a move in the first is on the second's next frame, with no second elapsed."""
    chron = start(tmp_path)
    one, two, frames = two_tabs(chron)
    key(one, "right", "right", "enter")
    assert one.presenter.chron.state["at"]["cell"] == [6, 6]
    assert frames, "the second tab got no frame"
    assert two.presenter.chron.state["at"]["cell"] == [6, 6]


def test_from_one_session_to_another(tmp_path):
    """ui-presenters, "From one session to another": the second session hears FilesChanged before the next message."""
    chron = start(tmp_path)
    one, two, _ = two_tabs(chron)
    heard = []
    real = two.presenter.on_files_changed
    two.presenter.on_files_changed = lambda e: heard.append(e.name) or real(e)
    key(one, "w")
    assert "chronicle" in heard


def test_the_dm_in_a_terminal_and_the_players_in_a_browser(tmp_path):
    """The Textual DM app's command (another process) is in the tab after the server's look, within a second."""
    chron = start(tmp_path)
    tab = world_session(chron)
    hub = ChronicleWatch(WH.Sessions(lambda size: None))
    hub.sessions.by_id["tab"] = tab
    assert other_writer(chron).do({"op": DM.DM_GIVE, "fighter": AIDA_ID, "item": "painkillers"}, by=W.DM) is None
    hub.tick()  # the server's look, once a second
    assert "painkillers" in party_text(tab.presenter)
    assert "A stranger presses painkillers into Aida Grassi's hand." in log_text(tab.presenter)


def test_the_dm_loads_under_the_players_tab(tmp_path):
    """ "The DM loads under the players' tab": the DM's load rewinds the log; the players' tab says so."""
    chron = start(tmp_path)
    to_town(chron)
    SV.save(chron.folder, SV.QUICK)
    tab = world_session(other_writer(chron))
    tab.presenter.polled = time.time() - 5
    assert chron.do({"op": W.MOVE, "to": [2, 5]}) is None
    tab.look()
    dm = WH.Session(DMProgram(chron.folder), SIZE)
    dm.presenter.load_save(SV.QUICK_ID)
    tab.presenter.polled = time.time() - 5
    hub = ChronicleWatch(WH.Sessions(lambda size: None))
    hub.sessions.by_id["tab"] = tab
    hub.tick()
    assert tab.presenter.message == SV.DM_LOADED
    assert tab.presenter.chron.state["at"]["map"] == "town" and tab.presenter.chron.state["at"]["cell"] != [2, 5]
    DM.leave(chron.folder)


def test_two_tabs_race(tmp_path):
    """ "Two tabs race": both move at once; the loser is refused by the log's seq check, reads again, and goes on."""
    chron = start(tmp_path)
    one, two = world_session(chron), world_session(other_writer(chron))
    key(one, "right", "enter")
    key(two, "down", "enter")  # its own look first (handle()), then its command on the fresh state
    entries = W.Chronicle.load(chron.folder).entries
    assert [e["to"] for e in entries] == [[5, 6], [4, 7]]  # both appended, the second after reading the first
    assert two.presenter.chron.state["at"]["cell"] == [4, 7]


# =========================================================================== the world's logic free of Textual


def test_a_move_in_a_fresh_interpreter(tmp_path):
    """ "A move in a fresh interpreter": a web session of the world screen, three cursor moves and Enter, no Textual."""
    chron = start(tmp_path)
    code = f"""
import sys
from fights.web import host as WH
from fights.web import tree as TR
from fights.web.tree import walk
import fights.present.world
from fights.engine import world as W
from fights.present.world.screen import WorldProgram, WorldScreen
chron = W.Chronicle.load({str(chron.folder)!r})
s = WH.Session(WorldProgram(WorldScreen(chron)), (160, 45))
for k in ("right", "right", "right", "enter"):
    s.handle({{"type": "key", "key": k}})
assert chron.state["at"]["cell"] == [7, 6], chron.state["at"]
assert "moved to 7,6" in s.presenter.view().children[1].children[1].children[3].body[0].text.plain
loaded = sorted(m for m in sys.modules if m.startswith("textual"))
assert not loaded, loaded
"""
    env = os.environ | {"FIGHTS_DATA": os.environ.get("FIGHTS_DATA", "")}
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=False)
    assert done.returncode == 0, done.stderr


def test_the_old_names_still_work():
    """ "The old names still work": the Textual modules re-export the apps, the loop and the drawing helpers."""
    from fights.ui.fight import peace as FP  # noqa: PLC0415
    from fights.ui.fight import saves as FSV  # noqa: PLC0415
    from fights.ui.fight import world as FW  # noqa: PLC0415

    for name in ("WorldApp", "DMApp", "PlaceApp", "play", "world_map_text"):
        assert hasattr(FW, name), name
    assert FP.PeaceApp and FSV.SAVE_BINDINGS
    for name in ("world_map_text", "info_text", "party_line", "entries_text", "log_text", "journal_text"):
        assert getattr(FW, name) is getattr(TX, name), name


# =========================================================================== editing the world from the browser


def test_the_web_editor_in_a_new_tab(tmp_path, monkeypatch):
    """web-world, "No console to open": `E` in the DM view of a web session starts `editor --open
    world:Ashford/to_town --setting ...` as a detached child process (it opens its own tab), not waited for; the
    message line says the editor opens in a new tab and the world is read again once saved."""
    import subprocess  # noqa: PLC0415

    started = []
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    chron = start(tmp_path)
    session = world_session(chron)
    key(session, "D")
    session.presenter.cursor = (10, 4)  # in the to_town entry
    session.take_plays()
    session.handle({"type": "key", "key": "E"})
    (cmd,) = started
    assert cmd[1:4] == ["-m", "fights.editor", "--open"] and cmd[4] == "world:Ashford/to_town"
    assert "--setting" in cmd and "--web" not in cmd
    assert session.presenter.message == "the editor opens in a new tab: the world is read again once saved"
    assert not [m for m in session.take_plays() if m["type"] == "copy"]


def test_no_console_to_open(tmp_path, monkeypatch):
    """ "No console to open" (now: no editor to start): when the web editor can't be started, `E` in the DM view
    says the command and copies it."""
    import subprocess  # noqa: PLC0415

    def refused(*_a, **_kw):
        raise OSError("no such program")

    monkeypatch.setattr(subprocess, "Popen", refused)
    chron = start(tmp_path)
    session = world_session(chron)
    key(session, "D")
    session.presenter.cursor = (10, 4)  # in the to_town entry
    session.take_plays()
    session.handle({"type": "key", "key": "E"})
    words = "run `uv run editor --open world:Ashford/to_town` in a terminal: the world is read again once saved"
    assert session.presenter.message == words
    copies = [m for m in session.take_plays() if m["type"] == "copy"]
    assert copies == [{"type": "copy", "text": "uv run editor --open world:Ashford/to_town"}]


def test_a_place_added_from_the_browser(tmp_path):
    """ "A place added from the browser": the (fake) launcher adds the cellar; the town map offers it, no reload."""
    import json  # noqa: PLC0415

    world = json.loads(ASHFORD.read_text(encoding="utf-8"))
    chron = start(tmp_path, world=world)
    to_town(chron)

    def launch(presenter, argv):
        path = presenter.chron.world_path()
        data = json.loads(path.read_text(encoding="utf-8"))
        data["maps"][1]["entries"].append(
            {"id": "cellar_door", "name": "The Cellar", "zone": [8, 6, 8, 6], "to": {"place": "cellar"}}
        )
        data["places"].append({"id": "cellar", "name": "The Cellar", "scenario": "Bar Brawl"})
        path.write_text(json.dumps(data), encoding="utf-8")
        later = time.time() + 5
        os.utime(path, (later, later))
        return False

    session = world_session(chron, launcher=launch)
    key(session, "D", "E")
    assert "The Cellar" in K.find(session.presenter.view(), "entriestext").text.plain


# =========================================================================== the chronicle read when it changes


def test_nothing_changed_nothing_read(tmp_path):
    """ "Nothing changed, nothing read": 5 s with no writer: the log wasn't read again."""
    chron = start(tmp_path)
    h = Harness(WorldProgram(WorldScreen(chron)), SIZE)
    reads = []
    monkey = h.presenter.chron.refresh
    h.presenter.chron.refresh = lambda: reads.append(1) or monkey()
    h.advance(5)
    assert reads == [] and h.presenter.reads == 0


def test_another_writers_entry(tmp_path):
    """ "Another writer's entry": a second Chronicle appends a move; one second on, the screen shows the party there."""
    chron = start(tmp_path)
    h = Harness(WorldProgram(WorldScreen(chron)), SIZE)
    assert other_writer(chron).do({"op": W.MOVE, "to": [6, 7]}) is None
    h.advance(1)
    assert h.presenter.chron.state["at"]["cell"] == [6, 7]


def test_a_file_written_in_the_harness(tmp_path):
    """ui-presenters, "A file written in the harness": one FilesChanged after a write, none after no write."""
    path = tmp_path / "chronicle.commands"
    path.write_text("{}\n", encoding="utf-8")

    class Watcher(Presenter):
        def __init__(self) -> None:
            super().__init__()
            self.heard: list[str] = []

        def mounted(self) -> None:
            self.ctx.watch([path], "chronicle")

        def view(self) -> K.Root:
            return K.Root()

        def on_files_changed(self, event: EV.FilesChanged) -> None:
            self.heard.append(event.name)

    h = Harness(Watcher(), SIZE)
    with path.open("a", encoding="utf-8") as fh:
        fh.write('{"op": "x"}\n')
    h.advance(0.1)
    assert h.presenter.heard == ["chronicle"]
    h.advance(0.1)
    assert h.presenter.heard == ["chronicle"]


# =========================================================================== a worker that posts progress


def test_progress_before_the_result():
    """ui-presenters, "Progress before the result": WorkerProgress 1, then 2, then WorkerDone 3."""

    class Counting(Presenter):
        def __init__(self) -> None:
            super().__init__()
            self.heard: list = []

        def mounted(self) -> None:
            def work(post, stopped):
                post(1)
                post(2)
                return 3

            self.ctx.run_worker(work, "count", progress=True)

        def view(self) -> K.Root:
            return K.Root()

        def on_worker_progress(self, event: EV.WorkerProgress) -> None:
            self.heard.append(("progress", event.value))

        def on_worker_done(self, event: EV.WorkerDone) -> None:
            self.heard.append(("done", event.result))

    h = Harness(Counting(), SIZE)
    h.run_workers()
    assert h.presenter.heard == [("progress", 1), ("progress", 2), ("done", 3)]


def test_a_newer_rating_stops_the_older(tmp_path):
    """ui-presenters, "A newer rating stops the older": the party moves mid-rating, the first worker is stopped."""
    chron = start(tmp_path)
    to_town(chron)
    seen = {}

    def rater(job, party, statuses, *, stop=None, progress=None):
        if "first" not in seen:
            seen["first"] = stop
            h.presenter.chron.do({"op": W.WAIT})  # the party's turn goes on: a new key, a new worker
            h.presenter.after_event()
        return {"band": "deadly", "range": ("deadly", "hard")}

    h = Harness(WorldProgram(WorldScreen(chron, rater=rater)), SIZE)
    h.press("D", "R")
    first_gen = h.presenter.danger_gen
    h.run_workers()
    assert seen["first"]()  # the first worker was told to stop
    assert h.presenter.danger_gen > first_gen


# =========================================================================== the world's components


def test_the_dm_views_keys_only_in_the_dm_view(tmp_path):
    """ui-presenters, "The DM view's keys only in the DM view": `M` does nothing and isn't in the footer; after `D`."""
    chron = start(tmp_path)
    h = Harness(WorldProgram(WorldScreen(chron)), SIZE)
    h.press("M")
    assert len(h.screens) == 1
    footer = {b.key for b in TR.footer_bindings(h.presenter, h.program.BINDINGS)}
    assert "M" not in footer
    h.press("D", "M")
    assert len(h.screens) == 2 and type(h.presenter).__name__ == "DMMenu"


def test_enter_in_a_field():
    """ui-presenters, "Enter in a field" (the kit's side): Submitted with "docks", no binding on enter."""
    h = Harness(NameSave(), SIZE)
    for ch in "docks":
        h.press(ch)
    popped = []
    h.stack[-1].on_result = popped.append
    h.press("enter")
    assert popped == ["docks"]


def test_only_digits():
    """ui-presenters, "Only digits" (the kit's side): "3" (selected), backspace, x, 2: "2"."""
    h = Harness(Count("bandage", 3), SIZE)
    h.press("backspace", "x", "2")
    assert h.presenter.values["countin"] == "2"


def test_the_world_maps_arrows(tmp_path):
    """ui-presenters, "The world map's arrows" (the kit's side): right moves the cursor; after p, left doesn't."""
    chron = start(tmp_path)
    h = Harness(WorldProgram(WorldScreen(chron)), SIZE)
    h.press("right")
    assert h.presenter.cursor == (5, 6)
    h.press("p", "left")
    assert h.focused == "party" and h.presenter.cursor == (5, 6)
    assert KY.binding_for(K.find(h.view(), "worldmap").bindings, "left") is not None


# =========================================================================== in Chromium


def world_server(chron: W.Chronicle):
    """A server whose every tab is a world screen of the chronicle (each its own Chronicle on the folder)."""
    return WEB.Server(lambda: WorldProgram(WorldScreen(W.Chronicle.load(chron.folder))))


def open_page(chromium, url: str):  # noqa: F811  the fixture's browser
    """A page of the server at 160x45, once its first view is painted."""
    page = chromium.new_page(viewport={"width": 1600, "height": 900})
    page.goto(url + "?cols=160&rows=45")
    page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=15000)
    return page


@pytest.mark.web
def test_a_walk_in_chromium(chromium, tmp_path):  # noqa: F811  the fixture
    """ "A walk in Chromium": three cursor moves, Enter (the party at 7,6, the log on), `j` the journal over it, `?`
    (a punctuation key through the client) the keys screen."""
    from web_browser import serving  # noqa: PLC0415

    chron = start(tmp_path)
    server = world_server(chron)
    with serving(server.app()) as url:
        page = open_page(chromium, url)
        session = next(iter(server.sessions.by_id.values()))
        screen = session.presenter
        for _ in range(3):
            page.keyboard.press("ArrowRight")
        poll(page, lambda: screen.cursor == (7, 6))
        page.keyboard.press("Enter")
        poll(page, lambda: screen.chron.state["at"]["cell"] == [7, 6])
        wait_text(page, "worldlog", "moved to 7,6")
        page.keyboard.press("j")
        poll(page, lambda: type(session.presenter).__name__ == "Journal")
        page.keyboard.press("Escape")
        poll(page, lambda: session.presenter is screen)
        page.keyboard.press("?")
        poll(page, lambda: type(session.presenter).__name__ == "KeysPresenter")


@pytest.mark.web
def test_two_tabs_in_chromium(chromium, tmp_path):  # noqa: F811  the fixture
    """ "Two tabs in Chromium": Enter moves the party in the first; the second paints it without a key pressed."""
    from web_browser import serving  # noqa: PLC0415

    chron = start(tmp_path)
    server = world_server(chron)
    with serving(server.app()) as url:
        one = open_page(chromium, url)
        two = open_page(chromium, url)
        poll(one, lambda: len(server.sessions.by_id) == 2)
        one.bring_to_front()
        one.keyboard.press("ArrowRight")
        one.keyboard.press("ArrowRight")
        one.keyboard.press("Enter")
        wait_text(two, "worldlog", "moved to 6,6")


@pytest.mark.web
def test_a_quick_save_in_the_tab(chromium, tmp_path):  # noqa: F811  the fixture
    """ "A quick-save in the tab": F5 doesn't reload the page; the line says so, the save is there."""
    from web_browser import serving  # noqa: PLC0415

    chron = start(tmp_path)
    server = world_server(chron)
    with serving(server.app()) as url:
        page = open_page(chromium, url)
        page.evaluate("window.__marker = 1")
        page.keyboard.press("F5")
        wait_text(page, "wmsg", "Quick-saved.")
        assert page.evaluate("window.__marker") == 1  # not reloaded
        assert SV.find(chron.folder, SV.QUICK_ID) is not None


@pytest.mark.web
def test_the_load_screen_in_the_tab(chromium, tmp_path):  # noqa: F811  the fixture
    """ "The Load screen in the tab": ctrl+l shows the Load screen; the page keeps the focus (no address bar)."""
    from web_browser import serving  # noqa: PLC0415

    chron = start(tmp_path)
    server = world_server(chron)
    with serving(server.app()) as url:
        page = open_page(chromium, url)
        session = next(iter(server.sessions.by_id.values()))
        page.keyboard.press("Control+l")
        poll(page, lambda: type(session.presenter).__name__ == "LoadSaves")
        assert page.evaluate("document.hasFocus()")
