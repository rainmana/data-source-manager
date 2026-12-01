import pytest
from sqlalchemy.exc import IntegrityError

from src.core.enums import BatchStatus
from src.db.client.async_ import AsyncDatabaseClient
from src.db.models.impl.batch.pydantic.info import BatchInfo
from src.db.models.impl.link.batch_url.sqlalchemy import LinkBatchURL
from src.db.models.impl.url.core.enums import URLSource
from src.db.models.impl.url.core.pydantic.info import URLInfo
from src.db.models.impl.url.core.sqlalchemy import URL


@pytest.mark.parametrize(("first_url", "second_url"), [
    ("example.com/1", "example.com/2"),
    ("https://example.com/1/", "https://example.com/2"),
    ("https://example.com/list?record=1", "https://example.com/list?record=2"),
])
@pytest.mark.asyncio
async def test_insert_urls(
        db_client_test,
        adb_client_test,
        first_url: str,
        second_url: str,
):
    # Insert batch
    batch_info = BatchInfo(
        strategy="ckan",
        status=BatchStatus.IN_PROCESS,
        parameters={},
        user_id=1
    )
    batch_id = await adb_client_test.insert_batch(batch_info)

    urls = [
        URLInfo(
            url=first_url,
            collector_metadata={"name": "example_1"},
            source=URLSource.COLLECTOR
        ),
        URLInfo(
            url=second_url,
            source=URLSource.COLLECTOR
        ),
        # Duplicate
        URLInfo(
            url=first_url,
            collector_metadata={"name": "example_duplicate"},
            source=URLSource.COLLECTOR
        )
    ]
    insert_urls_info = await adb_client_test.insert_urls(
        url_infos=urls,
        batch_id=batch_id
    )

    url_mappings = insert_urls_info.url_mappings
    assert len(url_mappings) == 2
    assert url_mappings[0].url == first_url
    assert url_mappings[1].url == second_url


    assert insert_urls_info.original_count == 2
    assert insert_urls_info.duplicate_count == 1

    urls = await adb_client_test.get_all(URL)
    assert len(urls) == 2

    links: list[LinkBatchURL] = await adb_client_test.get_all(LinkBatchURL)
    assert len(links) == 2
    for link in links:
        assert link.batch_id == batch_id


async def test_invalid_url_row_preserves_integrity_error(adb_client_test: AsyncDatabaseClient) -> None:
    """A missing required source is an error even if its URL already exists."""
    url = "https://records.example/reports"
    batch_info = BatchInfo(strategy="ckan", status=BatchStatus.IN_PROCESS, parameters={}, user_id=1)
    batch_id = await adb_client_test.insert_batch(batch_info)
    await adb_client_test.insert_urls([URLInfo(url=url, source=URLSource.COLLECTOR)], batch_id=batch_id)
    with pytest.raises(IntegrityError):
        await adb_client_test.insert_urls([URLInfo(url=url)], batch_id=batch_id)
