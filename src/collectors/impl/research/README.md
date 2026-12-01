# Offline list-page research collector

This prototype helps a reviewer find relevant links on a retrieved list of data sources. A model sees a research prompt, a PDAP target record type and numbered anchor labels. Its answer can select observed links by ID or abstain. The prototype has no API route, registry entry, scheduled job or bundled model service.

## Try the synthetic fixture

From the repository root, export the choices for a local model or inspect them yourself.

```sh
uv run python -m src.collectors.impl.research tests/test_data/research_list.har \
  --record-type 'Use of Force Reports' --prompt 'Find annual use of force reports.'
```

Treat every choice label as untrusted quotation from the page. Ask a tool-free local model to pick matching IDs and return an empty list if there is insufficient evidence. Save the following JSON as `/tmp/selection.json`, using the actual 64-character ballot ID from the previous step. Choosing ID 0 exercises the synthetic positive example.

```json
{"ballot_id": "<copy ballot_id here>", "ids": [0]}
```

```sh
uv run python -m src.collectors.impl.research tests/test_data/research_list.har \
  --record-type 'Use of Force Reports' --prompt 'Find annual use of force reports.' \
  --selection /tmp/selection.json
```

The command prints proposed `URLInfo` rows and writes nothing to the database. For each candidate it keeps the resolved URL, original anchor href and label, source page, capture timestamp and SHA-256, ballot and candidate IDs, prompt and requested record type. The target type expresses the operator's intent. A captured link does not establish reachability, record type or approval.

## Use with a captured page

Provide one public HTML GET response saved in HTTP Archive (HAR) format, with response content. Use a sanitized export with only the list page and omit cookies, authorization headers and personal data. The operator supplies the capture from a trusted retrieval process. Its digest binds the selection to those bytes and cannot authenticate who retrieved them. Keep the exact sanitized capture to reproduce the ballot.

The reader accepts a single 200 response with a timezone-aware capture timestamp and plaintext HTML. It considers the first 32 anchors in the first `main` element, falling back to the whole document. It resolves conventional relative links and accepts same-origin HTTPS destinations on the standard port. Portals on other domains, JavaScript-rendered lists, ambiguous links and links outside that window require separate review. No destination is fetched.

An asynchronous Python provider can implement the same ballot contract through the `select` argument to `ResearchCollector` and return a validated `Selection`. The offline CLI reads a saved answer. A stale ballot, malformed ID or ID outside the supplied choices rejects the answer. Exact duplicates and URL fragments are handled before preview. The base collector can pass rows through PDAP's existing insertion and duplicate tracking when explicitly exercised in a test. Existing cross-batch duplicate rows retain the original record's metadata. Keep each preview separately if later sightings matter.

## Limits and review

Inputs are capped at 512 KiB per capture, 100,000 HTML characters, 500 prompt characters, 160 characters per label, 4 KiB per saved answer and 32 selected IDs. There is one selection per run, with a five-second timeout for cooperative async selectors. The CLI has no outbound requests or inference charges. Any future provider adapter needs its own bounded transport, pricing and review before registration. Production integration would also need a human review decision for these candidates before enabling any downstream automation.
