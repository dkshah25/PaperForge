# Agent integration contract

PaperForge owns workflow state. The agent owns research interpretation and artifact
creation. It must have repository file access, command execution, primary-source web
retrieval, and image inspection. An ordinary text-completion API without these tools
cannot carry out the contract.

## Process boundary

- Launch the configured JSON argv with `shell=False`, cwd = repository.
- Send the complete stage prompt to stdin; close stdin at end.
- Environment: PAPERFORGE_TASK (Markdown path), PAPERFORGE_RUN (run root),
  PAPERFORGE_RECEIPT (expected JSON receipt path).
- Standard output and stderr are captured under logs; exit nonzero on failure.
- The stage has a configurable timeout. Resource/monetary limits are agent-side.
- Read AGENTS.md. Use configured permissions. Never publish automatically.
- Receipt goes last, with exact stage, input_digest, outputs from the prompt.

Example receipt (values copied from the actual task):

```json
{
  "stage": "plan",
  "input_digest": "COPY_ACTUAL_TASK_DIGEST",
  "outputs": ["protocol.json", "repository_inventory.json", "research_brief.md"]
}
```

Each task provides its exact required outputs and audit contract. The engine parses all
JSON outputs, opens required PDFs and verifies audit structures. It does not accept stdout
as a substitute for files. No private reasoning is requested or stored.

## Stable issue identity

Use the same issue ID across rounds. Report `resolved` explicitly only after verifying
the repaired artifact; omission is not resolution. Disputes remain blocking until resolved
with evidence. Original severity and audit rationale should appear in the Markdown report.

The audit JSON contains skill, input_digest, coverage_complete, unverified_count, checks,
and issues. Checks require a status, name, reason, and existing relative evidence_path.
Issues require id, severity, status, location, finding, evidence, and fix. See generated
audit task for allowed enums. All checks must pass or be justifiably not applicable.

## PDF JSON contract

The native extractor creates schema_version 1.0, paper_id, pdf_sha256, parser/version,
page_count, pages (text, geometry, text/image blocks, render filename, OCR flag), warnings,
quality, and initially empty sections/tables/figures/equations/references/footnotes/
supplements arrays. Render filenames resolve inside `<paper_id>_pages/`, adjacent to JSON.

Enrich without destroying raw extraction. Recommended entries:

- sections: id, heading, level, parent_id, paragraphs, page spans;
- tables: id, caption, page, bbox, columns, rows/cells, units, footnotes, extraction_status;
- equations: id, page, bbox, raw_text, verified_latex or null, verification_status;
- figures: id, caption, page, bbox, asset_path, accessibility_description;
- references: id, raw_text, verified identifiers/metadata, citation occurrence locators;
- footnotes/supplements: id, page or URL, text/content path, access status.

Do not invent missing structure. Images plus text are loss-preserving references, not a
claim that table cells and equations were semantically reconstructed. Use partial status
until reconciliation is complete. Every successful PDF gets a row in extraction_review
with its exact hash, pages checked, problems and status. The readiness gate checks these
against the current PDF and parser output.

## Original results

Map every result to measured artifacts, parameters, dataset versions/hashes, split,
seeds, hardware and command. Imported literature numbers map to paper/version/page.
Proposed behavior must remain proposed; source code existing is not evidence of a result.

## Review-specific integrity

Record search cutoff, eligibility, screening stages and exclusions. Use actual counts.
Do not label multiple calls to one model as independent human screening. Do not combine
incommensurate effect sizes. Adapt reporting guidance to review type and domain.
