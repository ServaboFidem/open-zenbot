import json
from pathlib import Path

from src.tailscale import state

FX = Path(__file__).parent / "fixtures"


def fx(name):
    return json.loads((FX / name).read_text(encoding="utf-8"))


def check(st, want, address="", port=443):
    assert st.state == want
    assert st.sentence == state.SENTENCES[want].format(port=port)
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


def funnel_on(port, proxy="http://127.0.0.1:8765"):
    key = f"pc.tail1234.ts.net:{port}"
    return {"TCP": {str(port): {"HTTPS": True}}, "Web": {key: {"Handlers": {"/": {"Proxy": proxy}}}},
            "AllowFunnel": {key: True}}


def test_funnel_on_a_handler_not_ours():
    st = state.read(fx("status_running.json"), funnel_on(443, "http://localhost:8765"), 8765)
    check(st, "funnel")
    assert st.fix == "tailscale funnel --https=443 off"
    assert st.name == "pc.tail1234.ts.net"


def test_funnel_on_another_port():
    st = state.read(fx("status_running.json"), funnel_on(8443), 8765)
    check(st, "funnel")
    assert st.fix == "tailscale funnel --https=8443 off"


def test_funnel_names_the_lowest_port():
    serve = funnel_on(10000)
    serve["AllowFunnel"]["pc.tail1234.ts.net:8443"] = True
    serve["AllowFunnel"]["pc.tail1234.ts.net:9000"] = False
    serve["AllowFunnel"]["other.tail1234.ts.net:443"] = True
    assert state.read(fx("status_running.json"), serve, 8765).fix == "tailscale funnel --https=8443 off"


def test_funnel_false_or_another_name_is_not_funnel():
    serve = fx("serve_ours.json")
    serve["AllowFunnel"] = {"pc.tail1234.ts.net:443": False, "other.tail1234.ts.net:443": True}
    check(state.read(fx("status_running.json"), serve, 8765), "on", "https://pc.tail1234.ts.net/")


def test_ours_is_the_exact_handler():
    assert state.ours(fx("serve_ours.json"), "pc.tail1234.ts.net", 8765)
    assert state.ours(fx("serve_ours_funnel.json"), "pc.tail1234.ts.net", 8765)
    assert not state.ours(fx("serve_other.json"), "pc.tail1234.ts.net", 8765)
    assert not state.ours(funnel_on(443, "http://localhost:8765"), "pc.tail1234.ts.net", 8765)
    assert not state.ours(fx("serve_empty.json"), "pc.tail1234.ts.net", 8765)
    assert not state.ours({"Web": []}, "pc.tail1234.ts.net", 8765)


def test_funnel_in_a_foreground_session_is_funnel():
    serve = fx("serve_ours.json")
    serve["Foreground"] = {"session-1": {"TCP": {"8443": {"HTTPS": True}},
                                         "AllowFunnel": {"pc.tail1234.ts.net:8443": True}}}
    st = state.read(fx("status_running.json"), serve, 8765)
    check(st, "funnel")
    assert st.fix == "tailscale funnel --https=8443 off"
    serve["Foreground"] = {"session-1": {"AllowFunnel": {"other.tail1234.ts.net:443": True}}, "session-2": {}}
    check(state.read(fx("status_running.json"), serve, 8765), "on", "https://pc.tail1234.ts.net/")


def test_any_truthy_allow_funnel_is_funnel():
    for value in (1, "yes", {"x": 1}, [1]):
        serve = fx("serve_ours.json")
        serve["AllowFunnel"] = {"pc.tail1234.ts.net:443": value}
        check(state.read(fx("status_running.json"), serve, 8765), "funnel")
    for value in (0, "", None, False, {}):
        serve = fx("serve_ours.json")
        serve["AllowFunnel"] = {"pc.tail1234.ts.net:443": value}
        check(state.read(fx("status_running.json"), serve, 8765), "on", "https://pc.tail1234.ts.net/")


def test_a_serve_part_that_is_not_a_map_is_unknown():
    for key in ("Web", "TCP", "AllowFunnel", "Foreground"):
        for odd in ([], "", 0, False, "x", [1]):
            serve = fx("serve_ours.json")
            serve[key] = odd
            check(state.read(fx("status_running.json"), serve, 8765), "unknown")
    for odd in ([], "x", 0, None):
        serve = fx("serve_ours.json")
        serve["Foreground"] = {"session-1": odd}
        check(state.read(fx("status_running.json"), serve, 8765), "unknown")
    for key in ("Web", "TCP", "AllowFunnel"):
        serve = fx("serve_ours.json")
        serve["Foreground"] = {"session-1": {key: []}}
        check(state.read(fx("status_running.json"), serve, 8765), "unknown")


def test_services_is_not_read():
    serve = fx("serve_ours.json")
    serve["Services"] = ["anything", {"AllowFunnel": True}]
    check(state.read(fx("status_running.json"), serve, 8765), "on", "https://pc.tail1234.ts.net/")


ZEN = {"/": {"Proxy": "http://127.0.0.1:8765"}}


def test_a_foreground_443_handler_not_zenbots_is_taken():
    for session in ({"TCP": {"443": {"HTTPS": True}}},
                    {"Web": {"pc.tail1234.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:3000"}}}}},
                    {"TCP": {"443": {"HTTPS": True}},
                     "Web": {"pc.tail1234.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:9999"}}}}}):
        serve = fx("serve_empty.json")
        serve["Foreground"] = {"session-1": session}
        check(state.read(fx("status_running.json"), serve, 8765), "taken")


def test_a_foreground_handler_is_never_zenbots_own():
    serve = fx("serve_empty.json")
    serve["Foreground"] = {"session-1": {"TCP": {"443": {"HTTPS": True}},
                                         "Web": {"pc.tail1234.ts.net:443": {"Handlers": ZEN}}}}
    check(state.read(fx("status_running.json"), serve, 8765), "off")  # not on, and not taken either


def test_a_foreground_handler_on_another_port_or_name_is_not_taken():
    serve = fx("serve_empty.json")
    serve["Foreground"] = {"session-1": {"TCP": {"8443": {"HTTPS": True}},
                                         "Web": {"pc.tail1234.ts.net:8443": {"Handlers": ZEN},
                                                 "other.tail1234.ts.net:443": {"Handlers": ZEN}}}}
    check(state.read(fx("status_running.json"), serve, 8765), "off")


def test_zenbots_top_level_handler_stays_on_beside_a_foreground_one():
    serve = fx("serve_ours.json")
    serve["Foreground"] = {"session-1": {"TCP": {"443": {"HTTPS": True}}}}
    check(state.read(fx("status_running.json"), serve, 8765), "on", "https://pc.tail1234.ts.net/")


def test_funnel_still_wins_over_a_foreground_taken():
    serve = fx("serve_empty.json")
    serve["Foreground"] = {"session-1": {"TCP": {"443": {"HTTPS": True}},
                                         "AllowFunnel": {"pc.tail1234.ts.net:443": True}}}
    check(state.read(fx("status_running.json"), serve, 8765), "funnel")


# ZenBot on its own port (8443 by default): beside another server's handler on 443


def test_shared_443_is_someone_else_and_8443_is_zenbot():
    st = state.read(fx("status_running.json"), fx("serve_shared.json"), 8765, https_port=8443)
    check(st, "on", "https://pc.tail1234.ts.net:8443/", port=8443)


def test_on_8443_alone():
    st = state.read(fx("status_running.json"), fx("serve_ours_8443.json"), 8765, https_port=8443)
    check(st, "on", "https://pc.tail1234.ts.net:8443/", port=8443)
    assert state.ours(fx("serve_ours_8443.json"), "pc.tail1234.ts.net", 8765, https_port=8443)
    assert not state.ours(fx("serve_ours_8443.json"), "pc.tail1234.ts.net", 8765)


def test_443_taken_by_another_server_names_the_port():
    st = state.read(fx("status_running.json"), fx("serve_shared.json"), 8765, https_port=443)
    check(st, "taken", port=443)
    assert st.sentence == ("Tailscale already serves something on port 443 of this computer. "
                           "Pick another port for ZenBot, or remove it.")


def test_8443_taken_by_another_server():
    st = state.read(fx("status_running.json"), fx("serve_other_8443.json"), 8765, https_port=8443)
    check(st, "taken", port=8443)
    assert "port 8443" in st.sentence


def test_someone_on_443_is_no_concern_on_8443():
    check(state.read(fx("status_running.json"), fx("serve_other.json"), 8765, https_port=8443), "off")


def test_a_foreground_handler_on_our_port_is_taken():
    serve = fx("serve_empty.json")
    serve["Foreground"] = {"s": {"TCP": {"8443": {"HTTPS": True}}}}
    check(state.read(fx("status_running.json"), serve, 8765, https_port=8443), "taken", port=8443)


def test_zenbot_on_443_is_off_when_the_port_is_8443():
    check(state.read(fx("status_running.json"), fx("serve_ours.json"), 8765, https_port=8443), "off")


def test_zen_ports_finds_zenbots_exact_handler_on_any_port():
    assert state.zen_ports(fx("serve_ours.json"), 8765) == frozenset({443})
    assert state.zen_ports(fx("serve_shared.json"), 8765) == frozenset({8443})
    assert state.zen_ports(fx("serve_other.json"), 8765) == frozenset()
    assert state.zen_ports(fx("serve_ours.json"), 9000) == frozenset()  # another harness's handler is not ours
    assert state.zen_ports({"Web": {"pc.tail1234.ts.net:abc": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8765"}}}}},
                           8765) == frozenset()
    assert state.zen_ports({"Web": []}, 8765) == frozenset() and state.zen_ports(None, 8765) == frozenset()
