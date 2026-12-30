import socket
import threading
import time

import httpx
import pytest

from src.sonos import clip_server
from src.sonos.clip_server import ClipServer, local_ip_toward

WAV = bytes(range(256)) * 4


@pytest.fixture(scope="module")
def loopback_http():
    with httpx.Client(trust_env=False) as client:
        yield client


def test_serves_the_clip_to_the_allowed_address(loopback_http):
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        r = loopback_http.get(s.url)
        assert r.status_code == 200
        assert r.content == WAV
        assert r.headers["content-type"] == "audio/wav"
        assert r.headers["content-length"] == str(len(WAV))
        assert r.headers["cache-control"] == "no-store"
        assert s.hits == 1


def test_head_has_no_body(loopback_http):
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        r = loopback_http.head(s.url)
        assert r.status_code == 200
        assert r.headers["content-length"] == str(len(WAV))
        assert r.content == b""
        assert s.hits == 0  # a HEAD is not a fetch of the audio


def test_refuses_other_addresses_before_reading_them(loopback_http):
    # closed in the accept loop, so no handler thread waits on a request line that never comes
    with ClipServer(WAV, allowed="127.0.0.2", bind="127.0.0.1", life_s=30) as s:
        with pytest.raises(httpx.TransportError):
            loopback_http.get(s.url)
        assert s.hits == 0


def test_a_stalled_connection_is_closed_after_the_timeout(monkeypatch, loopback_http):
    monkeypatch.setattr(clip_server, "REQUEST_TIMEOUT_S", 0.3)
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        host, port = s.url.split("/")[2].split(":")
        with socket.create_connection((host, int(port)), timeout=5) as c:
            c.sendall(b"GET /")  # never finishes the request line
            assert c.recv(1024) == b""  # the server gave up and closed it
        assert loopback_http.get(s.url).status_code == 200


def test_connections_at_once_are_bounded(monkeypatch, loopback_http):
    monkeypatch.setattr(clip_server, "MAX_CONNECTIONS", 2)
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        host, port = s.url.split("/")[2].split(":")
        held = [socket.create_connection((host, int(port)), timeout=5) for _ in range(2)]
        try:
            time.sleep(0.2)
            with pytest.raises(httpx.TransportError):
                loopback_http.get(s.url)
        finally:
            for c in held:
                c.close()
        time.sleep(0.2)
        assert loopback_http.get(s.url).status_code == 200


def test_unknown_path_is_404(loopback_http):
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        base = s.url.rsplit("/", 1)[0]
        assert loopback_http.get(base + "/nope.wav").status_code == 404


def test_range_request_gets_206(loopback_http):
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        r = loopback_http.get(s.url, headers={"Range": "bytes=4-9"})
        assert r.status_code == 206
        assert r.content == WAV[4:10]
        assert r.headers["content-range"] == f"bytes 4-9/{len(WAV)}"
        r = loopback_http.get(s.url, headers={"Range": "bytes=1000-"})
        assert r.status_code == 206
        assert r.content == WAV[1000:]


def test_bad_range_gets_the_whole_file(loopback_http):
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        for rng in ("bytes=abc", "bytes=0-1,3-4", "bytes=9-4", "items=1-2", "bytes=" + "9" * 5000 + "-"):
            r = loopback_http.get(s.url, headers={"Range": rng})
            assert r.status_code == 200 and r.content == WAV, rng[:60]


def test_post_is_refused(loopback_http):
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        assert loopback_http.post(s.url, content=b"x").status_code == 501


def test_stops_after_its_life(loopback_http):
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=0.2) as s:
        time.sleep(0.5)
        with pytest.raises(httpx.TransportError):
            loopback_http.get(s.url)


def test_local_ip_toward_loopback():
    assert local_ip_toward("127.0.0.1") == "127.0.0.1"


def test_handler_error_writes_nothing_to_stderr(capfd, monkeypatch, loopback_http):
    handled = threading.Event()
    original = clip_server._QuietServer.handle_error

    def boom(self):
        raise RuntimeError("boom")

    def handle_error(self, request, address):
        original(self, request, address)
        handled.set()

    monkeypatch.setattr(ClipServer, "_count", boom)
    monkeypatch.setattr(clip_server._QuietServer, "handle_error", handle_error)
    with ClipServer(WAV, allowed="127.0.0.1", bind="127.0.0.1", life_s=30) as s:
        assert loopback_http.get(s.url).content == WAV
        assert handled.wait(5)
    out, err = capfd.readouterr()
    assert err == "" and out == ""
