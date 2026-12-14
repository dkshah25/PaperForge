# Validation record

Validation date: 14 December 2026. Python 3.12 on Linux.

## Executed

- Standard-library unittest suite: 24 tests passed.
- Offline end-to-end pipeline using a synthetic agent subprocess and local source PDF.
- Actual PyMuPDF text/geometry extraction and page rendering.
- Actual Tectonic compilation and rendered manuscript pages in the pipeline tests.
- A seeded audit issue, a repair, explicit resolution and two clean follow-up audit rounds.
- Round-budget blocking, manual-agent pause, stale audit/PDF detection, issue persistence,
  incomplete extraction, unsupported citations and missing full-text handling.
- Provider fixtures for OpenAlex cursor results and arXiv Atom parsing.
- Path traversal/symlink checks, local-address rejection, locking and publication export.
- Wheel built successfully and installed into a separate target directory.
- Four bundled skill archives checked byte-for-byte against packaged resources.

The host's default pdflatex executable lacked its format file. The successful integration
runs therefore used Tectonic; the default latexmk command requires a complete TeX install.

## Not claimed

- No live OpenAlex/arXiv acquisition benchmark or long-running rate-limit/load test.
- No real coding-agent research/writing run against a scientific project.
- No validation that agent-supplied scientific judgments are correct or unbiased.
- No journal submission, acceptance estimate, plagiarism certification or exhaustive search.
- No large-corpus performance, Windows/macOS execution or OCR-language benchmark.

The fake agent is a contract fixture under tests/. Its text, citations and judgments are
explicitly synthetic and must not be presented as research. A successful fixture run proves
workflow wiring and gate behavior, not that automated research is publication-ready.
