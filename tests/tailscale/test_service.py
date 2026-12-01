"""TailscaleService with a stand-in CLI. No program runs."""

import asyncio

import httpx
import pytest

from src.harness.api import Harness, create_app
from src.harness.config import HarnessConfig
from src.memory.ledger import Ledger
from src.skills.catalog import Catalog
from src.tailscale.service import PortBusy, PortNotSaved, ServeRefused, TailscaleService
from src.tailscale.settings import ServePort
from tests.conftest import ScriptedProvider
from tests.tailscale.fake import FakeCli

NAME = "pc.tail1234.ts.net"


def service(vault, cli, **kw):
    return TailscaleService(cli, 8765, Ledger(vault), **kw)


def serve_entries(svc):
    return [e.data for e in svc.ledger.iter() if e.kind == "tailscale" and e.data.get("event") == "serve"]


async def test_starts_missing_then_refresh_learns_the_name(vault):
    svc = service(vault, FakeCli())
    assert svc.state.state == "missing"
    assert svc.allowed_names() == frozenset()
    st = await svc.refresh()
    assert st.state == "off" and st.name == NAME
    assert svc.state is st
    assert svc.allowed_names() == frozenset()  # admitted only while on


async def test_refresh_learns_the_name(vault):
    svc = service(vault, FakeCli(serve="serve_ours.json"))
    st = await svc.refresh()
    assert (st.state, st.address) == ("on", f"https://{NAME}/")
    assert NAME in svc.allowed_names()


async def test_a_cli_error_gives_its_state(vault):
    from src.tailscale.cli import TailscaleError

    svc = service(vault, FakeCli(fail=TailscaleError("missing")))
    assert (await svc.refresh()).state == "missing"
    svc.cli.fail = TailscaleError("timeout")
    assert (await svc.refresh()).state == "unknown"


async def test_set_serve_on_runs_serve_on_only_from_off(vault):
    cli = FakeCli()
    svc = service(vault, cli)
    await svc.refresh()
    st = await svc.set_serve(True)
    assert st.state == "on" and ("serve_on", 8765, 443) in cli.calls
    assert serve_entries(svc)[-1] == {"event": "serve", "on": True, "ok": True, "error": ""}
    cli.calls.clear()
    with pytest.raises(ServeRefused) as e:  # already on: no second serve_on
        await svc.set_serve(True)
    assert e.value.state.state == "on"
    assert not [c for c in cli.calls if isinstance(c, tuple)]
    cli.serve_fx = "serve_other.json"  # someone else's serve on 443
    with pytest.raises(ServeRefused):
        await svc.set_serve(True)
    assert not [c for c in cli.calls if isinstance(c, tuple)]


async def test_set_serve_off_never_touches_taken(vault):
    cli = FakeCli(serve="serve_other.json")
    svc = service(vault, cli)
    await svc.refresh()
    assert svc.state.state == "taken"
    with pytest.raises(ServeRefused) as e:
        await svc.set_serve(False)
    assert e.value.state.state == "taken"
    assert ("serve_off", 443) not in cli.calls
    assert serve_entries(svc)[-1]["ok"] is False


async def test_set_serve_off_from_on_and_funnel(vault):
    cli = FakeCli(serve="serve_ours.json")
    svc = service(vault, cli)
    await svc.refresh()
    assert (await svc.set_serve(False)).state == "off"
    cli.serve_fx = "serve_ours_funnel.json"
    await svc.refresh()
    assert (await svc.set_serve(False)).state == "off"
    assert cli.calls.count(("serve_off", 443)) == 2


async def test_a_failed_serve_gives_its_kind(vault):
    cli = FakeCli()
    svc = service(vault, cli)
    await svc.refresh()
    cli.serve_error = "not_allowed"
    st = await svc.set_serve(True)
    assert st.state == "not_allowed" and svc.state is st
    assert serve_entries(svc)[-1] == {"event": "serve", "on": True, "ok": False, "error": "not_allowed"}


async def test_on_change_sees_each_new_state(vault):
    seen = []
    cli = FakeCli()
    svc = service(vault, cli, on_change=lambda s: seen.append(s.state))
    await svc.refresh()
    await svc.refresh()  # the same: not called again
    await svc.set_serve(True)
    assert seen == ["off", "on"]


@pytest.fixture
async def harness(vault, tmp_path):
    c = HarnessConfig(vault_root=vault, skills_dir=tmp_path, shell_cwd=tmp_path)
    c.validate()
    h = Harness(config=c, provider=ScriptedProvider(), ledger=Ledger(c.vault_root), catalog=Catalog())
    yield h
    await h.discover.close()
    await h.mail.close()
    await h.telnyx.close()


async def test_funnel_drops_the_name_and_blocks_pairing(harness):
    harness.tailscale.cli = FakeCli(serve="serve_ours_8443.json")
    await harness.tailscale.refresh()
    assert f"{NAME}:8443" in harness.tailscale.allowed_names()
    assert harness.tailscale_address() == f"https://{NAME}:8443/"
    harness.tailscale.cli.serve_fx = "serve_ours_funnel.json"
    await harness.tailscale.refresh()
    assert harness.tailscale.state.state == "funnel"
    assert harness.tailscale.allowed_names() == frozenset()
    assert harness.tailscale_address() is None
    app = create_app(harness)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        assert (await c.post("/phones/pairing", json={})).status_code == 409
        r = await c.get("/tailscale/status", headers={"host": f"{NAME}:8443"})
        assert r.status_code == 400


async def test_the_name_reaches_the_app_through_the_host_check(harness):
    harness.tailscale.cli = FakeCli(serve="serve_ours_8443.json")
    await harness.tailscale.refresh()
    app = create_app(harness)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://{NAME}:8443") as c:
        assert (await c.get("/tailscale/status")).status_code == 200
        assert (await c.post("/phones/pairing", json={})).status_code == 200
    for host in (NAME, f"{NAME}:443"):  # another server's port on the same name never reaches ZenBot
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://{host}") as c:
            assert (await c.get("/tailscale/status")).status_code == 400


async def test_the_harness_serves_on_the_saved_port(vault, tmp_path):
    from src.vault_settings import settings_dir
    settings_dir(vault).mkdir(parents=True, exist_ok=True)
    (settings_dir(vault) / "tailscale.json").write_text('{"https_port": 9443}', encoding="utf-8")
    c = HarnessConfig(vault_root=vault, skills_dir=tmp_path, shell_cwd=tmp_path)
    c.validate()
    h = Harness(config=c, provider=ScriptedProvider(), ledger=Ledger(c.vault_root), catalog=Catalog())
    try:
        assert h.tailscale.https_port == 9443
    finally:
        await h.discover.close()
        await h.mail.close()
        await h.telnyx.close()


async def test_the_harness_default_port_is_8443(harness):
    assert harness.tailscale.https_port == 8443


async def test_loop_outlives_errors(vault):
    cli = FakeCli(fail=RuntimeError("boom"))
    svc = service(vault, cli, interval_s=0.01)
    stop = asyncio.Event()
    task = asyncio.create_task(svc.run(stop))
    for _ in range(200):
        await asyncio.sleep(0.01)
        if svc.state.state == "off":
            break
    assert svc.state.state == "off"
    stop.set()
    await asyncio.wait_for(task, 1)


async def test_loop_ends_promptly_on_stop(vault):
    svc = service(vault, FakeCli(), interval_s=3600)
    stop = asyncio.Event()
    task = asyncio.create_task(svc.run(stop))
    await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, 1)


async def test_leaving_on_voids_the_code(harness):
    harness.tailscale.cli = FakeCli(serve="serve_ours_8443.json")  # the harness serves on 8443 by default
    await harness.tailscale.refresh()
    harness.pairing.make()
    assert harness.pairing.status()["live"]
    harness.tailscale.cli.serve_fx = "serve_empty.json"
    await harness.tailscale.refresh()
    assert not harness.pairing.status()["live"]


async def test_a_failed_read_after_funnel_keeps_the_name_out(vault):
    from src.tailscale.cli import TailscaleError

    cli = FakeCli(serve="serve_ours.json")
    svc = service(vault, cli)
    await svc.refresh()
    assert NAME in svc.allowed_names()
    cli.serve_fx = "serve_ours_funnel.json"
    await svc.refresh()
    assert NAME not in svc.allowed_names()
    for kind in ("timeout", "not_allowed", "missing", "failed"):
        cli.fail = TailscaleError(kind)
        await svc.refresh()
        assert svc.state.name == "" and NAME not in svc.allowed_names()
    cli.status_fx = "status_stopped.json"
    await svc.refresh()
    assert svc.state.state == "stopped" and NAME not in svc.allowed_names()
    cli.status_fx, cli.serve_fx = "status_running.json", "serve_ours.json"
    await svc.refresh()  # a read naming it again, not under funnel, brings it back
    assert NAME in svc.allowed_names()


async def test_a_failed_serve_off_from_funnel_keeps_the_name_out(vault):
    cli = FakeCli(serve="serve_ours.json")
    svc = service(vault, cli)
    await svc.refresh()  # learned while on
    cli.serve_fx = "serve_ours_funnel.json"
    await svc.refresh()
    cli.serve_error = "failed"
    st = await svc.set_serve(False)
    assert st.state == "unknown" and ("serve_off", 443) in cli.calls
    assert NAME not in svc.allowed_names()


def _funnel_not_ours():
    key = f"{NAME}:443"
    return {"TCP": {"443": {"HTTPS": True}}, "Web": {key: {"Handlers": {"/": {"Proxy": "http://localhost:8765"}}}},
            "AllowFunnel": {key: True}}


async def test_set_serve_off_from_funnel_needs_our_handler(vault):
    cli = FakeCli()
    cli.serve_status = lambda: (cli.calls.append("serve_status"), _funnel_not_ours())[1]
    svc = service(vault, cli)
    await svc.refresh()
    assert svc.state.state == "funnel"
    with pytest.raises(ServeRefused) as e:
        await svc.set_serve(False)
    assert e.value.state.state == "funnel"
    assert ("serve_off", 443) not in cli.calls
    assert serve_entries(svc)[-1]["ok"] is False


async def test_the_name_is_admitted_only_while_on(vault):
    from src.tailscale.cli import TailscaleError

    cli = FakeCli(serve="serve_ours.json")
    svc = service(vault, cli)
    for good_off in [("status_running.json", "serve_empty.json"),  # off
                     ("status_running.json", "serve_other.json"),  # taken
                     ("status_no_certs.json", "serve_ours.json"),  # no_https
                     ("status_stopped.json", "serve_ours.json"),  # stopped
                     ("status_running.json", "serve_ours_funnel.json")]:  # funnel
        cli.status_fx, cli.serve_fx = "status_running.json", "serve_ours.json"
        assert (await svc.refresh()).state == "on" and svc.allowed_names() == frozenset({NAME, f"{NAME}:443"})
        cli.fail = TailscaleError("timeout")  # a failed read after on keeps it
        assert (await svc.refresh()).state == "unknown" and svc.allowed_names() == frozenset({NAME, f"{NAME}:443"})
        for kind in ("not_allowed", "missing", "failed"):
            cli.fail = TailscaleError(kind)
            await svc.refresh()
            assert svc.allowed_names() == frozenset({NAME, f"{NAME}:443"})
        cli.status_fx, cli.serve_fx = good_off
        st = await svc.refresh()
        assert st.state != "on" and svc.allowed_names() == frozenset(), st.state
        cli.fail = TailscaleError("timeout")  # and a failed read after it keeps it out
        await svc.refresh()
        assert svc.allowed_names() == frozenset()


# The serve port (`ServePort`, 8443 by default in the harness)


def port_svc(vault, cli, port=8443, path=None):
    return service(vault, cli, https=ServePort(path, port))


def port_entries(svc):
    return [e.data for e in svc.ledger.iter() if e.kind == "tailscale" and e.data.get("event") == "port"]


async def test_serve_on_uses_the_saved_port(vault):
    cli = FakeCli()
    svc = port_svc(vault, cli)
    st = await svc.set_serve(True)
    assert ("serve_on", 8765, 8443) in cli.calls
    assert (st.state, st.address) == ("on", f"https://{NAME}:8443/")
    await svc.set_serve(False)
    assert ("serve_off", 8443) in cli.calls


async def test_beside_another_server_on_443(vault):
    svc = port_svc(vault, FakeCli(serve="serve_shared.json"))
    assert (await svc.refresh()).state == "on"


async def test_allowed_names_carry_the_port(vault):
    svc = port_svc(vault, FakeCli(serve="serve_ours_8443.json"))
    await svc.refresh()
    assert svc.allowed_names() == frozenset({f"{NAME}:8443"})
    svc443 = port_svc(vault, FakeCli(serve="serve_ours.json"), port=443)
    await svc443.refresh()
    assert svc443.allowed_names() == frozenset({NAME, f"{NAME}:443"})


async def test_set_port_refused_while_on(vault):
    cli = FakeCli(serve="serve_ours_8443.json")
    svc = port_svc(vault, cli)
    with pytest.raises(PortBusy) as e:
        await svc.set_port(9443)
    assert e.value.state.state == "on"
    assert e.value.sentence == "Turn off Reach ZenBot from your phone first."
    assert svc.https_port == 8443
    assert not any(isinstance(c, tuple) and c[0] == "serve_off" for c in cli.calls)
    assert port_entries(svc) == []


async def test_set_port_refused_in_funnel_on_our_handler(vault):
    svc = port_svc(vault, FakeCli(serve="serve_ours_funnel.json"), port=443)  # ZenBot's 443 handler, Funnel on
    with pytest.raises(PortBusy):
        await svc.set_port(8443)
    assert svc.https_port == 443


async def test_set_port_while_off_saves_and_reads(vault, tmp_path):
    path = tmp_path / "tailscale.json"
    svc = port_svc(vault, FakeCli(), path=path)
    st = await svc.set_port(9443)
    assert svc.https_port == 9443 and st.state == "off"
    assert ServePort(path).get() == 9443
    assert port_entries(svc) == [{"event": "port", "port": 9443}]


async def test_set_port_to_a_taken_port_shows_taken(vault):
    svc = port_svc(vault, FakeCli(serve="serve_other.json"))  # someone else on 443
    assert (await svc.refresh()).state == "off"
    st = await svc.set_port(443)
    assert st.state == "taken" and "port 443" in st.sentence
    assert svc.state is st


async def test_set_port_to_the_same_port_writes_nothing(vault, tmp_path):
    path = tmp_path / "tailscale.json"
    svc = port_svc(vault, FakeCli(), path=path)
    assert (await svc.set_port(8443)).state == "off"
    assert not path.exists() and port_entries(svc) == []


async def test_set_port_refuses_a_bad_port(vault):
    svc = port_svc(vault, FakeCli())
    for bad in (0, 65536, "9443", True):
        with pytest.raises(ValueError):
            await svc.set_port(bad)
    assert svc.https_port == 8443


async def test_set_port_save_failure(vault, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file", encoding="utf-8")
    svc = port_svc(vault, FakeCli(), path=blocker / "tailscale.json")
    with pytest.raises(PortNotSaved):
        await svc.set_port(9443)
    assert svc.https_port == 8443 and port_entries(svc) == []


# Never leave ZenBot's handler behind: adopt a lone handler on another port; refuse a port change Tailscale cannot vouch for


async def test_set_port_refused_after_a_failed_read(vault):
    from src.tailscale.cli import TailscaleError
    cli = FakeCli(serve="serve_ours_8443.json")
    svc = port_svc(vault, cli)
    assert (await svc.refresh()).state == "on"
    cli.fail = TailscaleError("timeout")
    with pytest.raises(PortBusy) as e:
        await svc.set_port(9443)
    assert e.value.sentence == "ZenBot could not read Tailscale just now. Try again."
    assert svc.https_port == 8443 and port_entries(svc) == []


async def test_set_port_refused_while_stopped_with_our_handler(vault):
    svc = port_svc(vault, FakeCli(status="status_stopped.json", serve="serve_ours_8443.json"))
    with pytest.raises(PortBusy):
        await svc.set_port(9443)
    assert svc.https_port == 8443


async def test_set_port_allowed_when_tailscale_is_not_installed(vault):
    from src.tailscale.cli import TailscaleError
    cli = FakeCli()
    svc = port_svc(vault, cli)
    cli.fail = TailscaleError("missing")
    await svc.set_port(9443)
    assert svc.https_port == 9443


async def test_a_lone_handler_on_another_port_is_adopted(vault, tmp_path):
    path = tmp_path / "tailscale.json"  # no file: the upgrade from a ZenBot that served on 443
    svc = port_svc(vault, FakeCli(serve="serve_ours.json"), path=path)
    st = await svc.refresh()
    assert (st.state, st.address) == ("on", f"https://{NAME}/")
    assert svc.https_port == 443 and ServePort(path).get() == 443
    assert port_entries(svc) == [{"event": "port", "port": 443, "adopted": True}]
    assert svc.allowed_names() == frozenset({NAME, f"{NAME}:443"})


async def test_a_port_moved_behind_a_failed_read_is_taken_back(vault):
    cli = FakeCli(serve="serve_ours_8443.json")
    svc = port_svc(vault, cli, port=9443)  # the saved port moved, ZenBot's handler still on 8443
    st = await svc.refresh()
    assert st.state == "on" and svc.https_port == 8443


async def test_two_handlers_on_other_ports_are_not_adopted(vault):
    serve = {"Web": {f"{NAME}:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8765"}}},
                     f"{NAME}:9443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8765"}}}}}
    cli = FakeCli()
    cli.serve_status = lambda: serve
    svc = port_svc(vault, cli)
    assert (await svc.refresh()).state == "off" and svc.https_port == 8443
    with pytest.raises(PortBusy):
        await svc.set_port(10000)


async def test_adoption_that_cannot_be_saved_changes_nothing(vault, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file", encoding="utf-8")
    svc = port_svc(vault, FakeCli(serve="serve_ours.json"), path=blocker / "tailscale.json")
    st = await svc.refresh()
    assert st.state == "off" and svc.https_port == 8443 and port_entries(svc) == []


# PR 69 review (CodeRabbit)


async def test_funnel_on_the_saved_port_is_not_adopted_again_every_read(vault, tmp_path):
    path = tmp_path / "tailscale.json"
    svc = port_svc(vault, FakeCli(serve="serve_ours_funnel.json"), port=443, path=path)
    assert (await svc.refresh()).state == "funnel"
    await svc.refresh()
    assert port_entries(svc) == [] and not path.exists()


async def test_serve_on_refused_while_our_handler_sits_on_another_port(vault, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file", encoding="utf-8")
    cli = FakeCli(serve="serve_ours.json")  # ZenBot on 443; adopting it cannot be saved, so the read says off on 8443
    svc = port_svc(vault, cli, path=blocker / "tailscale.json")
    with pytest.raises(ServeRefused):
        await svc.set_serve(True)
    assert not any(c[0] == "serve_on" for c in cli.calls)


async def test_set_port_refused_when_the_answer_is_not_understood(vault):
    cli = FakeCli()
    cli.serve_status = lambda: {"Web": []}
    svc = port_svc(vault, cli)
    with pytest.raises(PortBusy) as e:
        await svc.set_port(9443)
    assert e.value.sentence == "ZenBot could not read Tailscale just now. Try again."
    assert svc.https_port == 8443 and port_entries(svc) == []
