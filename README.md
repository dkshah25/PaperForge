# PaperForge

**Repository → literature corpus → evidence → manuscript → audit → repair.**

PaperForge is a Python command-line orchestrator for research papers and narrative,
scoping, and systematic reviews. Run it against an existing repository. A configured
coding agent supplies scientific judgment, web verification, writing, and repairs;
Python handles persistent state, acquisition, extraction, compilation, and release gates.

Version 0.2.0 is a hardened orchestrator (currently unpiloted), not an autonomous scientist or a
promise of publication. No manuscript or live scientific review is included in this repository.

## What is implemented

- OpenAlex and arXiv discovery, explicit search limits, saved raw responses and failures.
- Local PDF imports, DOI/title deduplication, stable paper IDs and provenance.
- Public PDF retrieval with byte limits, retries and redirect checks.
- Page-level full-text JSON, geometry, rendered page images and optional OCR.
- Agent tasks for search expansion, relevance screening, semantic extraction verification,
  claim/source mapping, synthesis, LaTeX writing and substantive revision.
- The four supplied skills bundled intact: citation-inquisitor, figure-auditor,
  brutal-paper-reviewer, ruthless-paper-auditor, including their scripts/checklists.
- Native LaTeX compilation, PDF rendering and checks for unresolved references/overflow.
- Four separate audit invocations per round, persistent issue history, strict checks,
  two clean rounds, hashes to reject stale audits, bounded repair cycles and resume.
- Portable JSON-argv adapter for an existing coding agent; a manual task-file mode.
- Publication export that omits downloaded third-party PDFs and full-text JSON.

## Install

Python 3.10+ is required. From this directory:

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell instead: .venv\Scripts\Activate.ps1
python -m pip install -e .
paperforge --help
```

Install a working TeX distribution with `latexmk`, `pdflatex`, BibTeX and the chosen
venue packages. Alternatively set `build_command` in the run config to
`["tectonic", "--keep-logs", "main.tex"]` after installing Tectonic. The builder is run
inside the run's `paper/` directory. For OCR install Tesseract and the needed language
files; use `--ocr`. OCR errors remain visible, never silently become verified text.

For unattended operation, install and authenticate a coding agent that can edit files,
execute commands, search/open the web, and inspect images. Agent credentials stay in its
own environment/configuration. PaperForge does not supply a model or subscription.
OpenAlex pagination may require `OPENALEX_API_KEY`; configure it in your environment.
API limits and provider availability vary; all retrieval failures are recorded.

## Start a research paper

Example for Codex CLI (check your installed `codex exec --help`):

```bash
paperforge init --repo /path/to/project --name first-paper \
  --type research --topic "Your precise research question" \
  --agent-command '["codex","exec","--sandbox","workspace-write","-"]'
paperforge run /path/to/project/.paperforge/first-paper
```

This uses the agent's configured model. It sends each stage prompt on stdin, starts a
new invocation per stage, and leaves the host's sandbox/permission settings in force.
Enable web search/access in your agent's supported configuration; the research tasks
require it. A sandbox blocking a needed command causes an explicit blocker. For a
non-Git directory, a Codex version may require its `--skip-git-repo-check` option.
Run on a branch or working copy: research repairs may change project source code.

On PowerShell, JSON argument quoting can differ. Use manual init without
`--agent-command`, then edit `agent_command` in the generated config.json to the JSON
array shown above. This avoids shell-quoting ambiguity.

Omit `--topic` to let the planning stage infer a question from the repository. Provide
`--venue` if you have a target venue. The agent must verify its actual template and
requirements; there is no automatic 'IEEE perfect' claim.

For a review:

```bash
paperforge init --repo /path/to/project --name survey \
  --type systematic-review --topic "Your bounded review question" \
  --agent-command '["codex","exec","--sandbox","workspace-write","-"]'
paperforge run /path/to/project/.paperforge/survey
```

Other modes: `narrative-review`, `scoping-review`. Do not label a narrative survey as
systematic just for prestige. The agent is instructed to use type-appropriate methods.

## Manual mode and other agents

Omit `--agent-command`. `paperforge run RUN` writes a task under `RUN/tasks/`, prints its
path and exits 2. Ask your coding agent to execute that file. It writes outputs and the
specified receipt. Run the same command to validate outputs and advance. This is also
useful when your editor's agent has no unattended CLI.

For another CLI, set `agent_command` to an argument array that reads the full task from
stdin. No shell interpolation is used. The subprocess's current directory is the target
repository. It also receives `PAPERFORGE_TASK`, `PAPERFORGE_RUN` and
`PAPERFORGE_RECEIPT`. See [agent contract](docs/AGENT_CONTRACT.md).

## Add existing papers

Before discovery (while the run is in `plan` or `discover`):

```bash
paperforge import-pdf RUN /path/to/paper.pdf --title "Exact title" \
  --doi "10.xxxx/example" --source-url "https://publisher.example/article"
```

Replace illustrative metadata with actual values. Local papers are merged with searches.
For an offline corpus, set `providers` to `[]`; import PDFs before discovery. You still
need an agent to screen and interpret them. Without live verification, citation checks
must remain unverified; offline extraction alone cannot earn scientific readiness.

The default discovery limits are 2 pages per query: up to 200 OpenAlex and 100 arXiv
records per query before deduplication. Change `pages_per_query` or pass
`--pages-per-query` at initialization. The agent handles domain databases and citation
chasing in the screening stage. This is bounded coverage, never a guarantee of all papers.

## Progress, recovery and export

```bash
paperforge status RUN
paperforge run RUN              # resumes the same stage
paperforge retry-ingest RUN     # retries unresolved literature PDFs and resumes
paperforge waive RUN KEY --reason "..." --author "..."  # waive minor/nit issue
paperforge doctor [RUN]         # check Python, PyMuPDF, TeX, network, agent
paperforge recheck RUN          # new audit sequence after manuscript/evidence edits
paperforge export RUN --out /path/outside/run/paper-delivery.zip --include-evidence
```

Exit codes: `0` done/advanced, `2` error/blocked, `3` awaiting manual agent task, `4` needs author decision (disputes/missing PDFs).

Status is `initialized`, `running`, `blocked` or `ready_for_author_review`. The final
status means the configured mechanical and agent-reported gates passed. Human authors
remain responsible for correctness, disclosures, licensing and submission.

A missing dependency, access failure, malformed receipt or build error stops advancement
and records the exact reason. Fix it and resume. If an agent wrote an invalid receipt,
retain a copy in logs, remove that stage's receipt, and resume to retry; do not edit a
success receipt to bypass checks. A stale audit candidate requires `recheck`. If a
process crashes, inspect `run.lock` and remove it only after confirming no run is active.

Default maximum: 8 audit rounds, with 2 clean rounds required. Increase `max_rounds` in
config.json if more work is justified. Zero-change repair cycles stop after 2 attempts.
No quality threshold is relaxed when a budget is reached. Limits are attempt/time limits,
not monetary spending caps; model billing remains controlled by your agent/provider.
A scientific gap needing unavailable data or experiments remains a blocker.

To revise the literature protocol or import additional material after screening, start a
new run with the revised scope. To recover a previously failed selected download, place a
lawfully obtained copy at its recorded `literature/pdfs/<paper_id>.pdf` while in ingestion
and resume. Do not secretly exclude an inaccessible but relevant study to get a green gate.

## Output layout

| Path within a run | Purpose |
|---|---|
| `protocol.json`, `research_brief.md` | Scope, queries, evidence requirements |
| `repository_inventory.json` | Files examined and omissions |
| `literature/search_log.json` | Native search queries, raw results, failures |
| `literature/candidates.json`, `selection.json` | Deduplicated candidates and decisions |
| `literature/pdfs/`, `json/` | Original PDFs, page-level/verified structured text, renders |
| `literature/corpus.json` | Download/extraction status for every included source |
| `evidence/` | Claims, studies, citations, result provenance, extraction verification |
| `paper/` | LaTeX, BibTeX, source figures, compiled PDF, build logs, previews |
| `audits/round-NN/` | Four reports and a deterministic gate decision |
| `issues.json`, `repairs/` | Persistent criticism and documented fixes |
| `tasks/`, `receipts/`, `logs/` | Agent instructions, stage receipts, execution output |
| `state.json`, `events.jsonl` | Resume state and append-only execution history |

## Limits worth understanding

Full PDF semantics are not guaranteed by an automatic parser. The built-in extractor
preserves text per page, blocks/coordinates and page images. Section hierarchy, table
cells, equations, bibliography linkage and completeness require the evidence-stage
agent's reconciliation. GROBID can assist that stage but is not an installed native
adapter in this release. Scanned/unusual PDFs may remain partial.

Passing gates checks structured evidence and artifact consistency; it does not prove an
agent told the truth. The four skills use separate invocations but may share the same
model. They are not four independent human reviewers. Run a real project pilot and
human-check critical claims before relying on this system for a submission.

Snapshotting includes the run corpus, manuscript/evidence and common source/config/data
file extensions in the target repo; it excludes symlinks and common dependency/cache
folders. Large binary datasets and model weights need explicit hashes in the result
manifest. Public-URL checks are basic defenses, not a hardened hostile-network sandbox.
Use trusted repositories and your agent's own execution isolation.

## Development

```bash
python -m unittest discover -s tests -v
python -m pip wheel --no-deps . --wheel-dir dist
```

Tests include an offline, synthetic agent fixture, provider response fixtures, real PDF
extraction, manuscript compilation when the TeX toolchain is installed, stale audits,
issue persistence, missing evidence, path checks and export. The fixture is deliberately
not a scientific reviewer. See [validation](docs/VALIDATION.md).

## Publishing this project later

This folder is structured for a GitHub repository. Review the bundled skill ownership
in [THIRD_PARTY.md](THIRD_PARTY.md), select a license, and inspect the files before pushing.
No license has been assigned on your behalf. Full-text source papers and run credentials
should not be committed. `.paperforge/` is ignored. See [architecture](docs/ARCHITECTURE.md)
and [publication checklist](docs/PUBLISHING.md).
