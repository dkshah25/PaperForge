# JSON Schemas

PaperForge v0.2.0 ships JSON Schema files under `src/paperforge/resources/schemas/`:

- `result_manifest.schema.json`: validates `evidence/result_manifest.json` (`results[]` with `id`, `file`, `sha256`, optional `claim_id`, `command`, `parameters`).
- `visual_checks.schema.json`: validates `evidence/visual_checks.json` (`pages[]` with `page` >= 1, `status` in `["pass", "fail"]`, optional `notes`).

## Key Artifact Contracts

- `evidence/claims.json`: `claims[]` with `id`, `text`, `kind` (`literature|measured|proposed`), `source_id`, `locator` (must include page number for `literature`), `support`, `evidence_path`, optional `quote` and `paraphrase`.
- `evidence/citation_ledger.json`: `references[]` with `key`, `metadata_url`, `claims[]`, and either `doi`, `arxiv_id`, or `unresolvable_reason`.
- `repairs/round-NN.json`: `fixes[]` (`issue_id`, `status` in `fixed|disputed|blocked`, `verification_evidence`), `changed_files[]`, `manuscript_sha256`.
