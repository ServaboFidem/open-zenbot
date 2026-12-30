from __future__ import annotations

from pathlib import Path

import os

import pytest

os.environ.setdefault("ZEN_MEMORY_BACKEND", "local")  # the suite runs offline; no test starts a Hindsight server
# a turn note's summary call would take items from other tests' scripted providers; tests/test_turn_notes.py turns them on
os.environ["ZEN_TURN_NOTES"] = "0"
for _name in [n for n in os.environ if n.startswith("LANGFUSE_")]:  # never trace a test run to a real Langfuse
    del os.environ[_name]


@pytest.fixture(autouse=True)
def _bot_prompts_dir(monkeypatch, tmp_path_factory):
    """Bots created in tests persist under a scratch bot-prompts/, never the repo's."""
    monkeypatch.setenv("ZEN_BOT_PROMPTS", str(tmp_path_factory.mktemp("bot-prompts")))

@pytest.fixture(autouse=True)
def _vault_is_scratch(monkeypatch, tmp_path_factory):
    """A bare HarnessConfig() reads ZEN_VAULT: without this it is the user's own ~/.zen-agents/vault, with the
    saved keys and tracing settings beside it. A test that wants another vault sets ZEN_VAULT or passes one."""
    monkeypatch.setenv("ZEN_VAULT", str(tmp_path_factory.mktemp("scratch") / "vault"))


@pytest.fixture(autouse=True)
def _tailscale_inert(monkeypatch):
    """No test may run the real `tailscale` program: the CLI a harness builds finds none.
    tests/tailscale/ passes its own binary and run."""
    from src.tailscale import cli

    monkeypatch.setattr(cli, "find_binary", lambda: None)


@pytest.fixture(autouse=True)
def _sonos_inert(monkeypatch):
    """A harness built in a test makes a SonosService, whose default speakers are the real ones over SoCo, and the
    app's lifespan starts a look. No test may send a multicast or reach a speaker: the default finds nothing.
    tests/sonos/ passes its own FakeSpeakers; tests/sonos/test_devices.py tests SocoSpeakers against stand-ins."""
    from src.sonos import service

    class NoSpeakers:
        def discover(self, known, scan, timeout):
            return []

        def __getattr__(self, name):
            def refuse(*args, **kwargs):
                from src.sonos.devices import SpeakerError
                raise SpeakerError("network", "no speakers in tests")
            return refuse

    monkeypatch.setattr(service, "SocoSpeakers", NoSpeakers)


@pytest.fixture(autouse=True)
def _speakers_inert(monkeypatch):
    """A harness built in a test makes a SpeakerService, whose default finders are the real ones (zeroconf, SSDP).
    No test may listen on the network: the default finders find nothing. tests/speakers/ passes its own fakes."""
    from src.speakers import service

    class NoSpeakers:
        async def find(self, timeout):
            return []

    monkeypatch.setattr(service, "real_finders", lambda: {p: NoSpeakers() for p in ("airplay", "chromecast", "dlna")})


@pytest.fixture(autouse=True)
def _harness_http_offline(monkeypatch):
    """Avoid building real HTTPS transports for the harness's default media, mail and SMS clients.

    Patch the constructors used by Harness so tests can still build the real services with their own clients.
    """
    import httpx
    from src.harness import api
    from src.harness.media import MediaProxy
    from src.mail.service import MailService
    from src.telnyx.service import TelnyxService

    def refuse(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"unexpected HTTP request to {request.url.host}; supply a test transport", pytrace=False)

    def offline_client() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(refuse), trust_env=False)

    def media(hosts):
        return MediaProxy(hosts, client=offline_client())

    def mail(vault_root, ledger):
        return MailService(vault_root, ledger, http=offline_client())

    def telnyx(vault_root, ledger, calendar_store):
        return TelnyxService(vault_root, ledger, calendar_store, http=offline_client())

    monkeypatch.setattr(api, "MediaProxy", media)
    monkeypatch.setattr(api, "MailService", mail)
    monkeypatch.setattr(api, "TelnyxService", telnyx)


@pytest.fixture(autouse=True)
def _unifi_inert(monkeypatch):
    """Clear UniFi env vars and keep default UniFiService HTTP/WS transports strictly offline in tests."""
    import httpx
    from src.unifi import service as unifi_service

    for name in (
        "UNIFI_API_KEY",
        "UNIFI_LOCAL_HOST",
        "UNIFI_LOCAL_PORT",
        "UNIFI_LOCAL_VERIFY_SSL",
        "UNIFI_LOCAL_CA_FILE",
        "UNIFI_LOCAL_TLS_SERVER_NAME",
        "UNIFI_DEFAULT_SITE",
    ):
        monkeypatch.delenv(name, raising=False)

    def refuse(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"unexpected UniFi HTTP request to {request.url.host}; supply a test transport", pytrace=False)

    class _RefuseWS:
        def __init__(self, url: str):
            self.url = url

        async def __aenter__(self):
            pytest.fail(f"unexpected UniFi WebSocket request to {self.url}; supply a fake ws_connect", pytrace=False)

        async def __aexit__(self, *args):
            return False

    def refuse_ws(url: str, **kwargs):
        return _RefuseWS(url)

    orig_init = unifi_service.UniFiService.__init__

    def inert_init(self, *args, **kwargs):
        kwargs.setdefault("transport", httpx.MockTransport(refuse))
        kwargs.setdefault("ws_connect", refuse_ws)
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(unifi_service.UniFiService, "__init__", inert_init)


@pytest.fixture(autouse=True)
def _lmstudio_inert(monkeypatch):
    """A harness built in a test makes a SummaryContext whose client would read a real LM Studio, llama.cpp or Ollama
    when the summary model is local. No test may reach one: the default client answers 404 to everything, which
    makes the llama.cpp and Ollama reads inert too (no reader builds a client of its own).
    Tests that need LM Studio pass their own client."""
    import httpx
    from src.providers import lmstudio

    monkeypatch.setattr(lmstudio, "new_client",
                        lambda: httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(404))))


@pytest.fixture(autouse=True)
def _kokoro_inert(monkeypatch):
    """No test may load the real Kokoro model. tests/kokoro/ passes its own fake library."""
    from src.kokoro import engine

    def refuse(*args, **kwargs):
        # pytest's Failed is a BaseException: the engine's `except Exception` cannot turn it into EngineFailed
        pytest.fail("a test tried to load the Kokoro model", pytrace=False)

    monkeypatch.setattr(engine, "real_load", refuse)


def pytest_addoption(parser):
    parser.addoption("--live-openrouter", action="store_true", help="run tests that call the live OpenRouter API")


@pytest.fixture
def live_openrouter(pytestconfig):
    if not pytestconfig.getoption("--live-openrouter"):
        pytest.skip("pass --live-openrouter to call the live OpenRouter API")
    if not os.environ.get("OPENROUTER_API_KEY"):
        pytest.skip("live OpenRouter tests need OPENROUTER_API_KEY")


@pytest.fixture
def offline_provider_http(monkeypatch):
    """Keep provider construction and settings real while supplying a transport when a test has none."""
    import httpx
    from src.providers.openrouter import OpenRouterHttp

    original = OpenRouterHttp.__init__

    def refuse(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"unexpected provider request to {request.url.host}; supply a test transport", pytrace=False)

    def init(self, *args, transport=None, **kwargs):
        if transport is None:
            transport = httpx.MockTransport(refuse)
        original(self, *args, transport=transport, **kwargs)

    monkeypatch.setattr(OpenRouterHttp, "__init__", init)


def pytest_configure(config):
    config.addinivalue_line("markers", "real_agent_probe: run agent_clis.probe for real (against fake CLIs)")
    config.addinivalue_line("markers", "real_summary_measure: run Harness.measure_summary_context (against stand-ins)")
    config.addinivalue_line("markers", "real_model_retire: run ModelRetirer.run (against a stand-in model list)")
    config.addinivalue_line("markers", "real_tokrim: allow resolve_tokrim to inspect PATH/saved paths (against fake CLIs)")


@pytest.fixture(autouse=True)
def _summary_measure_inert(request, monkeypatch):
    """The harness measures a local summary model's context at start and when the summary role is chosen; that
    sends a long request to the provider. No test may send one: the measurement does nothing, unless the test is
    marked `real_summary_measure` and passes its own stand-ins (`h.probes.transport`, `lmstudio.new_client`)."""
    if request.node.get_closest_marker("real_summary_measure"):
        return
    from src.harness.api import Harness

    async def nothing(self) -> None:
        return None

    monkeypatch.setattr(Harness, "measure_summary_context", nothing)


@pytest.fixture(autouse=True)
def _tokrim_inert(request, monkeypatch):
    """No test may run a real `tkr` binary on PATH unless marked `real_tokrim` (against fake stand-ins)."""
    if request.node.get_closest_marker("real_tokrim"):
        return
    from src.harness import tool_output

    monkeypatch.setattr(tool_output, "resolve_tokrim", lambda _vault: None)


@pytest.fixture(autouse=True)
def _obsidian_inert(request, monkeypatch):
    """No test may read the host's real Obsidian config or launch obsidian CLI unless marked `real_obsidian`."""
    if request.node.get_closest_marker("real_obsidian"):
        return
    from src.obsidian import detect, service

    absent = lambda: detect.ObsidianStatus(installed=False, cli_enabled=False)  # noqa: E731
    monkeypatch.setattr(detect, "detect_obsidian", absent)
    monkeypatch.setattr(service, "detect_obsidian", absent)


@pytest.fixture(autouse=True)
def _model_retire_inert(request, monkeypatch):
    """The lifespan starts the retirer's loop, which reads OpenRouter's model list. No test may read the real one:
    the loop does nothing, unless the test is marked `real_model_retire` and gives the retirer its own lister."""
    if request.node.get_closest_marker("real_model_retire"):
        return
    from src.harness.model_retire import ModelRetirer

    async def nothing(self, stop) -> None:
        return None

    monkeypatch.setattr(ModelRetirer, "run", nothing)


@pytest.fixture(autouse=True)
def _agent_probes_inert(request, monkeypatch):
    """The harness probes the claude and codex programs at start; a test never runs the real ones. They read as
    not found, unless the test module is marked `real_agent_probe` (tests/test_agent_clis.py, which uses fake CLIs)."""
    if request.node.get_closest_marker("real_agent_probe"):
        return
    from src.harness import agent_clis

    def probe(vault_root, key, timeout=10.0):
        a, sw = agent_clis.AGENTS[key], agent_clis.load_settings(vault_root)[key]
        return {"id": key, "name": a.program.name, "vendor": a.vendor, "path": None, "source": "", "version": None,
                "auth": "unknown", "confinable": False, "runnable": not agent_clis.RUNNABLE.get(key, ""),
                "enabled": sw.enabled, "ask": sw.ask, "model": sw.model, "usable": False,
                "reason": f"{a.program.name} was not found (probing is off in tests).", "sign_in": a.sign_in}

    monkeypatch.setattr(agent_clis, "probe", probe)


from src.memory.exclusion import exclusion
from src.memory.ledger import Ledger
from src.providers.interface import Completion, Message, ProviderError, ToolCall, Usage

REPO = Path(__file__).resolve().parent.parent


def fake_program(dir: Path, name: str, sh: str = "echo 1.0", cmd: str = "@echo 1.0") -> Path:
    """A program named `name` in `dir` that the host can find and run: a `#!/bin/sh` script running `sh`, or on Windows
    `<name>.cmd` running `cmd`. Answers the path as `shutil.which` finds it."""
    import shutil
    dir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        (dir / f"{name}.cmd").write_text(cmd + "\r\n", encoding="utf-8")
    else:
        p = dir / name
        p.write_text(f"#!/bin/sh\n{sh}\n", encoding="utf-8")
        p.chmod(0o755)
    found = shutil.which(name, path=str(dir))
    assert found, f"{name} was written to {dir} but cannot be found there"
    return Path(found)


def completion(text: str = "", calls: list[tuple[str, str, dict]] | None = None, finish: str | None = None) -> Completion:
    tool_calls = [ToolCall(id=i, name=n, arguments=a) for i, n, a in (calls or [])]
    return Completion(
        message=Message("assistant", text, tool_calls=tool_calls),
        finish_reason=finish or ("tool_calls" if tool_calls else "stop"),
        model="mock-model",
        usage=Usage(10, 5, 0.0001),
        kind="mock",
    )


class ScriptedProvider:
    """Returns completions (or raises errors) from a script, in order."""

    kind = "mock"

    def __init__(self, script: list[Completion | ProviderError] | None = None, probe: bool = True):
        self.script = list(script or [])
        self.calls: list[list[Message]] = []
        self.tools: list[list[str]] = []  # the tool names offered on each call
        self.session_ids: list[str | None] = []
        self.probe_result = probe

    async def complete(self, messages, *, tools=None, model=None, session_id=None) -> Completion:
        self.calls.append(list(messages))
        self.tools.append([t.name for t in tools or []])
        self.session_ids.append(session_id)
        if not self.script:
            raise AssertionError("scripted provider ran out of script")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def probe(self) -> bool:
        return self.probe_result


class MockScorer:
    """Answers from a function of the request, or from a script of answer
    dicts. Counts calls so caching tests can see them."""

    kind = "mock-scorer"

    def __init__(self, answer=None, script=None, probe: bool = True):
        self.answer = answer
        self.script = list(script or [])
        self.requests = []
        self.probe_result = probe

    async def decide(self, request):
        from src.decider.interface import DecisionResult, DecisionUsage

        self.requests.append(request)
        if self.answer is not None:
            answers = self.answer(request)
        elif self.script:
            answers = self.script.pop(0)
        else:
            raise AssertionError("mock scorer has nothing to answer with")
        if isinstance(answers, Exception):
            raise answers
        return DecisionResult(answers=answers, model="mock-1", kind=self.kind, usage=DecisionUsage(7, 1, 0.000002), id=f"dec-{len(self.requests)}")

    async def probe(self):
        return self.probe_result


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "vault"
    v.mkdir()
    return v


@pytest.fixture
def ledger(vault: Path) -> Ledger:
    return Ledger(vault)


@pytest.fixture(autouse=True)
def _clean_exclusion():
    exclusion.clear_values()
    yield
    exclusion.clear_values()


@pytest.fixture
def example_skill_dir() -> Path:
    return REPO / "skills" / "example-brief"


TEST_TOKEN = "test-token-" + "x" * 32


@pytest.fixture(autouse=True)
def _api_credential(monkeypatch):
    """Every harness the suite builds gets TEST_TOKEN, and every in-process request carries it unless the test
    marks it bare with the request extension `zen_bare` (see tests/test_auth_routes.py). There is no switch that
    turns the check off: the credential is supplied here, centrally."""
    import httpx
    from src.harness import auth

    monkeypatch.setattr(auth, "new_token", lambda: TEST_TOKEN)
    real = httpx.ASGITransport.handle_async_request

    async def with_credential(self, request):
        if "authorization" not in request.headers and not request.extensions.get("zen_bare"):
            request.headers["Authorization"] = f"Bearer {TEST_TOKEN}"
        return await real(self, request)

    monkeypatch.setattr(httpx.ASGITransport, "handle_async_request", with_credential)
