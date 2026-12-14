# Architecture

```mermaid
flowchart TD
    A[Repository and protocol] --> B[Discovery and screening]
    B --> C[PDF corpus and extraction]
    C --> D[Evidence and manuscript]
    D --> E[Compile and render]
    E --> F[Four audits]
    F --> G{Quality gates}
    G -->|Issues| H[Repair and verify]
    H --> E
    G -->|First clean round| F
    G -->|Two clean rounds| I[Author review]
```

All agent stages are sequential. The implementation does not spawn parallel agents.
Each audit receives a fresh subprocess invocation and the same frozen artifact digest.

| Component | Responsibility |
|---|---|
| `cli.py` | Init, run, status, recheck, PDF import, export |
| `engine.py` | Stage machine, agent adapter, compilation, snapshots, audit gates |
| `literature.py` | OpenAlex/arXiv, deduplication, selection validation, download, extraction |
| `network.py` | Public URL validation, redirects, bounded fetches and retries |
| `prompts.py` | Stage instructions, full audit integration and structured contracts |
| `io.py` | Atomic JSON writes, locks, hashes, path containment, event history |
| `resources/skills/` | Exact user-supplied skill content |

Stages: plan → discover → screen → ingest → evidence → draft → build → audit.
A failed audit leads to repair → build → audit. A clean round leads to a second complete
audit round. Missing tools or unavailable external evidence produce a blocked state.

Native search candidates are expanded by the screening agent using domain sources and
citation chasing. Deduplication normalizes DOIs, arXiv version IDs, then titles. Cross-ID
preprint/published relationships and near-duplicate titles require the screening agent.
A shared study family is not automatically the same publication or independent evidence.

## Finishing criteria

- All required artifacts exist and parse.
- Compilation succeeded; no recorded undefined references or overfull boxes remain.
- Current manuscript PDF and source match the build receipt hashes.
- Every included full text is available and extraction review covers all its pages.
- Citation and claim ledgers report verified support.
- Four complete audit reports, zero unverified count, no failed checks.
- No unresolved issue of any severity, including historical issues omitted in later reports.
- Two clean rounds on unchanged scientific artifacts.

These are consistency and workflow gates. Agent assertions still need scientific human
oversight. Evidence files cannot mechanically prove that a reviewer inspected every pixel
or that a source supports a subtle causal claim.

## Resume and change handling

State is saved after each stage and each auditor. An interrupted agent stage has a pending
task digest and can be continued manually. Reports, repairs and events are retained.
`recheck` starts a new build and audit sequence and resets the clean-round count.
The maximum-round budget can be raised without changing scientific artifacts.

Use a new run when changing the review protocol or expanding the corpus after screening.
This release does not implement general dependency-graph rollback to arbitrary earlier stages.

## Extension points

Add discovery providers to literature.py and config validation. Use a service adapter for
GROBID if automated TEI normalization is needed. Replace the subprocess command for another
agent. Add explicit formal schemas and richer extraction benchmarks before scaling to
large production corpora. Extend file-hash manifests for domain-specific binary data.
