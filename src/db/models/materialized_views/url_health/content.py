"""Interpret previously observed URL health evidence for human review."""

import re
from enum import Enum
from http import HTTPStatus
from urllib.parse import SplitResult, urlsplit


class URLContentSignal(str, Enum):
    """Describe the evidence independently of the source's approval or HTTP health."""

    POSSIBLE_SOFT_404 = "possible_soft_404_title"
    POSSIBLE_HOMEPAGE_REDIRECT = "possible_homepage_redirect"
    PRESERVED_RESOURCE_PATH = "redirect_preserves_resource_path"
    NO_TITLE_MATCH = "no_missing_page_title_match"
    INCONCLUSIVE = "inconclusive"


MAX_HEALTH_TITLE_LENGTH = 512

# Match a whole title segment so that e.g. "Missing Persons Not Found Alive"
# and "What to do if a record is not found" do not become missing-page signals.
_MISSING_PAGE = re.compile(r"(?:(?:error )?404\s*[:\-]?\s*)?(?:(?:page|file|resource) )?not found")
_HOMEPAGE_PATHS = {"", "/home", "/index.html", "/index.htm", "/index.php", "/default.aspx"}


def _split_stored_url(url: str) -> SplitResult:
    # The URL table also contains older records without a scheme.
    if "://" not in url and not url.startswith("//"):
        url = "//" + url
    return urlsplit(url)


def classify_url_content(
    source_url: str,
    status_code: int | None,
    redirect_url: str | None,
    redirect_status_code: int | None,
    title: str | None,
) -> URLContentSignal:
    """Assess the current probe and stored destination title without fetching either URL."""
    if redirect_url is None:
        final_status = status_code
    elif status_code in (301, 302, 303, 307, 308):
        final_status = redirect_status_code
    else:
        # A retained redirect link can outlive the source's redirect response.
        return URLContentSignal.INCONCLUSIVE
    if final_status != HTTPStatus.OK:
        return URLContentSignal.INCONCLUSIVE

    has_title = bool(title and len(title) <= MAX_HEALTH_TITLE_LENGTH and title.strip())
    if has_title:
        segments = re.split(r"\s*\|\s*|\s+[–—-]\s+", title.casefold().strip())
        if any(_MISSING_PAGE.fullmatch(part) for part in segments):
            return URLContentSignal.POSSIBLE_SOFT_404
    if redirect_url is None:
        return URLContentSignal.NO_TITLE_MATCH if has_title else URLContentSignal.INCONCLUSIVE

    try:
        source = _split_stored_url(source_url)
        dest = _split_stored_url(redirect_url)
        if not source.hostname or not dest.hostname:
            return URLContentSignal.INCONCLUSIVE
    except ValueError:
        return URLContentSignal.INCONCLUSIVE

    source_path = source.path.rstrip("/")
    dest_path = dest.path.rstrip("/")
    if source_path.casefold() in _HOMEPAGE_PATHS:
        return URLContentSignal.INCONCLUSIVE
    if (dest_path, dest.query, dest.fragment) == (source_path, source.query, source.fragment):
        return URLContentSignal.PRESERVED_RESOURCE_PATH
    if (source.hostname == dest.hostname and dest_path.casefold() in _HOMEPAGE_PATHS
            and not dest.query and not dest.fragment):
        return URLContentSignal.POSSIBLE_HOMEPAGE_REDIRECT
    return URLContentSignal.INCONCLUSIVE
