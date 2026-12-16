"""The on-demand narrator (llm-narration): the provider and its client, the recap window, the request, the `tell`
entry (recorded, replayed, undone), the setting's style and the fight screen's `l`. No test reaches the network:
the fights get a ScriptedProvider (fight_harness), the Anthropic provider a stub client, and conftest's guard fails a
test that would make the real one."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2 as httpx  # the SDK's HTTP client (its errors carry its requests and responses)
import pytest
from conftest import ScriptedDice, common, initiative, sheet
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
from fights.present.fight import narratepanel as PN
from fights.present.fight.narratepanel import NarratePanel as NP
from fights.present.fight.text import TELL_STYLE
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


def provider(app) -> NR.ScriptedProvider:
    return app.narrator


# =========================================================================== the provider and its client


def test_a_line_with_a_number(duo):
    """Scenario "A line with a number": the provider answers "She is 178 cm of bad news.": it is recorded; numbers
    are kept out by the prompt, not refused."""
    line = "She is 178 cm of bad news."

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l")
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
        await press(pilot, "l")
        assert tells(app) == [] and NA.DROPPED in app.notes

    run(make_app(duo, [answer]), t)


def test_no_credentials(duo):
    """Scenario "No credentials": the notice names FIGHTS_ANTHROPIC_API_KEY, `ant auth login` and ANTHROPIC_API_KEY,
    nothing is recorded, and the next action can be played at once."""

    def no_key():
        raise TypeError('"Could not resolve authentication method. Expected either api_key or auth_token to be set."')

    assert LLM.Client(make=no_key).ask("s", "u").reason == LLM.NO_KEY
    stub = Stub(error=api_error(anthropic.AuthenticationError, 401))
    assert LLM.Client(make=lambda: stub).ask("s", "u").reason == LLM.NO_KEY
    stub = Stub(error=anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com")))
    assert LLM.Client(make=lambda: stub).ask("s", "u").reason == LLM.OFFLINE
    stub = Stub(error=api_error(anthropic.RateLimitError, 429))
    assert LLM.Client(make=lambda: stub).ask("s", "u").reason == LLM.RATE_LIMITED
    stub = Stub(error=api_error(anthropic.InternalServerError, 500))
    assert LLM.Client(make=lambda: stub).ask("s", "u").reason.startswith("API error 500")

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l")
        note = app.notes[-1]
        assert "FIGHTS_ANTHROPIC_API_KEY" in note and "ant auth login" in note and " ANTHROPIC_API_KEY" in note
        assert tells(app) == [] and not app.teller.busy
        await play(app, pilot, "wait")  # B plays at once
        assert app.turn_no == 3

    run(make_app(duo, [NR.Reply(None, LLM.NO_KEY)]), t)


def test_the_models_name(duo, monkeypatch):
    """Scenario "The model's name": FIGHTS_NARRATOR_MODEL names another model: the provider asks it, the `tell`
    entry records it. No sampling knobs; the effort is low and the system prompt cached."""
    monkeypatch.setenv(LLM.MODEL_ENV, "claude-other-1")
    stub = Stub(text=LINE)
    claude = NR.AnthropicProvider(LLM.Client(make=lambda: stub))
    assert claude.model == "claude-other-1"

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l")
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


def test_the_games_own_credentials(monkeypatch):
    """Scenario "The game's own credentials": FIGHTS_ANTHROPIC_API_KEY, else FIGHTS_ANTHROPIC_PROFILE, is passed to
    the SDK explicitly (so it reads no credential variable); with neither, the SDK's own lookup."""
    for var in (LLM.KEY_ENV, LLM.PROFILE_ENV):
        monkeypatch.delenv(var, raising=False)
    assert LLM.credentials() == {}
    monkeypatch.setenv(LLM.PROFILE_ENV, " fights ")
    assert LLM.credentials() == {"profile": "fights"}
    monkeypatch.setenv(LLM.KEY_ENV, "sk-ant-game")
    assert LLM.credentials() == {"api_key": "sk-ant-game"}  # the key wins over the profile
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-job")
    assert anthropic.Anthropic(**LLM.credentials()).api_key == "sk-ant-game"  # the job's key is never read
    monkeypatch.setenv(LLM.KEY_ENV, "  ")
    assert LLM.credentials() == {"profile": "fights"}  # blank: unset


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
        await press(pilot, "l")
        assert app.notes[-1] == NA.NOTHING_NEW and provider(app).requests == [] and tells(app) == []

    run(make_app(duo, ["A jabs."]), t)


def test_a_retry(duo):
    """Scenario "A retry": `l` again with nothing played since: the same turns asked again, without the old line in
    the story so far; the new line replaces it in the log and the strip; the pane keeps both, with a note."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l")
        (first,) = tells(app)
        await press(pilot, "l")
        assert NA.RETRYING in app.notes
        (again,) = tells(app)
        assert again["text"] == "Two." and again["through"] == first["through"] and again["n"] == first["n"]
        one, two = provider(app).requests
        assert two.turns == one.turns and "One." not in two.last_lines
        assert (NA.RETOLD, NA.NOTE_STYLE) in app.logged and ("One.", TELL_STYLE) in app.logged
        strip = [e[1].plain for e in app.log_strip.strip_buf["summary"]]
        assert "Two." in strip and "One." not in strip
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
    """Scenario "The finisher noted": a finisher asked for is noted in the log: who, whom, the idea or none."""
    monkeypatch.setattr(SET, "finisher_chance", lambda: 100)
    monkeypatch.setattr(NR.random, "random", lambda: 0.5)
    b = duo[1]
    b.session.set_status(b, {**b.status, "hp": -(b.status["max_hp"] // 2)})

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l")
        note = "# Finisher asked: A kills B with jab, no idea: the narrator invents it"
        assert (note, NA.NOTE_STYLE) in app.logged
        assert NR.finisher_note(NR.Finisher("A", "B", "jab", "stamps")) == (
            '# Finisher asked: A kills B with jab, the idea "stamps"'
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
        await press(pilot, "l")
        first = tells(app)[-1]
        await play(app, pilot, "wait")
        await press(pilot, "l")
        assert [e["text"] for e in tells(app)] == ["One.", "Two."]
        await press(pilot, "u")
        assert [e["text"] for e in tells(app)] == ["One."] and app.turn_no == 2
        assert ("Two.", TELL_STYLE) in app.logged  # the pane keeps its lines; the session doesn't
        await play(app, pilot, "wait")
        await press(pilot, "l")
        assert provider(app).requests[-1].last_lines == ("One.",)
        assert len(provider(app).requests[-1].turns) == 1 and tells(app)[-1]["through"] > first["through"]

    run(make_app(duo, ["One.", "Two.", "Three."]), t)


def test_a_reply_after_its_turns_were_undone(duo):
    """Scenario "A reply after its turns were undone": `l`, then undo before the reply: dropped with a notice."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l", workers=False)
        held = hold(pilot)
        await press(pilot, "u")
        await release(pilot, held)
        assert tells(app) == [] and app.notes[-1] == NA.UNDONE

    run(make_app(duo, [LINE]), t)


def test_resume_shows_the_line(duo):
    """Scenario "Resume shows the line": a fight with a `tell` entry closed and resumed: the line in the log, no
    request."""

    async def first(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l")

    run(make_app(duo, [LINE]), first)
    again = make_app(duo, init=())

    async def second(app, pilot):
        assert (LINE, TELL_STYLE) in app.logged and provider(app).requests == []

    run(again, second)


# =========================================================================== the key


def test_a_line_after_one_exchange(duo):
    """Scenario "A line after one exchange": the log's last line is the reply in the narrator's colour, and
    fight.commands ends with a `tell` entry of that text."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l")
        assert app.logged[-1] == (LINE, TELL_STYLE)
        assert app.session.entries[-1]["op"] == "tell" and app.session.entries[-1]["text"] == LINE
        assert app.log_strip.strip_buf["summary"][-1][1].plain == LINE  # the big map's strip shows it too
        (req,) = provider(app).requests
        assert len(req.turns) == 1

    run(make_app(duo, [LINE]), t)


def test_a_second_press_while_it_writes(duo):
    """Scenario "A second press while it writes": one request, and the notice."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l", workers=False)
        await press(pilot, "l", workers=False)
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
        await press(pilot, "l", workers=False)
        held = hold(pilot)
        await play(app, pilot, "wait")
        await release(pilot, held)
        assert tells(app)[-1]["through"] == before
        await press(pilot, "l")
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
    for bad in ({"text": "stamps down twice, 2 times"}, {"text": ""}, {"text": "ok", "chance": 0}, {"chance": 5}, {"text": "ok", "id": "x"}):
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
def killing(make_char):
    """A, whose sheet has a finisher idea, one jab from killing B."""
    a = make_char("A", initiative=5, finishers=[{"text": "stamps the skull in", "chance": 10}])
    b = make_char("B", initiative=1)
    for c, x in ((a, 2), (b, 3)):
        R.place_scene(c, (x, 4), [])
    a.session.set_range(a, b, "striking")
    a.session.set_status(b, {**b.status, "hp": -(b.status["max_hp"] // 2)})
    return [a, b]


def panel(pilot):
    """The panel, opened with `L`."""
    h = pilot.harness
    h.press("L")
    assert isinstance(h.presenter, NP)
    return h


FIN, OWN = f"{NP.FINISHER}0", f"{NP.OWN}0"


async def narrate(pilot) -> None:
    """The panel's Narrate, and the answer arrived."""
    pilot.harness.click(NP.GO)
    await settled(pilot)


def test_choosing_an_idea(killing):
    """Scenario "Choosing the finisher": the panel has, for the kill, no finisher, an invented one, the player's own
    and each idea; the one picked is the request's, whatever the chance, and a retry with `l` asks for it again."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        h = panel(pilot)
        assert [v for _, v in h.find(FIN).options] == [PN.NO_FINISHER, PN.INVENTED, PN.CUSTOM, f"{PN.IDEA}0"]
        h.pick(FIN, f"{PN.IDEA}0")
        await narrate(pilot)
        await press(pilot, "l")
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
        assert '"bites"' in req.prompt() and any('the idea "bites"' in x for x, _ in app.logged)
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
        assert req.aftermath == NR.Aftermath("A", "B", "feeds on the belly") and [x.victim for x in req.autopsies] == ["B"]
        said = req.message()
        assert said.index("The exchange to narrate") < said.index('A, to the body of B: "feeds') < said.index("autopsy of B")
        assert any(x == '# Aftermath asked: A, to the body of B: "feeds on the belly"' for x, _ in app.logged)
        (told,) = tells(app)
        assert told["aftermath"] == {"who": a, "target": b, "text": "feeds on the belly"} and told["autopsy"] == b
        assert app.session.state.fighters == before.fighters

    run(make_app(killing, ["One."]), t)


def test_any_number_of_aftermaths(killing):
    """Scenario "One after the other": with no turn, each aftermath is a new passage that knows what the ones before
    did to the body, and so does a later autopsy; `l` writes the last one again as it was asked."""

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "l")
        for text in ("feeds", "drags the body off"):
            h = panel(pilot)
            assert h.presenter.offer.id == NA.STILL  # nothing new to tell: no turn comes first
            h.tick(NP.AFTER)
            h.set_field(NP.TEXT, text)
            await narrate(pilot)
        req = provider(app).requests[-1]
        assert req.turns == () and req.aftermath.earlier == ("A: feeds",)
        assert "the passage is the aftermath alone" in req.message() and "A: feeds" in req.message()
        assert [(e["text"], e.get("still")) for e in tells(app)] == [("Kill.", None), ("One.", True), ("Two.", True)]

        await press(pilot, "l")
        assert provider(app).requests[-1].aftermath == req.aftermath
        assert [e["text"] for e in tells(app)] == ["Kill.", "One.", "Two again."]

        h = panel(pilot)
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
    fight = SimpleNamespace(session=session, teller=SimpleNamespace(after="", custom=""))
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
        assert req.message().index("Make these deaths") < req.message().index("an autopsy of B")
        assert any(x == "# Autopsy asked: B" for x, _ in app.logged)
        assert not panel(pilot).presenter.ticked(NP.AUTOPSY)

    run(make_app(killing, ["One."]), t)


def test_an_autopsy_knows_what_is_inside(tmp_path):
    """Scenario "An autopsy of something not flesh": the victim's gore material is in the request."""
    session, a, b = duel(tmp_path, gore="oil")
    jab(session, a, dying(session, b))
    req = NR.request(session, NR.window(session.entries), choices=NR.Choices(autopsy=b["_id"]))
    assert req.autopsies[0].inside == "oil" and "Where B is opened there is oil, not blood" in req.message()


def test_a_malformed_finishers_file_is_a_notice(killing, tmp_path, monkeypatch):
    """Scenario "A malformed common finisher": `l` says so and the fight goes on, nothing asked."""
    write_finishers(tmp_path, {"id": "x", "text": ""})
    monkeypatch.setattr(R, "COMMON_FINISHERS_PATH", tmp_path / "common" / "finishers")
    app = make_app(killing)

    async def test(app, pilot):
        await play(app, pilot, "jab", R.fid(killing[1]), HIT)
        app.teller.press()
        await press(pilot, "L", "enter")
        assert sum("some.json" in n for n in app.notes) == 2 and not provider(app).requests

    run(app, test)


def test_choosing_none_or_cancelling(killing, monkeypatch):
    """No finisher picked: none asked, even at 100% and on a retry; Esc: no request at all."""
    monkeypatch.setattr(SET, "finisher_chance", lambda: 100)

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "L", "escape")
        assert provider(app).requests == [] and tells(app) == []
        await press(pilot, "L", "enter")  # the first offer, as it is
        await press(pilot, "l")
        assert [r.finishers for r in provider(app).requests] == [(), ()]

    run(make_app(killing, ["A kills.", "Again."]), t)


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
        assert (NA.TURN_TOLD.format(2), NA.NOTE_STYLE) in app.logged

        await press(pilot, "l")
        req = provider(app).requests[-1]
        assert [bool(x.events) for x in req.turns] == [True, False, True]
        assert "Already told" in req.turns[1].summary and req.last_lines == ("Two alone.",)
        assert told_of(app)[-1] == ("The rest.", None, acts[2])

        h = panel(pilot)  # turn 2 has a passage of its own: it is written again, with no later line before it
        assert [NA.HAS_PASSAGE in x for x in h.options(NP.LIST)] == [False, False, False, True, False]
        await press(pilot, "down", "down", "down", "enter")
        assert provider(app).requests[-1].last_lines == ()
        assert told_of(app) == [("Two again.", acts[1], acts[1]), ("The rest.", None, acts[2])]
        assert (NA.TURN_RETOLD.format(2), NA.NOTE_STYLE) in app.logged

    run(make_app(duo, ["Two alone.", "The rest.", "Two again."]), t)


def test_one_turn_alone_cancelled_or_none(duo):
    """Esc on the list asks nothing; with nothing played there is no list."""

    async def t(app, pilot):
        await press(pilot, "L")
        assert app.notes[-1] == NA.NOTHING_NEW
        await play(app, pilot, "jab", "B", HIT)
        await press(pilot, "L", "escape")
        assert provider(app).requests == [] and tells(app) == []

    run(make_app(duo), t)


def test_undo_keeps_an_older_turns_line(duo, tmp_path):
    """Scenario "Undo keeps an older turn's line": told after the turn taken back, it stays in the log, the strip and
    narration.txt, and that turn's own line goes."""

    async def t(app, pilot):
        app.log_strip.narration.path = tmp_path / "narration.txt"
        await play(app, pilot, "jab", "B", HIT)
        await play(app, pilot, "jab", "A", HIT)
        await press(pilot, "L", "down", "down", "down", "enter")
        await press(pilot, "u")
        assert [e["text"] for e in tells(app)] == ["One alone."]
        lines = [e[1].plain for e in app.log_strip.strip_buf["summary"]]
        assert lines[-1] == "One alone." and len(lines) == 2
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
        assert "the passage is the autopsy alone" in req.message() and "Now B is dead." in req.message()
        b = R.fid(killing[1])
        assert [(e["text"], e.get("autopsy"), e.get("still")) for e in tells(app)] == [("Body.", b, True)]

        await press(pilot, "l")  # the kill itself was never told
        assert len(provider(app).requests[-1].turns) == 1 and "autopsy" not in tells(app)[-1]

        h = panel(pilot)
        h.tick(NP.AUTOPSY)
        h.pick(NP.WHOSE, R.fid(killing[0]))  # someone alive
        await narrate(pilot)
        assert "Now A is unhurt." in provider(app).requests[-1].message()
        assert [e["text"] for e in tells(app)] == ["Body.", "The kill.", "Alive."]

    run(make_app(killing, ["Body.", "The kill.", "Alive."]), t)
