"""The language model's client: one call to Claude, its failures turned into reasons (llm-narration).

`Client.ask(system, user)` sends one request (the system prompt cached, low effort, MAX_TOKENS) and returns an
`Answer`: the reply's text, or the reason there is none. Nothing here raises for a failure of the API, of the network
or of the credentials, and nothing reaches the network at import: the SDK is imported and its client made at the
first call. The narrator (`narrator.py`) is its first user; `llm-dialogue` is meant to be the next.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fights.engine import paths as P
from fights.engine import settings as SET

if TYPE_CHECKING:
    from pathlib import Path

    from collections.abc import Callable

MODEL_ENV = "FIGHTS_NARRATOR_MODEL"  # names another model than settings.json's, for one run
KEY_ENV = "FIGHTS_ANTHROPIC_API_KEY"  # the game's own API key: no other credential is read when it is set
PROFILE_ENV = "FIGHTS_ANTHROPIC_PROFILE"  # the game's own `ant auth login --profile NAME` profile, likewise
DEFAULT_MODEL = "claude-sonnet-5-5"  # Haiku 5.5 softened the grim finishers the settings ask for; about a cent a line
MODELS = ("claude-haiku-5-5", DEFAULT_MODEL, "claude-opus-5-5", "claude-fable-5-2")  # offered by L, cheapest first
MAX_TOKENS = 8192  # a crowd's recap with a finisher, an aftermath and an autopsy; thinking counts against it
EFFORT = "low"  # a retelling needs no deliberation; it keeps the wait to a few seconds

NO_KEY = (
    "no API key: put one in {file}, or set FIGHTS_ANTHROPIC_API_KEY (or FIGHTS_ANTHROPIC_PROFILE after "
    "`ant auth login --profile NAME`), or run `ant auth login` or set ANTHROPIC_API_KEY"
)  # {file}: the key file's path (P.api_key_file), filled in by no_key()
OFFLINE = "offline: the API couldn't be reached"
RATE_LIMITED = "rate limited: try again in a moment"
REFUSED = "the model refused to write it"
CUT_OFF = "the reply was cut off at the token limit"


@dataclass(frozen=True, slots=True)
class Answer:
    """A reply's text, or the reason there is none; `unfit` when the model answered but its answer can't be used.

    `unfit` (a refusal, a reply cut off) is the model's doing; a reason without it is the API's, the network's or
    the credentials'.
    """

    text: str | None
    reason: str | None = None
    unfit: bool = False
    no_key: bool = False  # the reason is missing (or refused) credentials: a key would help (store_key())


def model_name() -> str:
    """The model asked: FIGHTS_NARRATOR_MODEL's, else `narrator_model` of data/settings.json, else DEFAULT_MODEL."""
    return os.environ.get(MODEL_ENV, "").strip() or SET.narrator_model() or DEFAULT_MODEL


def no_key() -> str:
    """The reason for missing credentials, naming the key file where this machine looks for it."""
    return NO_KEY.format(file=P.api_key_file(os.environ))


def stored_key() -> str:
    """The key in the game's key file (P.api_key_file: the per-user data folder's `anthropic-api-key`), else ""."""
    try:
        return P.api_key_file(os.environ).read_text(encoding="utf-8").strip()
    except OSError, UnicodeDecodeError:
        return ""


def store_key(key: str) -> Path:
    """`key` saved in the game's key file (its folder made, the file readable by its owner only); its path.

    Raises OSError when it can't be written.
    """
    path = P.api_key_file(os.environ)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key.strip() + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def credentials() -> dict[str, str]:
    """The SDK client's credential argument: the game's own key (FIGHTS_ANTHROPIC_API_KEY), else its own profile
    (FIGHTS_ANTHROPIC_PROFILE), else the key in its key file (stored_key()), else none (the SDK's own lookup:
    ANTHROPIC_API_KEY, ANTHROPIC_PROFILE, the active `ant` profile). The environment's beat the file's: one run's.

    An explicit credential is total: the SDK then reads no credential variable, so a key or profile set for something
    else on the machine (Claude Code's, a job's) is never used, and the game's never leaks to them.
    """  # noqa: D205  the summary is one sentence over three lines
    if key := os.environ.get(KEY_ENV, "").strip():
        return {"api_key": key}
    if profile := os.environ.get(PROFILE_ENV, "").strip():
        return {"profile": profile}
    if key := stored_key():
        return {"api_key": key}
    return {}


def sdk_client() -> object:
    """The Anthropic SDK's client with credentials() (the environment's when the game names none).

    Imported here, not at the module's top: loading the engine costs nothing for a fight that never narrates.
    """
    import anthropic  # noqa: PLC0415  lazy: only a request needs the SDK

    return anthropic.Anthropic(**credentials())


def missing_key(error: BaseException) -> bool:
    """Whether the SDK's `error` says there are no credentials (a TypeError when the client was made or first used),
    or that the key was refused.
    """  # noqa: D205  the summary is one sentence over two lines
    import anthropic  # noqa: PLC0415  lazy, as sdk_client()

    refused = (anthropic.AuthenticationError, getattr(anthropic, "CredentialsError", anthropic.AuthenticationError))
    return isinstance(error, refused) or (isinstance(error, TypeError) and "auth" in str(error).lower())


def failure(error: BaseException) -> str:
    """The reason for an error the SDK raised (or raised making its client)."""
    import anthropic  # noqa: PLC0415  lazy, as sdk_client()

    if missing_key(error):
        return no_key()
    said = (  # the first class the error is an instance of says it (the subclasses before APIStatusError)
        (anthropic.PermissionDeniedError, lambda e: f"permission denied: {_message(e)}"),
        (anthropic.APIConnectionError, lambda _e: OFFLINE),
        (anthropic.RateLimitError, lambda _e: RATE_LIMITED),
        (anthropic.APIStatusError, lambda e: f"API error {e.status_code}: {_message(e)}"),
    )
    say = next((say for cls, say in said if isinstance(error, cls)), None)
    return say(error) if say is not None else f"{type(error).__name__}: {error}"


def _message(error: BaseException) -> str:
    """An API error's own message (its body's, else its text)."""
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        inner = body.get("error")
        if isinstance(inner, dict) and inner.get("message"):
            return str(inner["message"])
    return str(getattr(error, "message", None) or error)


class Client:
    """One model's client: `ask()` sends a request; the SDK's client is made at the first one.

    `make` builds the SDK's client (tests give a stub; None: sdk_client()); `model` None: model_name(),
    looked up at every request, so a change of settings.json needs no restart.
    """

    def __init__(self, model: str | None = None, make: Callable[[], object] | None = None) -> None:
        """A client of `model` (None: model_name()), its SDK client made by `make` (None: sdk_client())."""
        self._model = model
        self._make = make or sdk_client
        self._sdk: object | None = None

    @property
    def model(self) -> str:
        """The model asked."""
        return self._model or model_name()

    @model.setter
    def model(self, model: str | None) -> None:
        """Ask `model` from now on (None: model_name())."""
        self._model = model

    def ask(self, system: str, user: str, context: str = "") -> Answer:
        """One request: `system` and `context` (each cached: what stays the same through a fight) then the user
        message `user`; the reply's text or why there is none.
        """  # noqa: D205  the summary is one sentence over two lines
        try:
            if self._sdk is None:
                self._sdk = self._make()
            response = self._sdk.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                output_config={"effort": EFFORT},
                system=[
                    {"type": "text", "text": x, "cache_control": {"type": "ephemeral"}} for x in (system, context) if x
                ],
                messages=[{"role": "user", "content": user}],
            )
        except Exception as e:  # noqa: BLE001  every failure is a reason, never an error in the fight
            if missing := missing_key(e):
                self._sdk = None  # the next request makes it again, with the credentials then (a key just stored)
            return Answer(None, failure(e), no_key=missing)
        stop = getattr(response, "stop_reason", None)
        if stop == "refusal":
            return Answer(None, REFUSED, unfit=True)
        if stop == "max_tokens":
            return Answer(None, CUT_OFF, unfit=True)
        text = "".join(b.text for b in getattr(response, "content", ()) if getattr(b, "type", None) == "text")
        return Answer(text)
