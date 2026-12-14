# Implementation references

Checked 14 December 2026. Recheck provider documentation before changing integrations;
APIs, quotas, authentication requirements and CLI flags can change.

- OpenAlex API: https://help.openalex.org/api/
- OpenAlex paging: https://help.openalex.org/api/paging/
- OpenAlex authentication: https://help.openalex.org/api/authentication/
- OpenAlex full-text access: https://help.openalex.org/access/fulltext/
- GROBID REST service: https://grobid.readthedocs.io/en/latest/Grobid-service/
- PyMuPDF extraction: https://pymupdf.readthedocs.io/en/latest/recipes-text.html
- PRISMA reporting resources: https://www.prisma-statement.org/prisma-2020
- Codex noninteractive operation: https://learn.chatgpt.com/docs/non-interactive-mode

The default OpenAlex adapter discovers open PDF locations in work metadata; it does not
use the separate metered content-download API. GROBID is an optional agent-side tool,
not a native dependency. PRISMA is reporting guidance to apply where appropriate, not a
claim that every generated review meets a systematic-review protocol.

The Codex command example was also checked against the installed CLI's `exec --help`.
