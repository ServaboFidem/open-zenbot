import subprocess
import sys

import pytest

from src.tailscale import cli
from src.tailscale.cli import TailscaleCli, TailscaleError


def make(result=(0, "{}", ""), binary="/bin/ts"):
    calls = []

    def run(argv):
        calls.append(argv)
        if isinstance(result, Exception):
            raise result
        return result

    return TailscaleCli(lambda: binary, run), calls


def test_argv_is_exact():
    c, calls = make()
    c.status()
    c.serve_status()
    c.serve_on(8765)
    c.serve_off()
    assert calls == [
        ["/bin/ts", "status", "--json"],
        ["/bin/ts", "serve", "status", "--json"],
        ["/bin/ts", "serve", "--bg", "--https=443", "http://127.0.0.1:8765"],
        ["/bin/ts", "serve", "--https=443", "off"],
    ]


@pytest.mark.parametrize("err", ["Access denied", "permission denied", "use --operator", "must be Administrator"])
def test_not_allowed_from_stderr(err):
    c, _ = make((1, "", err))
    with pytest.raises(TailscaleError) as e:
        c.serve_on(8765)
    assert e.value.kind == "not_allowed"


def test_failed_and_unreadable():
    c, _ = make((1, "", "boom"))
    with pytest.raises(TailscaleError) as e:
        c.status()
    assert e.value.kind == "failed"
    for out in ("not json", "[1]", ""):
        c, _ = make((0, out, ""))
        with pytest.raises(TailscaleError) as e:
            c.status()
        assert e.value.kind == "unreadable"


def test_missing_binary():
    c, calls = make(binary=None)
    with pytest.raises(TailscaleError) as e:
        c.status()
    assert e.value.kind == "missing" and calls == []


def test_timeout_and_oserror():
    c, _ = make(subprocess.TimeoutExpired(["x"], 10))
    with pytest.raises(TailscaleError) as e:
        c.status()
    assert e.value.kind == "timeout"
    c, _ = make(OSError("gone"))
    with pytest.raises(TailscaleError) as e:
        c.status()
    assert e.value.kind == "missing"


def test_error_message_holds_no_output():
    c, _ = make((1, "leaky-output", "leaky-output"))
    with pytest.raises(TailscaleError) as e:
        c.status()
    assert "leaky-output" not in str(e.value)
    c, _ = make((0, "leaky-output", ""))
    with pytest.raises(TailscaleError) as e:
        c.status()
    assert "leaky-output" not in str(e.value)


def test_find_binary_uses_path(monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda n: "/x/tailscale")
    assert cli._search() == "/x/tailscale"


def test_default_binary_is_looked_up_at_call_time():
    # conftest's _tailscale_inert makes find_binary answer None
    with pytest.raises(TailscaleError) as e:
        TailscaleCli(run=lambda argv: (0, "{}", "")).status()
    assert e.value.kind == "missing"


def test_default_run_decodes_utf8_whatever_the_locale():
    payload = '{"Peer": "café ☃"}'.encode("utf-8") + b"\x81"  # 0x81 is undefined in cp1252
    code = f"import sys; sys.stdout.buffer.write({payload!r})"
    rc, out, err = cli.default_run([sys.executable, "-c", code])
    assert rc == 0 and "café ☃" in out


def test_unexpected_exception_is_failed_without_message():
    c, _ = make(ValueError("leaky-output"))
    with pytest.raises(TailscaleError) as e:
        c.serve_on(8765)
    assert e.value.kind == "failed" and "leaky-output" not in str(e.value)
