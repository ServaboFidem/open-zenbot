import json

import pytest

from src.tailscale.settings import DEFAULT_PORT, ServePort, check_port


def test_default_is_8443_when_absent(tmp_path):
    assert DEFAULT_PORT == 8443
    assert ServePort(tmp_path / "tailscale.json").get() == 8443


def test_set_writes_and_reads_back(tmp_path):
    p = tmp_path / "tailscale.json"
    ServePort(p).set(9443)
    assert ServePort(p).get() == 9443
    assert json.loads(p.read_text(encoding="utf-8")) == {"https_port": 9443}


@pytest.mark.parametrize("raw", [b"{", b"[]", b'{"https_port": "8443"}', b'{"https_port": 0}',
                                 b'{"https_port": 70000}', b'{"https_port": true}', b'{}'])
def test_damaged_file_reads_default(tmp_path, raw):
    p = tmp_path / "tailscale.json"
    p.write_bytes(raw)
    assert ServePort(p).get() == 8443


@pytest.mark.parametrize("bad", [0, 65536, -1, 1.5, True, "443", None])
def test_check_port_refuses(bad):
    with pytest.raises(ValueError):
        check_port(bad)


def test_check_port_takes_the_range():
    assert check_port(1) == 1
    assert check_port(65535) == 65535


def test_memory_only(tmp_path):
    s = ServePort(None)
    s.set(10000)
    assert s.get() == 10000
    assert list(tmp_path.iterdir()) == []


def test_memory_only_default_can_be_given():
    assert ServePort(None, 443).get() == 443


def test_set_refuses_a_bad_port(tmp_path):
    s = ServePort(tmp_path / "tailscale.json")
    with pytest.raises(ValueError):
        s.set(0)
    assert s.get() == 8443
    assert not (tmp_path / "tailscale.json").exists()


def test_failed_write_keeps_old_value(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")
    s = ServePort(blocker / "tailscale.json")
    with pytest.raises(OSError):
        s.set(9443)
    assert s.get() == 8443
