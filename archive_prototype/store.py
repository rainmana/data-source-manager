"""Private, local proof of byte custody for small synthetic captures."""

import hashlib
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

MAX_BODY_BYTES = 8 * 1024 * 1024
MAX_RECEIPT_BYTES = 16 * 1024


def _verified_read(directory: Path, digest: str, limit: int) -> bytes:
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Invalid SHA-256 identifier")
    with (directory / digest).open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Stored bytes failed verification")
    return data


def _publish(directory: Path, digest: str, data: bytes) -> None:
    """Publish complete files without overwriting an existing object."""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=directory) as staged:
        staged.write(data)
        staged.flush()
        try:
            os.link(staged.name, directory / digest)
        except FileExistsError:
            _verified_read(directory, digest, len(data))


def capture(
    root: Path,
    body: bytes,
    *,
    requested_url: str,
    final_url: str,
    captured_at: datetime,
    status: int,
    content_type: str,
) -> str:
    """Record supplied response bytes and return the capture receipt's digest."""
    if captured_at.utcoffset() is None:
        raise ValueError("A capture requires a timezone-aware timestamp")
    if len(body) > MAX_BODY_BYTES:
        raise ValueError("Body size limit exceeded")
    body_digest = hashlib.sha256(body).hexdigest()
    receipt = {
        "version": 1,
        "requested_url": requested_url,
        "final_url": final_url,
        "captured_at": captured_at.astimezone(UTC).isoformat(),
        "status": status,
        "content_type": content_type,
        "length": len(body),
        "sha256": body_digest,
    }
    encoded = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
    if len(encoded) > MAX_RECEIPT_BYTES:
        raise ValueError("Receipt size limit exceeded")
    capture_id = hashlib.sha256(encoded).hexdigest()
    _publish(root / "objects", body_digest, body)
    _publish(root / "captures", capture_id, encoded)
    return capture_id


def restore(root: Path, capture_id: str) -> tuple[dict, bytes]:
    """Verify both the receipt and payload before returning either."""
    receipt = json.loads(_verified_read(root / "captures", capture_id, MAX_RECEIPT_BYTES))
    body = _verified_read(root / "objects", receipt["sha256"], MAX_BODY_BYTES)
    if receipt["length"] != len(body):
        raise ValueError("Receipt and payload lengths differ")
    return receipt, body


def demo() -> None:
    """Record and restore two synthetic observations in a temporary directory."""
    body = b"period,count\r\n2026-Q1,17\r\n"
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        for day in (1, 2):
            capture_id = capture(
                root, body, requested_url="https://example.invalid/reports",
                final_url="https://example.invalid/counts.csv",
                captured_at=datetime(2026, 1, day, tzinfo=UTC),
                status=200, content_type="text/csv",
            )
            receipt, original = restore(root, capture_id)
            if original != body:
                raise ValueError("Restored bytes differ from fixture")
            print(f"{receipt['captured_at']}  {len(original)} bytes  SHA-256 {receipt['sha256']}")
        print(f"{len(list((root / 'captures').iterdir()))} captures, "
              f"{len(list((root / 'objects').iterdir()))} stored payload")


if __name__ == "__main__":
    demo()
