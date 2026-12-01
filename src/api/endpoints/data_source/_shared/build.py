from sqlalchemy import Select, select, and_, func
from sqlalchemy.orm import selectinload

from src.db.models.impl.flag.url_validated.enums import URLType
from src.db.models.impl.flag.url_validated.sqlalchemy import FlagURLValidated
from src.db.models.impl.link.batch_url.sqlalchemy import LinkBatchURL
from src.db.models.impl.url.core.sqlalchemy import URL
from src.db.models.impl.url.html.content.enums import HTMLContentType
from src.db.models.impl.url.html.content.sqlalchemy import URLHTMLContent
from src.db.models.impl.url.optional_ds_metadata.sqlalchemy import URLOptionalDataSourceMetadata
from src.db.models.impl.url.record_type.sqlalchemy import URLRecordType
from src.db.models.materialized_views.url_health.content import MAX_HEALTH_TITLE_LENGTH
from src.db.models.materialized_views.url_health.sqlalchemy import URLHealthMaterializedView


def build_data_source_get_query() -> Select:
    return (
        select(
            URL,
            URL.id,
            URL.url,

            # Required Attributes
            URL.name,
            URLRecordType.record_type,

            # Optional Attributes
            URL.description,
            LinkBatchURL.batch_id,
            URLOptionalDataSourceMetadata.record_formats,
            URLOptionalDataSourceMetadata.data_portal_type,
            URLOptionalDataSourceMetadata.supplying_entity,
            URLOptionalDataSourceMetadata.coverage_start,
            URLOptionalDataSourceMetadata.coverage_end,
            URLOptionalDataSourceMetadata.agency_supplied,
            URLOptionalDataSourceMetadata.agency_aggregation,
            URLOptionalDataSourceMetadata.agency_originated,
            URLOptionalDataSourceMetadata.update_method,
            URLOptionalDataSourceMetadata.readme_url,
            URLOptionalDataSourceMetadata.originating_entity,
            URLOptionalDataSourceMetadata.retention_schedule,
            URLOptionalDataSourceMetadata.scraper_url,
            URLOptionalDataSourceMetadata.submission_notes,
            URLOptionalDataSourceMetadata.access_notes,
            URLOptionalDataSourceMetadata.access_types,

            func.substr(URLHTMLContent.content, 1, MAX_HEALTH_TITLE_LENGTH + 1).label("health_title"),
            URLHealthMaterializedView.health,
            URLHealthMaterializedView.code,
            URLHealthMaterializedView.status_code,
            URLHealthMaterializedView.redirect_url_id,
            URLHealthMaterializedView.redirect_url,
            URLHealthMaterializedView.redirect_status_code,
            URLHealthMaterializedView.has_redirect,
            URLHealthMaterializedView.redirect_is_healthy,
            URLHealthMaterializedView.has_archive,
            URLHealthMaterializedView.archive_url,
        )
        .join(
            URLRecordType,
            URLRecordType.url_id == URL.id
        )
        .join(
            FlagURLValidated,
            and_(
                FlagURLValidated.url_id == URL.id,
                FlagURLValidated.type == URLType.DATA_SOURCE
            )
        )
        .outerjoin(
            LinkBatchURL,
            LinkBatchURL.url_id == URL.id
        )
        .outerjoin(
            URLOptionalDataSourceMetadata,
            URLOptionalDataSourceMetadata.url_id == URL.id
        )
        .outerjoin(
            URLHealthMaterializedView,
            URLHealthMaterializedView.url_id == URL.id,
        )
        .outerjoin(
            URLHTMLContent,
            and_(
                URLHTMLContent.url_id == func.coalesce(URLHealthMaterializedView.redirect_url_id, URL.id),
                URLHTMLContent.content_type == HTMLContentType.TITLE.value,
            ),
        )
        .options(
            selectinload(URL.confirmed_agencies),
        )
    )
