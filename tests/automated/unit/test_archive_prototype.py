"""Offline checks for the standalone archival experiment."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest

from archive_prototype.store import MAX_BODY_BYTES, MAX_RECEIPT_BYTES, capture, restore

BODY = b"period,caf\xc3\xa9\r\nQ1,17\r\n\x00"
REQUESTED = "https://example.invalid/records"
FINAL = "https://example.invalid/2026/counts.csv"


def _capture(root: Path, body: bytes = BODY, day: int = 1) -> str:
    return capture(
        root, body, requested_url=REQUESTED, final_url=FINAL,
        captured_at=datetime(2026, 1, day, tzinfo=UTC),
        status=200, content_type="text/csv",
    )


def test_distinct_observations_share_verified_bytes(tmp_path: Path) -> None:
    """Keep each observation and every byte, including CRLF and NUL."""
    first = _capture(tmp_path)
    second = _capture(tmp_path, day=2)
    assert second != first
    receipt, body = restore(tmp_path, first)
    assert body == BODY
    assert receipt["requested_url"] == REQUESTED
    assert receipt["final_url"] == FINAL
    assert receipt["status"] == 200
    assert receipt["content_type"] == "text/csv"
    later, same_body = restore(tmp_path, second)
    assert same_body == BODY
    assert later["sha256"] == receipt["sha256"]
    assert later["captured_at"] != receipt["captured_at"]
    assert len(list((tmp_path / "objects").iterdir())) == 1
    changed = _capture(tmp_path, body=b"different")
    assert restore(tmp_path, changed)[1] == b"different"
    assert len(list((tmp_path / "objects").iterdir())) == 2


def test_concurrent_retry(tmp_path: Path) -> None:
    """Retries converge on complete files."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(_capture, [tmp_path] * 8))
    assert len(set(receipts)) == 1
    assert restore(tmp_path, receipts[0])[1] == BODY
    assert len(list((tmp_path / "captures").iterdir())) == 1
    assert len(list((tmp_path / "objects").iterdir())) == 1


def test_damaged_payload(tmp_path: Path) -> None:
    """Refuse equal-length corrupted data during both restore and reuse."""
    capture_id = _capture(tmp_path)
    blob, = (tmp_path / "objects").iterdir()
    blob.write_bytes(b"X" * len(BODY))
    with pytest.raises(ValueError, match="verification"):
        restore(tmp_path, capture_id)
    with pytest.raises(ValueError, match="verification"):
        _capture(tmp_path, day=2)
    assert len(list((tmp_path / "captures").iterdir())) == 1


def test_damaged_receipt(tmp_path: Path) -> None:
    """Check the receipt before following its payload reference."""
    capture_id = _capture(tmp_path)
    (tmp_path / "captures" / capture_id).write_bytes(b"{}")
    with pytest.raises(ValueError, match="verification"):
        restore(tmp_path, capture_id)


def test_size_cap(tmp_path: Path) -> None:
    """Oversized synthetic bodies produce no archive files."""
    with pytest.raises(ValueError, match="size limit"):
        _capture(tmp_path, body=b"x" * (MAX_BODY_BYTES + 1))
    assert not list(tmp_path.iterdir())


def test_capture_lookup_requires_digest(tmp_path: Path) -> None:
    """Only full lowercase SHA-256 identifiers address captures."""
    with pytest.raises(ValueError, match="identifier"):
        restore(tmp_path, "../elsewhere")


def test_oversized_receipt(tmp_path: Path) -> None:
    """Reject unsupported metadata before publishing a payload."""
    with pytest.raises(ValueError, match="Receipt size limit"):
        capture(
            tmp_path, BODY, requested_url=REQUESTED, final_url=FINAL,
            captured_at=datetime(2026, 1, 1, tzinfo=UTC), status=200,
            content_type="x" * MAX_RECEIPT_BYTES,
        )
    assert not list(tmp_path.iterdir())
