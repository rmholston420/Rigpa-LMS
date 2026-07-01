# Deterministic §7 fixture corpus

**Spec:** `phase-04-gnosis-plugin.md` §7 line 114 + 268 — ≥20 deterministic
`SearchResult` fixtures for the pipeline integration test.

**Consumer:** `plugins/gnosis/tests/test_pipeline_integration.py` (Slice
4.M-a, D27).

## Layout

Each `*.json` file is one `SearchResult` payload. Files are grouped
into five buckets by domain (4 per bucket = 20 total):

| Prefix | Domain | Source | Rows |
|--------|--------|--------|-----:|
| `wiki-*` | `en.wikipedia.org` | `open_web` | 4 |
| `arxiv-*` | `arxiv.org` | `open_web` | 4 |
| `dw-*` | `www.dharmawheel.net` | `knowsys` | 4 |
| `lh-*` | `www.lotsawahouse.org` | `open_web` | 4 |
| `mem-*` | `gnosis-memory.rigpa.local` | `memory` | 4 |

Five distinct domains ensure the VALIDATE multi-source corroboration
gate (`_MIN_CORROBORATING_DOMAINS = 2`) is satisfiable when the
integration test cites two rows from independent domains.

## Constraints

- Every file's `retrieved_at` is pinned to `2026-07-01T12:00:00+00:00`
  so pytest re-runs are hash-stable.
- `raw_embedding` is intentionally `null` — VALIDATE re-embeds via the
  injected embedding service at test time.
- No stray keys are permitted (`SearchResult.model_config.extra ==
  "forbid"`). To regenerate, run `/tmp/rigpa-pr22/gen_fixtures.py`.

## Extending

Do not delete existing rows — the integration test's citation URLs are
pinned to `wiki-rigpa-01.json` and `lh-longchenpa-14.json`. Additional
domains or rows can be appended freely.
