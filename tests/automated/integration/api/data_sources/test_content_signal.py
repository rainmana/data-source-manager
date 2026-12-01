"""Exercise the health signal using the same query as list and detail responses."""

from src.db.models.impl.link.url_redirect_url.sqlalchemy import LinkURLRedirectURL
from src.db.models.impl.url.core.enums import URLSource
from src.db.models.impl.url.core.sqlalchemy import URL
from src.db.models.impl.url.html.content.enums import HTMLContentType
from src.db.models.impl.url.html.content.sqlalchemy import URLHTMLContent
from src.db.models.impl.url.web_metadata.sqlalchemy import URLWebMetadata
from tests.helpers.api_test_helper import APITestHelper


async def test_redirect_to_soft_404(api_test_helper: APITestHelper, test_url_data_source_id: int) -> None:
    """Use the final page's saved title and preserve both URLs and transport health."""
    source_id = test_url_data_source_id
    adb = api_test_helper.adb_client()
    destination_id = await adb.add(
        URL(scheme="https", url="city.example/records", trailing_slash=True, source=URLSource.REDIRECT),
        return_id=True,
    )
    await adb.add_all([
        URLWebMetadata(url_id=source_id, accessed=True, status_code=301),
        URLWebMetadata(url_id=destination_id, accessed=True, status_code=200),
        LinkURLRedirectURL(source_url_id=source_id, destination_url_id=destination_id),
        URLHTMLContent(url_id=source_id, content_type=HTMLContentType.TITLE.value, content="Police records"),
        URLHTMLContent(url_id=destination_id, content_type=HTMLContentType.TITLE.value, content="404 Not Found | City"),
        URLHTMLContent(url_id=destination_id, content_type=HTMLContentType.H1.value, content="Municipal portal"),
    ])
    validator = api_test_helper.request_validator
    source = validator.get_v3(url=f"/data-sources/{source_id}")
    health = source["url_health"]
    assert health["source_url"] == f'https://{source["url"]}'
    assert health["redirect_url"] == "https://city.example/records/"
    assert health["content_signal"] == "possible_soft_404_title"
    assert health["value"] == "OK"
    assert health["redirect_is_healthy"]
    assert validator.get_v3(url="/data-sources")["results"] == [source]
