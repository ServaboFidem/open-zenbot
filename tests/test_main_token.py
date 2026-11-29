import io
import logging

import pytest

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
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: None)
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
