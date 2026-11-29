import io
import logging

import pytest

from src.harness import auth as api_auth
from src.harness import main as harness_main
from src.harness.main import QueryFreeAccess, choose_token, read_token, sign_in_line

TOK = "abc_DEF-123"


def test_read_token_takes_one_line():
    assert read_token(io.StringIO(TOK + "\nmore")) == TOK


@pytest.mark.parametrize("text", ["", "   \n", "a" * 201, "a b"])
def test_read_token_refuses(text):
    with pytest.raises(SystemExit) as e:
        read_token(io.StringIO(text + "\n"))
    assert "a b" not in str(e.value) and "a" * 201 not in str(e.value)


def test_choose_token():
    assert choose_token(["--token-stdin"], io.StringIO(TOK + "\n")) == (TOK, False)
    token, made = choose_token([], io.StringIO(""))
    assert made is True and len(token) == 43


def test_sign_in_line():
    assert sign_in_line(TOK) == f"Developer sign-in: http://127.0.0.1:8080/#token={TOK}"


def test_access_log_has_no_query():
    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                            ("1.2.3.4:5", "GET", "/uploads/a?exp=1&sig=s", "1.1", 200), None)
    assert QueryFreeAccess().filter(rec) is True
    assert rec.args[2] == "/uploads/a"
    assert "sig" not in rec.getMessage()


def test_log_config_carries_the_filter():
    cfg = harness_main.log_config()
    assert "uvicorn.access" in cfg["loggers"]
    assert cfg["loggers"]["uvicorn.access"]["filters"] == ["query_free"]
    assert cfg["filters"]["query_free"]["()"] is QueryFreeAccess


def test_read_token_accepts_a_bom():
    assert read_token(io.StringIO("\ufeff" + TOK + "\n")) == TOK


def test_read_token_refuses_no_stdin_and_bad_bytes():
    class Bad:
        def readline(self):
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")

    for stream in (None, Bad()):
        with pytest.raises(SystemExit) as e:
            read_token(stream)
        assert "xff" not in str(e.value)


def test_main_prints_the_sign_in_line_only_when_it_made_the_token(monkeypatch, capsys):
    seen = {}

    class H:
        bots = {"x": 1}
        bound = True
        provider = type("P", (), {"kind": "p"})()
        scorer = None
        catalog = type("C", (), {"skills": lambda self: []})()
        ledger = type("L", (), {"file": "f"})()
        config = type("Cfg", (), {"host": "127.0.0.1", "port": 1})()

    def build(config=None):
        seen["token"] = config.api_token
        return H()

    monkeypatch.setattr(harness_main, "build_harness", build)
    monkeypatch.setattr(harness_main, "serve", lambda *a, **k: None)
    monkeypatch.setattr(harness_main, "create_app", lambda h: None)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    harness_main.main([])
    out = capsys.readouterr()
    assert f"Developer sign-in: http://127.0.0.1:8080/#token={seen['token']}" in out.err
    monkeypatch.setattr("sys.stdin", io.StringIO(TOK + "\n"))
    harness_main.main(["--token-stdin"])
    out = capsys.readouterr()
    assert seen["token"] == TOK
    assert "sign-in" not in out.err and TOK not in out.err + out.out


def test_the_ready_line_is_the_prefix_and_the_proof_never_the_token():
    line = harness_main.ready_line(TOK, 8765)
    assert line == "openzenbot-ready " + api_auth.ready_proof(TOK, 8765)
    assert TOK not in line


def test_the_server_says_ready_only_after_it_has_bound(monkeypatch):
    import asyncio

    import uvicorn

    calls = []

    async def bound(self, sockets=None):
        self.started = True

    async def refused(self, sockets=None):
        self.started = False

    for fake, want in ((bound, 1), (refused, 0)):
        calls.clear()
        monkeypatch.setattr(uvicorn.Server, "startup", fake)
        server = harness_main.make_server(uvicorn.Config(app=None), lambda: calls.append(1))
        asyncio.run(server.startup())
        assert len(calls) == want


def test_main_prints_the_ready_line_on_stdout_once_the_server_has_started(monkeypatch, capsys):
    class H:
        bots = {"x": 1}
        bound = True
        provider = type("P", (), {"kind": "p"})()
        scorer = None
        catalog = type("C", (), {"skills": lambda self: []})()
        ledger = type("L", (), {"file": "f"})()
        config = type("Cfg", (), {"host": "127.0.0.1", "port": 8765})()

    seen = []

    def serve(app, host, port, on_started):
        seen.append(capsys.readouterr().out)  # nothing ready-like before the bind
        on_started()

    monkeypatch.setattr(harness_main, "build_harness", lambda config=None: H())
    monkeypatch.setattr(harness_main, "serve", serve)
    monkeypatch.setattr(harness_main, "create_app", lambda h: None)
    monkeypatch.setattr("sys.stdin", io.StringIO(TOK + "\n"))
    harness_main.main(["--token-stdin"])
    out = capsys.readouterr()
    assert "openzenbot-ready" not in seen[0]
    assert out.out.splitlines()[-1] == "openzenbot-ready " + api_auth.ready_proof(TOK, 8765)
    assert TOK not in out.out + out.err


def test_serve_swallows_the_keyboard_interrupt_uvicorn_re_raises_after_shutdown(monkeypatch):
    # uvicorn 0.54 re-raises a captured Ctrl+C once the server has shut down; uvicorn.run swallowed it, so serve does
    import uvicorn

    def run(self, sockets=None):
        self.started = True
        raise KeyboardInterrupt

    monkeypatch.setattr(uvicorn.Server, "run", run)
    harness_main.serve(object(), "127.0.0.1", 8765, lambda: None)  # returns, no traceback


def test_serve_still_exits_3_when_interrupted_before_it_started(monkeypatch):
    import uvicorn

    def run(self, sockets=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(uvicorn.Server, "run", run)
    with pytest.raises(SystemExit) as e:
        harness_main.serve(object(), "127.0.0.1", 8765, lambda: None)
    assert e.value.code == 3
