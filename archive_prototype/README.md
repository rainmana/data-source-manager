# RFC for independent custody of selected data-source captures

**Decision requested.** Keep the Internet Archive (IA) as a public discovery and replay service. Consider a small private collection of approved public files where loss of a linked asset would matter. A pilot needs a named custodian, a retention and removal policy, a tested restore path and a monthly budget. The deliverable here is an offline experiment. [Independent archive issue #475](https://github.com/Police-Data-Accessibility-Project/data-source-manager/issues/475)

## What Source Manager already does

The scheduled IA probe queries CDX and stores the Wayback URL, remote digest and reported length. The save task selects previously probed HTTP 200 URLs with no recent successful upload, submits the URL to Save Page Now, polls the job and records the upload time. The CDX collector also discovers archived URLs by domain. The Data Sources App sync already carries the Wayback link. A CDX digest describes a remote capture. It does not demonstrate that PDAP holds a restorable copy. [Client](../src/external/internet_archives/client.py) · [Scheduled tasks](../src/core/tasks/scheduled/impl/internet_archives/) · [Crawler](../src/collectors/impl/internet_archive/crawler.py) · [Sync query](../src/core/tasks/scheduled/impl/sync_to_ds/impl/data_sources/add/queries/get.py)

In #378 a maintainer describes an archived landing page whose linked spreadsheet was missing, and recommends linking users to Wayback's explorer. A PDAP holding could preserve a **separately selected file** in that case. Keep the link to the original source and treat each capture as an observation of it. [Issue #378 and discussion](https://github.com/Police-Data-Accessibility-Project/data-source-manager/issues/378)

## Try the local experiment

From the repository root, run the demo with Python 3.11 or later. Run its tests with the project's pytest environment.

```sh
python archive_prototype/store.py
uv run python -m pytest --noconftest -q tests/automated/unit/test_archive_prototype.py
```

The demo uses two dated observations of the same synthetic CSV. It prints the verified length (26 bytes) and SHA-256 for each, then reports `2 captures, 1 stored payload`. It uses a private temporary directory on a local filesystem supporting hard links. Each receipt records the supplied requested and final URLs, UTC timestamp, status, media type, byte length and SHA-256. An identical retry converges on the same receipt. A different URL or capture time preserves a separate observation even when the payload matches.

The writer stages complete files, links them into place and checks existing bytes on a collision. Restore verifies the receipt against its identifier, then the exact body against the recorded size and digest. Names come from SHA-256, including a digest of the serialized receipt. The experiment accepts at most 8 MiB of caller-supplied body and 16 KiB of receipt, in memory. It assumes a trusted private directory and trusted capture metadata. A crash between writing the body and the receipt can leave an unreferenced body. Power-loss durability, adversarial writers, network capture, replicas and garbage collection require separate work.

## Proposed preservation format and restore

- Stream the selected HTTP response to a bounded staging file and hash the content-encoded entity bytes before text parsing or content decompression. Record the original and final URL, redirect chain, UTC observation time, status, approved response headers including content encoding, capture tool/version, and payload digest/length. Keep the exact supplied body and note at which layer bytes were captured. Cap response size, duration, redirect hops and per-period total bytes before enabling collection. Use reviewed public-network egress controls on every hop.
- Use an established WARC 1.1 writer for exchange and replay. Retain the HTTP message in a WARC response record, with target URI, record ID, capture date and appropriate block/payload digests. Record intermediate redirect exchanges separately and associate them with the capture. A payload alone cannot reconstruct HTTP headers. Keep versioned manifests of admitted captures and references. For an offline handover, BagIt SHA-256 manifests support checking payload and tag files. Test independent reader interoperability before promising WARC export. [WARC 1.1](https://iipc.github.io/warc-specifications/specifications/warc-format/warc-1.1/) · [BagIt RFC 8493](https://www.rfc-editor.org/rfc/rfc8493.html)
- Address canonical payloads by SHA-256 across captures and retain separate provenance for every observation. If applying lossless compression at rest, measure savings on representative synthetic CSV/HTML and already-compressed PDF/ZIP. Verify decoded bytes against the canonical digest. For packaged WARC, consider gzip per record for indexed retrieval. Account for the extra bytes if both the native archive and WARC export are retained.
- Use a stable capture identity for retry, and publish receipts only after a completed payload write. Test conditional creation, streaming multipart completion, bounded retries and cleanup on the chosen S3-compatible backend. Keep access private. Authorize reads against the capture's access policy before resolving its digest. Verify SHA-256 after restore on a separate host and periodically exercise both replicas. Multipart ETags vary by backend and upload method.
- Keep a separately protected inventory of expected receipt digests and an audit trail of who admitted a capture. A party able to replace both content and the trusted inventory can present different bytes consistently. TinyBrain v4 verifies observation bytes against stored size and digest and limits inline artifacts to 1 MiB. That fixity check transfers to this experiment. For independently sized archival bodies, keep the bytes outside the provenance catalog. [TinyBrain v4 implementation](https://github.com/rainmana/tinybrain/blob/a59295efd4dd3220d62182a2f5c1891f71a04b28/v4/src/store.rs)

## Cost of retaining a private copy

Illustrative USD per month at published retail rates checked November 30, 2026. Each row uses **average physical storage after compression and deduplication**, including receipts, held for a full billing period. Figures use nominal decimal TB (1,000 GB), one cloud copy, and ignore free storage allowances, requests, bandwidth, taxes and discounts. Provider billing units, region and term can change an invoice.

| Average retained per copy | R2 Standard at $0.015/GB | B2 at $6.95/TB/30 days | Wasabi from $7.99/TB, 1 TB minimum |
| --- | ---: | ---: | ---: |
| 0.1 TB | $1.50 | $0.70 | $7.99 |
| 1 TB | $15.00 | $6.95 | $7.99 |
| 10 TB | $150.00 | $69.50 | $79.90 |

R2 Standard lists $4.50/million Class A writes and $0.36/million Class B reads, with free monthly allowances and direct R2 egress. B2 includes egress up to 3× average monthly storage and lists $0.01/GB beyond that. Check transaction classes for the selected API. Wasabi's pay-as-you-go plan has a 90-day minimum storage duration. Early removal can still incur charges. Check its egress and API use policies for the proposed workload. [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/) · [Backblaze B2 pricing](https://www.backblaze.com/cloud-storage/pricing) · [Wasabi pricing](https://wasabi.com/pricing)

For example, 100 GB of **new unique stored bytes** per month and a rolling 12-month retention give about 1.2 TB per copy at steady state. A B2 and R2 copy together would cost about $26.34/month for storage at these rates. Add manifest growth, temporary exports, retained versions, periodic full restore reads and transfer outside free allowances. Model unique-byte growth and capture count separately because unchanged records still generate receipts.

Local or donated disks can reduce vendor fees. Budget for replacement media, electricity, independent backup, operator time and verified restores. Donated object storage also requires a written export window, jurisdiction and deletion terms, access revocation and a plan for donor withdrawal. Keep encryption keys in PDAP custody and require an independently recoverable copy before relying on a donor.

## Admission, removal and a pilot decision

1. Have a reviewer select specific records with a documented public-interest purpose, redistribution basis and retention period. Start with synthetic data for format and restore trials. Exclude authenticated sources, signed URLs, cookies, identifying case details and data involving minors from an initial pilot. Review redirects, URLs, filenames, headers and bodies for sensitive content before any external copy. Preserve admitted originals privately and give any separately approved redaction its own digest.
2. Assign an owner for takedown requests. On receipt, restrict access to the capture and its derivatives, check for other references to the payload, and review whether suppression must cover the underlying bytes everywhere. Account for shared references, authorized holds, storage versions, exported WARCs, replicas and delayed backup expiry. Record the disposition and prevent a restore or recrawl from silently reintroducing removed content. Coordinate separately with IA for copies it controls.
3. Choose expiry and review dates per collection. Inventory expiring, held and unreferenced objects before any deletion. Agree on a spending limit and pause ingestion at the limit. Before a real pilot, demonstrate restore from an independent copy, a simulated takedown across shared references, and an exit from the donor/provider. The experiment incurs local CPU and temporary disk use only.
