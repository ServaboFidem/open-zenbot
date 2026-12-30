"""Offline tests for UniFi settings, validation, and secret precedence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.unifi.settings import (
    KEYS_FILE,
    SETTINGS_FILE,
    UniFiKeys,
    UniFiSettings,
    check_cooldown,
    check_host,
    check_key,
    check_port,
    check_site,
    check_speakers,
    check_tls_server_name,
    check_volume,
    clean_text,
)
from src.vault_settings import settings_dir


def test_key_validation_and_precedence(vault: Path):
    assert check_key("  abc123456789  ") == "abc123456789"
    for bad in ("", "   ", "has space", "line\nbreak", "x" * 201, 123, "nonascii-\u00e9"):
        with pytest.raises(ValueError):
            check_key(bad)

    keys = UniFiKeys.load(vault)
    assert keys.effective({"UNIFI_API_KEY": "env-key-123456"}) == ("env-key-123456", ".env")
    pub_env = keys.public({"UNIFI_API_KEY": "env-key-123456"})
    assert pub_env == {"key_set": True, "key_source": ".env", "key_hint": "3456"}
    assert "env-key-123456" not in json.dumps(pub_env)

    saved = UniFiKeys(api_key="saved-key-987654")
    saved.save(vault)
    assert (settings_dir(vault) / KEYS_FILE).is_file()
    assert "saved-key-987654" not in repr(saved)
    reloaded = UniFiKeys.load(vault)
    assert reloaded.effective({"UNIFI_API_KEY": "env-key-123456"}) == ("saved-key-987654", "saved")
    assert reloaded.public({"UNIFI_API_KEY": "env-key-123456"}) == {
        "key_set": True,
        "key_source": "saved",
        "key_hint": "7654",
    }


def test_host_port_site_tls_and_alert_validation():
    assert check_host("") == ""
    assert check_host("192.168.1.1") == "192.168.1.1"
    assert check_host("udm-pro.local") == "udm-pro.local"
    assert check_host("[fe80::1]") == "[fe80::1]"
    assert check_host("::1") == "::1"
    for bad in ("https://192.168.1.1", "192.168.1.1/proxy", "user@192.168.1.1", "bad host", "192.168.1.1:443", "-bad"):
        with pytest.raises(ValueError):
            check_host(bad)

    assert check_port(443) == 443
    for bad in (0, 65536, True, "443"):
        with pytest.raises(ValueError):
            check_port(bad)

    assert check_site("default") == "default"
    assert check_site("site-1.home") == "site-1.home"
    with pytest.raises(ValueError):
        check_site("bad/site")

    assert check_cooldown(5) == 5 and check_cooldown(300) == 300
    with pytest.raises(ValueError):
        check_cooldown(4)

    assert check_volume(1) == 1 and check_volume(100) == 100
    with pytest.raises(ValueError):
        check_volume(0)

    assert check_tls_server_name("unifi.local") == "unifi.local"
    with pytest.raises(ValueError):
        check_tls_server_name("https://unifi.local")

    assert check_speakers(["Kitchen", "kitchen", " Office "]) == ["Kitchen", "Office"]
    assert check_speakers([]) is None
    assert check_speakers(None) is None
    with pytest.raises(ValueError):
        check_speakers([f"Room {i}" for i in range(33)])

    assert clean_text("Front\n\tDoor\u2028\ud800  Cam") == "Front Door Cam"


def test_settings_round_trip_and_env_fallbacks(vault: Path):
    s = UniFiSettings.load(vault)
    env = {
        "UNIFI_LOCAL_HOST": "10.0.0.1",
        "UNIFI_LOCAL_PORT": "11443",
        "UNIFI_LOCAL_VERIFY_SSL": "false",
        "UNIFI_LOCAL_TLS_SERVER_NAME": "unifi.local",
        "UNIFI_DEFAULT_SITE": "home",
    }
    pub = s.public(env)
    assert pub["host"] == "10.0.0.1" and pub["host_source"] == ".env"
    assert pub["port"] == 11443 and pub["verify_ssl"] is False
    assert pub["tls_server_name"] == "unifi.local" and pub["default_site"] == "home"

    custom = UniFiSettings(
        enabled=True,
        host="192.168.10.1",
        port=443,
        verify_ssl=True,
        default_site="office",
        sonos_speakers=["Kitchen"],
        sonos_volume=55,
        cooldown_seconds=45,
    )
    custom.save(vault)
    assert (settings_dir(vault) / SETTINGS_FILE).is_file()
    loaded = UniFiSettings.load(vault)
    pub2 = loaded.public(env)
    assert pub2["host"] == "192.168.10.1" and pub2["host_source"] == "saved"
    assert pub2["port"] == 443 and pub2["verify_ssl"] is True
    assert pub2["default_site"] == "office" and pub2["sonos_speakers"] == ["Kitchen"]

    (settings_dir(vault) / SETTINGS_FILE).write_text("{broken", encoding="utf-8")
    assert UniFiSettings.load(vault).enabled is True
