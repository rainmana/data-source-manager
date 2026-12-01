"""Export a model ballot or preview an offline model's selection."""

import argparse
import asyncio
import json
from pathlib import Path

from src.collectors.impl.research.collector import ResearchPreprocessor, collect
from src.collectors.impl.research.evidence import MAX_CAPTURE_BYTES, ResearchInput, Selection, read_evidence
from src.core.enums import RecordType


def read_bounded(path: Path, limit: int) -> bytes:
    """Read a bounded local artifact."""
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("File exceeds prototype size limit.")
    return data


def main() -> None:
    """Print bounded JSON for the operator or model."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--record-type", required=True, choices=[t.value for t in RecordType])
    parser.add_argument("--selection", type=Path, help="Local model answer JSON.")
    args = parser.parse_args()
    try:
        dto = ResearchInput(prompt=args.prompt, target_record_type=args.record_type,
                            capture=read_bounded(args.capture, MAX_CAPTURE_BYTES))
        if args.selection is None:
            payload = read_evidence(dto).ballot(dto)
        else:
            decision = Selection.model_validate_json(read_bounded(args.selection, 4096))

            async def select(ballot: dict) -> Selection:
                if decision.ballot_id != ballot["ballot_id"]:
                    raise ValueError("Stale model answer.")
                return decision

            result = asyncio.run(collect(dto, select))
            payload = [entry.model_dump(mode="json", exclude_none=True)
                       for entry in ResearchPreprocessor().preprocess(result)]
    except (OSError, TypeError, KeyError, ValueError):
        parser.exit(2, "Invalid capture, input or selection. See the collector README.\n")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
