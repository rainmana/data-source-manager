"""Classify stored probe evidence using synthetic municipal records and titles."""

from unittest.mock import MagicMock

import pytest
from aiohttp import ClientSession, TooManyRedirects

from src.db.models.materialized_views.url_health.content import URLContentSignal, classify_url_content
from src.external.url_request.probe.core import URLProbeManager
from src.util.models.full_url import FullURL


SOURCE = "https://city.example/police/traffic-stops"


@pytest.mark.parametrize(("source", "destination", "signal"), [
    (SOURCE, "https://city.example/", URLContentSignal.POSSIBLE_HOMEPAGE_REDIRECT),
    (SOURCE, "https://city.example/Default.aspx", URLContentSignal.POSSIBLE_HOMEPAGE_REDIRECT),
    ("city.example/police/traffic-stops", "city.example/index.html", URLContentSignal.POSSIBLE_HOMEPAGE_REDIRECT),
    (SOURCE, "https://data.city.example/police/traffic-stops/", URLContentSignal.PRESERVED_RESOURCE_PATH),
    (SOURCE, "https://traffic-stops.example/", URLContentSignal.INCONCLUSIVE),
    (SOURCE, "https://city.example/?dataset=traffic-stops", URLContentSignal.INCONCLUSIVE),
    (SOURCE, "https://city.example/#/datasets/traffic-stops", URLContentSignal.INCONCLUSIVE),
    (SOURCE, "https://city.example/login", URLContentSignal.INCONCLUSIVE),
    (SOURCE + "?id=42", SOURCE + "?id=17", URLContentSignal.INCONCLUSIVE),
    ("https://city.example/home", "https://city.example/", URLContentSignal.INCONCLUSIVE),
    (SOURCE, "http://[invalid", URLContentSignal.INCONCLUSIVE),
])
def test_redirect_shape(source: str, destination: str, signal: URLContentSignal) -> None:
    """Separate lost and preserved resource paths from ambiguous destinations."""
    assert classify_url_content(source, 301, destination, 200, "City records") == signal


@pytest.mark.parametrize(("title", "signal"), [
    ("Page Not Found | City of Ashland", URLContentSignal.POSSIBLE_SOFT_404),
    ("City of Ashland — 404: Not Found", URLContentSignal.POSSIBLE_SOFT_404),
    ("Missing Persons Not Found Alive", URLContentSignal.NO_TITLE_MATCH),
    ("How to report a page not found error", URLContentSignal.NO_TITLE_MATCH),
    ("City of Ashland", URLContentSignal.NO_TITLE_MATCH),  # Body-only errors are invisible in titles.
    ("incident " * 500, URLContentSignal.INCONCLUSIVE),
    (None, URLContentSignal.INCONCLUSIVE),
])
def test_http_200_title(title: str | None, signal: URLContentSignal) -> None:
    """Only complete missing-page title segments yield a soft 404 signal."""
    assert classify_url_content(SOURCE, 200, None, None, title) == signal


@pytest.mark.parametrize(("source_status", "dest_status"), [(302, 503), (503, 200), (200, 200), (301, None)])
def test_incomplete_or_stale_redirect(source_status: int, dest_status: int | None) -> None:
    """Ignore successful titles attached to stale redirect links or failed probes."""
    assert classify_url_content(SOURCE, source_status, "https://city.example/", dest_status,
                                "Page Not Found") == URLContentSignal.INCONCLUSIVE


@pytest.mark.parametrize("probe_error", [TooManyRedirects(None, ()), TimeoutError()])
async def test_probe_failure(probe_error: Exception) -> None:
    """A loop or timeout has no observed destination and yields an inconclusive signal."""
    session = MagicMock(spec=ClientSession)
    session.head.side_effect = session.get.side_effect = probe_error
    result, = await URLProbeManager(session).probe_urls([FullURL(SOURCE)])
    assert not result.is_redirect
    assert result.response.error
    assert str(result.original_url) == SOURCE
    assert classify_url_content(SOURCE, result.response.status_code, None, None, None) == URLContentSignal.INCONCLUSIVE
