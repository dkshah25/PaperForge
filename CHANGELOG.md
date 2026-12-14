# Changelog

## [0.2.0] - 2026-12-14

### Phase 1: Run-stoppers
- **Deterministic snapshots**: `snapshot()` now hashes only source-of-truth inputs using `os.walk` with `IGNORE` directory pruning, excludes derived TeX build artifacts (`main.pdf`, `*.aux`, `*.log`, `previews/`, `build_checks.json`, etc.), and sets `SOURCE_DATE_EPOCH` and `FORCE_SOURCE_DATE=1` during `build()`.
- **Auditor isolation**: Each audit invocation copies the frozen candidate into `audits/round-NN/candidate/` and provides `audits/round-NN/work/` for scratch/evidence files; `validate_report()` enforces that every `evidence_path` lies under `audits/round-NN/`.
- **Ingestion recovery**: `ingest()` blocks with an explicit list of any unresolved included records; added `paperforge retry-ingest RUN` to retry only unresolved records and resume; added `full_text_status: "abstract_only_accepted"` with mandatory `full_text_reason` (allowed only for review types and gated on `readiness.json` `abstract_only_disclosed`).
- **Build checker**: Replaced single-regex log check with structured `parse_build_logs()` across `main.log`, `build.log`, and `main.blg`, with configurable `overfull_threshold_pt` (default `1.0`) and `build_ignore_patterns`.
- **Exception hardening**: Added JSON shape validation in `io.read()`, traceback logging to `logs/`, `Blocked` wrapping for unexpected stage exceptions, and `KeyboardInterrupt` handling (`status="interrupted"`, lock released).
- **Provider robustness**: `merge()`/`openalex()` skip and log malformed records into `search_log.json` `"skipped"`; added `OPENALEX_MAILTO` polite-pool support, `Retry-After` handling on HTTP 429, and stripping of auth headers on cross-host redirects.

### Phase 2: Deterministic verification
- **Citation integrity (`verify.py`)**: Parses `\cite`-family commands in `paper/*.tex` and `references.bib`, enforces key consistency with `citation_ledger.json`, verifies DOIs via Crossref/OpenAlex with disk caching, flags retractions, and ignores self-declared ledger status.
- **Cross-reference & schema validation**: Validates `claims.json` `source_id` against `corpus.json`, `locator` page bounds, `measured` claims against `result_manifest.json` file hashes, `visual_checks.json` page coverage, and ships JSON Schemas under `resources/schemas/`.
- **Engine-derived readiness**: Computes `unverified_claims`, `unverified_references`, and `missing_extractions` in Python and rejects mismatches with `readiness.json`.
- **Repair contract enforcement**: Enforces `repairs/round-NN.json` coverage of all open issues, `verification_evidence` existence, `manuscript_sha256` match, and `changed_files` consistency with snapshot diff.
- **Quote/numeric spot-check**: Verifies quoted spans and numeric values in literature claims against cited page text in `literature/json/`.

### Phase 3: Audit convergence
- **Waivers**: Added `paperforge waive RUN KEY --reason ... --author ...` for `minor`/`nit` issues only (never `critical`/`major`/`moderate`), recorded in `waivers.json` and `events.jsonl`, and surfaced in `gate.json`.
- **Stable issue identity**: Added issue fingerprinting (`skill|location|finding`), ID-drift linking (`superseded`), 2-round `disputed` deadlock detection (`disputes.md`, `needs_author_decision`), and oscillation detection.
- **Convergence reporting**: Writes `audits/round-NN/summary.md` after each audit round with severity counts and new/recurring/resolved/waived/oscillation status.
- **Per-stage agents**: Added `agent_commands` and `agent_timeouts` config support and `self_grading_warning` in `paperforge status`.

### Phase 4: Literature quality and scale
- **Rich discovery metadata**: Reconstructs OpenAlex `abstract_inverted_index`, captures arXiv `summary`, `venue`, `work_type`, `publication_status`, `citation_count`, `is_retracted`, `language`, and `license`; cross-identity `merge()` fills missing fields and records `match_reason` and `version_family`.
- **Batched screening**: Added `prepare_screening_batches()` with query-term/citation/recency pre-ranking, configurable `max_candidates` (default 600) and `screening_batch_size` (default 60).
- **Compact corpus**: `extract()` emits `literature/text/<id>.md` with page markers and table flags, writes `.json.gz` alongside JSON (with transparent `io.read()` support), and enforces PDF page/size limits.
- **Unpaywall**: Added optional `unpaywall_lookup()` when `UNPAYWALL_EMAIL` is set.

### Phase 5: Reliability and operations
- **Atomic stage commit**: `pending.json` is unlinked only after `state.json` is persisted, making resume idempotent after mid-commit crashes.
- **Lock with liveness**: `run.lock` stores `pid`, `hostname`, and `started_at`; auto-clears dead PIDs on the same host and supports `paperforge run --force-unlock`.
- **Distinct exit codes**: `0` done/advanced, `2` error/blocked, `3` awaiting manual agent task, `4` needs author decision.
- **Init & doctor**: `paperforge init` appends `.paperforge/` to `.git/info/exclude` and supports `--agent-command-file`; added `paperforge doctor`.
- **Export**: Added `--include-evidence`, `MANIFEST.json` (hashes, version, sanitized config, waivers), `limitations.md`, and `export_status` (`ready` vs `incomplete`).
- **Packaging**: Updated `pyproject.toml` to `0.2.0` with `py.typed`, `resources/**/*` package-data, ruff/mypy config, and GitHub Actions CI workflow.

### Phase 6: Tests
- Added `tests/adversarial_agent.py` and `tests/test_phase6.py` covering adversarial agent modes (timeout, nonzero exit after receipt, malformed JSON, wrong receipt outputs, manuscript tampering during audit, scratch in `evidence/`), path-containment/merge fuzzing, provider edge fixtures, and golden build-log fixtures.
