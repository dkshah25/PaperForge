# Troubleshooting

Every `Blocked` error names the stage or file, the reason, and the next action:

- **Agent task ready (`exit 3`)**: `agent_command` is `null`. Execute the printed `tasks/<stage>_NN.md` with your coding agent, write the receipt, and run `paperforge run RUN` again.
- **Incomplete full-text ingestion (`exit 4`)**: One or more included papers could not be downloaded/extracted. Place lawful PDFs at the listed `literature/pdfs/<id>.pdf` paths and run `paperforge retry-ingest RUN`.
- **Disputed issue deadlock (`exit 4`)**: An issue remained `disputed` for 2+ rounds. Inspect `audits/round-NN/disputes.md` and resolve or waive (`minor`/`nit` only) before resuming.
- **Manuscript build failed (`exit 2`)**: Inspect `paper/build.log` and `paper/main.log`, fix LaTeX/BibTeX errors, and resume.
- **Audit inputs changed during review (`exit 2`)**: The auditor or an external process modified source-of-truth files. Run `paperforge recheck RUN` to start a fresh audit round.
- **Malformed JSON / UTF-8 BOM / Encoding error (`exit 2`)**: Fix the named JSON file (ensure valid UTF-8 without BOM and expected object/array shape) and resume.
- **Another run may be active (`exit 2`)**: Inspect `run.lock`. Dead PIDs on the same host are auto-cleared; otherwise use `paperforge run RUN --force-unlock` only after confirming no run is active.
