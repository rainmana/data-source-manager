"""Build a bounded model ballot from links present in a retrieved list page."""

import hashlib
import json
import re
from typing import Literal, Self
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from pydantic import (
    AliasPath, AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl,
    StrictInt, ValidationError,
)

from src.core.enums import RecordType
from src.util.url import clean_url

MAX_CAPTURE_BYTES = 512 * 1024
MAX_ANCHORS = 32


class ResearchInput(BaseModel):
    """Operator's search intent and a single saved HAR response."""

    prompt: str = Field(min_length=1, max_length=500)
    target_record_type: RecordType
    capture: bytes = Field(max_length=MAX_CAPTURE_BYTES, exclude=True, repr=False)


class Page(BaseModel):
    """Fields needed from a plaintext HTML response in a HAR entry."""

    url: str = Field(validation_alias=AliasPath("request", "url"), max_length=2048)
    method: Literal["GET"] = Field(validation_alias=AliasPath("request", "method"))
    status: Literal[200] = Field(validation_alias=AliasPath("response", "status"))
    retrieved_at: AwareDatetime = Field(validation_alias="startedDateTime")
    mime: str = Field(validation_alias=AliasPath("response", "content", "mimeType"))
    html: str = Field(validation_alias=AliasPath("response", "content", "text"), max_length=100_000)
    encoding: None = Field(default=None, validation_alias=AliasPath("response", "content", "encoding"))


class Link(BaseModel):
    """An anchor as observed in the captured response."""

    url: str
    href: str
    label: str


class Evidence(BaseModel):
    """Discovery evidence. Candidate IDs index this ordered list."""

    source_url: str
    retrieved_at: AwareDatetime
    capture_sha256: str
    links: list[Link]

    def ballot(self: Self, dto: ResearchInput) -> dict:
        """Bind IDs to this evidence, extraction order and operator intent."""
        payload = {
            "prompt": dto.prompt,
            "target_record_type": dto.target_record_type.value,
            "choices": [{"id": i, "label": link.label} for i, link in enumerate(self.links)],
        }
        digest = hashlib.sha256(self.model_dump_json().encode())
        digest.update(json.dumps(payload, sort_keys=True).encode())
        return {"ballot_id": digest.hexdigest(), **payload}


class Selection(BaseModel):
    """Provider-neutral answer. An empty ID list represents abstention."""

    model_config = ConfigDict(extra="forbid")
    ballot_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    ids: list[StrictInt] = Field(max_length=MAX_ANCHORS)


def public_https_url(value: str) -> HttpUrl | None:
    """Conservatively accept HTTPS DNS names for offline discovery."""
    if not re.match(r"^https://[a-z0-9]", value, re.I):
        return None
    if len(value) > 2048 or "\\" in value or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        return None
    try:
        url = HttpUrl(value)
    except ValidationError:
        return None
    host = url.host or ""
    if (url.scheme != "https" or url.username is not None or url.password is not None
            or url.port != 443 or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", host)
            or host.endswith((".local", ".localhost", ".internal"))):
        return None
    return url


def resolve_anchor(base_url: str, href: str) -> HttpUrl | None:
    """Resolve conventional web links without repairing ambiguous references."""
    if not href or len(href) > 2048 or "\\" in href or any(c.isspace() or ord(c) < 32 for c in href):
        return None
    try:
        parts = urlsplit(href)
        if (href.startswith("///") or "//" in parts.path
                or (parts.scheme and (parts.scheme != "https" or not parts.netloc))):
            return None
        return public_https_url(urljoin(base_url, href))
    except ValueError:
        return None


def read_evidence(dto: ResearchInput) -> Evidence:
    """Extract same-origin links, resolving relative URLs against the document base."""
    entries = json.loads(dto.capture)["log"]["entries"]
    if not isinstance(entries, list) or len(entries) != 1:
        raise ValueError("Export a single public list-page response.")
    page = Page.model_validate(entries[0])
    source = public_https_url(page.url)
    if source is None or page.mime.lower().split(";")[0].strip() != "text/html":
        raise ValueError("Expected a public HTTPS HTML response.")
    soup = BeautifulSoup(page.html, "html.parser")
    base = soup.find("base", href=True)
    base_url = resolve_anchor(str(source), base["href"]) if base else source
    if base_url is None:
        raise ValueError("Unsupported document base.")
    content = soup.find("main") or soup
    links = []
    for anchor in content.find_all("a", href=True, limit=MAX_ANCHORS):
        href = anchor["href"]
        if href.startswith("#"):
            continue
        resolved = resolve_anchor(str(base_url), href)
        if resolved is None or resolved.host != source.host:
            continue
        # Keep literal evidence alongside the URL used by the normal deduplication path.
        url = clean_url(str(resolved))
        if url == clean_url(str(source)) or any(link.url == url for link in links):
            continue
        label = anchor.get_text(" ", strip=True) or urlsplit(url).path
        links.append(Link(url=url, href=href, label=label[:160]))
    return Evidence(
        source_url=str(source), retrieved_at=page.retrieved_at,
        capture_sha256=hashlib.sha256(dto.capture).hexdigest(), links=links,
    )
