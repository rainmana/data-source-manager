"""Unregistered research collector for a bounded, source-grounded selection."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Self

from pydantic import BaseModel

from src.collectors.impl.base import AsyncCollectorBase
from src.collectors.impl.research.evidence import Evidence, ResearchInput, Selection, read_evidence
from src.core.enums import RecordType
from src.core.logger import AsyncCoreLogger
from src.core.preprocessors.base import PreprocessorBase
from src.db.client.async_ import AsyncDatabaseClient
from src.db.models.impl.url.core.enums import URLSource
from src.db.models.impl.url.core.pydantic.info import URLInfo


class ResearchResult(BaseModel):
    """A validated selection referring only to observed anchors."""

    evidence: Evidence
    prompt: str
    target_record_type: RecordType
    selection: Selection


SELECTION_TIMEOUT = 5
Selector = Callable[[dict], Awaitable[Selection]]


async def collect(dto: ResearchInput, select: Selector) -> ResearchResult:
    """Accept at most one provider decision for this page and search intent."""
    evidence = read_evidence(dto)
    ballot = evidence.ballot(dto)
    ballot_id = ballot["ballot_id"]
    async with asyncio.timeout(SELECTION_TIMEOUT):
        decision = await select(ballot)
    if decision.ballot_id != ballot_id or any(i < 0 or i >= len(evidence.links) for i in decision.ids):
        raise ValueError("Selection does not match this ballot.")
    return ResearchResult(evidence=evidence, prompt=dto.prompt,
                          target_record_type=dto.target_record_type, selection=decision)


class ResearchPreprocessor(PreprocessorBase):
    """Convert grounded links into ordinary unlabelled collector candidates."""

    def preprocess(self: Self, data: ResearchResult) -> list[URLInfo]:
        """Keep each candidate's source, capture time, literal href and selection context."""
        evidence = data.evidence
        output = []
        for i in dict.fromkeys(data.selection.ids):
            link = evidence.links[i]
            output.append(URLInfo(url=link.url, source=URLSource.COLLECTOR, collector_metadata={
                "source_url": evidence.source_url,
                "retrieved_at": evidence.retrieved_at.isoformat(),
                "capture_sha256": evidence.capture_sha256,
                "href": link.href,
                "anchor_text": link.label,
                "ballot_id": data.selection.ballot_id,
                "candidate_id": i,
                "prompt": data.prompt,
                "target_record_type": data.target_record_type.value,
            }))
        return output


class ResearchCollector(AsyncCollectorBase):
    """Local-only collector. No manager registration, batch strategy, or API route."""

    preprocessor = ResearchPreprocessor
    dto: ResearchInput

    def __init__(
        self: Self, batch_id: int, dto: ResearchInput, logger: AsyncCoreLogger,
        adb_client: AsyncDatabaseClient, select: Selector, raise_error: bool = False,
    ) -> None:
        """Inject a reviewed selector separately from untrusted page and model data."""
        super().__init__(batch_id, dto, logger, adb_client, raise_error=raise_error)
        self.select = select

    async def run_implementation(self: Self) -> None:
        """Prepare the same output consumed by the local preview."""
        self.data = await collect(self.dto, self.select)
