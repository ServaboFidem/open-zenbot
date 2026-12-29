"""Tests for the read-only calendar tools (`src/events/calendar_tools.py`)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path

import pytest

from src.events.calendar_tools import (
    ANSWER_BUDGET,
    CONTENT_NOTE,
    GROUP,
    MAX_DESCRIPTION_CHARS,
    MAX_LOCATION_CHARS,
    NAMES,
    CalendarTools,
)
from src.events.service import CalendarService
from src.events.store import LOCAL
from src.events.sync import LAST_SYNC
from src.harness.api import Harness
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.harness.loop import offered_groups
from src.harness.tools import ToolRunner
from src.memory.ledger import Ledger
from src.skills.catalog import Catalog
from tests.conftest import ScriptedProvider

EST = timezone(timedelta(hours=-5), "EST")
NOW = datetime(2026, 12, 29, 10, 23, 0, tzinfo=EST)


def _body(text: str) -> dict:
    first, rest = text.split("\n", 1)
    assert first == CONTENT_NOTE
    return json.loads(rest)


@pytest.fixture
def service(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    cfg = HarnessConfig(vault_root=vault, shell_cwd=tmp_path)
    svc = CalendarService(cfg, Ledger(vault))
    yield svc
    svc.store.close()


@pytest.fixture
def cal_tools(service: CalendarService) -> CalendarTools:
    return CalendarTools(service, clock=lambda: NOW)


def test_register_is_idempotent_and_read_only(tmp_path: Path, cal_tools: CalendarTools):
    tools, catalog = ToolRunner(tmp_path), Catalog()
    assert cal_tools.register(tools, catalog) is True
    assert set(NAMES) == {"calendar_list", "calendar_events"}
    assert all(name in tools.names() for name in NAMES)
    assert all(tools.group_of(name) == GROUP for name in NAMES)
    assert [e.ref for e in catalog.mcps()] == [GROUP]

    # Calling register again does not duplicate the catalog entry.
    assert cal_tools.register(tools, catalog) is True
    assert [e.ref for e in catalog.mcps()] == [GROUP]


def test_calendar_list_returns_metadata_without_sync_tokens(service: CalendarService, cal_tools: CalendarTools):
    service.store.upsert_google([
        {"id": "work@example.com", "name": "Work", "color": "#123456", "tz": "America/New_York", "writable": True},
        {"id": "holidays@example.com", "name": "Holidays", "color": "#654321", "tz": "UTC", "writable": False},
    ])
    service.store.set_calendar("work@example.com", selected=True, visible=True)
    service.store.set_calendar("holidays@example.com", selected=True, visible=False)
    service.store.set_sync_token("work@example.com", "secret-sync-token", full_read_at="2026-12-29T15:00:00Z")
    service.store.set_meta(LAST_SYNC, "2026-12-29T15:20:00Z")

    raw = cal_tools.list_calendars()
    assert "secret-sync-token" not in raw
    data = _body(raw)
    assert data["today"] == "2026-12-29"
    assert data["day_of_week"] == "Tuesday"
    assert data["local_time"] == "10:23 AM"
    assert data["local_timezone"] == "EST"
    assert data["google_connected"] is False
    assert data["last_sync"] == "2026-12-29T15:20:00Z"
    by_id = {c["id"]: c for c in data["calendars"]}
    assert set(by_id) == {LOCAL, "work@example.com", "holidays@example.com"}
    assert by_id["work@example.com"]["visible"] is True
    assert by_id["holidays@example.com"]["visible"] is False
    assert "sync_token" not in by_id["work@example.com"]
    assert "full_read_at" not in by_id["work@example.com"]


def test_calendar_events_respects_local_day_boundaries_and_all_day(service: CalendarService, cal_tools: CalendarTools):
    # Yesterday evening EST (Dec 28 8:00 PM EST = Dec 29 01:00 UTC) -> NOT today.
    service.store.add({
        "title": "Yesterday Dinner",
        "all_day": False,
        "start": "2026-12-29T01:00:00Z",
        "end": "2026-12-29T02:30:00Z",
        "tz": "America/New_York",
    })
    # Today morning EST (Dec 29 9:30 AM EST = Dec 29 14:30 UTC) -> today.
    service.store.add({
        "title": "Standup",
        "location": "Zoom",
        "description": "Daily sync",
        "all_day": False,
        "start": "2026-12-29T14:30:00Z",
        "end": "2026-12-29T15:00:00Z",
        "tz": "America/New_York",
    })
    # Today late evening EST (Dec 29 8:00 PM EST = Dec 30 01:00 UTC) -> TODAY despite UTC date being Dec 30.
    service.store.add({
        "title": "Evening Concert",
        "all_day": False,
        "start": "2026-12-30T01:00:00Z",
        "end": "2026-12-30T03:00:00Z",
        "tz": "America/New_York",
    })
    # All-day event spanning Dec 28 - Dec 30 (exclusive) -> includes Dec 29.
    service.store.add({
        "title": "Winter Break",
        "all_day": True,
        "start": "2026-12-28",
        "end": "2026-12-30",
    })
    # All-day event on Dec 30 only -> NOT today.
    service.store.add({
        "title": "Tomorrow All Day",
        "all_day": True,
        "start": "2026-12-30",
        "end": "2026-12-31",
    })

    data = _body(cal_tools.list_events())
    assert data["range"] == {"start": "2026-12-29", "end": "2026-12-29"}
    titles = [e["title"] for e in data["events"]]
    assert titles == ["Winter Break", "Standup", "Evening Concert"]
    assert data["events"][0]["time"] == "All day"
    assert data["events"][1]["time"] == "9:30 AM - 10:00 AM"
    assert data["events"][1]["location"] == "Zoom"
    assert data["events"][2]["time"] == "8:00 PM - 10:00 PM"


def test_calendar_events_hidden_calendars_and_calendar_filter(service: CalendarService, cal_tools: CalendarTools):
    service.store.upsert_google([
        {"id": "hidden@example.com", "name": "Hidden Cal", "color": "", "tz": "America/New_York", "writable": False},
    ])
    service.store.set_calendar("hidden@example.com", selected=True, visible=False)
    service.store.apply_remote(
        "hidden@example.com",
        "g1",
        {
            "title": "Secret Holiday",
            "location": "",
            "description": "",
            "all_day": True,
            "start": "2026-12-29",
            "end": "2026-12-30",
            "tz": "",
        },
        etag="e1",
        link="",
        series_id="",
    )
    service.store.add({
        "title": "Visible Meeting",
        "all_day": False,
        "start": "2026-12-29T16:00:00Z",
        "end": "2026-12-29T17:00:00Z",
        "tz": "America/New_York",
    })

    # Hidden calendar excluded by default.
    assert [e["title"] for e in _body(cal_tools.list_events())["events"]] == ["Visible Meeting"]
    # Included when include_hidden=True.
    assert [e["title"] for e in _body(cal_tools.list_events(include_hidden=True))["events"]] == [
        "Secret Holiday",
        "Visible Meeting",
    ]
    # Included when specifically requested by calendar_id.
    assert [e["title"] for e in _body(cal_tools.list_events(calendar_id="hidden@example.com"))["events"]] == [
        "Secret Holiday",
    ]


def test_calendar_events_query_widens_default_range(service: CalendarService, cal_tools: CalendarTools):
    service.store.add({
        "title": "Dentist Appointment",
        "location": "Main Street Dental",
        "all_day": False,
        "start": "2027-01-15T15:00:00Z",
        "end": "2027-01-15T16:00:00Z",
        "tz": "America/New_York",
    })
    service.store.add({
        "title": "Lunch",
        "all_day": False,
        "start": "2026-12-29T17:00:00Z",
        "end": "2026-12-29T18:00:00Z",
        "tz": "America/New_York",
    })

    data = _body(cal_tools.list_events(query="dentist"))
    assert [e["title"] for e in data["events"]] == ["Dentist Appointment"]
    assert data["range"] == {"start": "2026-11-28", "end": "2027-12-30"}


def test_calendar_events_validation_and_truncation(service: CalendarService, cal_tools: CalendarTools):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        cal_tools.list_events(start="12/29/2026")
    with pytest.raises(ValueError, match="on or after"):
        cal_tools.list_events(start="2026-12-30", end="2026-12-29")
    with pytest.raises(ValueError, match="400 days"):
        cal_tools.list_events(start="2026-01-01", end="2027-06-01")

    # Long descriptions are trimmed and huge result sets stay under ANSWER_BUDGET.
    long_desc = "x" * (MAX_DESCRIPTION_CHARS + 200)
    for i in range(60):
        service.store.add({
            "title": f"Event {i:02d}",
            "description": long_desc,
            "all_day": True,
            "start": "2026-12-29",
            "end": "2026-12-30",
        })
    raw = cal_tools.list_events()
    assert len(raw) <= ANSWER_BUDGET
    data = _body(raw)
    assert data["total"] == 60
    assert data["returned"] < 60
    assert data["truncated"] is True
    assert len(data["events"][0]["description"]) == MAX_DESCRIPTION_CHARS + 1
    assert data["events"][0]["description"].endswith("…")


def test_harness_registers_calendar_tools_and_keeps_closed_bots_out(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    h = Harness(
        config=HarnessConfig(vault_root=vault, shell_cwd=tmp_path),
        provider=ScriptedProvider(),
        ledger=Ledger(vault),
        catalog=Catalog(),
    )
    assert all(name in h.tools.names() for name in NAMES)
    assert any(e.ref == GROUP for e in h.catalog.mcps())

    # Closed bot (e.g. event-scout) never gets the calendar group.
    scout = Bot(name="Event Scout", role="scout", id="event-scout", mcps=["events"], closed=True)
    groups, builtins = offered_groups(scout, {"bands": {"mcp": {}}, "mcps": ["calendar"]})
    assert groups == {"events"} and builtins is False
    scout_tool_names = {s.name for s in h.tools.specs(groups, caller=(scout.id, "s1"), builtins=builtins)}
    assert not scout_tool_names.intersection(NAMES)

    # Normal bot routed to calendar (or carrying calendar in mcps) gets calendar_list and calendar_events.
    zen = Bot(name="ZenBot", role="assistant", id="personal-assistant", mcps=["sonos", "calendar"])
    zen_groups, zen_builtins = offered_groups(zen, {"bands": {"mcp": {}}, "mcps": ["calendar"]})
    zen_tool_names = {s.name for s in h.tools.specs(zen_groups, caller=(zen.id, "s2"), builtins=zen_builtins)}
    assert set(NAMES).issubset(zen_tool_names)


class _EasternDst(tzinfo):
    """Minimal US Eastern tzinfo (EST -05:00 in winter, EDT -04:00 in Apr-Oct) for hermetic DST tests."""

    def utcoffset(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=-4) if (dt is not None and 4 <= dt.month <= 10) else timedelta(hours=-5)

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=1) if (dt is not None and 4 <= dt.month <= 10) else timedelta(0)

    def tzname(self, dt: datetime | None) -> str:
        return "EDT" if (dt is not None and 4 <= dt.month <= 10) else "EST"


def test_calendar_events_resolves_dst_offset_per_requested_date(service: CalendarService):
    # Clock is in winter (Dec 29, EST -05:00), but we query a summer date (July 1, EDT -04:00).
    tools = CalendarTools(service, clock=lambda: NOW, tz=_EasternDst())
    # 2027-07-01T04:15:00Z is 12:15 AM EDT on July 1 (would be 11:15 PM June 30 under frozen EST).
    service.store.add({
        "title": "Early Summer Event",
        "all_day": False,
        "start": "2027-07-01T04:15:00Z",
        "end": "2027-07-01T05:00:00Z",
        "tz": "America/New_York",
    })
    # 2027-07-01T13:00:00Z is 9:00 AM EDT (not 8:00 AM EST).
    service.store.add({
        "title": "Summer Morning",
        "all_day": False,
        "start": "2027-07-01T13:00:00Z",
        "end": "2027-07-01T14:00:00Z",
        "tz": "America/New_York",
    })

    data = _body(tools.list_events(start="2027-07-01", end="2027-07-01"))
    assert [e["title"] for e in data["events"]] == ["Early Summer Event", "Summer Morning"]
    assert data["events"][0]["time"] == "12:15 AM - 1:00 AM"
    assert data["events"][1]["time"] == "9:00 AM - 10:00 AM"


def test_calendar_list_enforces_answer_budget_and_reports_omitted(service: CalendarService, cal_tools: CalendarTools):
    service.store.upsert_google([
        {
            "id": f"cal-{i:03d}@example.com",
            "name": f"Shared Calendar Number {i:03d} — Team Schedule",
            "color": "#123456",
            "tz": "America/New_York",
            "writable": False,
        }
        for i in range(220)
    ])

    raw = cal_tools.list_calendars()
    assert len(raw) <= ANSWER_BUDGET
    data = _body(raw)
    assert data["total"] == 221  # 220 Google + local
    assert data["returned"] < data["total"]
    assert data["omitted"] == data["total"] - data["returned"]
    assert data["truncated"] is True


def test_calendar_events_bounds_oversized_remote_fields(service: CalendarService, cal_tools: CalendarTools):
    service.store.upsert_google([
        {"id": "remote@example.com", "name": "Remote", "color": "", "tz": "America/New_York", "writable": False},
    ])
    service.store.apply_remote(
        "remote@example.com",
        "huge-1",
        {
            "title": "Huge Location Event",
            "location": "L" * 20_000,
            "description": "D" * 10_000,
            "all_day": True,
            "start": "2026-12-29",
            "end": "2026-12-30",
            "tz": "",
        },
        etag="e1",
        link="",
        series_id="",
    )

    raw = cal_tools.list_events()
    assert len(raw) <= ANSWER_BUDGET
    data = _body(raw)
    assert data["returned"] == 1 and data["truncated"] is False
    assert len(data["events"][0]["location"]) == MAX_LOCATION_CHARS + 1
    assert data["events"][0]["location"].endswith("…")

