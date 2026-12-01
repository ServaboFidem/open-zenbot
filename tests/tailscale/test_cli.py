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
    c.serve_on(8765, 8443)
    c.serve_off(8443)
    c.serve_on(8765, 443)
    c.serve_off(443)
    assert calls == [
        ["/bin/ts", "status", "--json"],
        ["/bin/ts", "serve", "status", "--json"],
        ["/bin/ts", "serve", "--bg", "--https=8443", "http://127.0.0.1:8765"],
        ["/bin/ts", "serve", "--https=8443", "off"],
        ["/bin/ts", "serve", "--bg", "--https=443", "http://127.0.0.1:8765"],
        ["/bin/ts", "serve", "--https=443", "off"],
    ]


@pytest.mark.parametrize("err", ["Access denied", "permission denied", "use --operator", "must be Administrator"])
def test_not_allowed_from_stderr(err):
    c, _ = make((1, "", err))
    with pytest.raises(TailscaleError) as e:
        c.serve_on(8765, 8443)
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


def _exe(folder):
    folder.mkdir(parents=True, exist_ok=True)
    exe = folder / ("tailscale.exe" if cli.sys.platform == "win32" else "tailscale")
    exe.write_text("")
    exe.chmod(0o755)
    return exe


def test_find_binary_uses_path(monkeypatch, tmp_path):
    exe = _exe(tmp_path / "bin")
    monkeypatch.setenv("PATH", cli.os.pathsep.join(["", "relative", str(tmp_path / "empty"), str(tmp_path / "bin")]))
    assert cli._search() == str(exe)


def test_find_binary_never_takes_the_working_folder(monkeypatch, tmp_path):
    # shutil.which puts the working folder first on Windows even when given a path; a bot may have written one there
    work = tmp_path / "work"
    _exe(work)
    monkeypatch.chdir(work)
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)  # the shell this runs in may set it
    monkeypatch.setenv("PATH", cli.os.pathsep.join([".", "", str(tmp_path / "empty")]))
    monkeypatch.setattr(cli, "candidates", lambda: [])
    assert cli._search() is None
    monkeypatch.delenv("PATH")
    assert cli._search() is None


def test_find_binary_skips_an_absolute_path_entry_that_is_the_working_folder(monkeypatch, tmp_path):
    work = tmp_path / "work"
    _exe(work)
    exe = _exe(tmp_path / "bin")
    monkeypatch.chdir(work)
    monkeypatch.setattr(cli, "candidates", lambda: [])
    monkeypatch.setenv("PATH", cli.os.pathsep.join([str(work), str(tmp_path / "bin")]))
    assert cli._search() == str(exe)
    # spelled another way (a trailing separator, a .. step) it is still the working folder
    monkeypatch.setenv("PATH", cli.os.pathsep.join([str(work) + cli.os.sep, str(work / ".." / "work")]))
    assert cli._search() is None


def test_find_binary_falls_back_to_the_install_places(monkeypatch, tmp_path):
    exe = tmp_path / "tailscale"
    exe.write_text("")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setattr(cli, "candidates", lambda: [tmp_path / "nope", exe])
    assert cli._search() == str(exe)


def test_the_install_places(monkeypatch):
    monkeypatch.setattr(cli.sys, "platform", "win32")
    monkeypatch.setenv("ProgramW6432", r"C:\Program Files")
    monkeypatch.setenv("ProgramFiles", r"C:\Program Files")
    assert [str(p) for p in cli.candidates()] == [str(cli.Path(r"C:\Program Files") / "Tailscale" / "tailscale.exe")]
    monkeypatch.setattr(cli.sys, "platform", "linux")
    assert "/usr/bin/tailscale" in [p.as_posix() for p in cli.candidates()]


def test_tailscale_is_no_program_setting():
    from src.harness import tool_paths

    assert "tailscale" not in tool_paths.PROGRAMS
    assert not hasattr(tool_paths, "TAILSCALE")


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
        c.serve_on(8765, 8443)
    assert e.value.kind == "failed" and "leaky-output" not in str(e.value)
