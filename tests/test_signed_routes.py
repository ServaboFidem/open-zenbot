"""The harness's signed routes against the shared fixture the page's and Electron's lists are checked with too
(tests/gui/signed-routes.test.mjs), so a route added to one list only fails a test."""
from __future__ import annotations

import json
from pathlib import Path

from src.harness.auth import SIGNED_ROUTES

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "signed_routes.json").read_text(encoding="utf-8"))


def test_every_signed_route_has_exactly_one_sample():
    assert len(SIGNED_ROUTES) == len(FIXTURE["signed"])
    for pattern in SIGNED_ROUTES:
        assert [p for p in FIXTURE["signed"] if pattern.fullmatch(p)] != [], pattern.pattern
        assert len([p for p in FIXTURE["signed"] if pattern.fullmatch(p)]) == 1, pattern.pattern
    for path in FIXTURE["signed"]:
        assert len([r for r in SIGNED_ROUTES if r.fullmatch(path)]) == 1, path


def test_look_alikes_are_not_signed():
    for path in FIXTURE["not_signed"]:
        assert not any(r.fullmatch(path) for r in SIGNED_ROUTES), path
