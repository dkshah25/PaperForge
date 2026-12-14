# Validation record

Validation date: 14 December 2026. Python 3.14.5 on Windows 11 (local `pdflatex` / MiKTeX 25.12).

## Executed

- Standard-library unittest suite (`tests/test_pipeline.py`, `tests/test_phase1.py` through `tests/test_phase6.py`): 56+ tests covering:
  - Deterministic snapshots, `SOURCE_DATE_EPOCH`, `os.walk` pruning, repair stagnation.
  - Auditor isolation (`audits/round-NN/candidate/`, `work/`, `evidence_path` containment).
  - Ingestion recovery (`retry-ingest`, `abstract_only_accepted` gating).
  - Structured LaTeX/BibTeX build log parser (`overfull_threshold_pt`, `build_ignore_patterns`).
  - Exception hardening (malformed/truncated/BOM JSON, traceback logging, `KeyboardInterrupt` unlock).
  - Provider robustness (`OPENALEX_MAILTO`, `Retry-After`, cross-host redirect header stripping).
  - Deterministic verification (`verify.py`: `\cite`/`.bib`/ledger consistency, Crossref/OpenAlex DOI checks, retraction flags, cross-references, `result_manifest.json`, `visual_checks.json`, quote/numeric spot-check, engine-derived readiness, repair contract).
  - Convergence (`waive`, issue fingerprinting, `summary.md`, `disputes.md`, oscillation detection, `agent_commands`).
  - Literature scale (abstract reconstruction, cross-ID merge, batched screening, compact `.md` + `.json.gz`, Unpaywall).
  - Operations (atomic stage commit, lock liveness, exit codes `0/2/3/4`, `doctor`, `export --include-evidence` + `MANIFEST.json`).
  - Adversarial agent suite (`tests/adversarial_agent.py`), fuzzing, and golden log fixtures.

## Not claimed

- **Unpiloted**: No live unattended run with a real coding agent and live OpenAlex/arXiv/Crossref APIs was executed in this release (`docs/PILOT.md`).
- Engine checks verify structure, identifiers, hashes, and text presence; they do **not** verify scientific truth.
- `test_symlink_escape` is skipped on unprivileged Windows when `os.symlink` raises `WinError 1314`.
