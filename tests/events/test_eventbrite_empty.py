"""Empty Eventbrite results are valid; the first empty page is retried once.

Offline only: FakeSite helpers and httpx.MockTransport, no network.
Asserts use counts and error kinds only, never listing text.
"""

import json

import httpx
import pytest

from src.events import eventbrite
from src.events.eventbrite import SourceError, parse_page
from tests.events.conftest import page_with, row


# ---- parse_page: empty results are valid -----------------------------------

def test_empty_results_with_a_valid_count():
    events, pages = parse_page(page_with([], pages=3))
    assert events == [] and pages == 3


def test_empty_results_without_pagination_defaults_to_one():
    html = 'window.__SERVER_DATA__ = {"search_data": {"events": {"results": []}}};'
    assert parse_page(html) == ([], 1)


@pytest.mark.parametrize("pagination", [
    {"page_count": "3"},    # string count
    {"page_count": True},   # boolean count
    {"page_count": 2.5},    # float count
    {"page_count": None},   # null count
    {},                     # missing count
    [],                     # pagination not an object
])
def test_empty_results_with_malformed_pagination_defaults_to_one(pagination):
    data = {"search_data": {"events": {"results": [], "pagination": pagination}}}
    html = f"window.__SERVER_DATA__ = {json.dumps(data)};"
    assert parse_page(html) == ([], 1)


@pytest.mark.parametrize("count, expected", [(0, 1), (-4, 1), (1, 1), (7, 7)])
def test_empty_results_page_count_bounds(count, expected):
    assert parse_page(page_with([], pages=count)) == ([], expected)


def test_empty_results_huge_count_is_capped():
    assert parse_page(page_with([], pages=eventbrite.MAX_PAGE_COUNT + 500)) == ([], eventbrite.MAX_PAGE_COUNT)


def test_empty_results_of_only_cancelled_or_online_rows_is_valid():
    events, pages = parse_page(page_with([row(is_cancelled=True), row(is_online_event=True)], pages=2))
    assert events == [] and pages == 2


# ---- parse_page: non-empty bad shapes still fail ----------------------------

@pytest.mark.parametrize("html", [
    'window.__SERVER_DATA__ = {"search_data": {"events": {"results": {}, "pagination": {"page_count": 1}}}};',
    'window.__SERVER_DATA__ = {"search_data": {"events": {"results": [{"id": "1"}], '
    '"pagination": {"page_count": "3"}}}};',
    'window.__SERVER_DATA__ = {"search_data": {"events": {"results": [{"id": "1"}], "pagination": {}}}};',
    'window.__SERVER_DATA__ = {"search_data": {"events": {"results": [{"id": "1"}], '
    '"pagination": {"page_count": true}}}};',
    "",
    "<html>challenge</html>",
    "window.__SERVER_DATA__ = {not json};",
    'window.__SERVER_DATA__ = {"search_data": {}};',
])
def test_nonempty_bad_shapes_are_source_changed(html):
    with pytest.raises(SourceError) as exc:
        parse_page(html)
    assert exc.value.kind == "source_changed"


def test_rows_with_no_kept_shape_are_still_source_changed():
    rows = [{k: v for k, v in row().items() if k != "start_date"} for _ in range(5)]
    with pytest.raises(SourceError) as exc:
        parse_page(page_with(rows, pages=3))
    assert exc.value.kind == "source_changed"


# ---- read: the single retry of an empty first page ---------------------------

EMPTY_FIRST = httpx.Response(200, text=page_with([], pages=3))


async def _read_with_first_page_sequence(fake_site, responses):
    """Serve `responses` in order for (this, 1); every other page reads normally."""
    calls = {"n": 0}
    real_handler = fake_site.handler

    def handler(request: httpx.Request) -> httpx.Response:
        month = "next" if "events--next-month" in request.url.path else "this"
        page = int(request.url.params.get("page", "1"))
        if month == "this" and page == 1 and calls["n"] < len(responses):
            fake_site.requests.append(request)
            outcome = responses[calls["n"]]
            calls["n"] += 1
            return outcome
        return real_handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        return await eventbrite.Eventbrite(lambda: client, sleep=fake_site.sleep).read("oh--columbus")
    finally:
        await client.aclose()


def _page_requests(fake_site, month, page):
    frag = "events--next-month" if month == "next" else "events--this-month"
    return [r for r in fake_site.requests if frag in r.url.path and r.url.params.get("page") == str(page)]


async def test_first_empty_page_retried_once_and_resolves(fake_site):
    out = await _read_with_first_page_sequence(fake_site, [EMPTY_FIRST])
    assert out.error == ""
    assert len(out.events) == 2 * (fake_site.this_pages + fake_site.next_pages) + 1
    assert out.pages == len(fake_site.requests) == fake_site.this_pages + fake_site.next_pages + 1
    assert len(_page_requests(fake_site, "this", 1)) == 2
    assert fake_site.sleeps and all(s == 1.0 for s in fake_site.sleeps)


async def test_stable_empty_first_page_is_accepted(fake_site):
    fake_site.fail[("this", 1)] = httpx.Response(200, text=page_with([], pages=1))
    out = await fake_site.eventbrite().read("oh--columbus")
    assert out.error == ""
    assert len(_page_requests(fake_site, "this", 1)) == 2      # the one retry, then accepted
    assert out.pages == len(fake_site.requests)                # every fetch counts
    assert len(out.events) == 2 * fake_site.next_pages + 1     # this month contributed nothing


async def test_empty_retry_failure_raises(fake_site):
    outcome = httpx.Response(200, text="<html>challenge</html>")
    with pytest.raises(SourceError) as exc:
        await _read_with_first_page_sequence(fake_site, [EMPTY_FIRST, outcome])
    assert exc.value.kind == "source_changed"
    assert len(_page_requests(fake_site, "this", 1)) == 2


async def test_failed_retry_counts_no_extra_page(fake_site):
    fake_site.fail[("this", 1)] = 429
    with pytest.raises(SourceError) as exc:
        await fake_site.eventbrite().read("oh--columbus")
    assert exc.value.kind == "refused"
    assert len(fake_site.requests) == 1                        # a failure is never retried


async def test_later_empty_page_is_not_retried(fake_site):
    fake_site.fail[("this", 2)] = httpx.Response(200, text=page_with([], pages=3))
    out = await fake_site.eventbrite().read("oh--columbus")
    assert out.error == ""
    assert len(_page_requests(fake_site, "this", 2)) == 1
    assert out.pages == fake_site.this_pages + fake_site.next_pages


async def test_empty_first_page_of_next_month_is_not_retried(fake_site):
    fake_site.fail[("next", 1)] = httpx.Response(200, text=page_with([], pages=2))
    out = await fake_site.eventbrite().read("oh--columbus")
    assert out.error == ""
    assert len(_page_requests(fake_site, "next", 1)) == 1
