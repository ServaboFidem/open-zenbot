"""Offline tests for the UniFi SQLite event store."""

from __future__ import annotations

from pathlib import Path

from src.unifi.store import UniFiEventStore


def test_store_dedupe_read_update_and_prune(tmp_path: Path):
    store = UniFiEventStore(tmp_path / "unifi_events.sqlite3")
    assert store.record(
        "evt-1",
        kind="doorbell_ring",
        device_id="cam-1",
        device_name="Front Door",
        summary="Doorbell rang at Front Door.",
        occurred_at="2026-12-30T05:00:00Z",
        received_at=1000.0,
        channels={"desktop": "queued"},
        metadata={"action": "add"},
    )
    # Duplicate id ignored
    assert not store.record(
        "evt-1",
        kind="doorbell_ring",
        device_id="cam-1",
        device_name="Front Door",
        summary="Duplicate",
        occurred_at="2026-12-30T05:00:01Z",
        received_at=1001.0,
    )
    store.record(
        "evt-2",
        kind="doorbell_ring",
        device_id="cam-1",
        device_name="Front Door",
        summary="Second ring",
        occurred_at="2026-12-30T05:05:00Z",
        received_at=1300.0,
        channels={"desktop": "queued"},
    )
    store.update_channels("evt-1", {"sonos": "sent", "sms": "capped"})
    evt1 = store.get("evt-1")
    assert evt1 is not None and evt1["channels"] == {"desktop": "queued", "sonos": "sent", "sms": "capped"}

    assert store.unread_count() == 2
    assert [e["id"] for e in store.recent(limit=10)] == ["evt-2", "evt-1"]
    assert [e["id"] for e in store.recent(since=1200.0)] == ["evt-2"]

    assert store.mark_read("evt-2", at="2026-12-30T05:06:00Z") == 1
    assert store.unread_count() == 1
    assert [e["id"] for e in store.recent(unread_only=True)] == ["evt-1"]
    assert store.mark_read(None, at="2026-12-30T05:07:00Z") == 1
    assert store.unread_count() == 0

    assert store.prune(1200.0) == 1
    assert [e["id"] for e in store.recent()] == ["evt-2"]
