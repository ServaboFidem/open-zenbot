import json
from pathlib import Path

from src.tailscale import state

FX = Path(__file__).parent / "fixtures"


def fx(name):
    return json.loads((FX / name).read_text(encoding="utf-8"))


def check(st, want, address=""):
    assert st.state == want
    assert st.sentence == state.SENTENCES[want]
    assert st.address == address


def test_state_missing():
    st = state.read(None, None, 8765, error="missing")
    check(st, "missing")
    assert st.fix == "https://tailscale.com/download"
    assert st.name == ""


def test_state_not_allowed():
    check(state.read(None, None, 8765, error="not_allowed"), "not_allowed")
    assert state.read(None, None, 8765, error="not_allowed", platform="linux").fix == "sudo tailscale set --operator=$USER"
    assert state.read(None, None, 8765, error="not_allowed", platform="win32").fix == ""


def test_state_unknown():
    check(state.read(None, None, 8765, error="timeout"), "unknown")
    check(state.read({"BackendState": 3}, {}, 8765), "unknown")
    check(state.read(fx("status_running.json"), [], 8765), "unknown")
    check(state.read(None, None, 8765), "unknown")


def test_state_stopped():
    check(state.read(fx("status_stopped.json"), fx("serve_empty.json"), 8765), "stopped")


def test_state_no_https():
    st = state.read(fx("status_no_certs.json"), fx("serve_empty.json"), 8765)
    check(st, "no_https")
    assert st.fix == "https://login.tailscale.com/admin/dns"
    s = fx("status_running.json")
    s["CurrentTailnet"]["MagicDNSEnabled"] = False
    check(state.read(s, fx("serve_empty.json"), 8765), "no_https")


def test_state_funnel():
    st = state.read(fx("status_running.json"), fx("serve_ours_funnel.json"), 8765)
    check(st, "funnel")
    assert st.fix == "tailscale funnel --https=443 off"


def test_state_on():
    st = state.read(fx("status_running.json"), fx("serve_ours.json"), 8765)
    check(st, "on", "https://pc.tail1234.ts.net/")
    assert st.name == "pc.tail1234.ts.net"


def test_state_taken():
    st = state.read(fx("status_running.json"), fx("serve_other.json"), 8765)
    check(st, "taken")
    assert st.name == "pc.tail1234.ts.net"


def test_other_port_is_taken():
    check(state.read(fx("status_running.json"), fx("serve_ours.json"), 9000), "taken")


def test_state_off():
    st = state.read(fx("status_running.json"), fx("serve_empty.json"), 8765)
    check(st, "off")
    assert st.name == "pc.tail1234.ts.net"


def test_name_must_be_a_ts_net_name():
    s = fx("status_running.json")
    s["Self"]["DNSName"] = "evil.com."
    check(state.read(s, fx("serve_empty.json"), 8765), "unknown")
