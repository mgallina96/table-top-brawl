"""The on-demand narrator (llm-narration): the provider and its client, the recap window, the request, the `tell`
entry (recorded, replayed, undone), the setting's style and the fight screen's `l`. No test reaches the network:
the fights get a ScriptedProvider (fight_harness), the Anthropic provider a stub client, and conftest's guard fails a
test that would make the real one."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2 as httpx  # the SDK's HTTP client (its errors carry its requests and responses)
import pytest
from conftest import ScriptedDice, action, common, initiative, sheet
from fight_harness import HarnessFight, press, settled, start, until

from fights.engine import arrange as AR
from fights.engine import balance as B
from fights.engine import llm as LLM
from fights.engine import narrator as NR
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import session as S
from fights.engine import settings as SET
from fights.present.fight import narrate as NA
from fights.present.fight.text import TELL_STYLE
from fights.present.fight import narratepanel as PN
from fights.present.fight import keypanel as KP
from fights.present.fight import narrationpane as NN
from fights.present.fight import screen as SC
from fights.present.fight.askpanel import NO_QUESTION
from fights.present.fight.askpanel import AskPanel as AP
from fights.present.fight.narratepanel import NarratePanel as NP
from fights.web import replay as RP

HIT = {"attack": 9, "defense": 5, "damage": 3}
LINE = "A snaps a jab into B's face."
TREE = Path(__file__).resolve().parent / "fixtures" / "settings"


# --------------------------------------------------------------------------- helpers: sessions


def write_sheet(folder: Path, name: str, stem: str | None = None, **extra) -> Path:
    data = sheet(name, **extra)
    data.pop("_id")
    path = folder / f"{stem or name.lower()}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def duel(tmp_path: Path, folder: str = "x", **b_extra) -> tuple[S.Session, dict, dict]:
    """A session with A and B (ids a-fighter, b-fighter) at striking range."""
    session = R.open_fight(tmp_path / folder)
    a = session.join(R.load(str(write_sheet(tmp_path, "A", "a-fighter"))))
    b = session.join(R.load(str(write_sheet(tmp_path, "B", "b-fighter", **b_extra))))
    session.set_range(a, b, "striking")
    return session, a, b


def jab(session: S.Session, x: dict, y: dict, dice: dict | None = None) -> None:
    session.act(R.Command(actor=x, action=common("jab"), target=y, others=()), ScriptedDice(dice or HIT))


def last_act_n(session: S.Session) -> int:
    return next(e["n"] for e in reversed(session.entries) if e["op"] == "act")


class Stub:
    """The SDK's client, stubbed: `messages.create(**kw)` records its arguments and answers `response` (or raises)."""

    def __init__(self, text: str = "A line.", stop: str = "end_turn", error: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self.text, self.stop, self.error = text, stop, error
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=self.text)])


def api_error(cls, status: int):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("nope", response=httpx.Response(status, request=request), body=None)


# --------------------------------------------------------------------------- helpers: the fight screen


class App(HarnessFight):
    """The fight on the harness, keeping what it logged (with styles) and notified."""

    def __init__(self, *args, **kw):
        self.logged: list[tuple[str, str]] = []
        self.notes: list[str] = []
        super().__init__(*args, **kw)

    def log_line(self, text, style=""):
        self.logged.append((text, style))
        super().log_line(text, style)

    def notify(self, message, severity="information", timeout=None):
        self.notes.append(message)
        super().notify(message, severity, timeout)


@pytest.fixture
def duo(make_char):
    a, b = make_char("A", initiative=5), make_char("B", initiative=1)
    for c, x in ((a, 2), (b, 3)):
        R.place_scene(c, (x, 4), [])
    a.session.set_range(a, b, "striking")
    return [a, b]


def make_app(chars, answers=(), init=(1, 1)) -> App:
    app = App(chars, "", None, None)
    app.dice = initiative(chars, init)
    app.narrator = NR.ScriptedProvider(list(answers))
    return app


def run(app: App, test) -> App:
    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())
    return app


async def play(app, pilot, action="wait", target=None, dice=None):
    """The actor plays `action` (on `target`), `dice` scripted; the turn is over."""
    if dice is not None:
        app.dice = ScriptedDice(dice)
    if target is not None:
        app.actions.set_target(target)
        await settled(pilot)
    ol = app.query_one("#actions")
    ids = [ol.get_option_at_index(i).id for i in range(ol.option_count)]
    if action not in ids:
        app.show_blocked = True
        app.actions.rebuild_actions()
        await settled(pilot)
    ol.highlighted = ol.get_option_index(action)
    await settled(pilot)
    turn = app.turn_no
    app.do_action(dry=False)
    await until(pilot, lambda: app.turn_no > turn or app.over, what="the turn to be played")
    await settled(pilot)


def hold(pilot) -> list:
    """The narrator's worker taken off the harness's queue (its reply hasn't come yet)."""
    h = pilot.harness
    held = [w for w in h.workers if w.name == NA.WORKER]
    h.workers = [w for w in h.workers if w.name != NA.WORKER]
    return held


async def release(pilot, held: list) -> None:
    pilot.harness.workers.extend(held)
    await settled(pilot)


def tells(app) -> list[dict]:
    return [e for e in app.session.entries if e["op"] == "tell"]


def shown_id(app) -> str:
    """The id of the last passage's component."""
    return NN.passage_id(NR.passages(app.session)[-1].entry)


def read(pilot) -> list[tuple]:
    """What the narration panel shows: each passage's turns, text and why it is told no more."""
    app = pilot.harness.presenter
    ids = [c.id for c in pilot.harness.find(NN.NARRATION.id).body]
    told = {NN.passage_id(p.entry): (p.title(), p.text, p.why) for p in NR.passages(app.session)}
    return [told[i] for i in ids if i in told]


def provider(app) -> NR.ScriptedProvider:
    return app.narrator


# =========================================================================== the provider and its client


def test_a_line_with_a_number(duo):
    """Scenario "A line with a number": the provider answers "She is 178 cm of bad news.": it is recorded; numbers
    are kept out by the prompt, not refused."""
    line = "She is 178 cm of bad news."

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        assert [e["text"] for e in tells(app)] == [line] and NA.DROPPED not in app.notes

    run(make_app(duo, [line]), t)


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("  A jabs.  ", True),
        ("", False),
        ("x" * 5000, True),
        ("He turns away.", True),
        ("She tries to turn around.", True),
        ("Two hits.", True),
        ("2 hits.", True),
    ],
)
def test_the_checks(text, ok):
    reply = NR.narrate(NR.ScriptedProvider([text]), NR.Request("", (), None, (), ()))
    assert (reply.text == text.strip()) if ok else (reply.text is None and reply.unfit)


def test_a_refusal(duo):
    """Scenario "A refusal": the provider reports a refusal: nothing recorded, the notice."""
    answer = LLM.Client(make=lambda: Stub(stop="refusal")).ask("system", "user")
    assert answer.text is None and answer.unfit and answer.reason == LLM.REFUSED
    cut = LLM.Client(make=lambda: Stub(stop="max_tokens")).ask("system", "user")
    assert cut.text is None and cut.unfit

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        assert tells(app) == [] and NA.DROPPED in app.notes

    run(make_app(duo, [answer]), t)


def test_no_credentials(duo):
    """Scenario "No credentials": the notice names FIGHTS_ANTHROPIC_API_KEY, `ant auth login` and ANTHROPIC_API_KEY,
    nothing is recorded, and the next action can be played at once."""

    def no_key():
        raise TypeError('"Could not resolve authentication method. Expected either api_key or auth_token to be set."')

    assert LLM.Client(make=no_key).ask("s", "u").reason == LLM.no_key()
    stub = Stub(error=api_error(anthropic.AuthenticationError, 401))
    assert LLM.Client(make=lambda: stub).ask("s", "u").reason == LLM.no_key()
    assert str(paths.api_key_file(os.environ)) in LLM.no_key()  # where to put a key
    assert LLM.Client(make=lambda: stub).ask("s", "u").no_key  # a key would help: the fight asks for one
    assert not LLM.Client(make=lambda: Stub(error=api_error(anthropic.RateLimitError, 429))).ask("s", "u").no_key
    stub = Stub(error=anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com")))
    assert LLM.Client(make=lambda: stub).ask("s", "u").reason == LLM.OFFLINE
    stub = Stub(error=api_error(anthropic.RateLimitError, 429))
    assert LLM.Client(make=lambda: stub).ask("s", "u").reason == LLM.RATE_LIMITED
    stub = Stub(error=api_error(anthropic.InternalServerError, 500))
    assert LLM.Client(make=lambda: stub).ask("s", "u").reason.startswith("API error 500")

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        note = app.notes[-1]
        assert "FIGHTS_ANTHROPIC_API_KEY" in note and "ant auth login" in note and " ANTHROPIC_API_KEY" in note
        assert tells(app) == [] and not app.teller.busy
        await play(app, pilot, "wait")  # B plays at once
        assert app.turn_no == 3

    run(make_app(duo, [NR.Reply(None, LLM.no_key())]), t)


def test_the_models_name(duo, monkeypatch):
    """Scenario "The model's name": FIGHTS_NARRATOR_MODEL names another model: the provider asks it, the `tell`
    entry records it. No sampling knobs; the effort is low and the system prompt cached."""
    monkeypatch.setenv(LLM.MODEL_ENV, "claude-other-1")
    stub = Stub(text=LINE)
    claude = NR.AnthropicProvider(LLM.Client(make=lambda: stub))
    assert claude.model == "claude-other-1"

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        assert tells(app)[-1]["model"] == "claude-other-1" and tells(app)[-1]["text"] == LINE

    app = make_app(duo)
    app.narrator = claude
    run(app, t)
    (call,) = stub.calls
    assert call["model"] == "claude-other-1" and call["output_config"] == {"effort": "low"}
    assert not {"temperature", "top_p", "top_k", "thinking"} & set(call)
    assert call["system"][0]["text"] == NR.SYSTEM and call["system"][0]["cache_control"] == {"type": "ephemeral"}
    context = call["system"][1]  # who the fighters are and the place: the same through a fight, cached too
    assert context["text"].startswith("The fighters:") and context["cache_control"] == {"type": "ephemeral"}
    assert "B" in call["messages"][0]["content"] and "The fighters:" not in call["messages"][0]["content"]
    monkeypatch.delenv(LLM.MODEL_ENV)
    assert LLM.model_name() == LLM.DEFAULT_MODEL == "claude-sonnet-5-5"


def test_the_games_own_credentials(monkeypatch, tmp_path):
    """Scenario "The game's own credentials": FIGHTS_ANTHROPIC_API_KEY, else FIGHTS_ANTHROPIC_PROFILE, else the key
    file's key, is passed to the SDK explicitly (so it reads no credential variable); with none, the SDK's own lookup."""
    for var in (LLM.KEY_ENV, LLM.PROFILE_ENV):
        monkeypatch.delenv(var, raising=False)
    key_file = tmp_path / "anthropic-api-key"
    monkeypatch.setenv("FIGHTS_ANTHROPIC_KEY_FILE", str(key_file))
    assert LLM.credentials() == {}  # no file
    key_file.write_text("  \n", encoding="utf-8")
    assert LLM.credentials() == {}  # a blank file: none
    key_file.write_text("sk-ant-stored\n", encoding="utf-8")
    assert LLM.credentials() == {"api_key": "sk-ant-stored"}
    monkeypatch.setenv(LLM.PROFILE_ENV, " fights ")
    assert LLM.credentials() == {"profile": "fights"}
    monkeypatch.setenv(LLM.KEY_ENV, "sk-ant-game")
    assert LLM.credentials() == {"api_key": "sk-ant-game"}  # the key wins over the profile
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-job")
    assert anthropic.Anthropic(**LLM.credentials()).api_key == "sk-ant-game"  # the job's key is never read
    monkeypatch.setenv(LLM.KEY_ENV, "  ")
    assert LLM.credentials() == {"profile": "fights"}  # blank: unset


def test_a_key_is_stored(monkeypatch, tmp_path):
    """Scenario "The key asked for": store_key() writes the key file (its folder made, the owner's alone), and the
    next client built reads it."""
    key_file = tmp_path / "fights" / "anthropic-api-key"
    monkeypatch.setenv("FIGHTS_ANTHROPIC_KEY_FILE", str(key_file))
    for var in (LLM.KEY_ENV, LLM.PROFILE_ENV):
        monkeypatch.delenv(var, raising=False)
    assert LLM.store_key("  sk-ant-new \n") == key_file
    assert key_file.read_text(encoding="utf-8") == "sk-ant-new\n"
    if os.name == "posix":
        assert key_file.stat().st_mode & 0o777 == 0o600
    assert LLM.credentials() == {"api_key": "sk-ant-new"}


def test_a_client_without_a_key_tries_again():
    """A request that found no credentials forgets its SDK client: the next one makes it again (a key just saved)."""
    made = []

    def make():
        made.append(1)
        if len(made) == 1:
            raise TypeError("Could not resolve authentication method")
        return Stub(text="A line.")

    client = LLM.Client(make=make)
    assert client.ask("s", "u").no_key
    assert client.ask("s", "u").text == "A line." and len(made) == 2


def missing_key() -> NR.Reply:
    return NR.Reply(None, LLM.no_key(), no_key=True)


def test_the_key_asked_for(duo, monkeypatch, tmp_path):
    """Scenario "The key asked for": with no key, `l` opens the key prompt (a masked field); an empty one says so;
    the key given is saved to the key file and the same request is sent again, its line recorded."""
    key_file = tmp_path / "anthropic-api-key"
    monkeypatch.setenv("FIGHTS_ANTHROPIC_KEY_FILE", str(key_file))

    async def t(app, pilot):
        h = pilot.harness
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        assert isinstance(h.presenter, KP.KeyPanel)
        assert str(key_file) in h.text("keytext") and h.find(KP.KeyPanel.FIELD).password
        h.click(KP.KeyPanel.GO)
        assert h.text("keymsg") == KP.NO_KEY_GIVEN and not key_file.exists()
        h.set_field(KP.KeyPanel.FIELD, "sk-ant-test")
        h.click(KP.KeyPanel.GO)
        await settled(pilot)
        assert not isinstance(h.presenter, KP.KeyPanel)
        assert key_file.read_text(encoding="utf-8").strip() == "sk-ant-test"
        assert NA.KEY_SAVED.format(key_file) in app.notes
        first, again = provider(app).requests
        assert again.message() == first.message()
        assert [e["text"] for e in tells(app)] == ["A line."]

    run(make_app(duo, [missing_key(), "A line."]), t)


def test_the_key_prompt_closed(duo, monkeypatch, tmp_path):
    """Scenario "The key asked for": Esc closes the prompt: the notice says why, nothing is saved or recorded, and the
    next action can be played at once."""
    key_file = tmp_path / "anthropic-api-key"
    monkeypatch.setenv("FIGHTS_ANTHROPIC_KEY_FILE", str(key_file))

    async def t(app, pilot):
        h = pilot.harness
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        assert isinstance(h.presenter, KP.KeyPanel)
        h.press("escape")
        assert not isinstance(h.presenter, KP.KeyPanel)
        assert NA.FAILED.format(LLM.no_key()) in app.notes
        assert not key_file.exists() and tells(app) == [] and not app.teller.busy
        await play(app, pilot, "wait")
        assert app.turn_no == 3

    run(make_app(duo, [missing_key()]), t)


def test_the_guard_refuses_the_real_narrator():
    with pytest.raises(pytest.fail.Exception):
        NR.default_provider()
    with pytest.raises(pytest.fail.Exception):
        LLM.sdk_client()


# =========================================================================== the window and the request


def test_a_recap_of_several_turns(tmp_path):
    """Scenario "A recap of several turns": three turns after a `tell`: the request carries those three, and the new
    `tell` entry's `through` is the third turn's entry number."""
    session, a, b = duel(tmp_path)
    jab(session, a, b)
    session.tell("Opening line.", last_act_n(session), "scripted")
    for x, y in ((b, a), (a, b), (b, a)):
        jab(session, x, y)
    win = NR.window(session.entries)
    assert len(win.picks) == 3 and win.earlier == 0 and win.through == last_act_n(session)
    req = NR.request(session, win)
    assert len(req.turns) == 3 and all(t.summary and t.events for t in req.turns)
    got = NR.narrate(provider := NR.ScriptedProvider(["Three blows trade hands."]), req)
    session.tell(got.text, win.through, provider.model)
    assert session.entries[-1]["through"] == last_act_n(session)


def test_nothing_new(duo, tmp_path):
    """Scenario "Nothing new": `l` with nothing played and no line told: the notice, no request."""
    session, a, b = duel(tmp_path)
    assert NR.window(session.entries).picks == () and NR.last_tell(session.entries) is None

    async def t(app, pilot):
        await press(pilot, "N", "enter")
        assert app.notes[-1] == NA.NOTHING_NEW and provider(app).requests == [] and tells(app) == []

    run(make_app(duo, ["A jabs."]), t)


def test_a_retry(duo):
    """Scenario "A retry": `N` and Enter with nothing played since the last passage: the same turns asked again, without the old line in
    the story so far; the new line replaces it in the command log and the old one is shelved, hidden until `v`."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        (first,) = tells(app)
        await press(pilot, "N", "enter")
        assert NA.RETRYING in app.notes
        (again,) = tells(app)
        assert again["text"] == "Two." and again["through"] == first["through"] and again["n"] == first["n"]
        one, two = provider(app).requests
        assert two.turns == one.turns and "One." not in two.last_lines
        assert read(pilot) == [("Turn 1", "Two.", None)]
        await press(pilot, "s", "v")
        assert read(pilot) == [("Turn 1", "One.", S.REWRITTEN), ("Turn 1", "Two.", None)]
        on_disk = [json.loads(x) for x in (app.session.folder / S.COMMANDS).read_text(encoding="utf-8").splitlines()]
        assert [e["text"] for e in on_disk if e.get("op") == "tell"] == ["Two."]

    run(make_app(duo, ["One.", "Two."]), t)


def test_retold_window(tmp_path):
    """A retry's window is the turns its line covered, not the ones played after it was asked for."""
    session, a, b = duel(tmp_path)
    jab(session, a, b, {"attack": 1, "defense": 9})
    jab(session, b, a, {"attack": 1, "defense": 9})
    through = last_act_n(session)
    jab(session, a, b, {"attack": 1, "defense": 9})  # played while the line was being written
    session.tell("A line.", through, "scripted")
    k = NR.last_tell(session.entries)
    win = NR.retold_window(session.entries, k)
    assert len(win.picks) == 2 and win.through == through


def test_narration_txt_replace(tmp_path):
    """A rewritten line replaces the old one in narration.txt, held or written."""
    from fights.present.fight.log import NarrationLog  # noqa: PLC0415  only this test needs it

    nlog = NarrationLog(tmp_path / "narration.txt")
    nlog.add(1, "Old one.")
    assert nlog.replace("Old one.", "New one.") and nlog.lines == ["New one."]
    nlog.add(2, "Second.")  # round 1 written
    assert nlog.replace("New one.", "Newer one.")
    nlog.write()
    assert (tmp_path / "narration.txt").read_text(encoding="utf-8") == "Round 1\nNewer one.\n\nRound 2\nSecond.\n\n"
    assert not nlog.replace("Missing.", "x")


def test_finisher_noted(duo, monkeypatch):
    """Scenario "The finisher noted": a finisher asked for is noted with the passage: who, whom, the idea or none."""
    monkeypatch.setattr(SET, "finisher_chance", lambda: 100)
    monkeypatch.setattr(NR.random, "random", lambda: 0.5)
    b = duo[1]
    b.session.set_status(b, {**b.status, "hp": -(b.status["max_hp"] // 2)})

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        note = "Finisher asked: A kills B with jab, no idea: the narrator invents it"
        assert tells(app)[0]["notes"] == [note, "Autopsy asked: B"] and note in pilot.harness.text(
            f"{shown_id(app)}notes"
        )
        assert not any("Finisher" in x for x, _ in app.logged)
        assert NR.finisher_note(NR.Finisher("A", "B", "jab", "stamps")) == (
            'Finisher asked: A kills B with jab, the idea "stamps"'
        )

    run(make_app(duo, ["A kills."]), t)


def misses(session, a, b, count):
    """`count` jabs back and forth that miss: nobody goes down."""
    for k in range(count):
        x, y = (a, b) if k % 2 == 0 else (b, a)
        jab(session, x, y, {"attack": 1, "defense": 9})


def test_a_long_fight(tmp_path):
    """Scenario "A long fight": fifteen turns: all fifteen summaries, the last twelve with their events."""
    session, a, b = duel(tmp_path)
    misses(session, a, b, 15)
    win = NR.window(session.entries)
    assert len(win.picks) == 15 and win.earlier == 0
    req = NR.request(session, win)
    assert len(req.turns) == 15 and NR.DETAIL_MAX == 12
    assert [bool(t.events) for t in req.turns] == [False] * 3 + [True] * 12
    prompt = req.prompt()
    assert prompt.count("Facts:") == 12 and NR.EARLIER not in prompt


def test_a_very_long_silence(tmp_path, monkeypatch):
    """Scenario "A very long silence": more turns than the window holds: the latest, and the rest said untold."""
    monkeypatch.setattr(NR, "RECAP_MAX", 10)
    session, a, b = duel(tmp_path)
    misses(session, a, b, 15)
    win = NR.window(session.entries)
    assert len(win.picks) == 10 and win.earlier == 5
    assert NR.EARLIER in NR.request(session, win).prompt()


def test_the_requests_contents(tmp_path, monkeypatch):
    """Scenario "The request's contents": after a `tell` "Opening line." and a turn where A knocks B down: the style,
    A and B by name, the line among the last ones, the turn's summary and a knockdown event naming B, no id."""
    session, a, b = duel(tmp_path)
    jab(session, b, a, {"attack": 1, "defense": 9})
    session.tell("Opening line.", last_act_n(session), "scripted")
    session.set_status(b, {**b.status, "hp": 2})
    jab(session, a, b)
    req = NR.request(session, NR.window(session.entries), "Grim and plain.", "Arena")
    assert req.style == "Grim and plain." and req.map_name == "Arena"
    assert [f["name"] for f in req.fighters] == ["A", "B"]
    assert req.last_lines == ("Opening line.",)
    (turn,) = req.turns
    assert "B" in turn.summary
    assert {"type": "Down", "who": "B"} in turn.events
    prompt = req.prompt()
    assert "a-fighter" not in prompt and "b-fighter" not in prompt
    assert "Grim and plain." in prompt and "Opening line." in prompt and turn.summary in prompt


def test_where_things_stand(tmp_path):
    """Scenario "Where things stand": B down, on the ground and bleeding before the window's first turn, A unhurt:
    the request says so before the exchanges; the last passages are given as the story so far."""
    session, a, b = duel(tmp_path)
    jab(session, a, b)
    session.tell("Opening line.", last_act_n(session), "scripted")
    session.set_status(b, {**b.status, "hp": 1, "conditions": {"prone": None, "down": None, "bleeding": [2]}})
    jab(session, a, b)
    req = NR.request(session, NR.window(session.entries))
    (a_line, b_line) = req.standing
    assert a_line == "A is unhurt"
    assert all(w in b_line for w in ("is down", "is on the ground", "is bleeding"))
    prompt = req.prompt()
    assert prompt.index("Where things stand") < prompt.index("The exchange to narrate")
    assert "The story so far" in prompt and "Opening line." in prompt


def test_the_fighters_pronoun():
    """The sheet's `pronoun` reaches the model as such; without one, nothing is said."""
    req = NR.Request(
        "", (NR.fighter({"name": "Hatsumi", "creature_type": "humanoid", "pronoun": "she"}),), None, (), ()
    )
    assert "- Hatsumi (humanoid, pronoun she)" in req.prompt()
    assert "pronoun" not in NR.fighter({"name": "Pete", "creature_type": "humanoid"})


# =========================================================================== the `tell` entry


def test_replay_is_unchanged(tmp_path):
    """Scenario "Replay is unchanged": the state rebuilt from the log with and without its `tell` entries is equal."""
    session, a, b = duel(tmp_path)
    jab(session, a, b)
    session.tell("One.", last_act_n(session), "scripted")
    jab(session, b, a)
    session.tell("Two.", last_act_n(session), "scripted")
    assert session.entries[-1]["op"] in S.BOOKKEEPING
    opening = S.state_from_record(session.opening, session.state.defs)
    with_tells, without = opening, opening
    for e in session.entries:
        with_tells = S.apply_entry(with_tells, e)
        if e["op"] != "tell":
            without = S.apply_entry(without, e)
    assert S.state_record(with_tells) == S.state_record(without) == S.state_record(session.state)
    head, entries = S.read_log(session.folder)
    assert [e["text"] for e in entries if e["op"] == "tell"] == ["One.", "Two."]
    assert entries[-1] == {
        "op": "tell",
        "text": "Two.",
        "through": last_act_n(session),
        "model": "scripted",
        "n": len(entries),
    }


def test_the_replay_viewer(tmp_path):
    """Scenario "The replay viewer": a fight folder with a `tell` entry: the line at its place in the replay's log."""
    session, a, b = duel(tmp_path)
    jab(session, a, b)
    session.tell(LINE, last_act_n(session), "scripted")
    jab(session, b, a)
    data = RP.ReplayData.load(session.folder)
    at = next(i for i, e in enumerate(data.entries) if e["op"] == "tell") + 1  # lines[0] is the opening's
    (line,) = data.lines[at]
    assert line.plain == LINE and str(line.style) == TELL_STYLE
    assert data.lines[at - 1][0].plain.startswith("[") and data.lines[at + 1][0].plain.startswith("[")


def test_undo_takes_it_back(duo):
    """Scenario "Undo takes it back": a turn, a line, undo: both gone; the next press narrates from the previous
    `tell`."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        first = tells(app)[-1]
        await play(app, pilot, "wait")
        await press(pilot, "N", "enter")
        assert [e["text"] for e in tells(app)] == ["One.", "Two."]
        await press(pilot, "u")
        assert [e["text"] for e in tells(app)] == ["One."] and app.turn_no == 2
        assert read(pilot) == [("Turn 1", "One.", None)]
        await press(pilot, "s", "v")
        assert read(pilot) == [("Turn 1", "One.", None), ("Turn 2", "Two.", S.TAKEN_BACK)]
        await play(app, pilot, "wait")
        await press(pilot, "N", "enter")
        assert provider(app).requests[-1].last_lines == ("One.",)
        assert len(provider(app).requests[-1].turns) == 1 and tells(app)[-1]["through"] > first["through"]

    run(make_app(duo, ["One.", "Two.", "Three."]), t)


def test_a_reply_after_its_turns_were_undone(duo):
    """Scenario "A reply after its turns were undone": `l`, then undo before the reply: dropped with a notice."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter", workers=False)
        held = hold(pilot)
        await press(pilot, "u")
        await release(pilot, held)
        assert tells(app) == [] and app.notes[-1] == NA.UNDONE

    run(make_app(duo, [LINE]), t)


def test_resume_shows_the_line(duo):
    """Scenario "Resume shows the line": a fight with a `tell` entry closed and resumed: the line in the panel, no
    request."""

    async def first(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")

    run(make_app(duo, [LINE]), first)
    again = make_app(duo, init=())

    async def second(app, pilot):
        await press(pilot, "s")
        assert read(pilot) == [("Turn 1", LINE, None)] and provider(app).requests == []

    run(again, second)


def test_a_finished_fight_is_resumed(duo):
    """fight-screen, "A finished fight is resumed": killed, closed and resumed twice: over, the same round, the
    aftermath narrated again, and the kill can be taken back."""
    dying(duo[0].session, duo[1])

    async def kill(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        assert app.over

    async def reopened(app, pilot):
        assert app.over and app.round_no == rounds[0]
        assert any("Fight over: A" in text for text, _ in app.logged)
        if app.narrator.answers:
            await press(pilot, "N", "enter")
            assert [t["text"] for t in tells(app)] == [LINE]

    async def undone(app, pilot):
        await press(pilot, "u")
        assert not app.over

    rounds = [run(make_app(duo), kill).round_no]
    run(make_app(duo, [LINE], init=()), reopened)
    run(make_app(duo, init=()), reopened)
    run(make_app(duo, init=()), undone)


# =========================================================================== the key


def test_a_line_after_one_exchange(duo):
    """Scenario "A line after one exchange": the panel opens on the reply, the log and the strip have none of it, and
    fight.commands ends with a `tell` entry of that text."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        assert read(pilot) == [("Turn 1", LINE, None)] and app.focused == "actions"
        assert pilot.harness.scrolled[-1] == (shown_id(app), True)
        assert not any(LINE in x for x, _ in app.logged)
        assert app.session.entries[-1]["op"] == "tell" and app.session.entries[-1]["text"] == LINE
        assert LINE not in [e[1].plain for e in app.log_strip.strip_buf["summary"]]
        (req,) = provider(app).requests
        assert len(req.turns) == 1

    run(make_app(duo, [LINE]), t)


def test_a_second_press_while_it_writes(duo):
    """Scenario "A second press while it writes": one request, and the notice."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter", workers=False)
        await press(pilot, "N", "enter", workers=False)
        assert app.notes[-1] == NA.STILL_WRITING
        await settled(pilot)
        assert len(provider(app).requests) == 1 and len(tells(app)) == 1

    run(make_app(duo, [LINE, "Never asked."]), t)


def test_turns_played_while_it_writes(duo):
    """Scenario "Turns played while it writes": the first `tell` covers through the turn before the press; the second
    request carries only the turn played meanwhile."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        before = last_act_n(app.session)
        await press(pilot, "N", "enter", workers=False)
        held = hold(pilot)
        await play(app, pilot, "wait")
        await release(pilot, held)
        assert tells(app)[-1]["through"] == before
        await press(pilot, "N", "enter")
        second = provider(app).requests[-1]
        assert len(second.turns) == 1 and second.turns[0].summary.startswith("B")  # only B's turn, played meanwhile
        assert tells(app)[-1]["through"] == last_act_n(app.session)

    run(make_app(duo, ["One.", "Two."]), t)


# =========================================================================== the setting's style


@pytest.fixture
def tree(tmp_path, monkeypatch) -> Path:
    """A copy of the settings fixture (base, child extending it), the data root, child active."""
    root = tmp_path / "data"
    shutil.copytree(TREE, root)
    monkeypatch.setattr(paths, "DATA", root)
    monkeypatch.delenv(SET.ENV, raising=False)
    SET.activate(SET.choose("child"))
    return root / "settings"


def asked(tmp_path: Path) -> NR.Request:
    """The request a press makes in the active setting (one turn played), through a scripted provider."""
    session, a, b = duel(tmp_path, "styled")
    jab(session, a, b)
    scripted = NR.ScriptedProvider(["A line."])
    NR.narrate(scripted, NR.request(session, NR.window(session.entries), SET.narrator_style()))
    (req,) = scripted.requests
    return req


def test_a_childs_style_wins(tree, tmp_path):
    """Scenario "A child's style wins": both have a narrator.md: the child's text only."""
    (tree / "base" / "narrator.md").write_text("Neutral.\n", encoding="utf-8")
    (tree / "child" / "narrator.md").write_text("Noir.\n", encoding="utf-8")
    req = asked(tmp_path)
    assert req.style == "Noir." and "Neutral." not in req.prompt()


def test_inherited(tree, tmp_path):
    """Scenario "Inherited": only the parent has one: the parent's text."""
    (tree / "base" / "narrator.md").write_text("Neutral.", encoding="utf-8")
    assert asked(tmp_path).style == "Neutral."


def test_no_style(tree, tmp_path):
    """Scenario "None": no setting in the chain has one: no style, and the request is still made."""
    req = asked(tmp_path)
    assert req.style == "" and "style" not in req.prompt().split("\n")[0]


# =========================================================================== finishers


def dying(session: S.Session, b: dict) -> dict:
    """B one blow from death: HP just above the line (-max_hp/2)."""
    session.set_status(b, {**b.status, "hp": -(b.status["max_hp"] // 2)})
    return b


def killed(tmp_path: Path, chance: float, roll: float = 0.5, folder: str = "x") -> NR.Request:
    """A kills B with a jab; the request with `chance` percent and a roll of `roll`."""
    session, a, b = duel(tmp_path, folder)
    jab(session, a, dying(session, b))
    assert any(isinstance(e, NR.EV.Died) for e in NR.outcomes(session, NR.window(session.entries).picks)[0].events)
    return NR.request(session, NR.window(session.entries), finisher_chance=chance, roll=lambda: roll)


def test_a_finisher(tmp_path):
    """Scenario "A finisher": at 100% a kill is asked to be made a finisher: who, whom, the action."""
    req = killed(tmp_path, 100, roll=0.99)
    assert req.finishers == (NR.Finisher("A", "B", "jab"),)
    prompt = req.prompt()
    assert "Make these deaths finishers" in prompt and "then the death):\n- A kills B with jab" in prompt


def test_the_finisher_that_ends_the_fight(tmp_path):
    """Scenario "The finisher that ends the fight": with an enemy still able to act, a finisher has no autopsy;
    the last one has it, told again too; a kill not made a finisher hasn't. None has an aftermath by itself."""
    session, a, b = duel(tmp_path)
    c = session.join(R.load(str(write_sheet(tmp_path, "C", "c-fighter"))))
    session.set_range(a, c, "striking")

    def req(chance: float = 100) -> NR.Request:
        return NR.request(session, NR.window(session.entries), finisher_chance=chance, roll=lambda: 0.5)

    jab(session, a, dying(session, b))
    assert len(req().finishers) == 1 and req().autopsies == ()
    jab(session, a, dying(session, c))
    assert len(req().finishers) == 2 and [x.victim for x in req().autopsies] == ["C"] and req().aftermath is None
    assert req(0).finishers == () and req(0).autopsies == ()
    session.tell("A line.", len(session.entries), "scripted")
    again = NR.retold_window(session.entries, len(session.entries) - 1)
    assert [x.victim for x in NR.request(session, again, finisher_chance=100).autopsies] == ["C"]


def test_an_ally_left_doesnt_keep_the_fight_going(tmp_path):
    """Scenario "The finisher that ends the fight": the killer's ally still standing, the fight is over all the same."""
    session, a, b = duel(tmp_path)
    c = session.join(R.load(str(write_sheet(tmp_path, "C", "c-fighter"))))
    session.set_sides({a["_id"]: "us", c["_id"]: "us"})
    jab(session, a, dying(session, b))
    req = NR.request(session, NR.window(session.entries), finisher_chance=100)
    assert len(req.finishers) == 1 and len(req.autopsies) == 1


def test_the_chance(tmp_path):
    """Scenario "The chance": a roll under the chance makes a finisher, one over it doesn't; 0% never does."""
    assert killed(tmp_path, 60, roll=0.5, folder="a").finishers
    assert not killed(tmp_path, 40, roll=0.5, folder="b").finishers
    req = killed(tmp_path, 0, roll=0.0, folder="c")
    assert not req.finishers and "finisher" not in req.prompt()


def test_no_killer_no_finisher(tmp_path):
    """Scenario "No killer": a death from an upkeep (bleeding out) is never a finisher."""
    session, _a, b = duel(tmp_path)
    session.set_status(b, {**dying(session, b).status, "conditions": {"down": None, "bleeding": [2]}})
    session.upkeep(b, ScriptedDice({}))
    win = NR.window(session.entries)
    assert any(isinstance(e, NR.EV.Died) for e in NR.outcomes(session, win.picks)[0].events)
    assert not NR.request(session, win, finisher_chance=100).finishers


def write_setting(folder: Path, **extra) -> None:
    """`extra` added to the setting.json in `folder`."""
    path = folder / paths.SETTING_FILE
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **extra}), encoding="utf-8")


def test_the_settings_finisher_chance(tree):
    """Scenario "The setting's finisher chance": the child's, else the parent's, else 40; read again on each call."""
    assert SET.finisher_chance() == SET.DEFAULT_FINISHER_CHANCE == 40
    write_setting(tree / "base", finisher_chance=10)
    assert SET.finisher_chance() == 10
    write_setting(tree / "child", finisher_chance=100)
    assert SET.finisher_chance() == 100
    assert SET.problems(tree.parent) == ([], [])


def test_a_bad_finisher_chance():
    """A finisher chance outside 0 to 100 is a malformed setting.json."""
    from fights.engine import schema  # noqa: PLC0415  only this test needs it

    assert schema.setting_errors({"name": "X", "finisher_chance": 150})
    assert not schema.setting_errors({"name": "X", "finisher_chance": 100})


def test_an_idea_by_its_chance():
    """Scenario "An idea by its chance": ideas pooled up to 100% are scaled to leave FREE_MIN for none; one roll
    picks by the running total; an idea naming no chance has IDEA_CHANCE."""
    ideas = [{"text": "x", "chance": 50}, {"text": "y", "chance": 50}]  # scaled to 40 and 40: 20 left for none
    assert [NR.pick_idea(ideas, lambda r=r: r) for r in (0.3, 0.5, 0.9)] == ["x", "y", None]
    assert NR.pick_idea([{"text": "z"}], lambda: 0.2) == "z" and NR.pick_idea([{"text": "z"}], lambda: 0.3) is None
    assert NR.pick_idea([], lambda: 0.0) is None


def test_ideas_of_the_action_and_the_killer(tmp_path):
    """Scenario "The killer's and the action's ideas": B kills A with its own bite: the bite's idea, else B's own,
    reach the request; the prompt asks to vary it."""
    bite = {**common("jab"), "id": "bite", "name": "bite", "finishers": [{"text": "worries the throat", "chance": 80}]}
    session, a, b = duel(tmp_path, actions=[bite], finishers=[{"text": "drinks deep", "chance": 80}])
    assert [i["text"] for i in NR.ideas_of(session.state, b["_id"], "bite")] == ["worries the throat", "drinks deep"]
    session.set_status(a, {**a.status, "hp": -(a.status["max_hp"] // 2)})
    session.act(R.Command(actor=b, action=R.find_action(b, "bite"), target=a, others=()), ScriptedDice(HIT))
    win = NR.window(session.entries)
    req = NR.request(session, win, finisher_chance=100, roll=lambda: 0.1)  # under the bite's share (80 of 160 * 0.8)
    assert req.finishers == (NR.Finisher("B", "A", "bite", "worries the throat"),)
    assert 'an idea to start from, to vary and never copy: "worries the throat"' in req.prompt()
    late = NR.request(session, win, finisher_chance=100, roll=lambda: 0.5)  # past the bite's 40, under 80: B's own
    assert late.finishers[0].idea == "drinks deep"
    free = NR.request(session, win, finisher_chance=100, roll=lambda: 0.9)  # the 20 left: the model invents it
    assert free.finishers[0].idea is None and "an idea" not in free.prompt()


def write_finishers(folder: Path, *entries: dict) -> None:
    """A common finishers file in the setting (or data) folder `folder`."""
    path = folder / "common" / "finishers" / "some.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"_doc": "a note", "finishers": list(entries)}), encoding="utf-8")


@pytest.mark.parametrize(
    ("keys", "fits"),
    [
        ({}, ["none", "ghoul", "leader", "soldier"]),
        ({"tags": ["ghoul", "pack_leader"]}, ["leader"]),
        ({"tags_any": ["ghoul", "soldier"]}, ["ghoul", "leader", "soldier"]),
        ({"tags_any": ["soldier", ["ghoul", "pack_leader"]]}, ["leader", "soldier"]),
        ({"tags": ["ghoul"], "tags_any": ["pack_leader", "female"]}, ["ghoul", "leader"]),
        ({"tags_not": ["ghoul"]}, ["none", "soldier"]),
    ],
)
def test_a_finishers_tags(keys, fits):
    """Scenario "A finisher's tags": no key fits anyone; all, any, groups, the two together, and none of."""
    killers = {"none": [], "ghoul": ["ghoul", "female"], "leader": ["ghoul", "pack_leader"], "soldier": ["soldier"]}
    f = {"id": "x", "text": "stamps down", **keys}
    assert [k for k, tags in killers.items() if R.finisher_fits(f, {"tags": tags})] == fits


def test_common_finishers_join_the_pool(tree, tmp_path):
    """Scenario "Common finishers": after the action's and the killer's own ideas, those the killer's tags fit; the
    child's replaces its parent's of the same id, a hidden one is gone, and an edited file counts at once."""
    write_finishers(
        tree / "base",
        {"id": "anyone", "text": "stamps down"},
        {"id": "pack", "text": "shares the kill", "tags": ["ghoul"]},
        {"id": "other", "text": "reloads", "tags": ["soldier"]},
        {"id": "hidden", "text": "shrugs"},
    )
    session, a, b = duel(tmp_path, tags=["ghoul"], finishers=[{"text": "drinks deep"}])

    def texts(who: dict) -> list[str]:
        return [i["text"] for i in NR.ideas_of(session.state, who["_id"], "jab")]

    assert texts(b) == ["drinks deep", "stamps down", "shares the kill", "shrugs"]
    write_finishers(tree / "child", {"id": "anyone", "text": "breaks the neck"})
    write_setting(tree / "child", hide=["finishers/hidden"])
    SET.activate(SET.choose("child"))
    assert texts(b) == ["drinks deep", "breaks the neck", "shares the kill"] and texts(a) == ["breaks the neck"]
    assert SET.problems(tree.parent) == ([], [])


def test_a_common_finisher_by_its_id(tree, tmp_path):
    """Scenarios "A common finisher by its id" and "An unknown id": taken whatever the tags, at the entry's chance,
    once; an action's too; an id nobody has is left out, with a lint warning."""
    write_finishers(tree / "base", {"id": "pack", "text": "shares the kill", "tags": ["ghoul"], "chance": 10})
    bite = {**common("jab"), "id": "bite", "name": "bite", "finishers": [{"id": "pack"}]}
    refs = [{"id": "pack", "chance": 70}, {"id": "nope"}, {"text": "bites"}]

    def pool(folder: str, action: str = "jab", **extra) -> list[tuple]:
        session, _a, b = duel(tmp_path, folder, **extra)
        return [(i["text"], i.get("chance")) for i in NR.ideas_of(session.state, b["_id"], action)]

    want = [("shares the kill", 70), ("bites", None)]
    assert pool("plain", finishers=refs) == want and pool("ghoul", finishers=refs, tags=["ghoul"]) == want
    assert pool("none") == []
    assert pool("bite", "bite", actions=[bite]) == [("shares the kill", 10)]
    assert pool("both", "bite", actions=[bite], finishers=refs[:1]) == [("shares the kill", 10)]  # the action's first
    (warning,) = B.finisher_warnings({"finishers": refs})
    assert "'nope'" in warning and warning in B.lint({**bite, "finishers": refs})[1]


@pytest.mark.parametrize(
    ("entry", "why"),
    [
        ({"text": "stamps down"}, "id"),
        ({"id": "x", "text": "stamps down", "tags": "ghoul"}, "snake_case"),
        ({"id": "x", "text": "stamps down", "tags_any": [[]]}, "groups"),
        ({"id": "x", "text": "stamps down", "tag": ["ghoul"]}, "tag"),
    ],
)
def test_a_malformed_common_finisher(tree, entry, why):
    """Scenario "A malformed common finisher": the file is named with the reason."""
    write_finishers(tree / "base", entry)
    with pytest.raises(SystemExit, match=rf"some\.json.*{why}"):
        R.common_finishers()


def test_a_bad_finisher_idea():
    """A finisher idea needs a text without digits and a chance above 0, at most 100."""
    from fights.engine import schema  # noqa: PLC0415  only this test needs it

    sheet_ = {**sheet("X"), "finishers": [{"text": "stamps down"}]}
    sheet_.pop("_id")
    assert not schema.errors(schema.Sheet, sheet_)
    for bad in (
        {"text": "stamps down twice, 2 times"},
        {"text": ""},
        {"text": "ok", "chance": 0},
        {"chance": 5},
        {"text": "ok", "id": "x"},
    ):
        assert schema.errors(schema.Sheet, {**sheet_, "finishers": [bad]}), bad


def test_a_creatures_ideas_reach_its_spawn():
    """A creature template's finisher ideas are every spawned one's sheet's."""
    tpl = {"id": "ghoul", "name": "Ghoul", "stats": sheet("G")["stats"], "finishers": [{"text": "feeds", "chance": 40}]}
    assert R.creature_sheet(tpl, "Ghoul 1")["finishers"] == [{"text": "feeds", "chance": 40}]


# =========================================================================== the place


def test_the_place_and_what_is_around(make_char, tmp_path):
    """Scenario "The place": the map's description and the features near the fighters reach the request; a feature
    far from everyone doesn't."""
    from conftest import use_grid  # noqa: PLC0415  only this test plays on its own map

    a, b = make_char("A"), make_char("B")
    path = tmp_path / "shop.json"
    path.write_text(
        json.dumps(
            {
                "name": "Shop",
                "description": "a corner grocery, its lights buzzing",
                "rows": ["##############", "#S..........F#", "#............#", "##############"],
                "legend": {
                    "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                    "S": {"name": "the shelf", "blocks": True},
                    "F": {"name": "the freezer", "blocks": True},
                },
            }
        ),
        encoding="utf-8",
    )
    g = R.load_map(str(path))
    session = a.session
    use_grid(session, g)
    session.place(a, (2, 1))
    session.place(b, (3, 1))
    session.set_range(a, b, "striking")
    jab(session, a, b)
    req = NR.request(session, NR.window(session.entries), map_name="Shop")
    assert req.place == "a corner grocery, its lights buzzing"
    assert "the shelf" in req.around and "the wall" in req.around and "the freezer" not in req.around
    prompt = req.prompt()
    assert "The place: Shop: a corner grocery, its lights buzzing" in prompt
    assert "Around the fighters: " in prompt and "the shelf" in prompt


def test_a_map_description_is_text():
    """A map's `description` is optional text."""
    from fights.engine import schema  # noqa: PLC0415  only this test needs it

    shop = {"name": "Shop", "rows": ["..."], "legend": {}}
    assert not schema.errors(schema.Map, {**shop, "description": "a corner grocery"})
    assert schema.errors(schema.Map, {**shop, "description": 3})


# =========================================================================== who the fighters are


def test_a_persons_profile():
    """Scenario "Who they are": a person's tier and style, notes, initiative reason and stat reasons, in words, in
    the context (not the message)."""
    hatsumi = {
        "name": "Hatsumi",
        "pronoun": "she",
        "creature_type": "humanoid",
        "tier": "fit",
        "style": "dodger",
        "notes": "Tall, all in black and white.",
        "initiative_reason": "always assumes the worst",
        "reasons": {"STR": "lean frame", "NRV": "rarely shaken"},
    }
    f = NR.fighter(hatsumi)
    assert f["about"] == (
        "Fit, fights as a dodger.",
        "Tall, all in black and white.",
        "Quick to react: always assumes the worst",
        "Body and mind: strength: lean frame; nerve: rarely shaken.",
    )
    req = NR.Request("", (f,), None, (), (NR.Turn("Hatsumi waits."),))
    assert "  Tall, all in black and white." in req.context() and "Tall" not in req.message()
    assert NR.fighter({"name": "Pete", "creature_type": "humanoid"}).get("about") is None


def test_creatures_are_described_once():
    """Scenario "A pack": the same creature's spawn share one entry, its description said once; another kind and a
    person stand apart."""
    ghoul = {"creature": "ghoul", "description": "a humanoid corpse, its skin mottled", "pronoun": "it"}
    fighters = (
        NR.fighter({**ghoul, "name": "Ghoul 1"}),
        NR.fighter({"name": "Ana", "creature_type": "humanoid", "notes": "Short."}),
        NR.fighter({**ghoul, "name": "Ghoul 2"}),
        NR.fighter({"name": "Lord 1", "creature": "ghoul_lord", "description": "the lord of the horde"}),
    )
    context = NR.Request("", fighters, None, (), ()).context()
    assert "- Ghoul 1, Ghoul 2 (ghoul, pronoun it)\n  a humanoid corpse, its skin mottled" in context
    assert context.count("a humanoid corpse") == 1 and "- Lord 1 (ghoul lord)\n  the lord of the horde" in context
    assert "- Ana (humanoid)\n  Short." in context


# =========================================================================== choosing the finisher (L)


@pytest.fixture
def killing(make_char, monkeypatch):
    """A, whose sheet has a finisher idea, one jab from killing B; the setting's chance of a finisher 0."""
    monkeypatch.setattr(SET, "finisher_chance", lambda: 0)
    a = make_char("A", initiative=5, finishers=[{"text": "stamps the skull in", "chance": 10}])
    b = make_char("B", initiative=1)
    for c, x in ((a, 2), (b, 3)):
        R.place_scene(c, (x, 4), [])
    a.session.set_range(a, b, "striking")
    a.session.set_status(b, {**b.status, "hp": -(b.status["max_hp"] // 2)})
    return [a, b]


def panel(pilot):
    """The panel, opened with `N`."""
    h = pilot.harness
    h.press("N")
    assert isinstance(h.presenter, NP)
    return h


FIN, OWN = f"{NP.FINISHER}0", f"{NP.OWN}0"


async def narrate(pilot) -> None:
    """The panel's Narrate, and the answer arrived."""
    pilot.harness.click(NP.GO)
    await settled(pilot)


def test_choosing_an_idea(killing):
    """Scenario "Choosing the finisher": the panel has, for the kill, no finisher, an invented one, the player's own
    and each idea; the one picked is the request's, whatever the chance, and a retry asks for it again."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        h = panel(pilot)
        assert [v for _, v in h.find(FIN).options] == [PN.CHANCE, PN.NO_FINISHER, PN.INVENTED, PN.CUSTOM, f"{PN.IDEA}0"]
        h.pick(FIN, f"{PN.IDEA}0")
        await narrate(pilot)
        await press(pilot, "N", "enter")
        stamp = NR.Finisher("A", "B", "jab", "stamps the skull in")
        assert [r.finishers for r in provider(app).requests] == [(stamp,), (stamp,)]
        h = panel(pilot)
        h.highlight(NP.LIST, NA.SAME)  # the last passage again: as it was asked
        assert h.presenter.values[FIN] == f"{PN.IDEA}0"

    run(make_app(killing, ["A kills.", "Again."]), t)


def test_writing_a_finisher(killing):
    """Scenario "Writing a finisher": the line typed is the request's idea, offered again later, saved nowhere; an
    empty one isn't asked."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        h = panel(pilot)
        h.pick(FIN, PN.CUSTOM)
        assert h.focused == OWN
        await narrate(pilot)
        assert h.text("nrmsg") == PN.NO_CUSTOM.format("B") and provider(app).requests == []
        h.set_field(OWN, "bites")
        await narrate(pilot)
        (req,) = provider(app).requests
        assert req.finishers == (NR.Finisher("A", "B", "jab", "bites"),)
        assert '"bites"' in req.prompt() and any('the idea "bites"' in x for x in tells(app)[-1]["notes"])
        h = panel(pilot)
        h.highlight(NP.LIST, NA.SAME)
        assert (h.presenter.values[FIN], h.presenter.values[OWN]) == (PN.CUSTOM, "bites")
        assert killing[0]["finishers"] == [{"text": "stamps the skull in", "chance": 10}]

    run(make_app(killing, ["One."]), t)


def test_an_aftermath(killing):
    """Scenario "An aftermath": who, to which of the dead and what, told after the exchange and before the autopsy of
    the same body; the line typed is required; the state of the fight never changes."""
    a, b = (R.fid(c) for c in killing)

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        before = app.session.state
        h = panel(pilot)
        assert h.find(NP.TEXT) is None
        h.tick(NP.AFTER)
        assert h.focused == NP.TEXT and h.find(NP.BODY).options == (("B", b),)
        assert (h.find(NP.WHO).options, h.find(NP.WHO).value) == ((("A", a),), a)
        await narrate(pilot)
        assert h.text("nrmsg") == PN.NO_TEXT and provider(app).requests == []
        h.tick(NP.AUTOPSY)
        assert h.find(NP.WHOSE) is None and h.text("nrsame").startswith("B")
        h.set_field(NP.TEXT, "feeds on the belly")
        await narrate(pilot)
        (req,) = provider(app).requests
        assert len(req.turns) == 1 and req.finishers == ()
        assert req.aftermath == NR.Aftermath("A", "B", "feeds on the belly") and [x.victim for x in req.autopsies] == [
            "B"
        ]
        said = req.message()
        assert (
            said.index("The exchange to narrate")
            < said.index('A, to the body of B: "feeds')
            < said.index("close look at B")
        )
        assert 'Aftermath asked: A, to the body of B: "feeds on the belly"' in tells(app)[-1]["notes"]
        (told,) = tells(app)
        assert told["aftermath"] == {"who": a, "target": b, "text": "feeds on the belly"} and told["autopsy"] == b
        assert app.session.state.fighters == before.fighters

    run(make_app(killing, ["One."]), t)


def test_any_number_of_aftermaths(killing):
    """Scenario "One after the other": with no turn, each aftermath is a new passage that knows what the ones before
    did to the body, and so does a later autopsy; `N` and Enter write the last one again as it was asked."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        for text in ("feeds", "drags the body off"):
            h = panel(pilot)
            assert h.presenter.offer.id == NA.SAME  # nothing new to tell: the last passage again comes first
            h.highlight(NP.LIST, NA.STILL)
            h.tick(NP.AFTER)
            h.set_field(NP.TEXT, text)
            await narrate(pilot)
        req = provider(app).requests[-1]
        assert req.turns == () and req.aftermath.earlier == ("A: feeds",)
        assert "the passage is the aftermath alone" in req.message() and "A: feeds" in req.message()
        assert [(e["text"], e.get("still")) for e in tells(app)] == [("Kill.", None), ("One.", True), ("Two.", True)]

        await press(pilot, "N", "enter")
        assert provider(app).requests[-1].aftermath == req.aftermath
        assert [e["text"] for e in tells(app)] == ["Kill.", "One.", "Two again."]

        h = panel(pilot)
        h.highlight(NP.LIST, NA.STILL)
        h.tick(NP.AUTOPSY)
        await narrate(pilot)
        (body,) = provider(app).requests[-1].autopsies
        assert body.done == ("A: feeds", "A: drags the body off") and len(body.wounds) == 1
        assert "What was done to the body after death" in provider(app).requests[-1].message()

    run(make_app(killing, ["Kill.", "One.", "Two.", "Two again.", "Body."]), t)


def test_aftermath_without_a_body(duo):
    """Scenario "Nobody dead": no aftermath to tick, no finisher; with no turn and nothing ticked nothing is asked."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        h = panel(pilot)
        assert h.find(NP.AFTER) is None and h.find(FIN) is None
        h.highlight(NP.LIST, NA.STILL)
        assert h.text("nrleft") == PN.LEFT_OUT.format(1)
        await narrate(pilot)
        assert h.text("nrmsg") == PN.NOTHING and provider(app).requests == []

    run(make_app(duo), t)


def test_an_older_turn_knows_its_own_dead(tmp_path):
    """Scenario "An older turn's dead": for a turn picked, the dead and who can act are those just after it."""
    session, a, b = duel(tmp_path)
    c = session.join(R.load(str(write_sheet(tmp_path, "C", "c-fighter"))))
    session.set_range(a, c, "striking")
    jab(session, a, c)
    jab(session, a, dying(session, b))
    fight = SimpleNamespace(session=session, teller=SimpleNamespace(after="", custom="", provider=NR.ScriptedProvider))
    turns = [t.entry for t in NR.played_turns(session)]
    offers = [NA.Offer(str(i), "", NR.turn_window(session.entries, i)) for i in turns]
    assert NP(fight, offers).dead == {}
    later = NP(fight, offers[1:])
    assert later.dead == {b["_id"]: "B"} and set(later.able) == {a["_id"], c["_id"]}
    assert later.values[NP.WHO] == a["_id"]


def test_a_set_up_body(tmp_path):
    """Scenario "A body set up by hand": after an edit, with no turn played, an aftermath can be asked; what was told
    before the edit is another story's."""
    session, a, b = duel(tmp_path)
    jab(session, a, b)
    after = NR.Choices(aftermath=NR.Aftermath(a["_id"], b["_id"], "feeds"))
    session.tell("Old.", NR.still_window(session.entries).through, "scripted", about={"still": True, **after.record()})
    top = b.status["max_hp"]
    session.arrange(b["_id"], dataclasses.replace(AR.read(b), hp=AR.brink(top) - 1))
    for earlier in ((), ("A: feeds",)):
        win = NR.still_window(session.entries)
        req = NR.request(session, win, choices=after)
        assert win.still and req.aftermath.earlier == earlier and "B is dead" in req.standing
        assert req.last_lines == (("New.",) if earlier else ())
        session.tell("New.", win.through, "scripted", about={"still": True, **after.record()})


def test_an_autopsy(killing):
    """Scenario "An autopsy": ticked, the request ends on it, with what the victim took before the turns narrated too;
    unticked at every new `L`."""

    async def t(app, pilot):
        app.session.set_status(killing[1], {**killing[1].status, "hp": killing[1].status["max_hp"]})
        app.session.act(
            R.Command(actor=killing[0], action=R.find_action(killing[0], "jab"), target=killing[1], others=()),
            ScriptedDice(HIT),
        )
        app.session.tell("An older line.", len(app.session.entries), "scripted")  # that jab is told already
        app.session.set_status(killing[1], {**killing[1].status, "hp": -(killing[1].status["max_hp"] // 2)})
        await play(app, pilot, "jab", "B", HIT)
        h = panel(pilot)
        h.pick(FIN, PN.INVENTED)
        h.tick(NP.AUTOPSY)
        assert h.find(NP.WHOSE).value == R.fid(killing[1])
        await narrate(pilot)
        req = provider(app).requests[-1]
        (body,) = req.autopsies
        assert body.victim == "B" and len(req.turns) == 1 and len(body.wounds) == 2
        assert all("(harm: " in w for w in body.wounds)
        assert req.message().index("Make these deaths") < req.message().index("a close look at B")
        assert "Autopsy asked: B" in tells(app)[-1]["notes"]
        h = panel(pilot)
        assert h.presenter.ticked(NP.AUTOPSY)  # that passage again: as it was asked
        h.highlight(NP.LIST, NA.STILL)
        assert not h.presenter.ticked(NP.AUTOPSY)

    run(make_app(killing, ["One."]), t)


def test_an_autopsy_knows_what_is_inside(tmp_path):
    """Scenario "An autopsy of something not flesh": the victim's gore material is in the request."""
    session, a, b = duel(tmp_path, gore="oil")
    jab(session, a, dying(session, b))
    req = NR.request(session, NR.window(session.entries), choices=NR.Choices(autopsy=b["_id"]))
    assert req.autopsies[0].inside == "oil" and "Where B is opened there is oil, not blood" in req.message()


def test_a_malformed_finishers_file_is_a_notice(killing, tmp_path, monkeypatch):
    """Scenario "A malformed common finisher": the panel says so and the fight goes on, nothing asked."""
    write_finishers(tmp_path, {"id": "x", "text": ""})
    monkeypatch.setattr(R, "COMMON_FINISHERS_PATH", tmp_path / "common" / "finishers")
    app = make_app(killing)

    async def test(app, pilot):
        await play(app, pilot, "jab", R.fid(killing[1]), HIT)
        await press(pilot, "N", "enter")
        await press(pilot, "N", "enter")
        assert sum("some.json" in n for n in app.notes) == 2 and not provider(app).requests

    run(app, test)


def test_one_kill_picked_the_other_by_chance(make_char, monkeypatch):
    """The chooser starts each kill on the setting's chance: one set to no finisher leaves the other to it."""
    monkeypatch.setattr(SET, "finisher_chance", lambda: 100)
    a, b, c = make_char("A", initiative=5), make_char("B", initiative=3), make_char("C", initiative=1)
    for x, who in enumerate((b, a, c), 2):
        R.place_scene(who, (x, 4), [])
    for who in (b, c):
        a.session.set_range(a, who, "striking")
        a.session.set_status(who, {**who.status, "hp": -(who.status["max_hp"] // 2)})

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await play(app, pilot, "jab", "C", HIT)
        h = panel(pilot)
        assert h.find(FIN).value == h.find(f"{NP.FINISHER}1").value == PN.CHANCE
        h.pick(FIN, PN.NO_FINISHER)
        await narrate(pilot)
        assert [f.victim for f in provider(app).requests[-1].finishers] == ["C"]

    run(make_app([a, b, c], ["Both."], (1, 1, 1)), t)


def test_choosing_none_or_cancelling(killing, monkeypatch):
    """No finisher picked: none asked, even at 100% and on a retry; Esc: no request at all."""
    monkeypatch.setattr(SET, "finisher_chance", lambda: 100)

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "escape")
        assert provider(app).requests == [] and tells(app) == []
        h = panel(pilot)
        h.pick(FIN, PN.NO_FINISHER)
        await narrate(pilot)
        await press(pilot, "N", "enter")
        assert [r.finishers for r in provider(app).requests] == [(), ()]

    run(make_app(killing, ["A kills.", "Again."]), t)


# =========================================================================== the overkill (overkill-unbound)

MISS = {"attack": 2, "defense": 9}
FAR = "far more than it took to kill"
OPENED = "torn open or broken apart"
LITTLE = "little of the body was left whole"
END = "The blow itself is the end"


def slay(session: S.Session, a: dict, b: dict, over: float, kind: str = "blunt") -> None:
    """A kills B (unhurt) with a blow of `kind` that goes `over` of B's max HP past the death line."""
    top = b.status["max_hp"]
    session.set_status(b, {**b.status, "hp": top})
    act = action(on_hit=[{"step": "damage", "dice": "9d60", "type": kind}])
    dice = ScriptedDice({"attack": 7, "defense": 6, "damage": top + top // 2 + round(over * top)}, otherwise=1)
    session.act(R.Command(actor=a, action=act, target=b, others=()), dice)


def slain(tmp_path: Path, over: float, chance: float = 0, folder: str = "x", kind: str = "blunt") -> NR.Request:
    session, a, b = duel(tmp_path, folder)
    slay(session, a, b, over, kind)
    return NR.request(session, NR.window(session.entries), finisher_chance=chance, roll=lambda: 0.0)


def ruin_line(req: NR.Request) -> str:
    """The request's line on how far past death B's killing went ("" without one)."""
    return next((x for x in req.message().splitlines() if x.startswith("- B: the blow that killed them")), "")


def test_the_bands(tmp_path):
    """Scenario "The bands": 0.2 says nothing of it; 0.25, 1.0 and 2.5 each their own words, the victim and the harm,
    with no digit; Scenario "Without one, under the line": 0.6 carries its band's line, and the blow isn't the end."""
    quiet = slain(tmp_path, 0.2, folder="0")
    assert quiet.ruins == () and "past death" not in quiet.message()
    for over, words in ((0.25, FAR), (0.6, FAR), (1.0, OPENED), (2.5, LITTLE)):
        req = slain(tmp_path, over, folder=str(over), kind="slashing")
        line = ruin_line(req)
        assert [r.share for r in req.ruins] == [over]
        assert words in line and "slashing harm" in line and not any(ch.isdigit() for ch in line)
        assert [w for w in (FAR, OPENED, LITTLE) if w in req.message()] == [words]
        assert (END in line) is (over >= 1)
    assert "the measure of the injuries" in NR.SYSTEM


def test_the_overkill_with_gore_off(tmp_path, monkeypatch):
    """Scenario "Gore off": both flags false, the line is there all the same."""
    for flag in ("gore", "gore_overkill"):
        monkeypatch.setattr(SET, flag, lambda _data=None: False)
    assert OPENED in ruin_line(slain(tmp_path, 1.2))


def test_several_dead(tmp_path):
    """Scenario "Several dead": one action kills B at 1.2 and C at 0.1: a line for B, none for C."""
    session, a, b = duel(tmp_path)
    c = session.join(R.load(str(write_sheet(tmp_path, "C", "c-fighter"))))
    session.set_range(a, c, "striking")
    both = action(damage="9d60", hits=2, spread=True)
    top = b.status["max_hp"]
    dice = ScriptedDice(
        {"attack": [7, 7], "defense": [6, 6], "damage": [round(2.7 * top), round(1.6 * top)]}, otherwise=1
    )
    session.act(R.Command(actor=a, action=both, target=b, others=(), targets=(R.fid(b), R.fid(c))), dice)
    req = NR.request(session, NR.window(session.entries))
    assert all(R.dead(x) for x in (b, c))
    assert [(r.victim, r.share) for r in req.ruins] == [("B", 1.2)]


def test_the_overkill_scales_a_finisher(tmp_path):
    """Scenario "With a finisher": it is still asked, with its idea, its intensity said, the blow not the end."""
    session, a, b = duel(tmp_path)
    slay(session, a, b, 1.4)
    picked = NR.Choices((NR.Finisher("A", "B", "test hit", "A stamps on the throat"),))
    req = NR.request(session, NR.window(session.entries), choices=picked)
    message = req.message()
    assert 'A kills B with test hit; an idea to start from, to vary and never copy: "A stamps on the throat"' in message
    assert OPENED in ruin_line(req) and "as devastating as that" in ruin_line(req) and END not in message
    rolled = slain(tmp_path, 1.4, chance=100, folder="rolled")
    assert rolled.finishers and END not in rolled.message() and "as devastating as that" in rolled.message()


def test_the_blow_is_the_end(tmp_path):
    """Scenario "Without one": no finisher at 1.4: the blow itself is the end, in a full paragraph, no second act."""
    req = slain(tmp_path, 1.4)
    line = ruin_line(req)
    assert not req.finishers and "Make these deaths" not in req.message()
    assert END in line and "full paragraph" in line and "nothing more is done to them" in line


def test_an_older_log(tmp_path):
    """Scenario "An older log": an entry told with a picked finisher and nothing of the overkill is asked again with
    both; the overkill is never written in the entry."""
    session, a, b = duel(tmp_path)
    slay(session, a, b, 1.4)
    picked = NR.Choices((NR.Finisher("A", "B", "test hit", "an idea"),))
    old = {"finishers": [{"killer": "A", "victim": "B", "action": "test hit", "idea": "an idea"}]}
    assert picked.record() == old
    session.tell("A line.", NR.window(session.entries).through, "scripted", about=old)
    k = len(session.entries) - 1
    choices = NR.choices_of(session.entries[k])
    req = NR.request(session, NR.retold_window(session.entries, k), upto=k, choices=choices)
    assert choices == picked and req.finishers == picked.finishers
    assert OPENED in ruin_line(req)


def test_an_old_body(tmp_path):
    """Scenario "An old body": an autopsy alone, three turns later: the killing turn's line says little was left."""
    session, a, b = duel(tmp_path)
    c = session.join(R.load(str(write_sheet(tmp_path, "C", "c-fighter"))))
    session.set_range(a, c, "striking")
    jab(session, a, b)
    slay(session, a, b, 2.6, "slashing")
    for _ in range(3):
        jab(session, a, c, MISS)
    session.tell("All of it.", len(session.entries), "scripted")
    req = NR.request(session, NR.still_window(session.entries), choices=NR.Choices(autopsy=b["_id"]))
    first, killing_turn = req.autopsies[0].wounds
    assert LITTLE in killing_turn and "slashing harm" in killing_turn and "killed them" not in first
    assert not req.ruins and LITTLE in req.message()


# =========================================================================== a death with no wound (a `kill` step)

TOUCH = "one finger on the chest, and the heart implodes"


def touched(tmp_path: Path) -> S.Session:
    """A kills B with a `kill` step."""
    session, a, b = duel(tmp_path)
    act = {**action(on_hit=[{"step": "kill"}]), "description": TOUCH}
    session.act(R.Command(actor=a, action=act, target=b, others=()), ScriptedDice({"attack": 7, "defense": 6}))
    assert R.dead(b)
    return session


def test_the_heart_stops(tmp_path):
    """Scenario "The heart stops": no finisher at 100%, the body left whole, the description as all the blow does."""
    session = touched(tmp_path)
    req = NR.request(session, NR.window(session.entries), finisher_chance=100, roll=lambda: 0.0)
    (line,) = [x for x in req.message().splitlines() if NR.WHOLE_BODY in x]
    assert line.startswith("- B: ") and TOUCH in line and END in line
    assert not req.finishers and not req.ruins and "leaves the body whole" in NR.SYSTEM


def test_a_finisher_picked_for_a_whole_body(tmp_path):
    """Scenario "A finisher picked by hand": it is asked, and the body isn't said to be whole."""
    session = touched(tmp_path)
    picked = NR.Choices((NR.Finisher("A", "B", "test hit", "an idea"),))
    req = NR.request(session, NR.window(session.entries), choices=picked)
    assert req.finishers == picked.finishers and NR.WHOLE_BODY not in req.message()


def test_a_close_look_at_a_whole_body(tmp_path):
    """Scenario "A close look at them": the killing turn's line says the body is whole."""
    session = touched(tmp_path)
    req = NR.request(session, NR.still_window(session.entries), choices=NR.Choices(autopsy="b-fighter"))
    (wound,) = req.autopsies[0].wounds
    assert NR.WHOLE_BODY in wound and TOUCH in wound


# =========================================================================== asking about an autopsy


async def told_autopsy(app, pilot) -> str:
    """B killed and their autopsy told alone, the narration panel open; the id of its Ask button."""
    await play(app, pilot, "jab", "B", HIT)
    h = panel(pilot)
    h.highlight(NP.LIST, NA.STILL)
    h.tick(NP.AUTOPSY)
    await narrate(pilot)
    return f"{shown_id(app)}ask0"


async def question(pilot, button: str, text: str) -> None:
    """`text` asked with an autopsy's Ask, and the answer arrived."""
    h = pilot.harness
    h.click(button)
    assert isinstance(h.presenter, AP)
    h.set_field(AP.FIELD, text)
    h.click(AP.GO)
    await settled(pilot)


def test_a_question_on_an_autopsy(killing):
    """Scenarios "A question" and "Another question": the facts, the autopsy and what was answered are in the request;
    the answers are under the autopsy, in the roster, in the story so far and there after a resume."""

    async def t(app, pilot):
        h = pilot.harness
        a, b = (R.fid(c) for c in killing)
        button = await told_autopsy(app, pilot)
        await question(pilot, button, "And the hands?")
        req = provider(app).requests[-1]
        said = req.message()
        assert "Now B is dead." in said and "What B took through the fight" in said and BODY in said
        assert 'The question: "And the hands?"' in said and "already answered" not in said
        assert "End the passage" not in said and "autopsy" not in said.lower()
        box = h.find(f"{shown_id(app)}autopsy0")
        assert box.body[1].text.plain == "And the hands?\nOpen, palms up."
        await question(pilot, button, "Both?")
        assert '- "And the hands?": Open, palms up.' in provider(app).requests[-1].message()
        (told,) = tells(app)
        assert told["text"] == BODY and [q["answer"] for q in told["questions"]] == ["Open, palms up.", "Both."]
        (p,) = NR.passages(R.open_fight(app.session.folder))
        assert p.questions == (
            NR.Asked(b, "And the hands?", "Open, palms up.", NR.SCRIPTED_MODEL),
            NR.Asked(b, "Both?", "Both.", NR.SCRIPTED_MODEL),
        )
        h.press("F")
        h.highlight("rosterlist", f"l{b}")
        assert "And the hands?\nOpen, palms up." in h.text("rosterdetail")
        h.press("escape")
        await press(pilot, "N", "enter")  # the kill, untold so far
        assert "you answered: Open, palms up." in provider(app).requests[-1].message()

    run(make_app(killing, [BODY, "Open, palms up.", "Both.", "He falls."]), t)


def test_no_question(killing):
    """Scenario "Nothing asked": an empty field says so, Esc asks nothing; a failure records nothing and the next Ask
    still has the question."""

    async def t(app, pilot):
        h = pilot.harness
        button = await told_autopsy(app, pilot)
        h.click(button)
        h.click(AP.GO)
        assert h.text("askmsg") == NO_QUESTION
        h.press("escape")
        assert not isinstance(h.presenter, AP) and len(provider(app).requests) == 1
        await question(pilot, button, "And the hands?")
        assert "questions" not in tells(app)[0] and any(LLM.OFFLINE in n for n in app.notes)
        h.click(button)
        assert h.presenter.values[AP.FIELD] == "And the hands?"

    run(make_app(killing, [BODY, NR.Reply(None, LLM.OFFLINE)]), t)


def test_a_question_is_about_then(tmp_path):
    """Scenario "The body as it was then": what is done to the body after the autopsy isn't in the request."""
    session, a, b = duel(tmp_path)
    jab(session, a, dying(session, b))
    win = NR.still_window(session.entries)
    about = {"still": True, "autopsy": b["_id"], "autopsies": {b["_id"]: BODY}}
    session.tell(BODY, win.through, "scripted", None, about)
    k = len(session.entries) - 1
    after = {"aftermath": {"who": a["_id"], "target": b["_id"], "text": "feeds on the belly"}, "still": True}
    session.tell("Later.", len(session.entries), "scripted", None, after)
    req = NR.question_request(session, k, b["_id"], "And the hands?")
    assert "feeds on the belly" not in req.message() and len(req.autopsies[0].wounds) == 1
    assert req.autopsies[0].dead
    with pytest.raises(ValueError, match="no autopsy"):
        NR.question_request(session, k, a["_id"], "And the hands?")


def test_an_answer_after_an_undo(killing):
    """Scenario "Its turns taken back": the answer is kept with the shelved passage, which can't be asked about any
    more; a hidden one has no Ask either."""

    async def t(app, pilot):
        h = pilot.harness
        button = await told_autopsy(app, pilot)
        await press(pilot, "s")
        h.click(told_button(pilot, BODY))
        await press(pilot, "s", "v")
        assert h.find(f"{shown_id(app)}autopsy0") and h.find(button) is None
        h.click(told_button(pilot, BODY))
        h.click(button)
        h.set_field(AP.FIELD, "And the hands?")
        h.click(AP.GO)
        held = hold(pilot)
        await press(pilot, "escape", "u")
        await release(pilot, held)
        (p,) = NR.passages(app.session)
        assert p.why == S.TAKEN_BACK and [q.answer for q in p.questions] == ["Open."]
        assert h.find(f"{NN.passage_id(p.entry)}said0x0") and h.find(f"{NN.passage_id(p.entry)}ask0") is None

    run(make_app(killing, [BODY, "Open."]), t)


def test_written_again_without_its_answers(tmp_path):
    """Scenario "Written again": the new version starts with no answers, the old one keeps its own."""
    session, a, b = duel(tmp_path)
    jab(session, a, b)
    session.tell(BODY, len(session.entries), "scripted", None, {"autopsy": b["_id"], "autopsies": {b["_id"]: BODY}})
    k = len(session.entries) - 1
    session.add_answer(k, {"who": b["_id"], "question": "Q?", "answer": "A.", "model": "scripted"})
    session.retell(k, "New.", "scripted")
    assert {p.text: len(p.questions) for p in NR.passages(session)} == {BODY: 1, "New.": 0}


# =========================================================================== picking the turn (L)


def told_of(app) -> list[tuple]:
    return [(e["text"], e.get("first"), e["through"]) for e in tells(app)]


def test_one_turn_alone(duo):
    """Scenario "One turn alone": the list has what `l` would tell, then every turn, newest first; the one picked is
    asked alone, as things stood then, and `l` then tells the others, that one only marked as told."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await play(app, pilot, "jab", "A", HIT)
        await play(app, pilot, "jab", "B", HIT)
        acts = [e["n"] for e in app.session.entries if e["op"] == "act"]
        h = panel(pilot)
        labels = h.options(NP.LIST)
        assert labels[:2] == [NA.SINCE.format(3), NA.NO_TURN]
        assert [x[:7] for x in labels[2:]] == ["Turn 3:", "Turn 2:", "Turn 1:"]
        h.set_field(NP.FILTER, "turn 2")  # the list and the form follow the filter
        assert len(h.options(NP.LIST)) == 1
        await narrate(pilot)
        req = provider(app).requests[-1]
        assert len(req.turns) == 1 and req.turns[0].summary.startswith("B") and req.last_lines == ()
        assert told_of(app) == [("Two alone.", acts[1], acts[1])]
        assert ("Turn 2", None) in [(title, why) for title, _, why in read(pilot)]

        await press(pilot, "N", "enter")
        req = provider(app).requests[-1]
        assert [bool(x.events) for x in req.turns] == [True, False, True]
        assert "Already told" in req.turns[1].summary and req.last_lines == ("Two alone.",)
        assert told_of(app)[-1] == ("The rest.", None, acts[2])

        h = panel(pilot)  # turn 2 has a passage of its own: it is written again, with no later line before it
        assert [NA.HAS_PASSAGE in x for x in h.options(NP.LIST)] == [False, False, False, True, False]
        await press(pilot, "down", "down", "down", "enter")
        assert provider(app).requests[-1].last_lines == ()
        assert told_of(app) == [("Two again.", acts[1], acts[1]), ("The rest.", None, acts[2])]

    run(make_app(duo, ["Two alone.", "The rest.", "Two again."]), t)


def test_only_the_button_asks(duo):
    """Scenario "Only the button asks": a click on a turn, Enter on the list and Enter in a field ask nothing and go to
    the Narrate button, which asks for the turn picked."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await play(app, pilot, "jab", "A", HIT)
        h = panel(pilot)
        turn = h.option_ids(NP.LIST)[-1]
        h.click(NP.LIST, turn)
        assert h.presenter.offer.id == turn and h.focused == NP.GO
        h.presenter.focused = NP.LIST
        h.press("enter")
        assert h.focused == NP.GO
        h.presenter.focused = NP.FILTER
        h.press("enter")
        assert h.focused == NP.GO
        await settled(pilot)
        assert isinstance(h.presenter, NP) and provider(app).requests == []
        await press(pilot, "enter")
        (req,) = provider(app).requests
        assert len(req.turns) == 1 and req.turns[0].summary.startswith("A")

    run(make_app(duo, ["One alone."]), t)


def test_one_turn_alone_cancelled_or_none(duo):
    """Esc on the list asks nothing; with nothing played there is no list."""

    async def t(app, pilot):
        await press(pilot, "N")
        assert app.notes[-1] == NA.NOTHING_NEW
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "escape")
        assert provider(app).requests == [] and tells(app) == []

    run(make_app(duo), t)


def test_undo_keeps_an_older_turns_line(duo, tmp_path):
    """Scenario "Undo keeps an older turn's line": told after the turn taken back, it stays in the log, the panel and
    narration.txt, and that turn's own line goes."""

    async def t(app, pilot):
        app.log_strip.narration.path = tmp_path / "narration.txt"
        await play(app, pilot, "jab", "B", HIT)
        await play(app, pilot, "jab", "A", HIT)
        await press(pilot, "N", "down", "down", "down", "enter")
        await press(pilot, "u")
        assert [e["text"] for e in tells(app)] == ["One alone."]
        lines = [e[1].plain for e in app.log_strip.strip_buf["summary"]]
        assert len(lines) == 1 and read(pilot) == [("Turn 1", "One alone.", None)]
        log = app.log_strip.narration
        log.write()
        kept = log.path.read_text(encoding="utf-8")
        assert kept.rstrip().endswith("One alone.") and "A: jab" in kept and "B: jab" not in kept
        assert not any("could not take back" in x for x, _ in app.logged)

    run(make_app(duo, ["One alone."]), t)


def test_the_turns_of_a_log(tmp_path):
    """With no narrator line kept, a turn is listed by who did what; one turn's scene is the one just after it."""
    session, a, b = duel(tmp_path)
    jab(session, a, b)
    jab(session, b, a)
    one, two = NR.played_turns(session)
    assert (one.no, one.text, two.no, two.text) == (1, "A: jab", 2, "B: jab")
    session.join(R.load(str(write_sheet(tmp_path, "C", "c-fighter"))))
    req = NR.request(session, NR.turn_window(session.entries, one.entry))
    assert [f["name"] for f in req.fighters] == ["A", "B"] and len(req.turns) == 1


def test_the_cause_of_death(tmp_path):
    """Scenario "The cause of death": the injuries part by part for anyone, the cause of death for the dead only."""
    session, a, b = duel(tmp_path)
    jab(session, a, dying(session, b))
    said = {
        c["_id"]: NR.request(session, NR.window(session.entries), choices=NR.Choices(autopsy=c["_id"])).message()
        for c in (a, b)
    }
    assert all("part by part along the body" in text for text in said.values())
    assert "the cause of death: what killed B" in said[b["_id"]] and "cause of death" not in said[a["_id"]]


def test_an_autopsy_is_as_of_now(tmp_path):
    """Scenario "As of now": the request places the look at this moment, for the dead and the living, and the model
    is never told it is an autopsy."""
    session, a, b = duel(tmp_path)
    jab(session, a, dying(session, b))
    for c in (a, b):
        req = NR.request(session, NR.still_window(session.entries), choices=NR.Choices(autopsy=c["_id"]))
        assert "how they look right now, moments after" in req.message()
        assert "autopsy" not in (req.prompt() + NR.SYSTEM).lower()


def test_an_autopsy_alone(killing):
    """Scenario "An autopsy alone": anyone can be picked, the dead first; the request is the body alone; the recap
    window never moves."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        h = panel(pilot)
        h.highlight(NP.LIST, NA.STILL)
        h.tick(NP.AUTOPSY)
        assert [said for said, _ in h.find(NP.WHOSE).options] == ["B is dead", "A is unhurt"]
        await narrate(pilot)
        req = provider(app).requests[-1]
        assert req.turns == () and req.finishers == () and [a.victim for a in req.autopsies] == ["B"]
        assert "the passage is the close look alone" in req.message() and "Now B is dead." in req.message()
        b = R.fid(killing[1])
        assert [(e["text"], e.get("autopsy"), e.get("still")) for e in tells(app)] == [("Body.", b, True)]

        await press(pilot, "N", "enter")  # the kill itself was never told
        assert len(provider(app).requests[-1].turns) == 1 and "autopsy" not in tells(app)[-1]

        h = panel(pilot)
        h.highlight(NP.LIST, NA.STILL)
        h.tick(NP.AUTOPSY)
        h.pick(NP.WHOSE, R.fid(killing[0]))  # someone alive
        await narrate(pilot)
        assert "Now A is unhurt." in provider(app).requests[-1].message()
        assert [e["text"] for e in tells(app)] == ["Body.", "The kill.", "Alive."]

    run(make_app(killing, ["Body.", "The kill.", "Alive."]), t)


# =========================================================================== the narration panel


BODY = "B lies on one side, the jaw broken."


def test_the_panel_toggles(duo):
    """Scenario "The panel toggles": `s` opens the panel beside the fight with the focus, `q` there closes it."""

    async def t(app, pilot):
        beside = lambda: pilot.harness.find("fight").beside  # noqa: E731  the columns the page keeps for it
        assert not pilot.harness.find(NN.NARRATION.id).shown
        await press(pilot, "s")
        assert app.focused == NN.NARRATION.id and pilot.harness.text("toldempty") == NN.EMPTY
        assert beside() == NN.narration_width(app.size[0]) and pilot.harness.find("fight").shown
        await press(pilot, "escape")
        assert app.focused == "actions" and pilot.harness.find(NN.NARRATION.id).shown
        await press(pilot, "s", "q")
        assert app.focused == "actions" and beside() == 0
        assert not pilot.harness.find(NN.NARRATION.id).shown

    run(make_app(duo), t)


def told_button(pilot, text: str) -> str:
    """The id of the button of the passage that says `text`."""
    p = next(p for p in NR.passages(pilot.harness.presenter.session) if p.text == text)
    return f"{NN.passage_id(p.entry)}{NN.BUTTON}"


@pytest.mark.parametrize("size", [(180, 60), (110, 45)])
def test_hidden_by_hand(duo, size):
    """Scenario "Hidden by hand": Hide takes the passage off the panel and out of the story so far, its turns still
    told; Restore brings it back, after a resume too."""

    async def t(app, pilot):
        app.size = size
        h = pilot.harness
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter", "s")
        h.click(told_button(pilot, "One."))
        assert read(pilot) == [] and h.text("toldempty") == NN.ALL_HIDDEN
        assert app.focused == NN.NARRATION.id and h.find(NN.NARRATION.id).subtitle == "1 hidden (v)"
        (p,) = NR.passages(R.open_fight(app.session.folder))
        assert p.hidden and p.why is None
        await press(pilot, "escape")
        await play(app, pilot)
        await press(pilot, "N", "enter")
        two = provider(app).requests[-1]
        assert two.last_lines == () and len(two.turns) == 1
        await press(pilot, "s", "v")
        assert [text for _, text, _ in read(pilot)] == ["One.", "Two."]
        assert NN.BY_HAND in h.text(f"{NN.passage_id(p.entry)}head")
        h.click(told_button(pilot, "One."))
        await press(pilot, "s", "v")
        assert [text for _, text, _ in read(pilot)] == ["One.", "Two."]
        assert not any(q.hidden for q in NR.passages(R.open_fight(app.session.folder)))

    run(make_app(duo, ["One.", "Two."]), t)


def test_the_older_version_restored(duo):
    """Scenarios "The older version restored" and "A restored passage's turns taken back"."""

    async def t(app, pilot):
        h = pilot.harness
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        await press(pilot, "N", "enter")
        await press(pilot, "s", "v")
        h.click(told_button(pilot, "Old."))
        h.click(told_button(pilot, "New."))
        await press(pilot, "s", "v")
        assert read(pilot) == [("Turn 1", "Old.", S.REWRITTEN)]
        data = RP.ReplayData.load(app.session.folder)
        assert [x.plain for lines in data.lines for x in lines if x.plain in {"Old.", "New."}] == ["Old."]
        await press(pilot, "escape")
        await play(app, pilot)
        await press(pilot, "N", "enter")
        assert provider(app).requests[-1].last_lines == ("Old.",)
        await press(pilot, "N", "enter")  # a retry: what came before its turns is still there
        assert provider(app).requests[-1].last_lines == ("Old.",)
        await press(pilot, "u")
        assert read(pilot) == [("Turn 1", "Old.", S.REWRITTEN)]
        await press(pilot, "u")
        assert read(pilot) == []
        assert next(p.why for p in NR.passages(app.session) if p.text == "Old.") == S.TAKEN_BACK

    run(make_app(duo, ["Old.", "New.", "Next.", "Next again."]), t)


def test_the_panels_width():
    """The panel never goes under its least width nor over its most, and leaves the fight its columns."""
    assert NN.narration_width(NN.BESIDE_MIN + NN.WIDTH_MIN - 1) == 0
    for columns in range(NN.BESIDE_MIN + NN.WIDTH_MIN, 400, 7):
        width = NN.narration_width(columns)
        assert NN.WIDTH_MIN <= width <= NN.WIDTH_MAX and columns - width >= NN.BESIDE_MIN


def test_a_narrow_screen(duo):
    """Scenario "A narrow screen": a passage is only said to be there; `s` reads it on the whole screen, where a turn
    starting leaves it, and Esc gives the panes back."""

    async def t(app, pilot):
        app.size = (110, 45)
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "N", "enter")
        assert app.notes[-1] == SC.WRITTEN and not app.reading() and pilot.harness.find("fight").shown
        await press(pilot, "s")
        assert app.reading() and not pilot.harness.find("fight").shown and read(pilot) == [("Turn 1", LINE, None)]
        app.begin_turn()
        assert app.reading()
        await press(pilot, "escape")
        assert app.focused == "actions" and pilot.harness.find("fight").shown

    run(make_app(duo, [LINE]), t)


def test_undone_passages_outlive_undos_and_resumes(tmp_path):
    """Scenario "Kept through undos": a passage taken back stays shelved, once, through later undos and a resume."""
    session, a, b = duel(tmp_path)
    for who, whom in ((a, b), (b, a)):
        session.turn(order=["a-fighter", "b-fighter"], keys={}, at=0, no=1, due=False, scenario=None, begin=True)
        jab(session, who, whom)
    session.tell("Both.", last_act_n(session), "scripted", None, {"turns": [1, 2]})
    for _ in range(2):
        assert session.undo_turn().says() in (["Both."], [])
    again = R.open_fight(session.folder)
    for s in (session, again):
        (p,) = NR.passages(s)
        assert (p.text, p.title(), p.why) == ("Both.", "Turns 1-2", S.TAKEN_BACK)
        assert NR.window(s.entries).picks == ()


@pytest.mark.parametrize(
    ("reply", "text", "found"),
    [
        (f"He falls.\n\n[autopsy: B]\n{BODY}\n\nMore.", f"He falls.\n\n{BODY}\n\nMore.", {"b": f"{BODY}\n\nMore."}),
        (f"He falls.\n\n[close look: B]\n{BODY}", f"He falls.\n\n{BODY}", {"b": BODY}),
        (f"**[Autopsy: b]**\n\n{BODY}", BODY, {"b": BODY}),
        ("X.\n[autopsy: C]\nOne.\n[autopsy: B]\nTwo.", "X.\n\nOne.\n\nTwo.", {"c": "One.", "b": "Two."}),
        (f"He falls.\n\n{BODY}\n\nAnd C.", f"He falls.\n\n{BODY}\n\nAnd C.", {"b": BODY, "c": "And C."}),
        ("[autopsy: B]", "", {}),
    ],
)
def test_finding_the_autopsies(reply, text, found):
    """Scenario "The mark": the line before an autopsy is taken out and what follows it is the autopsy; with no mark,
    the last paragraphs are."""
    asked = [NR.Autopsy("B", victim_id="b"), NR.Autopsy("C", victim_id="c")]
    assert NR.split_autopsies(reply, asked) == (text, found)
    assert NR.split_autopsies("No autopsy.", []) == ("No autopsy.", {})
    assert NR.split_autopsies("Only the fight.", asked[:1]) == ("Only the fight.", {})  # it may have been left out
    assert NR.split_autopsies("Only the body.", asked[:1], alone=True) == ("Only the body.", {"b": "Only the body."})


def test_an_autopsy_is_boxed_and_on_the_roster(killing):
    """Scenarios "An autopsy stands out" and "The latest autopsy": it has a box of its own in the panel, and the
    roster (`f`) shows the latest one under the fighter it is of; the request gives the mark to write."""

    async def ask(app, pilot):
        h = panel(pilot)
        h.highlight(NP.LIST, NA.STILL)
        h.tick(NP.AUTOPSY)
        await narrate(pilot)

    def summary(h, who):
        h.press("F")
        h.highlight("rosterlist", f"l{who}")
        text = h.text("rosterdetail")
        h.press("escape")
        return text

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        a, b = (R.fid(c) for c in killing)
        assert "Latest autopsy" not in summary(pilot.harness, b)
        await ask(app, pilot)
        assert "[close look: B]" in provider(app).requests[0].prompt()
        box = pilot.harness.find(f"{shown_id(app)}autopsy0")
        assert box.title == "Autopsy: B" and box.body[0].text.plain == BODY and box.style["border"] == "round $error"
        assert tells(app)[0]["text"] == BODY and tells(app)[0]["autopsies"] == {b: BODY}
        assert f"Latest autopsy (after turn 1)\n{BODY}" in summary(pilot.harness, b)
        assert "Latest autopsy" not in summary(pilot.harness, a)
        await ask(app, pilot)
        assert "Paler now." in summary(pilot.harness, b) and BODY not in summary(pilot.harness, b)

    run(make_app(killing, [f"[close look: B]\n{BODY}", "[close look: B]\nPaler now."]), t)


def test_the_settings_model(tmp_path, monkeypatch):
    """Scenario "The settings' model": `narrator_model` of settings.json, read at every request; the environment's
    name goes before it, the default is for a file without one."""
    monkeypatch.delenv(LLM.MODEL_ENV, raising=False)
    monkeypatch.setattr(paths, "DATA", tmp_path)
    client = LLM.Client(make=Stub)
    assert client.model == LLM.DEFAULT_MODEL
    for text, model in (
        ('{"narrator_model": "claude-haiku-5-5"}', "claude-haiku-5-5"),
        ('{"narrator_model": 3}', LLM.DEFAULT_MODEL),
        ("not json", LLM.DEFAULT_MODEL),
        ('{"narrator_model": "claude-opus-5-5"}', "claude-opus-5-5"),
    ):
        (tmp_path / "settings.json").write_text(text, encoding="utf-8")
        assert client.model == model
    monkeypatch.setenv(LLM.MODEL_ENV, "claude-other-1")
    assert client.model == "claude-other-1"


def test_picking_the_model(duo):
    """Scenario "Picking the model": the panel starts on the model in use; another one writes the passage and the
    next ones of the fight."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        h = panel(pilot)
        assert h.presenter.values[NP.MODEL] == NR.SCRIPTED_MODEL
        assert [v for _, v in h.find(NP.MODEL).options] == [*LLM.MODELS, NR.SCRIPTED_MODEL]
        h.pick(NP.MODEL, "claude-opus-5-5")
        await narrate(pilot)
        await press(pilot, "N", "enter")
        assert tells(app)[0]["model"] == "claude-opus-5-5"
        assert "opus-5-5" in pilot.harness.text(f"{shown_id(app)}head")

    run(make_app(duo, ["One.", "Two."]), t)
